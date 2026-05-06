"""Unit tests for release_invoice_block tool."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestReleaseInvoiceBlock:
    """Tests for the release_invoice_block tool."""

    async def test_successful_release_returns_confirmation(self, add_agent_to_path):
        """release_invoice_block returns confirmation with action='released'."""
        from tools.release_invoice_block import _release_invoice_block

        result_str = await _release_invoice_block(
            invoice_id="5105600001",
            fiscal_year="2024",
            reason=(
                "All line items within tolerance: qty_delta=2.0% (<5%), "
                "price_delta=0.8% (<3%). Root cause: WITHIN_TOLERANCE. "
                "Confidence: 0.95. Auto-release approved."
            ),
        )
        result = json.loads(result_str)

        assert result["action"] == "released"
        assert result["invoice_id"] == "5105600001"
        assert result["fiscal_year"] == "2024"
        assert "reason" in result
        assert "timestamp" in result

    async def test_release_confirmation_has_timestamp(self, add_agent_to_path):
        """release_invoice_block confirmation includes a UTC timestamp."""
        from tools.release_invoice_block import _release_invoice_block

        result_str = await _release_invoice_block(
            invoice_id="5105600001",
            fiscal_year="2024",
            reason="Variance within tolerance — auto-releasing.",
        )
        result = json.loads(result_str)

        assert "timestamp" in result
        # Timestamp should be ISO format with timezone info
        assert "T" in result["timestamp"]
