"""MCP client used by the agent to talk to local MCP servers.

The server runs as a subprocess and we talk to it over stdin/stdout
(the MCP "stdio" transport). No network port is opened.
"""

import sys
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters


PROJECT_ROOT = Path(__file__).resolve().parent.parent

# How to launch the System MCP server: same Python interpreter (the venv),
# run as a module from the project root so `mcp_servers` is importable.
SYSTEM_SERVER = StdioServerParameters(
    command=sys.executable,
    args=["-m", "mcp_servers.system.server"],
    cwd=PROJECT_ROOT,
)


class MCPToolError(RuntimeError):
    """Raised when an MCP tool reports an error."""


async def list_system_tools() -> list[str]:
    """Return the names of the tools the System MCP server exposes."""

    async with Client(SYSTEM_SERVER) as client:
        tools = await client.list_tools()

    return [tool.name for tool in tools.tools]


async def call_system_tool(
    name: str, arguments: dict[str, Any] | None = None
) -> Any:
    """Call one tool on the System MCP server and return its structured result."""

    async with Client(SYSTEM_SERVER) as client:
        result = await client.call_tool(name, arguments or {})

    if result.is_error:
        message = " ".join(
            getattr(block, "text", "") for block in result.content
        )
        raise MCPToolError(f"{name} failed: {message}")

    return result.structured_content
