"""Tool: get_goods_receipts

Retrieves goods receipt confirmation records for a purchase order line from
SAP S/4HANA via the Goods Receipt Confirmations OData API (SSPOPENITMGOODSRECEIPT_0001).

Maps to MCP tool: SSPOPENITMGOODSRECEIPT_0001
Endpoints used:
  GET /A_SSPOpenItemGoodsReceipt?$filter=PurchaseOrder eq '{po}' and PurchaseOrderItem eq '{item}'
"""

import json
import logging

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class GetGoodsReceiptsInput(BaseModel):
    purchase_order: str = Field(description="Purchase order number (e.g. '4500000123')")
    purchase_order_item: str = Field(description="PO item number (e.g. '00010')")


async def _get_goods_receipts_impl(purchase_order: str, purchase_order_item: str) -> str:
    """Retrieve GR-confirmed quantities for a PO line.

    Fetches all goods receipt documents for the given PO/item combination and
    returns the total confirmed quantity. Each GR record includes:
      - OpenQuantity: the confirmed quantity on this GR document
      - PurchaseOrderQuantityUnit: unit of measure

    The result includes a 'total_confirmed_quantity' field that sums all GR lines.
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    tool = tool_map.get("get_goods_receipts")
    if tool is None:
        raise RuntimeError("MCP tool 'get_goods_receipts' not found — check mcp-mock.json or Agent Gateway config")

    result = await tool.coroutine(
        purchase_order=purchase_order,
        purchase_order_item=purchase_order_item,
    )

    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    gr_records = data.get("goods_receipts", [])
    total_confirmed = sum(
        float(gr.get("OpenQuantity", 0)) for gr in gr_records
    )

    # Attach computed total to response
    data["total_confirmed_quantity"] = total_confirmed

    logger.info(
        "Retrieved %d GR record(s) for PO %s item %s: total confirmed qty = %s",
        len(gr_records),
        purchase_order,
        purchase_order_item,
        total_confirmed,
    )

    return json.dumps(data)


async def _get_goods_receipts(purchase_order: str, purchase_order_item: str) -> str:
    """Instrumented wrapper for M2 GR data retrieval."""
    with tracer.start_as_current_span("M2_sap_data_gathered_goods_receipts") as span:
        try:
            result_str = await _get_goods_receipts_impl(purchase_order, purchase_order_item)
            data = json.loads(result_str)
            gr_count = len(data.get("goods_receipts", []))
            span.set_attribute("gr_count", gr_count)
            return result_str
        except Exception as e:
            span.record_exception(e)
            raise


get_goods_receipts_tool = StructuredTool(
    name="get_goods_receipts",
    description=(
        "Retrieve goods receipt confirmation records for a purchase order line from "
        "SAP S/4HANA. Returns a list of GR records with confirmed quantities "
        "(OpenQuantity, PurchaseOrderQuantityUnit) and a total_confirmed_quantity "
        "field summing all GR lines for the PO item."
    ),
    args_schema=GetGoodsReceiptsInput,
    coroutine=_get_goods_receipts,
)
