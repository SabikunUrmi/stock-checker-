"""Launch PharmaStock's MCP server as a subprocess over stdio and call a tool.

    MCP_USER_EMAIL=owner@shapla-pharmacy.example uv run python examples/mcp_client_stdio.py

The server needs DATABASE_URL and JWT_SECRET_KEY in its environment (e.g. from .env). It acts as the user named in
MCP_USER_EMAIL, with that user's role and branch access."""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "app.mcp_server.stdio"],
                                   env={**os.environ, "MCP_USER_EMAIL": os.environ.get(
                                       "MCP_USER_EMAIL", "owner@shapla-pharmacy.example")})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("TOOLS:", [t.name for t in (await session.list_tools()).tools])
            low = await session.call_tool("get_low_stock_medicines", {"limit": 3})
            data = json.loads(low.content[0].text)
            print(f"low-stock medicines: {data['count']}")
            for item in data["items"]:
                print(f"  {item['branch_name']}: {item['medicine_name']} - {item['saleable_quantity']} left "
                      f"(minimum {item['min_stock_threshold']})")


asyncio.run(main())
