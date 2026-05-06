"""Tests for agent file structure and module validity."""

import pytest


@pytest.mark.structure
class TestRequiredFiles:
    """Test that all required files exist."""

    def test_agent_directory_exists(self, agent_path):
        assert agent_path.exists(), f"Agent directory not found: {agent_path}"
        assert agent_path.is_dir(), f"Agent path is not a directory: {agent_path}"

    def test_app_directory_exists(self, agent_app_path):
        assert agent_app_path.exists(), f"App directory not found: {agent_app_path}"
        assert agent_app_path.is_dir(), f"App path is not a directory: {agent_app_path}"

    def test_requirements_txt_exists(self, agent_path):
        req_file = agent_path / "requirements.txt"
        assert req_file.exists(), "requirements.txt is missing"
        assert req_file.stat().st_size > 0, "requirements.txt is empty"

    def test_tools_directory_exists(self, agent_app_path):
        tools_dir = agent_app_path / "tools"
        assert tools_dir.exists(), "app/tools/ directory is missing"
        assert tools_dir.is_dir(), "app/tools/ is not a directory"

    def test_all_tool_files_exist(self, agent_app_path):
        tools_dir = agent_app_path / "tools"
        expected = [
            "get_blocked_invoice.py",
            "get_purchase_order.py",
            "get_goods_receipts.py",
            "get_pricing_conditions.py",
            "get_info_record.py",
            "release_invoice_block.py",
            "escalate_to_clerk.py",
        ]
        for f in expected:
            assert (tools_dir / f).exists(), f"Missing tool file: {f}"

    def test_mcp_mock_exists(self, agent_path):
        mock_file = agent_path / "mcp-mock.json"
        assert mock_file.exists(), "mcp-mock.json is missing"
        assert mock_file.stat().st_size > 0, "mcp-mock.json is empty"
