"""
MCP Client for Agent Gateway Integration.

Loads MCP tools from Agent Gateway using volume mount or environment variable credentials with mTLS authentication.
"""

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from typing import Any, Callable

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

logger = logging.getLogger(__name__)

# Hardcoded MCP endpoint path (will be configurable in the future)
MCP_ENDPOINT_PATH = "/v1/mcp/sap.mcpbuilder:apiResource:cost-center:v1/730297600"

# Resource name for token request
AGW_RESOURCE_NAME = "agent-gateway"


@dataclass
class AgwCredentials:
    """Credentials for Agent Gateway authentication."""

    auth_type: str
    certificate: str
    client_id: str
    expires_at: str
    gateway_url: str
    private_key: str
    token_service_url: str
    uri: str

    @classmethod
    def from_dict(cls, data: dict) -> "AgwCredentials":
        """Create credentials from dictionary."""
        return cls(
            auth_type=data.get("authType", ""),
            certificate=data.get("certificate", ""),
            client_id=data.get("clientid", ""),
            expires_at=data.get("expiresAt", ""),
            gateway_url=data.get("gatewayUrl", ""),
            private_key=data.get("privateKey", ""),
            token_service_url=data.get("tokenServiceUrl", ""),
            uri=data.get("uri", ""),
        )

    @property
    def mcp_url(self) -> str:
        """Get the full MCP server URL."""
        return f"{self.gateway_url.rstrip('/')}{MCP_ENDPOINT_PATH}"


@dataclass
class MCPTool:
    """Represents an MCP tool."""

    name: str
    server_name: str
    description: str
    input_schema: dict
    url: str

    @property
    def namespaced_name(self) -> str:
        """Get namespaced tool name."""
        return f"{self.server_name}__{self.name}"


# Path where UMS operator mounts credentials
UMS_CREDENTIALS_PATH = "/etc/ums/credentials/credentials"


def load_agw_credentials() -> AgwCredentials | None:
    """Load Agent Gateway credentials from volume mount or environment variable."""
    data = None
    source = None

    if os.path.exists(UMS_CREDENTIALS_PATH):
        try:
            with open(UMS_CREDENTIALS_PATH, "r") as f:
                data = json.load(f)
            source = f"volume mount ({UMS_CREDENTIALS_PATH})"
        except Exception as e:
            logger.error(f"Failed to read credentials from {UMS_CREDENTIALS_PATH}: {e}")
            return None

    if data is None:
        credentials_json = os.environ.get("AGW_CREDENTIALS_JSON", "")
        if credentials_json:
            try:
                data = json.loads(credentials_json)
                source = "AGW_CREDENTIALS_JSON environment variable"
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse AGW_CREDENTIALS_JSON: {e}")
                return None

    if data is None:
        logger.info("No AGW credentials found - MCP tools will not be available")
        return None

    try:
        credentials = AgwCredentials.from_dict(data)
        if not credentials.gateway_url or not credentials.client_id:
            logger.warning("AGW credentials missing required fields")
            return None
        if not credentials.certificate or not credentials.private_key or not credentials.token_service_url:
            logger.warning("AGW mTLS credentials incomplete")
            return None
        logger.info(f"Loaded AGW credentials from {source}")
        return credentials
    except Exception as e:
        logger.error(f"Failed to load AGW credentials: {e}")
        return None


async def get_oauth_token(credentials: AgwCredentials) -> str:
    """Get OAuth token using mTLS authentication."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".pem", delete=False) as cert_file:
        cert_file.write(credentials.certificate)
        cert_path = cert_file.name

    with tempfile.NamedTemporaryFile(mode="w", suffix=".pem", delete=False) as key_file:
        key_file.write(credentials.private_key)
        key_path = key_file.name

    try:
        async with httpx.AsyncClient(cert=(cert_path, key_path), timeout=30.0) as client:
            response = await client.post(
                credentials.token_service_url,
                headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
                data={
                    "client_id": credentials.client_id,
                    "grant_type": "client_credentials",
                    "resource": f"urn:sap:identity:application:provider:name:{AGW_RESOURCE_NAME}",
                },
            )
            response.raise_for_status()
            token_data = response.json()
            access_token = token_data.get("access_token")
            if not access_token:
                raise ValueError("No access_token in response")
            return f"Bearer {access_token}"
    finally:
        try:
            os.unlink(cert_path)
            os.unlink(key_path)
        except Exception:
            pass


class MCPClient:
    """Client for discovering and calling MCP tools via Agent Gateway."""

    def __init__(self, credentials: AgwCredentials | None = None):
        self.credentials = credentials or load_agw_credentials()

    async def _get_auth_header(self) -> str:
        if not self.credentials:
            raise ValueError("No AGW credentials available")
        return await get_oauth_token(self.credentials)

    async def get_mcp_tools(self) -> list[MCPTool]:
        if not self.credentials:
            return []

        tools: list[MCPTool] = []
        mcp_url = self.credentials.mcp_url

        try:
            auth_header = await self._get_auth_header()
            async with httpx.AsyncClient(headers={"Authorization": auth_header}, timeout=30.0) as http_client:
                async with streamable_http_client(mcp_url, http_client=http_client) as (read, write, _):
                    async with ClientSession(read, write) as session:
                        init_result = await session.initialize()
                        server_name = (
                            init_result.serverInfo.name
                            if init_result and init_result.serverInfo and init_result.serverInfo.name
                            else "agent-gateway"
                        )
                        result = await session.list_tools()
                        tools = [
                            MCPTool(
                                name=t.name,
                                server_name=server_name,
                                description=t.description or "",
                                input_schema=t.inputSchema or {},
                                url=mcp_url,
                            )
                            for t in result.tools
                        ]
            return tools
        except Exception as e:
            logger.exception(f"Failed to discover MCP tools: {e}")
            return []

    async def call_tool(self, tool: MCPTool, **kwargs) -> str:
        if not self.credentials:
            raise ValueError("No AGW credentials available")

        auth_header = await self._get_auth_header()
        async with httpx.AsyncClient(headers={"Authorization": auth_header}, timeout=60.0) as http_client:
            async with streamable_http_client(tool.url, http_client=http_client) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool.name, kwargs)
                    return str(result.content[0].text if result.content else "")


class MCPToolConverter:
    """Converter for transforming MCP tools to LangChain StructuredTool format."""

    def __init__(self, mcp_client: MCPClient):
        self.mcp_client = mcp_client

    def to_langchain(self, mcp_tool: MCPTool) -> "StructuredTool":
        from langchain_core.tools import StructuredTool
        from pydantic import create_model

        mcp_client = self.mcp_client

        async def run(**kwargs) -> str:
            return await mcp_client.call_tool(mcp_tool, **kwargs)

        properties = mcp_tool.input_schema.get("properties", {})
        required = set(mcp_tool.input_schema.get("required", []))

        fields = {}
        for name, prop in properties.items():
            prop_type = prop.get("type", "string")
            python_type = str
            if prop_type == "integer":
                python_type = int
            elif prop_type == "number":
                python_type = float
            elif prop_type == "boolean":
                python_type = bool

            if name in required:
                fields[name] = (python_type, ...)
            else:
                fields[name] = (python_type | None, None)

        args_schema = create_model(f"{mcp_tool.name}_args", **fields) if fields else None

        return StructuredTool.from_function(
            coroutine=run,
            name=mcp_tool.name,
            description=mcp_tool.description,
            args_schema=args_schema,
        )
