"""Tool: get_blocked_invoice

Retrieves a blocked supplier invoice header and its line items from SAP S/4HANA
via the Supplier Invoice OData API (API_SUPPLIERINVOICE_PROCESS_SRV).

Maps to MCP tool: API_SUPPLIERINVOICE_PROCESS_SRV
Endpoints used:
  GET /A_SupplierInvoice(SupplierInvoice='{invoice_id}',FiscalYear='{fiscal_year}')
  GET /A_SupplierInvoice(...)/to_SuplrInvcItemPurOrdRef
"""

import json
import logging
from typing import Optional

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class GetBlockedInvoiceInput(BaseModel):
    invoice_id: str = Field(description="SupplierInvoice document number (e.g. '5105600001')")
    fiscal_year: str = Field(description="Fiscal year of the invoice (e.g. '2024')")


async def _get_blocked_invoice_impl(invoice_id: str, fiscal_year: str) -> str:
    """Retrieve blocked invoice header and line items from SAP S/4HANA.

    Returns invoice header fields (CompanyCode, InvoicingParty, InvoiceGrossAmount,
    DocumentCurrency, PaymentBlockingReason, PostingDate) and a list of PO-referenced
    line items (SupplierInvoiceItem, PurchaseOrder, PurchaseOrderItem,
    SupplierInvoiceItemAmount, InvoicedQuantity, PurchaseOrderQuantityUnit).

    Raises ValueError if the invoice is not blocked (PaymentBlockingReason is empty).
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    # This tool delegates to the MCP-mapped get_blocked_invoice tool at runtime.
    # In test mode, mcp-mock.json provides the response; in production the Agent
    # Gateway routes calls to API_SUPPLIERINVOICE_PROCESS_SRV.
    tool = tool_map.get("get_blocked_invoice")
    if tool is None:
        raise RuntimeError("MCP tool 'get_blocked_invoice' not found — check mcp-mock.json or Agent Gateway config")

    result = await tool.coroutine(invoice_id=invoice_id, fiscal_year=fiscal_year)

    # Parse and validate
    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    header = data.get("header", {})
    payment_blocking_reason = header.get("PaymentBlockingReason", "")
    if not payment_blocking_reason:
        raise ValueError(
            f"Invoice {invoice_id} (FY {fiscal_year}) is not blocked; nothing to investigate."
        )

    logger.info(
        "Retrieved blocked invoice %s (FY %s): vendor=%s, amount=%s %s, block_reason=%s",
        invoice_id,
        fiscal_year,
        header.get("InvoicingParty"),
        header.get("InvoiceGrossAmount"),
        header.get("DocumentCurrency"),
        payment_blocking_reason,
    )

    return json.dumps(data)


async def _get_blocked_invoice(invoice_id: str, fiscal_year: str) -> str:
    """Instrumented wrapper that emits M1 milestone spans and logs."""
    with tracer.start_as_current_span("M1_invoice_block_detected") as span:
        try:
            result_str = await _get_blocked_invoice_impl(invoice_id, fiscal_year)
            data = json.loads(result_str)
            header = data.get("header", {})
            vendor_id = header.get("InvoicingParty", "unknown")
            company_code = header.get("CompanyCode", "unknown")
            logger.info(
                "M1.achieved: Invoice block detected for invoice %s, vendor %s, company code %s",
                invoice_id, vendor_id, company_code,
            )
            span.set_attribute("invoice_id", invoice_id)
            span.set_attribute("vendor_id", vendor_id)
            span.set_attribute("company_code", company_code)
            return result_str
        except Exception as e:
            logger.warning(
                "M1.missed: Failed to retrieve or confirm block status for invoice %s — escalating",
                invoice_id,
            )
            span.record_exception(e)
            raise


get_blocked_invoice_tool = StructuredTool(
    name="get_blocked_invoice",
    description=(
        "Retrieve a blocked supplier invoice header and its PO-referenced line items "
        "from SAP S/4HANA. Returns header fields (CompanyCode, InvoicingParty, "
        "InvoiceGrossAmount, DocumentCurrency, PaymentBlockingReason, PostingDate) and "
        "line items (SupplierInvoiceItem, PurchaseOrder, PurchaseOrderItem, "
        "InvoicedQuantity, SupplierInvoiceItemAmount, PurchaseOrderQuantityUnit). "
        "Raises an error if the invoice is not blocked."
    ),
    args_schema=GetBlockedInvoiceInput,
    coroutine=_get_blocked_invoice,
)
