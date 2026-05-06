"""Unit tests for get_pricing_conditions tool."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestGetPricingConditions:
    """Tests for the get_pricing_conditions tool."""

    async def test_returns_active_conditions(self, add_agent_to_path):
        """get_pricing_conditions returns active condition records."""
        from tools.get_pricing_conditions import _get_pricing_conditions

        result_str = await _get_pricing_conditions(
            material="MAT-1001",
            vendor="0000100123",
            purchasing_org="1000",
        )
        result = json.loads(result_str)

        active = result["active_conditions"]
        assert isinstance(active, list)
        assert len(active) > 0, "Should have at least one active condition"

        # Each condition should have type, rate, and currency
        for cond in active:
            assert "ConditionType" in cond
            assert "ConditionRateValue" in cond
            assert "ConditionCurrency" in cond

    async def test_validity_dates_present(self, add_agent_to_path):
        """Active conditions include validity start and end dates."""
        from tools.get_pricing_conditions import _get_pricing_conditions

        result_str = await _get_pricing_conditions(
            material="MAT-1001",
            vendor="0000100123",
            purchasing_org="1000",
        )
        result = json.loads(result_str)

        for cond in result["active_conditions"]:
            assert "ValidityStartDate" in cond
            assert "ValidityEndDate" in cond

    async def test_optional_plant_parameter(self, add_agent_to_path):
        """get_pricing_conditions accepts optional plant parameter."""
        from tools.get_pricing_conditions import _get_pricing_conditions

        result_str = await _get_pricing_conditions(
            material="MAT-1001",
            vendor="0000100123",
            purchasing_org="1000",
            plant="1000",
        )
        result = json.loads(result_str)
        assert "active_conditions" in result
