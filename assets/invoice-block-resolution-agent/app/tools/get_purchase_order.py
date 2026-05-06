"""Tool: get_purchase_order

Retrieves purchase order header, items, and pricing elements from SAP S/4HANA
via the Purchase Order OData API (CE_PURCHASEORDER_0001).

Maps to MCP tool: CE_PURCHASEORDER_0001
Endpoints used:
  GET /PurchaseOrder/{purchase_order}
  GET /PurchaseOrder/{purchase_order}/_PurchaseOrderItem
  GET /PurchaseOrderItem/{purchase_order}/{item}/_PurOrdPricingElement
"""

import json
import logging
from typing import Optional

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class GetPurchaseOrderInput(BaseModel):
    purchase_order: str = Field(description="Purchase order number (e.g. '4500000123')")
    purchase_order_item: Optional[str] = Field(
        default=None,
        description="PO item number (e.g. '00010'). If omitted, fetches all items."
    )


async def _get_purchase_order_impl(purchase_order: str, purchase_order_item: Optional[str] = None) -> str:
    """Retrieve PO header, item quantities, pricing conditions, and tolerances.

    Returns:
      - PO header: Supplier, CompanyCode, PurchasingOrganization
      - Per-item data: OrderQuantity, NetPriceAmount, NetPriceCurrency,
        Material, Plant, GoodsReceiptIndicator, InvoiceReceiptIndicator
      - Pricing elements per item: ConditionType, ConditionRateValue, ConditionCurrency
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    tool = tool_map.get("get_purchase_order")
    if tool is None:
        raise RuntimeError("MCP tool 'get_purchase_order' not found — check mcp-mock.json or Agent Gateway config")

    kwargs = {"purchase_order": purchase_order}
    if purchase_order_item is not None:
        kwargs["purchase_order_item"] = purchase_order_item

    result = await tool.coroutine(**kwargs)

    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    logger.info(
        "Retrieved PO %s: supplier=%s, %d item(s)",
        purchase_order,
        data.get("header", {}).get("Supplier"),
        len(data.get("items", [])),
    )

    return json.dumps(data)


async def _get_purchase_order(purchase_order: str, purchase_order_item: Optional[str] = None) -> str:
    """Instrumented wrapper that emits M2 partial milestone spans and logs."""
    with tracer.start_as_current_span("M2_sap_data_gathered_purchase_order") as span:
        try:
            result_str = await _get_purchase_order_impl(purchase_order, purchase_order_item)
            span.set_attribute("purchase_order", purchase_order)
            return result_str
        except Exception as e:
            span.record_exception(e)
            raise


get_purchase_order_tool = StructuredTool(
    name="get_purchase_order",
    description=(
        "Retrieve purchase order header, items, and pricing elements from SAP S/4HANA. "
        "Returns PO header (Supplier, CompanyCode, PurchasingOrganization) and per-item "
        "data (OrderQuantity, NetPriceAmount, NetPriceCurrency, Material, Plant, "
        "GoodsReceiptIndicator, InvoiceReceiptIndicator) with pricing elements "
        "(ConditionType, ConditionRateValue, ConditionCurrency)."
    ),
    args_schema=GetPurchaseOrderInput,
    coroutine=_get_purchase_order,
)
