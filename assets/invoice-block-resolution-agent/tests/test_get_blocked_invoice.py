"""Unit tests for get_blocked_invoice tool."""

import json
import sys
from pathlib import Path

import pytest

# Ensure app/ is on the path
sys.path.insert(0, str(Path(__file__).parent.parent / "app"))


class TestGetBlockedInvoice:
    """Tests for the get_blocked_invoice tool."""

    async def test_happy_path_returns_blocked_invoice(self, add_agent_to_path):
        """get_blocked_invoice returns invoice header and line items when invoice is blocked."""
        from tools.get_blocked_invoice import _get_blocked_invoice

        result_str = await _get_blocked_invoice(
            invoice_id="5105600001",
            fiscal_year="2024",
        )

        result = json.loads(result_str)

        # Header assertions
        header = result["header"]
        assert header["SupplierInvoice"] == "5105600001"
        assert header["FiscalYear"] == "2024"
        assert header["CompanyCode"] == "1000"
        assert header["PaymentBlockingReason"] != "", "Invoice should be blocked"
        assert header["InvoiceGrossAmount"] is not None
        assert header["DocumentCurrency"] == "EUR"

        # Line items
        line_items = result["line_items"]
        assert len(line_items) > 0, "Should have at least one line item"
        first_line = line_items[0]
        assert "PurchaseOrder" in first_line
        assert "InvoicedQuantity" in first_line
        assert "SupplierInvoiceItemAmount" in first_line

    async def test_not_blocked_raises_error(self, add_agent_to_path, monkeypatch):
        """get_blocked_invoice raises ValueError when invoice is not blocked."""
        from tools.get_blocked_invoice import _get_blocked_invoice
        from mcp_tools import _build_mock_tools

        # Patch the mock response to return an invoice without a block reason
        import mcp_tools as mcp_tools_mod

        original_build = mcp_tools_mod._build_mock_tools

        def patched_build():
            tools = original_build()
            for tool in tools:
                if tool.name == "get_blocked_invoice":
                    # Override the coroutine to return an unblocked invoice
                    async def unblocked_coroutine(**kwargs):
                        return json.dumps({
                            "header": {
                                "SupplierInvoice": "5105600002",
                                "FiscalYear": "2024",
                                "CompanyCode": "1000",
                                "InvoicingParty": "0000100123",
                                "InvoiceGrossAmount": "5000.00",
                                "DocumentCurrency": "EUR",
                                "PaymentBlockingReason": "",
                                "PostingDate": "2024-03-15",
                            },
                            "line_items": []
                        })
                    tool.coroutine = unblocked_coroutine
            return tools

        monkeypatch.setattr(mcp_tools_mod, "_build_mock_tools", patched_build)

        with pytest.raises(ValueError, match="not blocked"):
            await _get_blocked_invoice(
                invoice_id="5105600002",
                fiscal_year="2024",
            )
