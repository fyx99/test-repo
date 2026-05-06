"""Unit tests for get_purchase_order tool."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestGetPurchaseOrder:
    """Tests for the get_purchase_order tool."""

    async def test_returns_po_header_and_items(self, add_agent_to_path):
        """get_purchase_order returns PO header, items, and pricing elements."""
        from tools.get_purchase_order import _get_purchase_order

        result_str = await _get_purchase_order(purchase_order="4500000123")
        result = json.loads(result_str)

        # Header
        header = result["header"]
        assert header["PurchaseOrder"] == "4500000123"
        assert "Supplier" in header
        assert "CompanyCode" in header
        assert "PurchasingOrganization" in header

        # Items
        items = result["items"]
        assert len(items) > 0, "Should have at least one item"
        item = items[0]
        assert "OrderQuantity" in item
        assert "NetPriceAmount" in item
        assert "NetPriceCurrency" in item
        assert "Material" in item
        assert "GoodsReceiptIndicator" in item

        # Pricing elements
        pricing = item.get("pricing_elements", [])
        assert len(pricing) > 0, "Item should have pricing elements"
        assert "ConditionType" in pricing[0]
        assert "ConditionRateValue" in pricing[0]

    async def test_optional_item_filter(self, add_agent_to_path):
        """get_purchase_order accepts an optional item filter."""
        from tools.get_purchase_order import _get_purchase_order

        result_str = await _get_purchase_order(
            purchase_order="4500000123",
            purchase_order_item="00010",
        )
        result = json.loads(result_str)
        assert "header" in result
        assert "items" in result
