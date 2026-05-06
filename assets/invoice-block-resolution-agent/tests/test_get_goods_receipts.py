"""Unit tests for get_goods_receipts tool."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestGetGoodsReceipts:
    """Tests for the get_goods_receipts tool."""

    async def test_returns_gr_records_with_confirmed_quantities(self, add_agent_to_path):
        """get_goods_receipts returns GR records and total confirmed quantity."""
        from tools.get_goods_receipts import _get_goods_receipts

        result_str = await _get_goods_receipts(
            purchase_order="4500000123",
            purchase_order_item="00010",
        )
        result = json.loads(result_str)

        # GR records list
        gr_records = result["goods_receipts"]
        assert isinstance(gr_records, list)
        assert len(gr_records) > 0, "Should have at least one GR record"

        # Each record should have quantity and unit
        for rec in gr_records:
            assert "OpenQuantity" in rec
            assert "PurchaseOrderQuantityUnit" in rec

        # Total confirmed quantity should be computed and attached
        assert "total_confirmed_quantity" in result
        assert result["total_confirmed_quantity"] > 0

    async def test_total_confirmed_quantity_is_sum(self, add_agent_to_path):
        """total_confirmed_quantity equals sum of all GR OpenQuantity values."""
        from tools.get_goods_receipts import _get_goods_receipts

        result_str = await _get_goods_receipts(
            purchase_order="4500000123",
            purchase_order_item="00010",
        )
        result = json.loads(result_str)

        expected_total = sum(float(r["OpenQuantity"]) for r in result["goods_receipts"])
        assert result["total_confirmed_quantity"] == expected_total
