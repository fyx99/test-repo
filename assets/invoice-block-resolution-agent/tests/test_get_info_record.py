"""Unit tests for get_info_record tool."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestGetInfoRecord:
    """Tests for the get_info_record tool."""

    async def test_returns_info_record_with_last_po_price(self, add_agent_to_path):
        """get_info_record returns info record with last purchase order price."""
        from tools.get_info_record import _get_info_record

        result_str = await _get_info_record(
            vendor="0000100123",
            material="MAT-1001",
            purchasing_org="1000",
        )
        result = json.loads(result_str)

        # Header
        header = result["header"]
        assert "PurchasingInfoRecord" in header
        assert "Supplier" in header
        assert "Material" in header

        # Org/plant data with historical price
        org_plant = result["org_plant_data"]
        assert "LastPurchaseOrderPrice" in org_plant
        assert "Currency" in org_plant
        assert "PriceUnit" in org_plant
        assert float(org_plant["LastPurchaseOrderPrice"]) > 0

    async def test_optional_plant_parameter(self, add_agent_to_path):
        """get_info_record accepts optional plant parameter."""
        from tools.get_info_record import _get_info_record

        result_str = await _get_info_record(
            vendor="0000100123",
            material="MAT-1001",
            purchasing_org="1000",
            plant="1000",
        )
        result = json.loads(result_str)
        assert "header" in result
        assert "org_plant_data" in result
