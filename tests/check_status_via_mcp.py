"""Day 9 check: run /status's logic without Telegram.

Launches the System MCP server as a subprocess (stdio transport),
calls get_pi_status, and prints the message the bot would send.

Run from the project root:
    python -m tests.check_status_via_mcp
"""

import asyncio

from agent.formatting import format_pi_status
from agent.mcp_client import call_system_tool, list_system_tools


async def main() -> None:
    tools = await list_system_tools()
    print("Tools found over stdio:", ", ".join(sorted(tools)))

    status = await call_system_tool("get_pi_status")

    print("\nMessage the bot will send for /status:\n")
    print(format_pi_status(status))

    print("\nDay 9 check passed!")


if __name__ == "__main__":
    asyncio.run(main())
