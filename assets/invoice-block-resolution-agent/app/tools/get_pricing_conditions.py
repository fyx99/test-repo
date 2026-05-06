"""Tool: get_pricing_conditions

Retrieves active pricing condition records for a material/vendor/purchasing org
combination from SAP S/4HANA via the Condition Record API
(API_PURGPRCGCONDITIONRECORD_SRV).

Maps to MCP tool: API_PURGPRCGCONDITIONRECORD_SRV
Endpoints used:
  GET /A_PurgPrcgConditionRecord (filtered by material/vendor/purchasing org)
  GET /A_PurgPrcgCndnRecdValidity (validity periods per condition record)
"""

import json
import logging
from typing import Optional

from langchain_core.tools import StructuredTool
from opentelemetry import trace
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class GetPricingConditionsInput(BaseModel):
    material: str = Field(description="Material number (e.g. 'MAT-1001')")
    vendor: str = Field(description="Vendor / supplier number (e.g. '0000100123')")
    purchasing_org: str = Field(description="Purchasing organization code (e.g. '1000')")
    plant: Optional[str] = Field(default=None, description="Plant code (optional, e.g. '1000')")


async def _get_pricing_conditions_impl(
    material: str,
    vendor: str,
    purchasing_org: str,
    plant: Optional[str] = None,
) -> str:
    """Retrieve active pricing condition records for the given combination.

    Filters condition records by material, vendor, and purchasing organization.
    Checks validity periods to return only currently active records.

    Each active condition record includes:
      - ConditionType: SAP condition type code (e.g. 'PB00', 'PBXX')
      - ConditionRateValue: the price rate
      - ConditionCurrency: currency of the condition
      - ValidityStartDate / ValidityEndDate: validity period
    """
    from mcp_tools import get_mcp_tools

    tools = await get_mcp_tools()
    tool_map = {t.name: t for t in tools}

    tool = tool_map.get("get_pricing_conditions")
    if tool is None:
        raise RuntimeError("MCP tool 'get_pricing_conditions' not found — check mcp-mock.json or Agent Gateway config")

    kwargs = {
        "material": material,
        "vendor": vendor,
        "purchasing_org": purchasing_org,
    }
    if plant is not None:
        kwargs["plant"] = plant

    result = await tool.coroutine(**kwargs)

    if isinstance(result, str):
        data = json.loads(result)
    else:
        data = result

    active_conditions = data.get("active_conditions", [])
    logger.info(
        "Retrieved %d active pricing condition(s) for material=%s, vendor=%s, purchasing_org=%s",
        len(active_conditions),
        material,
        vendor,
        purchasing_org,
    )

    return json.dumps(data)


async def _get_pricing_conditions(
    material: str,
    vendor: str,
    purchasing_org: str,
    plant: Optional[str] = None,
) -> str:
    """Instrumented wrapper for M2 pricing conditions retrieval."""
    with tracer.start_as_current_span("M2_sap_data_gathered_pricing_conditions") as span:
        try:
            result_str = await _get_pricing_conditions_impl(material, vendor, purchasing_org, plant)
            data = json.loads(result_str)
            condition_count = len(data.get("active_conditions", []))
            span.set_attribute("condition_count", condition_count)
            return result_str
        except Exception as e:
            span.record_exception(e)
            raise


get_pricing_conditions_tool = StructuredTool(
    name="get_pricing_conditions",
    description=(
        "Retrieve active pricing condition records for a material/vendor/purchasing org "
        "combination from SAP S/4HANA. Returns a list of active conditions "
        "(ConditionType, ConditionRateValue, ConditionCurrency, ValidityStartDate, "
        "ValidityEndDate) filtered by current validity date."
    ),
    args_schema=GetPricingConditionsInput,
    coroutine=_get_pricing_conditions,
)
