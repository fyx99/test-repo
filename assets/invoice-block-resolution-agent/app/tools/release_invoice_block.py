"""Tool: release_invoice_block

⚠️  WRITE OPERATION — this tool modifies data in SAP S/4HANA.

Clears the payment blocking reason on a supplier invoice via the Supplier
Invoice OData API (API_SUPPLIERINVOICE_PROCESS_SRV).

Maps to MCP tool: API_SUPPLIERINVOICE_PROCESS_SRV (write)
Endpoint used:
  PATCH /A_SupplierInvoice(SupplierInvoice='{invoice_id}',FiscalYear='{fiscal_year}')
  Body: {"PaymentBlockingReason": ""}

IMPORTANT: This tool must ONLY be called when the confidence score exceeds
CONFIDENCE_THRESHOLD and the invoice amount is below MAX_AUTO_RELEASE_AMOUNT.
Never call this tool on ambiguous cases or when any read tool has failed.
"""

import json
import logging
from datetime import datetime, timezone

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class ReleaseInvoiceBlockInput(BaseModel):
    invoice_id: str = Field(description="SupplierInvoice document number (e.g. '5105600001')")
    fiscal_year: str = Field(description="Fiscal year of the invoice (e.g. '2024')")
    reason: str = Field(
        description="Human-readable rationale for the release decision, including root cause and variance summary"
    )


async def _release_invoice_block_impl(invoice_id: str, fiscal_year: str, reason: str) -> str:
    """Clear the payment block on a supplier invoice in SAP S/4HANA.

    ⚠️  SIDE EFFECT: This function MODIFIES SAP data by setting PaymentBlockingReason
    to an empty string on the specified invoice. This enables the invoice for payment.

    Only call this function when:
    1. All read tools have returned successfully
    2. Variance analysis shows all lines within configured tolerances
    3. Invoice amount is below MAX_AUTO_RELEASE_AMOUNT
    4. Confidence score exceeds CONFIDENCE_THRESHOLD
    5. Root cause is not INCONCLUSIVE

    Returns a confirmation dict with invoice_id, fiscal_year, action="released",
    reason, and timestamp.
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    tool = tool_map.get("release_invoice_block")
    if tool is None:
        raise RuntimeError("MCP tool 'release_invoice_block' not found — check mcp-mock.json or Agent Gateway config")

    result = await tool.coroutine(
        invoice_id=invoice_id,
        fiscal_year=fiscal_year,
        reason=reason,
    )

    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    # Enrich response with standard fields
    confirmation = {
        "invoice_id": invoice_id,
        "fiscal_year": fiscal_year,
        "action": "released",
        "reason": reason,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        **data,
    }

    logger.info(
        "Invoice block released: invoice=%s, fiscal_year=%s, reason=%s",
        invoice_id,
        fiscal_year,
        reason[:100],
    )

    return json.dumps(confirmation)


async def _release_invoice_block(invoice_id: str, fiscal_year: str, reason: str) -> str:
    """Instrumented wrapper — emits M4 decision (release) and M5 action spans."""
    with tracer.start_as_current_span("M4_decision_reached") as m4_span:
        m4_span.set_attribute("action", "release")
        logger.info(
            "M4.achieved: Decision reached for invoice %s — action: release, confidence: HIGH",
            invoice_id,
        )

    with tracer.start_as_current_span("M5_action_executed_release") as m5_span:
        try:
            result_str = await _release_invoice_block_impl(invoice_id, fiscal_year, reason)
            logger.info(
                "M5.achieved: Action executed for invoice %s — released in SAP",
                invoice_id,
            )
            m5_span.set_attribute("invoice_id", invoice_id)
            m5_span.set_attribute("action", "released")
            return result_str
        except Exception as e:
            logger.error(
                "M5.missed: Action execution failed for invoice %s — release API error: %s — manual intervention required",
                invoice_id, str(e),
            )
            m5_span.record_exception(e)
            raise


release_invoice_block_tool = StructuredTool(
    name="release_invoice_block",
    description=(
        "⚠️ WRITE OPERATION — clears the payment block on a supplier invoice in SAP S/4HANA. "
        "Sets PaymentBlockingReason to empty string to enable payment processing. "
        "ONLY call this when confidence is HIGH (all variances within tolerance, "
        "amount below threshold, root cause not INCONCLUSIVE). "
        "Returns confirmation with action='released' and timestamp."
    ),
    args_schema=ReleaseInvoiceBlockInput,
    coroutine=_release_invoice_block,
)
