import pytest

from mcp import Client

from mcp_servers.system.server import mcp


@pytest.mark.anyio
async def test_get_pi_status():
    async with Client(mcp) as client:
        result = await client.call_tool("get_pi_status", {})

        assert result is not None
