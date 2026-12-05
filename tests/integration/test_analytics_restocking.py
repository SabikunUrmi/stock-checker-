from tests.helpers import (backdate_batch, backdate_sale, make_medicine, make_staff, make_supplier, owner_setup,
                           receive, sell, set_expiry, set_sale_time, today)

A = "/api/v1"


async def test_restock_recommendation_end_to_end_with_pending_po(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h, min_stock_threshold=10)
    sup = await make_supplier(client, h, lead=5)
    await client.put(f"{A}/suppliers/{sup['id']}/medicines", headers=h, json={"medicine_id": med["id"], "unit_price": "2.00"})
    await receive(client, h, br, med, qty=80, supplier=sup)
    for q in (20, 20, 20):
        s = await sell(client, h, br, med, q)
        await backdate_sale(s["id"], 20)  # first sale 20 days ago -> 21 observation days
    rep = (await client.get(f"{A}/restocking/recommendations", headers=h)).json()
    it = rep["items"][0]
    assert (it["available_quantity"], it["units_sold"], it["observation_days"]) == (20, 60, 21)
    assert it["avg_daily_sales"] == "2.8571" and it["days_of_stock_remaining"] == "7.0"
    assert (it["safety_stock"], it["reorder_point"], it["target_level"], it["suggested_quantity"]) == (9, 24, 64, 44)
    assert it["urgency"] == "high" and it["confidence"] == "ok" and it["lead_time_source"] == "supplier"
    assert it["unit_cost"] == "2.00" and it["estimated_cost"] == "88.00" and rep["total_estimated_cost"] == "88.00"
    assert len(it["calculation"]) >= 6 and any("60 units / 21 days" in line for line in it["calculation"])
    assert any("seasonal" in n for n in rep["notes"])
    # a submitted PO for 50 units covers the gap, so the recommendation disappears
    po = (await client.post(f"{A}/purchase-orders", headers=h, json={"branch_id": br["id"], "supplier_id": sup["id"],
          "items": [{"medicine_id": med["id"], "quantity": 50, "unit_price": "2.00"}]})).json()
    await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)
    assert (await client.get(f"{A}/restocking/recommendations", headers=h)).json()["items"] == []
    full = (await client.get(f"{A}/restocking/recommendations?include_ok=true", headers=h)).json()["items"][0]
    assert full["pending_po_quantity"] == 50 and full["suggested_quantity"] == 0


async def test_short_history_is_flagged_low_confidence(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h, min_stock_threshold=5)
    await receive(client, h, br, med, qty=12)
    await sell(client, h, br, med, 10)
    it = (await client.get(f"{A}/restocking/recommendations", headers=h)).json()["items"][0]
    assert it["observation_days"] == 1 and it["confidence"] == "low"


async def test_expired_stock_is_not_available_for_restocking(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h, min_stock_threshold=10)
    b = await receive(client, h, br, med, qty=100)
    await set_expiry(b["id"], -2)
    it = (await client.get(f"{A}/restocking/recommendations", headers=h)).json()["items"][0]
    assert it["available_quantity"] == 0 and it["urgency"] == "critical"


async def test_sales_performance_is_net_of_returns_and_cancellations(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    await receive(client, h, br, med, qty=100, cost="2.00", price="3.00")
    s1 = await sell(client, h, br, med, 10)  # revenue 30, cogs 20
    s2 = await sell(client, h, br, med, 5)
    await client.post(f"{A}/sales/{s2['id']}/cancel", headers=h, json={"reason": "mistake entered"})
    await client.post(f"{A}/sales/{s1['id']}/return", headers=h, json={"items": [{"sale_item_id": s1["items"][0]["id"], "quantity": 2}]})
    p = (await client.get(f"{A}/analytics/sales", headers=h)).json()
    t = p["totals"]
    assert (t["revenue"], t["cost_of_goods"], t["gross_profit"], t["margin_pct"]) == ("24.00", "16.00", "8.00", "33.33")
    assert (t["units_sold"], t["sales_count"]) == (8, 1)
    assert p["top_medicines"][0]["units_sold"] == 8 and p["daily"][0]["revenue"] == "24.00"


async def test_top_medicines_sort_by_margin(client):
    h, [br] = await owner_setup(client)
    a, b = await make_medicine(client, h, "HighRevenue"), await make_medicine(client, h, "HighMargin")
    await receive(client, h, br, a, qty=50, cost="9.00", price="10.00", batch="A")   # margin 10%
    await receive(client, h, br, b, qty=50, cost="1.00", price="2.00", batch="B")    # margin 50%
    await sell(client, h, br, a, 10)
    await sell(client, h, br, b, 5)
    by_rev = (await client.get(f"{A}/analytics/sales?sort_by=revenue", headers=h)).json()["top_medicines"]
    by_margin = (await client.get(f"{A}/analytics/sales?sort_by=margin_pct", headers=h)).json()["top_medicines"]
    assert by_rev[0]["medicine_name"] == "HighRevenue" and by_margin[0]["medicine_name"] == "HighMargin"
    assert by_margin[0]["margin_pct"] == "50.00"


async def test_compare_with_previous_month(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    await receive(client, h, br, med, qty=100, cost="2.00", price="3.00")
    now = await sell(client, h, br, med, 10)            # this month: revenue 30
    old = await sell(client, h, br, med, 5)             # previous month: revenue 15
    t = today()
    prev_last = t.replace(day=1)
    from datetime import timedelta
    prev_first = (prev_last - timedelta(days=1)).replace(day=1)
    await set_sale_time(old["id"], f"{prev_first.isoformat()}T12:00:00+06:00")
    c = (await client.get(f"{A}/analytics/compare-periods", headers=h)).json()
    assert c["current"]["totals"]["revenue"] == "30.00" and c["previous_full_month"]["totals"]["revenue"] == "15.00"
    assert c["previous_same_span"]["totals"]["revenue"] == "15.00"
    assert c["change_vs_same_span"]["revenue_change"] == "15.00" and c["change_vs_same_span"]["revenue_change_pct"] == "100.00"


async def test_slow_moving_identifies_idle_stock_and_tied_up_cash(client):
    h, [br] = await owner_setup(client)
    idle = await make_medicine(client, h, "Idle")
    active = await make_medicine(client, h, "Active")
    fresh = await make_medicine(client, h, "Fresh")
    bi = await receive(client, h, br, idle, qty=40, cost="5.00", batch="I")
    ba = await receive(client, h, br, active, qty=40, cost="5.00", batch="A")
    await receive(client, h, br, fresh, qty=40, cost="5.00", batch="F")
    await backdate_batch(bi["id"], 100)
    await backdate_batch(ba["id"], 100)
    await sell(client, h, br, active, 1)  # sold today -> not slow
    r = (await client.get(f"{A}/analytics/slow-moving?days=60", headers=h)).json()
    assert [i["medicine_name"] for i in r["items"]] == ["Idle"]
    assert r["items"][0]["tied_up_cost"] == "200.00" and r["items"][0]["last_sold_at"] is None and r["total_tied_up_cost"] == "200.00"


async def test_branch_comparison_and_stockout_risk(client):
    h, [b1, b2] = await owner_setup(client, branches=("Busy", "Quiet"))
    med = await make_medicine(client, h, min_stock_threshold=5)
    await receive(client, h, b1, med, qty=30, batch="X", cost="2.00", price="4.00")
    await receive(client, h, b2, med, qty=500, batch="Y", cost="2.00", price="4.00")
    for _ in range(3):
        s = await sell(client, h, b1, med, 8)
        await backdate_sale(s["id"], 9)
    r = (await client.get(f"{A}/analytics/branches", headers=h)).json()
    by = {b["branch_name"]: b for b in r["branches"]}
    assert by["Busy"]["revenue"] == "96.00" and by["Busy"]["gross_profit"] == "48.00" and by["Busy"]["margin_pct"] == "50.00"
    assert by["Busy"]["stockout_risk_count"] == 1 and by["Quiet"]["stockout_risk_count"] == 0
    assert r["highest_stockout_risk_branch"] == "Busy"


async def test_dashboard_metrics(client):
    h, [br] = await owner_setup(client)
    low = await make_medicine(client, h, "Low", min_stock_threshold=50)
    ok = await make_medicine(client, h, "Ok", min_stock_threshold=1)
    await make_medicine(client, h, "Inactive", is_active=False)
    sup = await make_supplier(client, h)
    await receive(client, h, br, low, qty=10, cost="2.00", batch="L")
    exp = await receive(client, h, br, ok, qty=10, cost="3.00", batch="E", expiry_days=400)
    near = await receive(client, h, br, ok, qty=5, cost="3.00", batch="N", expiry_days=40)
    await set_expiry(exp["id"], -1)
    await sell(client, h, br, low, 2)
    po = (await client.post(f"{A}/purchase-orders", headers=h, json={"branch_id": br["id"], "supplier_id": sup["id"],
          "items": [{"medicine_id": low["id"], "quantity": 10, "unit_price": "2.00"}]})).json()
    await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)
    d = (await client.get(f"{A}/analytics/dashboard", headers=h)).json()
    assert d["total_active_medicines"] == 2 and d["low_stock_products"] == 1
    assert d["total_inventory_value"] == str(f"{8 * 2 + 5 * 3:.2f}") and d["expired_inventory_value"] == "30.00"
    assert d["near_expiry_batches"] == 1 and d["pending_purchase_orders"] == 1 and d["pending_purchase_order_value"] == "20.00"
    assert d["todays_sales"] == "6.00" or float(d["todays_sales"]) > 0
    assert d["todays_sales_count"] == 1 and len(d["sales_last_14_days"]) == 1


async def test_notifications_refresh_is_idempotent_and_branch_scoped(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    staff = await make_staff(client, owner, "s@a.com", "staff", [b1["id"]])
    med = await make_medicine(client, owner, min_stock_threshold=50)
    x = await receive(client, owner, b1, med, qty=5, batch="X")
    y = await receive(client, owner, b2, med, qty=5, batch="Y")
    z = await receive(client, owner, b1, med, qty=5, batch="Z", expiry_days=30)
    await set_expiry(y["id"], -3)
    r1 = (await client.post(f"{A}/notifications/refresh", headers=owner)).json()
    assert r1["created"] >= 4 and r1["updated"] == 0
    r2 = (await client.post(f"{A}/notifications/refresh", headers=owner)).json()
    assert r2["created"] == 0 and r2["updated"] == r1["created"]
    all_n = (await client.get(f"{A}/notifications", headers=owner)).json()
    types = {(n["type"], n["branch_id"]) for n in all_n["items"]}
    assert ("low_stock", b1["id"]) in types and ("expired", b2["id"]) in types and ("near_expiry", b1["id"]) in types
    mine = (await client.get(f"{A}/notifications", headers=mgr)).json()
    assert all(n["branch_id"] == b1["id"] for n in mine["items"]) and mine["total"] < all_n["total"]
    assert (await client.post(f"{A}/notifications/refresh", headers=staff)).status_code == 403
    n0 = mine["items"][0]
    assert (await client.post(f"{A}/notifications/{n0['id']}/read", headers=mgr)).json()["is_read"] is True
    other_branch = next(n for n in all_n["items"] if n["branch_id"] == b2["id"])
    assert (await client.post(f"{A}/notifications/{other_branch['id']}/read", headers=mgr)).status_code == 404
    unread = (await client.get(f"{A}/notifications/unread-count", headers=owner)).json()["unread"]
    assert (await client.post(f"{A}/notifications/read-all", headers=owner)).json() == {"unread": 0}
    assert unread > 0


async def test_analytics_are_tenant_isolated(client):
    a, [ba] = await owner_setup(client, "a@a.com", "Org A")
    b, _ = await owner_setup(client, "b@b.com", "Org B")
    med = await make_medicine(client, a)
    await receive(client, a, ba, med, qty=10)
    await sell(client, a, ba, med, 3)
    pb = (await client.get(f"{A}/analytics/sales", headers=b)).json()
    assert pb["totals"]["revenue"] == "0.00" and pb["top_medicines"] == []
    assert (await client.get(f"{A}/analytics/dashboard", headers=b)).json()["total_inventory_value"] == "0.00"
    assert (await client.get(f"{A}/restocking/recommendations", headers=b)).json()["items"] == []
    assert (await client.get(f"{A}/analytics/sales?branch_id={ba['id']}", headers=b)).status_code == 404
