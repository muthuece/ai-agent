
import asyncio

from mcp import Client
from mcp_servers.system.server import mcp


async def main():

    # Connect to the MCP server in-process.
    async with Client(mcp) as client:

        # Discover available tools.
        tools = await client.list_tools()

        print("\nAvailable MCP tools:")

        for tool in tools.tools:
            print(f" - {tool.name}")

        # Check whether our expected tools exist.
        expected_tools = {
            "get_pi_status",
            "get_cpu_temperature",
            "get_memory_usage",
            "get_disk_usage"
        }

        available_tools = {tool.name for tool in tools.tools}

        missing = expected_tools - available_tools

        if missing:
            raise RuntimeError(
                f"Missing MCP tools: {missing}"
            )

        print("\nCalling get_pi_status...")

        result = await client.call_tool(
            "get_pi_status",
            {}
        )

        if result.is_error:
            raise RuntimeError(
                f"MCP tool failed: {result.content}"
            )

        print("\nPi System Status:")

        print(result.structured_content)

        print("\nCalling individual tools...")

        for tool_name in (
            "get_cpu_temperature",
            "get_memory_usage",
            "get_disk_usage"
        ):

            response = await client.call_tool(
                tool_name,
                {}
            )

            if response.is_error:
                raise RuntimeError(
                    f"{tool_name} failed: {response.content}"
                )

            print(f"\n{tool_name}:")
            print(response.structured_content)

        print("\nAll MCP tests passed!")


if __name__ == "__main__":
    asyncio.run(main())
