import json

import pytest

from app.integrations.llm.base import LLMTurn, ToolCall
from app.integrations.llm.factory import set_overrides
from app.modules.ai_agent import tools as ai_tools
from app.services_container import Services
from tests.fakes import FailingLLM, RuleLLM, ScriptedLLM
from tests.helpers import (backdate_sale, make_medicine, make_staff, make_supplier, owner_setup,
                           receive, sell, signup)

A = "/api/v1"
REQUIRED = {"get_low_stock_medicines", "get_expiring_medicines", "get_inventory_valuation", "analyze_sales_performance",
            "get_slow_moving_medicines", "generate_restock_recommendation", "get_pending_purchase_orders",
            "compare_branch_performance"}


async def chat(client, headers, message, conversation_id=None, expect=200):
    body = {"message": message, **({"conversation_id": conversation_id} if conversation_id else {})}
    r = await client.post(f"{A}/ai/chat", json=body, headers=headers)
    assert r.status_code == expect, r.text
    return r.json()


async def _seeded(client):
    h, [b1, b2] = await owner_setup(client, branches=("Dhanmondi", "Uttara"))
    napa = await make_medicine(client, h, "Napa 500", min_stock_threshold=20)
    seclo = await make_medicine(client, h, "Seclo 20", min_stock_threshold=5)
    sup = await make_supplier(client, h, lead=3)
    await receive(client, h, b1, napa, qty=8, cost="1.20", price="2.00", batch="N1", supplier=sup)
    await receive(client, h, b1, seclo, qty=100, cost="5.00", price="7.00", batch="S1", supplier=sup)
    await receive(client, h, b2, napa, qty=50, cost="1.20", price="2.00", batch="N2", supplier=sup)
    return h, b1, b2, napa, seclo, sup


# ----------------------------------------------------------------------------- registry & schemas
def test_registry_has_all_required_tools_with_valid_schemas():
    assert REQUIRED <= set(ai_tools.TOOLS)
    for t in ai_tools.TOOLS.values():
        schema = t.args_model.model_json_schema()
        assert schema["type"] == "object" and t.description
    assert "limit" in ai_tools.TOOLS["get_low_stock_medicines"].args_model.model_json_schema()["properties"]


def test_gemini_schema_cleaning_and_declarations():
    from google.genai import types

    from app.integrations.llm.gemini import clean_schema

    for t in ai_tools.tool_specs():
        cleaned = clean_schema(t.parameters)
        dumped = json.dumps(cleaned)
        assert "$ref" not in dumped and "anyOf" not in dumped and '"title"' not in dumped
        types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=cleaned)


def test_gemini_message_conversion_and_parsing():
    from google.genai import types

    from app.integrations.llm.base import LLMError, LLMMessage
    from app.integrations.llm.gemini import parse_response, to_contents

    msgs = [LLMMessage("user", "hi"), LLMMessage("assistant", None, [ToolCall("a", {"x": 1}), ToolCall("b", {})]),
            LLMMessage("tool", tool_name="a", tool_result={"v": 1}), LLMMessage("tool", tool_name="b", tool_result={"v": 2}),
            LLMMessage("assistant", "done")]
    c = to_contents(msgs)
    assert [x.role for x in c] == ["user", "model", "user", "model"]
    assert len(c[2].parts) == 2 and c[2].parts[0].function_response.name == "a"  # parallel results share one turn
    resp = types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model", parts=[
        types.Part(function_call=types.FunctionCall(name="get_inventory_valuation", args={"branch": "X"}))]))])
    turn = parse_response(resp)
    assert turn.tool_calls[0].name == "get_inventory_valuation" and turn.tool_calls[0].args == {"branch": "X"}
    assert parse_response(types.GenerateContentResponse(candidates=[types.Candidate(
        content=types.Content(role="model", parts=[types.Part(text="Hello")]))])).text == "Hello"
    with pytest.raises(LLMError):
        parse_response(types.GenerateContentResponse(candidates=[]))


# ----------------------------------------------------------------------------- tool execution
async def _ctx_services(client, headers):
    """Build the same RequestContext/Services the API uses, for direct tool tests."""
    from app.db.session import get_sessionmaker
    from app.modules.auth.repositories import UserRepository
    from app.modules.auth.services import AuthService

    session = get_sessionmaker()()
    services = Services(session)
    user = await AuthService(session, UserRepository(session)).authenticate_token(headers["Authorization"][7:])
    ctx = await services.organizations.build_context(user)
    return ctx, services, session


async def test_tools_validate_arguments_and_never_raise(client):
    h, *_ = await _seeded(client)
    ctx, services, session = await _ctx_services(client, h)
    try:
        for name, args in [("get_low_stock_medicines", {"limit": 0}), ("get_low_stock_medicines", {"limit": "many"}),
                           ("analyze_sales_performance", {"sort_by": "DROP TABLE"}),
                           ("get_expiring_medicines", {"days": 100000}), ("nope", {}),
                           ("analyze_sales_performance", {"date_from": "not-a-date"})]:
            result, is_err = await ai_tools.execute_tool(ctx, services, name, args)
            assert is_err and "error" in result, (name, args)
        result, is_err = await ai_tools.execute_tool(ctx, services, "get_low_stock_medicines", {})
        assert not is_err and result["count"] == 1 and result["items"][0]["medicine_name"] == "Napa 500"
        assert result["items"][0]["saleable_quantity"] == 8 and result["items"][0]["branch_name"] == "Dhanmondi"
    finally:
        await session.close()


async def test_branch_argument_resolves_by_name_and_respects_authorisation(client):
    owner, b1, b2, *_ = await _seeded(client)
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    ctx, services, session = await _ctx_services(client, mgr)
    try:
        ok, err = await ai_tools.execute_tool(ctx, services, "get_inventory_valuation", {"branch": "dhanmondi"})
        assert not err and ok["branches"][0]["branch_name"] == "Dhanmondi"
        denied, err = await ai_tools.execute_tool(ctx, services, "get_inventory_valuation", {"branch": "Uttara"})
        assert err and "Available: Dhanmondi" in denied["error"]
        by_id, err = await ai_tools.execute_tool(ctx, services, "get_inventory_valuation", {"branch": b2["id"]})
        assert err  # raw UUID of an unauthorised branch is refused too
        scoped, err = await ai_tools.execute_tool(ctx, services, "get_inventory_valuation", {})
        assert not err and scoped["saleable_cost_value"] == "509.60"  # only Dhanmondi: 8*1.20 + 100*5.00
    finally:
        await session.close()


async def test_every_required_tool_returns_structured_data(client):
    h, b1, b2, napa, seclo, sup = await _seeded(client)
    s = await sell(client, h, b1, seclo, 10)
    await backdate_sale(s["id"], 5)
    ctx, services, session = await _ctx_services(client, h)
    try:
        for name in REQUIRED:
            result, err = await ai_tools.execute_tool(ctx, services, name, {})
            assert not err and isinstance(result, dict) and "error" not in result, (name, result)
            json.dumps(result)  # must be JSON-serialisable for the model
        val, _ = await ai_tools.execute_tool(ctx, services, "get_inventory_valuation", {})
        assert val["saleable_cost_value"] == "519.60"  # 8*1.20 + 50*1.20 + (100-10)*5.00
        sales, _ = await ai_tools.execute_tool(ctx, services, "analyze_sales_performance", {"sort_by": "gross_profit"})
        assert sales["totals"]["revenue"] == "70.00" and sales["top_medicines"][0]["medicine_name"] == "Seclo 20"
        cmp_, _ = await ai_tools.execute_tool(ctx, services, "analyze_sales_performance", {"compare_with_previous_month": True})
        assert "previous_same_span" in cmp_
        rs, _ = await ai_tools.execute_tool(ctx, services, "generate_restock_recommendation", {"cover_days": 7})
        assert rs["items"] and "calculation" in rs["items"][0]
    finally:
        await session.close()


# ----------------------------------------------------------------------------- agent loop
async def test_agent_answers_from_database_via_tool_calls_and_persists(client):
    h, *_ = await _seeded(client)
    llm = RuleLLM()
    set_overrides(llm=llm)
    r = await chat(client, h, "Which medicines are running low?")
    assert r["tools_used"][0]["name"] == "get_low_stock_medicines" and not r["tools_used"][0]["is_error"]
    assert "Napa 500" in r["answer"]["content"] and '"saleable_quantity": 8' in r["answer"]["content"]
    assert "Seclo" not in r["tools_used"][0]["result"]["items"][0]["medicine_name"]
    # the model was given the tool list and business context, and was told to rely on tools
    first = llm.calls[0]
    assert REQUIRED <= set(first["tools"]) and "Dhanmondi" in first["system"] and "NOT a medical resource" in first["system"]
    detail = (await client.get(f"{A}/ai/conversations/{r['conversation_id']}", headers=h)).json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant", "tool", "assistant"]
    assert detail["messages"][1]["tool_calls"][0]["name"] == "get_low_stock_medicines"
    assert detail["messages"][2]["tool_result"]["count"] == 1
    assert [c["id"] for c in (await client.get(f"{A}/ai/conversations", headers=h)).json()] == [r["conversation_id"]]


async def test_multi_turn_history_is_replayed(client):
    h, *_ = await _seeded(client)
    llm = RuleLLM()
    set_overrides(llm=llm)
    r1 = await chat(client, h, "Which medicines are running low?")
    await chat(client, h, "thanks, and anything else?", r1["conversation_id"])
    replay = llm.calls[-1]["messages"]
    assert [m.role for m in replay] == ["user", "assistant", "user"]  # tool plumbing is not replayed
    assert replay[0].text == "Which medicines are running low?" and "Napa 500" in replay[1].text
    detail = (await client.get(f"{A}/ai/conversations/{r1['conversation_id']}", headers=h)).json()
    assert len(detail["messages"]) == 6


async def test_conversations_are_private_to_user_and_tenant(client):
    h, b1, *_ = await _seeded(client)
    mgr = await make_staff(client, h, "m@a.com", "manager", [b1["id"]])
    other, _ = await owner_setup(client, "b@b.com", "Org B")
    set_overrides(llm=RuleLLM())
    r = await chat(client, h, "Which medicines are running low?")
    cid = r["conversation_id"]
    for who in (mgr, other):
        assert (await client.get(f"{A}/ai/conversations/{cid}", headers=who)).status_code == 404
        assert (await client.delete(f"{A}/ai/conversations/{cid}", headers=who)).status_code == 404
        await chat(client, who, "continue", cid, expect=404)
    assert (await client.get(f"{A}/ai/conversations", headers=other)).json() == []
    assert (await client.delete(f"{A}/ai/conversations/{cid}", headers=h)).status_code == 204


async def test_agent_cannot_leak_other_tenants_data(client):
    a, *_ = await _seeded(client)
    b, [bb] = await owner_setup(client, "b@b.com", "Org B")
    set_overrides(llm=RuleLLM())
    r = await chat(client, b, "Which medicines are running low?")
    assert r["tools_used"][0]["result"]["count"] == 0 and "Napa" not in r["answer"]["content"]
    r = await chat(client, b, "show valuation")
    assert r["tools_used"][0]["result"]["saleable_cost_value"] == "0.00"


async def test_branch_restricted_user_gets_only_their_branch_through_the_agent(client):
    owner, b1, b2, *_ = await _seeded(client)
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b2["id"]])
    set_overrides(llm=RuleLLM())
    r = await chat(client, mgr, "show valuation")
    names = [b["branch_name"] for b in r["tools_used"][0]["result"]["branches"]]
    assert names == ["Uttara"]


async def test_model_supplied_bad_arguments_and_tools_are_reported_back_not_executed(client):
    h, *_ = await _seeded(client)
    llm = ScriptedLLM([
        LLMTurn(None, [ToolCall("get_low_stock_medicines", {"limit": -5}), ToolCall("drop_database", {}),
                       ToolCall("get_inventory_valuation", {"branch": "Atlantis"})]),
        LLMTurn("Some of that data was unavailable.", [])])
    set_overrides(llm=llm)
    r = await chat(client, h, "do everything")
    assert [t["is_error"] for t in r["tools_used"]] == [True, True, True]
    assert "Unknown tool" in r["tools_used"][1]["result"]["error"] and "Atlantis" in r["tools_used"][2]["result"]["error"]
    assert r["answer"]["content"] == "Some of that data was unavailable."
    # the model saw the errors as tool results
    assert [m.role for m in llm.calls[1]["messages"]][-3:] == ["tool", "tool", "tool"]


async def test_tool_loop_is_bounded(client):
    h, *_ = await _seeded(client)
    llm = ScriptedLLM([LLMTurn(None, [ToolCall("get_inventory_valuation", {})])])  # never stops
    set_overrides(llm=llm)
    r = await chat(client, h, "loop forever")
    assert len(llm.calls) == 6 and "not able to complete" in r["answer"]["content"]


async def test_llm_failure_is_a_clean_502_and_question_is_kept(client):
    h, *_ = await _seeded(client)
    set_overrides(llm=FailingLLM())
    r = await client.post(f"{A}/ai/chat", json={"message": "hello there"}, headers=h)
    assert r.status_code == 502 and r.json()["error"]["code"] == "external_service_error"
    assert "Traceback" not in r.text and "api" not in r.json()["error"]["message"].lower().replace("ai service", "")
    convs = (await client.get(f"{A}/ai/conversations", headers=h)).json()
    detail = (await client.get(f"{A}/ai/conversations/{convs[0]['id']}", headers=h)).json()
    assert [m["role"] for m in detail["messages"]] == ["user"]


async def test_unconfigured_ai_is_a_clear_503_and_auth_is_required(client):
    h, *_ = await _seeded(client)
    r = await client.post(f"{A}/ai/chat", json={"message": "hi"}, headers=h)  # no override, no GEMINI_API_KEY
    assert r.status_code == 503 and "GEMINI_API_KEY" in r.json()["error"]["message"]
    assert (await client.post(f"{A}/ai/chat", json={"message": "hi"})).status_code == 401
    lone = await signup(client, "lone@x.com")
    assert (await client.post(f"{A}/ai/chat", json={"message": "hi"}, headers=lone)).status_code == 403
    set_overrides(llm=RuleLLM())
    assert (await client.post(f"{A}/ai/chat", json={"message": ""}, headers=h)).status_code == 422
    assert (await client.post(f"{A}/ai/chat", json={"message": "x" * 4001}, headers=h)).status_code == 422


async def test_tool_catalogue_endpoint(client):
    h, *_ = await _seeded(client)
    tools = (await client.get(f"{A}/ai/tools", headers=h)).json()
    assert REQUIRED <= {t["name"] for t in tools}
