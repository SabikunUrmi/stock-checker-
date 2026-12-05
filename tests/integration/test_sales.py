from tests.helpers import (days, ledger, make_medicine, make_staff, owner_setup, receive, sell)

A = "/api/v1"


async def test_sale_uses_fefo_across_batches_and_deducts_stock(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    late = await receive(client, h, br, med, qty=10, expiry_days=300, batch="LATE", price="3.00", cost="2.00")
    soon = await receive(client, h, br, med, qty=6, expiry_days=40, batch="SOON", price="2.50", cost="1.50")
    s = await sell(client, h, br, med, 9)
    lines = {i["batch_number"]: i for i in s["items"]}
    assert lines["SOON"]["quantity"] == 6 and lines["LATE"]["quantity"] == 3
    assert lines["SOON"]["unit_price"] == "2.50" and lines["LATE"]["unit_price"] == "3.00"
    assert s["subtotal"] == "24.00" and s["total_amount"] == "24.00" and s["status"] == "completed"
    assert (await client.get(f"{A}/inventory/batches/{soon['id']}", headers=h)).json()["current_quantity"] == 0
    assert (await client.get(f"{A}/inventory/batches/{late['id']}", headers=h)).json()["current_quantity"] == 7
    assert len([t for t in await ledger(client, h) if t["type"] == "sale"]) == 2


async def test_discount_is_apportioned_exactly(client):
    h, [br] = await owner_setup(client)
    m1, m2 = await make_medicine(client, h, "A"), await make_medicine(client, h, "B")
    await receive(client, h, br, m1, qty=10, price="10.00", batch="A1")
    await receive(client, h, br, m2, qty=10, price="5.00", batch="B1")
    r = await client.post(f"{A}/sales", headers=h, json={
        "branch_id": br["id"], "discount_amount": "5.00", "payment_method": "mobile_banking",
        "items": [{"medicine_id": m1["id"], "quantity": 2}, {"medicine_id": m2["id"], "quantity": 1}]})
    s = r.json()
    assert s["subtotal"] == "25.00" and s["total_amount"] == "20.00" and s["payment_method"] == "mobile_banking"
    assert sum(float(i["line_discount"]) for i in s["items"]) == 5.0
    assert sum(float(i["line_total"]) for i in s["items"]) == 20.0
    assert (await client.post(f"{A}/sales", headers=h, json={
        "branch_id": br["id"], "discount_amount": "25.01", "items": [{"medicine_id": m1["id"], "quantity": 2}, {"medicine_id": m2["id"], "quantity": 1}]})).status_code == 422


async def test_insufficient_stock_changes_nothing(client):
    h, [br] = await owner_setup(client)
    m1, m2 = await make_medicine(client, h, "A"), await make_medicine(client, h, "B")
    b1 = await receive(client, h, br, m1, qty=10, batch="A1")
    await receive(client, h, br, m2, qty=2, batch="B1")
    r = await client.post(f"{A}/sales", headers=h, json={"branch_id": br["id"], "items": [
        {"medicine_id": m1["id"], "quantity": 5}, {"medicine_id": m2["id"], "quantity": 3}]})
    assert r.status_code == 422 and "Insufficient" in r.json()["error"]["message"]
    assert (await client.get(f"{A}/inventory/batches/{b1['id']}", headers=h)).json()["current_quantity"] == 10
    assert (await client.get(f"{A}/sales", headers=h)).json()["total"] == 0
    assert [t["type"] for t in await ledger(client, h)] == ["receive", "receive"]


async def test_same_medicine_on_two_lines_cannot_oversell(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    b = await receive(client, h, br, med, qty=5)
    r = await client.post(f"{A}/sales", headers=h, json={"branch_id": br["id"], "items": [
        {"medicine_id": med["id"], "quantity": 3}, {"medicine_id": med["id"], "quantity": 3}]})
    assert r.status_code == 422
    assert (await client.get(f"{A}/inventory/batches/{b['id']}", headers=h)).json()["current_quantity"] == 5
    r = await client.post(f"{A}/sales", headers=h, json={"branch_id": br["id"], "items": [
        {"medicine_id": med["id"], "quantity": 2}, {"medicine_id": med["id"], "quantity": 3}]})
    assert r.status_code == 201
    assert (await client.get(f"{A}/inventory/batches/{b['id']}", headers=h)).json()["current_quantity"] == 0


async def test_cancel_restores_stock_once(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    b = await receive(client, h, br, med, qty=10)
    s = await sell(client, h, br, med, 4)
    r = await client.post(f"{A}/sales/{s['id']}/cancel", headers=h, json={"reason": "customer changed mind"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["net_amount"] == "0.00"
    assert (await client.get(f"{A}/inventory/batches/{b['id']}", headers=h)).json()["current_quantity"] == 10
    assert (await client.post(f"{A}/sales/{s['id']}/cancel", headers=h, json={"reason": "again please"})).status_code == 422
    assert [t["type"] for t in await ledger(client, h, batch_id=b["id"])][:2] == ["sale_cancel", "sale"]


async def test_partial_and_full_returns_refund_exact_amounts(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    b = await receive(client, h, br, med, qty=10, price="3.33")
    s = await sell(client, h, br, med, 3, discount_amount="1.00")  # 9.99 - 1.00 = 8.99
    assert s["total_amount"] == "8.99"
    item = s["items"][0]
    r = (await client.post(f"{A}/sales/{s['id']}/return", headers=h, json={"items": [{"sale_item_id": item["id"], "quantity": 1}]})).json()
    assert r["status"] == "partially_returned" and r["refunded_amount"] == "3.00"  # 8.99/3 = 2.9967 -> 3.00
    r = (await client.post(f"{A}/sales/{s['id']}/return", headers=h, json={"items": [{"sale_item_id": item["id"], "quantity": 2}]})).json()
    assert r["status"] == "returned" and r["refunded_amount"] == "8.99" and r["net_amount"] == "0.00"  # no rounding drift
    assert (await client.get(f"{A}/inventory/batches/{b['id']}", headers=h)).json()["current_quantity"] == 10
    assert (await client.post(f"{A}/sales/{s['id']}/return", headers=h, json={"items": [{"sale_item_id": item["id"], "quantity": 1}]})).status_code == 422
    assert (await client.post(f"{A}/sales/{s['id']}/cancel", headers=h, json={"reason": "too late"})).status_code == 422


async def test_return_more_than_sold_rejected(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    await receive(client, h, br, med, qty=10)
    s = await sell(client, h, br, med, 2)
    r = await client.post(f"{A}/sales/{s['id']}/return", headers=h, json={"items": [{"sale_item_id": s["items"][0]["id"], "quantity": 3}]})
    assert r.status_code == 422


async def test_staff_can_sell_but_not_cancel_or_return_and_only_in_their_branch(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    staff = await make_staff(client, owner, "s@a.com", "staff", [b1["id"]])
    med = await make_medicine(client, owner)
    await receive(client, owner, b1, med, qty=10, batch="X")
    await receive(client, owner, b2, med, qty=10, batch="Y")
    s = await sell(client, staff, b1, med, 1)
    assert (await client.post(f"{A}/sales/{s['id']}/cancel", headers=staff, json={"reason": "nope nope"})).status_code == 403
    assert (await client.post(f"{A}/sales/{s['id']}/return", headers=staff, json={"items": [{"sale_item_id": s["items"][0]["id"], "quantity": 1}]})).status_code == 403
    await sell(client, staff, b2, med, 1, expect=403)
    assert (await client.get(f"{A}/sales", headers=staff)).json()["total"] == 1


async def test_sales_history_filters_and_tenant_isolation(client):
    a, [ba] = await owner_setup(client, "a@a.com", "Org A")
    b, [bb] = await owner_setup(client, "b@b.com", "Org B")
    med = await make_medicine(client, a)
    await receive(client, a, ba, med, qty=20)
    s1 = await sell(client, a, ba, med, 1, payment_method="cash")
    await sell(client, a, ba, med, 1, payment_method="card")
    assert (await client.get(f"{A}/sales?payment_method=card", headers=a)).json()["total"] == 1
    assert (await client.get(f"{A}/sales?date_from={days(0)}&date_to={days(0)}", headers=a)).json()["total"] == 2
    assert (await client.get(f"{A}/sales?date_from={days(1)}", headers=a)).json()["total"] == 0
    assert (await client.get(f"{A}/sales/{s1['id']}", headers=b)).status_code == 404
    assert (await client.post(f"{A}/sales/{s1['id']}/cancel", headers=b, json={"reason": "steal it"})).status_code == 404
    other = await make_medicine(client, b)
    r = await client.post(f"{A}/sales", headers=b, json={"branch_id": ba["id"], "items": [{"medicine_id": other["id"], "quantity": 1}]})
    assert r.status_code == 404
    r = await client.post(f"{A}/sales", headers=b, json={"branch_id": bb["id"], "items": [{"medicine_id": med["id"], "quantity": 1}]})
    assert r.status_code == 404
