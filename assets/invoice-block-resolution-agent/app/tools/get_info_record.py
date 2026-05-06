"""Tool: get_info_record

Retrieves purchasing info record data from SAP S/4HANA via the Purchasing
Info Record OData API (API_INFORECORD_PROCESS_SRV).

Maps to MCP tool: API_INFORECORD_PROCESS_SRV
Endpoints used:
  GET /A_PurchasingInfoRecord (filtered by vendor and material)
  GET /A_PurgInfoRecdOrgPlantData (org/plant-specific pricing data)
"""

import json
import logging
from typing import Optional

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class GetInfoRecordInput(BaseModel):
    vendor: str = Field(description="Vendor / supplier number (e.g. '0000100123')")
    material: str = Field(description="Material number (e.g. 'MAT-1001')")
    purchasing_org: str = Field(description="Purchasing organization code (e.g. '1000')")
    plant: Optional[str] = Field(default=None, description="Plant code (optional, e.g. '1000')")


async def _get_info_record_impl(
    vendor: str,
    material: str,
    purchasing_org: str,
    plant: Optional[str] = None,
) -> str:
    """Retrieve purchasing info record with historical price data.

    Returns the info record header (PurchasingInfoRecord ID, Supplier, Material)
    and org/plant-specific data including:
      - LastPurchaseOrderPrice: last agreed purchase price
      - PriceUnit: quantity unit for the price
      - Currency: price currency
      - PlannedDeliveryDuration: expected lead time in days

    The last purchase order price serves as a historical reference for price
    variance analysis when current PO pricing is disputed.
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    tool = tool_map.get("get_info_record")
    if tool is None:
        raise RuntimeError("MCP tool 'get_info_record' not found — check mcp-mock.json or Agent Gateway config")

    kwargs = {
        "vendor": vendor,
        "material": material,
        "purchasing_org": purchasing_org,
    }
    if plant is not None:
        kwargs["plant"] = plant

    result = await tool.coroutine(**kwargs)

    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    header = data.get("header", {})
    org_plant_data = data.get("org_plant_data", {})
    logger.info(
        "Retrieved info record %s for vendor=%s, material=%s: last_po_price=%s %s",
        header.get("PurchasingInfoRecord"),
        vendor,
        material,
        org_plant_data.get("LastPurchaseOrderPrice"),
        org_plant_data.get("Currency"),
    )

    return json.dumps(data)


async def _get_info_record(
    vendor: str,
    material: str,
    purchasing_org: str,
    plant: Optional[str] = None,
) -> str:
    """Instrumented wrapper for M2 info record retrieval. Emits M2 milestone log when all data gathered."""
    with tracer.start_as_current_span("M2_sap_data_gathered_info_record") as span:
        try:
            result_str = await _get_info_record_impl(vendor, material, purchasing_org, plant)
            # M2 achieved log — info record is the last of 4 data retrieval steps
            logger.info(
                "M2.achieved: All SAP data retrieved — info record fetched for vendor %s, material %s",
                vendor, material,
            )
            span.set_attribute("vendor", vendor)
            span.set_attribute("material", material)
            return result_str
        except Exception as e:
            logger.warning(
                "M2.missed: Incomplete SAP data — info record unavailable for vendor %s, material %s — escalating without analysis",
                vendor, material,
            )
            span.record_exception(e)
            raise


get_info_record_tool = StructuredTool(
    name="get_info_record",
    description=(
        "Retrieve purchasing info record from SAP S/4HANA for a vendor/material "
        "combination. Returns header (PurchasingInfoRecord, Supplier, Material) and "
        "org/plant data (LastPurchaseOrderPrice, PriceUnit, Currency, "
        "PlannedDeliveryDuration). Used as a historical price reference for variance analysis."
    ),
    args_schema=GetInfoRecordInput,
    coroutine=_get_info_record,
)
