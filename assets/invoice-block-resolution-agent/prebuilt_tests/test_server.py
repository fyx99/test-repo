"""Tests for agent server startup and A2A endpoints."""

import json
import urllib.error
import urllib.request
import uuid

import pytest


@pytest.mark.server
class TestServerStartup:
    def test_server_starts(self, start_agent):
        assert start_agent["process"].poll() is None, "Server process should be running"
        assert start_agent["port"] > 0, "Server should have a valid port"


@pytest.mark.server
class TestA2AEndpoints:
    def test_agent_card_endpoint(self, start_agent):
        port = start_agent["port"]
        url = f"http://localhost:{port}/.well-known/agent-card.json"

        try:
            with urllib.request.urlopen(url, timeout=5) as resp:
                raw = resp.read().decode()
                status = resp.status
        except urllib.error.URLError as e:
            pytest.fail(f"Could not connect to server on port {port}: {e}")

        assert status == 200, f"Agent card endpoint returned status {status}"

        try:
            card_data = json.loads(raw)
        except ValueError as e:
            pytest.fail(f"Agent card endpoint returned invalid JSON: {e}")

        assert "name" in card_data or "agentName" in card_data

    def test_invoke_agent(self, start_agent):
        port = start_agent["port"]
        url = f"http://localhost:{port}"

        payload = json.dumps({
            "jsonrpc": "2.0",
            "method": "message/send",
            "params": {
                "message": {
                    "messageId": str(uuid.uuid4()),
                    "role": "user",
                    "parts": [{"kind": "text", "text": "hello"}],
                }
            },
            "id": 1,
        }).encode()

        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read().decode()
                status = resp.status
        except urllib.error.URLError as e:
            pytest.fail(f"Could not connect to server on port {port}: {e}")

        assert status == 200, f"Agent invocation returned status {status}"

        try:
            result = json.loads(raw)
        except ValueError as e:
            pytest.fail(f"Agent invocation returned invalid JSON: {e}")

        assert "jsonrpc" in result
        assert "result" in result or "error" not in result
