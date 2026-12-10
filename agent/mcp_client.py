"""MCP client used by the agent to talk to local MCP servers.

Each server runs as a subprocess and we talk to it over stdin/stdout
(the MCP "stdio" transport). No network port is opened.
"""

import sys
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _server(module: str) -> StdioServerParameters:
    """Launch a server module with the venv's Python from the project root."""

    return StdioServerParameters(
        command=sys.executable,
        args=["-m", module],
        cwd=PROJECT_ROOT,
    )


SYSTEM_SERVER = _server("mcp_servers.system.server")
FILESYSTEM_SERVER = _server("mcp_servers.filesystem.server")
GIT_SERVER = _server("mcp_servers.git.server")

SERVERS = {
    "system": SYSTEM_SERVER,
    "filesystem": FILESYSTEM_SERVER,
    "git": GIT_SERVER,
}


class MCPToolError(RuntimeError):
    """Raised when an MCP tool reports an error."""


async def list_tools(server: str) -> list[str]:
    """Return the names of the tools one MCP server exposes."""

    async with Client(SERVERS[server]) as client:
        tools = await client.list_tools()

    return [tool.name for tool in tools.tools]


async def call_tool(
    server: str, name: str, arguments: dict[str, Any] | None = None
) -> Any:
    """Call one tool on an MCP server and return its structured result."""

    async with Client(SERVERS[server]) as client:
        result = await client.call_tool(name, arguments or {})

    if result.is_error:
        message = " ".join(
            getattr(block, "text", "") for block in result.content
        ).strip()
        # Drop the SDK's "Error executing tool <name>: " prefix.
        message = message.removeprefix(f"Error executing tool {name}: ")
        raise MCPToolError(message or f"{name} failed")

    return result.structured_content


async def list_system_tools() -> list[str]:
    return await list_tools("system")


async def call_system_tool(
    name: str, arguments: dict[str, Any] | None = None
) -> Any:
    return await call_tool("system", name, arguments)
