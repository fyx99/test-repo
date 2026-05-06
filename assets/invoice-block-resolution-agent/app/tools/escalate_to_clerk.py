"""Tool: escalate_to_clerk

Delivers a structured escalation payload to the responsible AP clerk when
an invoice cannot be auto-released (confidence too low, variance exceeds
tolerance, amount too high, or root cause is inconclusive).

In local/test mode: logs the escalation payload.
In production: would call a notification service (SAP BTP notification,
email, or SAP workflow task) to deliver the payload to the AP clerk.
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class VarianceLine(BaseModel):
    invoice_item: str = Field(description="Invoice line item number")
    material: str = Field(description="Material number")
    po_quantity: float = Field(description="Purchase order quantity")
    gr_quantity: float = Field(description="Goods receipt confirmed quantity")
    invoiced_quantity: float = Field(description="Invoiced quantity")
    qty_delta_pct: float = Field(description="Quantity deviation percentage (0.0–1.0)")
    po_price: float = Field(description="Purchase order price")
    invoiced_price: float = Field(description="Invoiced unit price")
    price_delta_pct: float = Field(description="Price deviation percentage (0.0–1.0)")


class EscalateToClerkInput(BaseModel):
    invoice_id: str = Field(description="SupplierInvoice document number")
    fiscal_year: str = Field(description="Fiscal year of the invoice")
    vendor: str = Field(description="Vendor / supplier number")
    invoice_amount: float = Field(description="Invoice gross amount")
    currency: str = Field(description="Invoice currency (e.g. 'EUR')")
    root_cause: str = Field(
        description="Root cause classification: QUANTITY_DEVIATION, PRICE_DEVIATION, COMBINED_DEVIATION, WITHIN_TOLERANCE, or INCONCLUSIVE"
    )
    variance_summary: list[dict[str, Any]] = Field(
        description="Per-line variance breakdown with qty and price deltas"
    )
    recommendation: str = Field(description="Agent recommendation: RELEASE or KEEP_BLOCK")
    confidence_score: float = Field(description="Confidence score between 0.0 and 1.0")
    reasoning: str = Field(description="Full reasoning narrative for the escalation")


async def _escalate_to_clerk_impl(
    invoice_id: str,
    fiscal_year: str,
    vendor: str,
    invoice_amount: float,
    currency: str,
    root_cause: str,
    variance_summary: list[dict[str, Any]],
    recommendation: str,
    confidence_score: float,
    reasoning: str,
) -> str:
    """Construct and deliver a structured escalation payload to the AP clerk.

    In production this would call a notification service. In local/test mode
    this logs the payload and returns a confirmation.

    Returns a confirmation dict with escalation_id (UUID), invoice_id,
    clerk_notified=True, and timestamp.
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    escalation_payload = {
        "escalation_id": str(uuid.uuid4()),
        "invoice_id": invoice_id,
        "fiscal_year": fiscal_year,
        "vendor": vendor,
        "invoice_amount": invoice_amount,
        "currency": currency,
        "root_cause": root_cause,
        "variance_summary": variance_summary,
        "recommendation": recommendation,
        "confidence_score": confidence_score,
        "reasoning": reasoning,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    tool = tool_map.get("escalate_to_clerk")
    if tool is not None:
        # Delegate to MCP tool if available (production notification channel)
        result = await tool.coroutine(
            invoice_id=invoice_id,
            fiscal_year=fiscal_year,
            vendor=vendor,
            invoice_amount=invoice_amount,
            currency=currency,
            root_cause=root_cause,
            variance_summary=variance_summary,
            recommendation=recommendation,
            confidence_score=confidence_score,
            reasoning=reasoning,
        )
        if isinstance(result, str):
            response_data = json.loads(result)
        else:
            response_data = result
    else:
        # Fallback: log the escalation (local/test mode)
        logger.info("ESCALATION PAYLOAD:\n%s", json.dumps(escalation_payload, indent=2))
        response_data = {}

    # Own generated UUID always takes precedence over mock/service response_data
    confirmation = {
        **response_data,
        "escalation_id": escalation_payload["escalation_id"],
        "invoice_id": invoice_id,
        "clerk_notified": True,
        "timestamp": escalation_payload["timestamp"],
    }

    logger.info(
        "Escalated invoice %s (FY %s) to AP clerk: root_cause=%s, confidence=%.2f, recommendation=%s, escalation_id=%s",
        invoice_id,
        fiscal_year,
        root_cause,
        confidence_score,
        recommendation,
        confirmation["escalation_id"],
    )

    return json.dumps(confirmation)


async def _escalate_to_clerk(
    invoice_id: str,
    fiscal_year: str,
    vendor: str,
    invoice_amount: float,
    currency: str,
    root_cause: str,
    variance_summary: list[dict[str, Any]],
    recommendation: str,
    confidence_score: float,
    reasoning: str,
) -> str:
    """Instrumented wrapper — emits M4 decision (escalate) and M5 action spans."""
    with tracer.start_as_current_span("M4_decision_reached") as m4_span:
        m4_span.set_attribute("action", "escalate")
        m4_span.set_attribute("confidence_score", confidence_score)
        logger.info(
            "M4.achieved: Decision reached for invoice %s — action: escalate, confidence: %.2f",
            invoice_id, confidence_score,
        )

    with tracer.start_as_current_span("M5_action_executed_escalate") as m5_span:
        try:
            result_str = await _escalate_to_clerk_impl(
                invoice_id=invoice_id,
                fiscal_year=fiscal_year,
                vendor=vendor,
                invoice_amount=invoice_amount,
                currency=currency,
                root_cause=root_cause,
                variance_summary=variance_summary,
                recommendation=recommendation,
                confidence_score=confidence_score,
                reasoning=reasoning,
            )
            result = json.loads(result_str)
            clerk_id = result.get("clerk_email", "ap-clerk")
            logger.info(
                "M5.achieved: Action executed for invoice %s — escalated to clerk %s",
                invoice_id, clerk_id,
            )
            m5_span.set_attribute("invoice_id", invoice_id)
            m5_span.set_attribute("action", "escalated")
            return result_str
        except Exception as e:
            logger.error(
                "M5.missed: Action execution failed for invoice %s — notification delivery failure: %s — manual intervention required",
                invoice_id, str(e),
            )
            m5_span.record_exception(e)
            raise


escalate_to_clerk_tool = StructuredTool(
    name="escalate_to_clerk",
    description=(
        "Deliver a structured escalation payload to the AP clerk for invoices that "
        "cannot be auto-released. Payload includes invoice number, vendor, amount, "
        "block reason, per-line variance breakdown, root cause classification, "
        "confidence score, and recommendation (RELEASE or KEEP_BLOCK). "
        "Returns confirmation with escalation_id and clerk_notified=True."
    ),
    args_schema=EscalateToClerkInput,
    coroutine=_escalate_to_clerk,
)
