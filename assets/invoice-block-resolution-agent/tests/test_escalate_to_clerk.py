"""Unit tests for escalate_to_clerk tool."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestEscalateToClerk:
    """Tests for the escalate_to_clerk tool."""

    async def test_escalation_returns_confirmation_with_clerk_notified(self, add_agent_to_path):
        """escalate_to_clerk returns confirmation with clerk_notified=True."""
        from tools.escalate_to_clerk import _escalate_to_clerk

        result_str = await _escalate_to_clerk(
            invoice_id="5105600003",
            fiscal_year="2024",
            vendor="0000100123",
            invoice_amount=75000.00,
            currency="EUR",
            root_cause="PRICE_DEVIATION",
            variance_summary=[
                {
                    "invoice_item": "1",
                    "material": "MAT-1001",
                    "po_quantity": 100.0,
                    "gr_quantity": 100.0,
                    "invoiced_quantity": 100.0,
                    "qty_delta_pct": 0.0,
                    "po_price": 125.00,
                    "invoiced_price": 148.75,
                    "price_delta_pct": 0.19,
                }
            ],
            recommendation="KEEP_BLOCK",
            confidence_score=0.42,
            reasoning=(
                "Invoice amount EUR 75,000 exceeds auto-release cap of EUR 50,000. "
                "Additionally, price deviation of 19.0% on line item 1 significantly "
                "exceeds the 3% tolerance. Root cause: PRICE_DEVIATION. Escalating to AP clerk."
            ),
        )

        result = json.loads(result_str)

        assert result["clerk_notified"] is True
        assert result["invoice_id"] == "5105600003"
        assert "escalation_id" in result
        assert "timestamp" in result

    async def test_escalation_id_is_unique_uuid(self, add_agent_to_path):
        """Each escalation produces a unique escalation_id."""
        from tools.escalate_to_clerk import _escalate_to_clerk

        kwargs = dict(
            invoice_id="5105600004",
            fiscal_year="2024",
            vendor="0000100456",
            invoice_amount=8500.00,
            currency="EUR",
            root_cause="QUANTITY_DEVIATION",
            variance_summary=[],
            recommendation="KEEP_BLOCK",
            confidence_score=0.55,
            reasoning="Quantity deviation of 8% exceeds 5% tolerance.",
        )

        result1 = json.loads(await _escalate_to_clerk(**kwargs))
        result2 = json.loads(await _escalate_to_clerk(**kwargs))

        assert result1["escalation_id"] != result2["escalation_id"], "Each escalation must have a unique ID"
