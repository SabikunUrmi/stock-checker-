import asyncio
import json

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.memory import create_connected_server_and_client_session

from app.mcp_server.auth import current_user_id
from app.mcp_server.server import build_mcp_server
from tests.helpers import make_medicine, make_staff, owner_setup, receive, sell, set_expiry

API = "/api/v1"
EXPECTED_TOOLS = {"get_inventory_summary", "get_expiring_batches", "get_low_stock_medicines", "get_sales_summary",
                  "get_restock_recommendations"}


async def _seed(client):
    h, [b1, b2] = await owner_setup(client, branches=("Dhanmondi", "Uttara"))
    napa = await make_medicine(client, h, "Napa 500", min_stock_threshold=20)
    seclo = await make_medicine(client, h, "Seclo 20")
    await receive(client, h, b1, napa, qty=8, cost="1.20", price="2.00", batch="N1")
    exp = await receive(client, h, b1, seclo, qty=10, cost="5.00", price="7.00", batch="S1")
    await receive(client, h, b1, seclo, qty=20, cost="5.00", price="7.00", batch="S2", expiry_days=20)
    await receive(client, h, b2, napa, qty=50, cost="1.20", price="2.00", batch="N2")
    await set_expiry(exp["id"], -3)
    await sell(client, h, b1, seclo, 5)
    return h, b1, b2


async def _user_id(client, headers) -> str:
    return (await client.get(f"{API}/auth/me", headers=headers)).json()["id"]


def _data(result) -> dict:
    assert not result.isError, result.content
    return json.loads(result.content[0].text)


# ----------------------------------------------------------------------------- in-memory protocol tests
async def test_lists_tools_resource_and_prompt(client):
    h, *_ = await _seed(client)
    import uuid

    current_user_id.set(uuid.UUID(await _user_id(client, h)))
    async with create_connected_server_and_client_session(build_mcp_server()._mcp_server) as s:
        assert EXPECTED_TOOLS <= {t.name for t in (await s.list_tools()).tools}
        schemas = {t.name: t.inputSchema for t in (await s.list_tools()).tools}
        assert schemas["get_expiring_batches"]["properties"]["days"]["type"] == "integer"
        res = await s.read_resource("pharmacy://inventory/policies")
        text = res.contents[0].text
        assert "FEFO" in text and "90 days" in text and "BDT" in text and "not provide medical advice" in text
        assert [p.name for p in (await s.list_prompts()).prompts] == ["inventory_analysis"]
        prompt = await s.get_prompt("inventory_analysis", {"focus": "expiry", "branch": "Uttara"})
        body = prompt.messages[0].content.text
        assert "get_expiring_batches" in body and "Uttara" in body and "Do not estimate" in body


async def test_tools_return_real_tenant_scoped_data(client):
    h, *_ = await _seed(client)
    import uuid

    current_user_id.set(uuid.UUID(await _user_id(client, h)))
    async with create_connected_server_and_client_session(build_mcp_server()._mcp_server) as s:
        summary = _data(await s.call_tool("get_inventory_summary", {}))
        assert summary["currency"] == "BDT" and summary["low_stock_count"] == 1
        assert summary["inventory_value"]["expired_cost_value"] == "50.00"
        assert summary["expiry"]["expired_batches"] == 1 and summary["expiry"]["near_expiry_batches"] == 1
        exp = _data(await s.call_tool("get_expiring_batches", {"days": 30}))
        assert [b["batch_number"] for b in exp["near_expiry"]["items"]] == ["S2"]
        assert [b["batch_number"] for b in exp["expired"]["items"]] == ["S1"]
        low = _data(await s.call_tool("get_low_stock_medicines", {"branch": "Dhanmondi"}))
        assert low["items"][0]["medicine_name"] == "Napa 500" and low["items"][0]["saleable_quantity"] == 8
        sales = _data(await s.call_tool("get_sales_summary", {"sort_by": "gross_profit"}))
        assert sales["totals"]["revenue"] == "35.00" and sales["top_medicines"][0]["medicine_name"] == "Seclo 20"
        restock = _data(await s.call_tool("get_restock_recommendations", {"cover_days": 7}))
        assert restock["items"] and restock["items"][0]["calculation"]


async def test_input_validation_and_errors_are_clean(client):
    h, *_ = await _seed(client)
    import uuid

    current_user_id.set(uuid.UUID(await _user_id(client, h)))
    async with create_connected_server_and_client_session(build_mcp_server()._mcp_server) as s:
        for tool, args in [("get_expiring_batches", {"days": 0}), ("get_expiring_batches", {"days": "soon"}),
                           ("get_sales_summary", {"sort_by": "; DROP TABLE users"}),
                           ("get_sales_summary", {"date_from": "yesterday"}),
                           ("get_low_stock_medicines", {"branch": "Atlantis"})]:
            r = await s.call_tool(tool, args)
            assert r.isError, (tool, args)
            assert "Traceback" not in r.content[0].text and "sqlalchemy" not in r.content[0].text.lower()
        assert "Dhanmondi" in (await s.call_tool("get_low_stock_medicines", {"branch": "Atlantis"})).content[0].text


async def test_unauthenticated_calls_are_refused(client):
    await _seed(client)
    current_user_id.set(None)
    async with create_connected_server_and_client_session(build_mcp_server()._mcp_server) as s:
        r = await s.call_tool("get_inventory_summary", {})
        assert r.isError and "Not authenticated" in r.content[0].text
        assert (await s.call_tool("get_low_stock_medicines", {})).isError


async def test_branch_scope_and_deactivation_apply_immediately(client):
    owner, b1, b2 = await _seed(client)
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b2["id"]])
    import uuid

    current_user_id.set(uuid.UUID(await _user_id(client, mgr)))
    async with create_connected_server_and_client_session(build_mcp_server()._mcp_server) as s:
        summary = _data(await s.call_tool("get_inventory_summary", {}))
        assert [b["branch_name"] for b in summary["inventory_value"]["branches"]] == ["Uttara"]
        assert (await s.call_tool("get_low_stock_medicines", {"branch": "Dhanmondi"})).isError
        members = (await client.get(f"{API}/organizations/members", headers=owner)).json()
        mid = next(m["member_id"] for m in members if m["email"] == "m@a.com")
        await client.patch(f"{API}/organizations/members/{mid}", headers=owner, json={"is_active": False})
        assert (await s.call_tool("get_inventory_summary", {})).isError  # context rebuilt per call


# ----------------------------------------------------------------------------- real HTTP transport at /mcp
from contextlib import asynccontextmanager


@asynccontextmanager
async def running_app():
    """Run the real app lifespan (starts the MCP session manager) inside the test's own task."""
    from app.main import create_app

    app = create_app()
    async with app.router.lifespan_context(app):
        yield app


async def _call(app, token, tool, args=None):
    http = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", timeout=30,
                             headers={"Authorization": f"Bearer {token}"}, follow_redirects=True)
    async with http, streamable_http_client("http://test/mcp", http_client=http) as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            return await s.call_tool(tool, args or {})


async def test_http_endpoint_requires_a_valid_bearer_token(client):
    h, *_ = await _seed(client)
    async with running_app() as mcp_http, httpx.AsyncClient(transport=httpx.ASGITransport(app=mcp_http), base_url="http://test") as c:
        init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
        hdr = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        assert (await c.post("/mcp", json=init, headers=hdr)).status_code == 401
        assert (await c.post("/mcp", json=init, headers={**hdr, "Authorization": "Bearer nope"})).status_code == 401
        ok = await c.post("/mcp", json=init, headers={**hdr, "Authorization": h["Authorization"]})
        assert ok.status_code == 200 and ok.json()["result"]["serverInfo"]["name"] == "PharmaStock AI"
        await client.post(f"{API}/auth/logout", headers=h)  # logout invalidates MCP access too
        assert (await c.post("/mcp", json=init, headers={**hdr, "Authorization": h["Authorization"]})).status_code == 401


async def test_http_client_end_to_end_and_no_cross_tenant_leak(client):
    a, *_ = await _seed(client)
    b, [bb] = await owner_setup(client, "b@b.com", "Org B")
    ta, tb = a["Authorization"][7:], b["Authorization"][7:]
    async with running_app() as mcp_http:
        await _cross_tenant_checks(mcp_http, ta, tb)


async def _cross_tenant_checks(mcp_http, ta, tb):
    res_a, res_b = await asyncio.gather(_call(mcp_http, ta, "get_inventory_summary"),
                                        _call(mcp_http, tb, "get_inventory_summary"))
    sa, sb = _data(res_a), _data(res_b)
    assert sa["inventory_value"]["saleable_cost_value"] != "0.00" and sb["inventory_value"]["saleable_cost_value"] == "0.00"
    assert [x["branch_name"] for x in sb["inventory_value"]["branches"]] == ["Main"]
    # interleave many calls from both tenants: identities must never mix (stateless server)
    results = await asyncio.gather(*[_call(mcp_http, t, "get_low_stock_medicines") for t in (ta, tb, ta, tb, tb, ta)])
    counts = [_data(r)["count"] for r in results]
    assert counts == [1, 0, 1, 0, 0, 1]
