"""Connect to PharmaStock's MCP server over HTTP using the official MCP Python client.

    uv run python examples/mcp_client_http.py [base_url] [email] [password]

Logs in through the REST API to get a JWT, then talks MCP at <base_url>/mcp with that token."""
import asyncio
import json
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
EMAIL = sys.argv[2] if len(sys.argv) > 2 else "owner@shapla-pharmacy.example"
PASSWORD = sys.argv[3] if len(sys.argv) > 3 else "Demo@12345678"


async def main() -> None:
    login = httpx.post(f"{BASE}/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    login.raise_for_status()
    token = login.json()["access_token"]

    http = httpx.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
    async with http, streamable_http_client(f"{BASE}/mcp", http_client=http) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print("TOOLS:", [t.name for t in (await session.list_tools()).tools])
            print("PROMPTS:", [p.name for p in (await session.list_prompts()).prompts])
            policies = await session.read_resource("pharmacy://inventory/policies")
            print("\nRESOURCE pharmacy://inventory/policies (first lines):")
            print("\n".join(policies.contents[0].text.splitlines()[:6]))

            summary = await session.call_tool("get_inventory_summary", {})
            print("\nget_inventory_summary ->")
            print(json.dumps(json.loads(summary.content[0].text), indent=2)[:900])

            expiring = await session.call_tool("get_expiring_batches", {"days": 30, "limit": 3})
            data = json.loads(expiring.content[0].text)
            print("\nget_expiring_batches(days=30) ->", data["near_expiry"]["batches"], "batches,",
                  data["near_expiry"]["cost_exposure"], data["currency"], "at risk")

            prompt = await session.get_prompt("inventory_analysis", {"focus": "stockouts"})
            print("\nPROMPT inventory_analysis ->", prompt.messages[0].content.text[:160], "...")


asyncio.run(main())
