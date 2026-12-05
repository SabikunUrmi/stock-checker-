import asyncio

from tests.helpers import (days, ledger, make_medicine, make_staff, make_supplier, owner_setup, receive, sell)

A = "/api/v1"


async def test_receive_creates_batch_and_ledger(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    sup = await make_supplier(client, h)
    b = await receive(client, h, br, med, qty=100, supplier=sup)
    assert b["current_quantity"] == 100 and b["initial_quantity"] == 100 and b["status"] == "ok"
    assert b["stock_value"] == "200.00"
    tx = await ledger(client, h)
    assert len(tx) == 1 and tx[0]["type"] == "receive" and tx[0]["quantity_delta"] == 100 and tx[0]["quantity_after"] == 100


async def test_receive_same_batch_adds_with_weighted_average_cost(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    await receive(client, h, br, med, qty=100, cost="2.00")
    b = await receive(client, h, br, med, qty=100, cost="4.00")
    assert b["current_quantity"] == 200 and b["initial_quantity"] == 200 and b["purchase_price"] == "3.00"
    # different expiry under the same batch number is refused
    r = await client.post(f"{A}/inventory/receive", headers=h, json={
        "branch_id": br["id"], "medicine_id": med["id"], "batch_number": "B1", "expiry_date": days(10),
        "purchase_price": "2", "selling_price": "3", "quantity": 5})
    assert r.status_code == 409


async def test_receive_validation_and_permissions(client):
    owner, [br] = await owner_setup(client)
    med = await make_medicine(client, owner)
    await receive(client, owner, br, med, expiry_days=-1, expect=422)  # already expired
    staff = await make_staff(client, owner, "s@a.com", "staff", [br["id"]])
    await receive(client, staff, br, med, expect=403)
    inactive = await make_medicine(client, owner, "Old", is_active=False)
    await receive(client, owner, br, inactive, expect=422)
    r = await client.post(f"{A}/inventory/receive", headers=owner, json={
        "branch_id": br["id"], "medicine_id": med["id"], "batch_number": "X", "expiry_date": days(100),
        "manufacturing_date": days(200), "purchase_price": "1", "selling_price": "1", "quantity": 1})
    assert r.status_code == 422  # mfg after expiry
    await receive(client, owner, br, med, qty=0, expect=422)


async def test_negative_stock_is_blocked_and_adjustments_are_logged(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    b = await receive(client, h, br, med, qty=10)
    r = await client.post(f"{A}/inventory/batches/{b['id']}/adjust", headers=h,
                          json={"quantity_delta": -11, "reason": "count error"})
    assert r.status_code == 422
    r = await client.post(f"{A}/inventory/batches/{b['id']}/adjust", headers=h,
                          json={"quantity_delta": -4, "reason": "damaged in storage"})
    assert r.status_code == 200 and r.json()["current_quantity"] == 6
    assert (await client.post(f"{A}/inventory/batches/{b['id']}/adjust", headers=h,
                              json={"quantity_delta": 0, "reason": "none"})).status_code == 422
    assert (await client.post(f"{A}/inventory/batches/{b['id']}/adjust", headers=h,
                              json={"quantity_delta": 1, "reason": ""})).status_code == 422
    types = [t["type"] for t in await ledger(client, h)]
    assert types.count("adjustment") == 1


async def test_ledger_always_reconciles_with_batch_quantity(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    b = await receive(client, h, br, med, qty=50)
    await sell(client, h, br, med, 7)
    await client.post(f"{A}/inventory/batches/{b['id']}/adjust", headers=h, json={"quantity_delta": 3, "reason": "found"})
    tx = await ledger(client, h, batch_id=b["id"])
    assert sum(t["quantity_delta"] for t in tx) == (await client.get(f"{A}/inventory/batches/{b['id']}", headers=h)).json()["current_quantity"] == 46
    assert [t["quantity_after"] for t in reversed(tx)] == [50, 43, 46]


async def test_transfer_between_branches(client):
    h, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    med = await make_medicine(client, h)
    batch = await receive(client, h, b1, med, qty=40)
    r = await client.post(f"{A}/inventory/batches/{batch['id']}/transfer", headers=h,
                          json={"to_branch_id": b2["id"], "quantity": 15})
    assert r.status_code == 200 and r.json()["branch_id"] == b2["id"] and r.json()["current_quantity"] == 15
    src = (await client.get(f"{A}/inventory/batches/{batch['id']}", headers=h)).json()
    assert src["current_quantity"] == 25
    tx = [t for t in await ledger(client, h) if t["type"].startswith("transfer")]
    assert {t["type"] for t in tx} == {"transfer_in", "transfer_out"} and len({t["reference_id"] for t in tx}) == 1
    assert (await client.post(f"{A}/inventory/batches/{batch['id']}/transfer", headers=h,
                              json={"to_branch_id": b1["id"], "quantity": 1})).status_code == 422  # same branch
    assert (await client.post(f"{A}/inventory/batches/{batch['id']}/transfer", headers=h,
                              json={"to_branch_id": b2["id"], "quantity": 999})).status_code == 422  # insufficient


async def test_transfer_requires_access_to_both_branches(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    med = await make_medicine(client, owner)
    batch = await receive(client, owner, b1, med, qty=10)
    r = await client.post(f"{A}/inventory/batches/{batch['id']}/transfer", headers=mgr,
                          json={"to_branch_id": b2["id"], "quantity": 1})
    assert r.status_code == 403


async def test_fefo_prefers_earliest_expiry_and_skips_expired(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    await receive(client, h, br, med, qty=10, expiry_days=300, batch="LATE")
    await receive(client, h, br, med, qty=10, expiry_days=30, batch="SOON")
    # an already-expired batch can only exist via aging; simulate by receiving then moving time is impossible,
    # so verify ordering + shortfall here and expired exclusion in the expiry tests.
    r = (await client.get(f"{A}/inventory/fefo?medicine_id={med['id']}&branch_id={br['id']}&quantity=15", headers=h)).json()
    assert [l["batch_number"] for l in r["lines"]] == ["SOON", "LATE"]
    assert [l["allocate_quantity"] for l in r["lines"]] == [10, 5] and r["shortfall"] == 0
    r = (await client.get(f"{A}/inventory/fefo?medicine_id={med['id']}&branch_id={br['id']}&quantity=50", headers=h)).json()
    assert r["allocated_quantity"] == 20 and r["shortfall"] == 30


async def test_valuation_matches_hand_calculation(client):
    h, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    m1, m2 = await make_medicine(client, h, "A"), await make_medicine(client, h, "B")
    await receive(client, h, b1, m1, qty=100, cost="2.00", price="3.00")     # cost 200, retail 300
    await receive(client, h, b1, m2, qty=10, cost="10.50", price="15.00")    # cost 105, retail 150
    await receive(client, h, b2, m1, qty=20, cost="2.00", price="3.00")      # cost 40,  retail 60
    v = (await client.get(f"{A}/inventory/valuation", headers=h)).json()
    assert v["saleable_cost_value"] == "345.00" and v["saleable_retail_value"] == "510.00"
    assert v["potential_gross_margin"] == "165.00" and v["expired_cost_value"] == "0.00"
    one = (await client.get(f"{A}/inventory/valuation?branch_id={b1['id']}", headers=h)).json()
    assert one["saleable_cost_value"] == "305.00"


async def test_stock_levels_and_low_stock_flag(client):
    h, [br] = await owner_setup(client)
    low = await make_medicine(client, h, "Low", min_stock_threshold=20)
    ok = await make_medicine(client, h, "Fine", min_stock_threshold=5)
    await receive(client, h, br, low, qty=8, batch="L1")
    await receive(client, h, br, ok, qty=50, batch="F1")
    levels = (await client.get(f"{A}/inventory/stock-levels?low_only=true", headers=h)).json()
    assert [l["medicine_name"] for l in levels] == ["Low"] and levels[0]["saleable_quantity"] == 8


async def test_concurrent_sales_never_oversell(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    b = await receive(client, h, br, med, qty=5)
    results = await asyncio.gather(*[
        client.post(f"{A}/sales", headers=h, json={"branch_id": br["id"], "items": [{"medicine_id": med["id"], "quantity": 3}]})
        for _ in range(4)])
    codes = sorted(r.status_code for r in results)
    assert codes == [201, 422, 422, 422]
    assert (await client.get(f"{A}/inventory/batches/{b['id']}", headers=h)).json()["current_quantity"] == 2


async def test_branch_scoping_of_inventory_reads(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    med = await make_medicine(client, owner)
    x = await receive(client, owner, b1, med, batch="X")
    y = await receive(client, owner, b2, med, batch="Y")
    seen = (await client.get(f"{A}/inventory/batches", headers=mgr)).json()["items"]
    assert [b["batch_number"] for b in seen] == ["X"]
    assert (await client.get(f"{A}/inventory/batches/{y['id']}", headers=mgr)).status_code == 403
    assert (await client.get(f"{A}/inventory/batches?branch_id={b2['id']}", headers=mgr)).status_code == 403


async def test_cross_tenant_inventory_is_invisible(client):
    a, [ba] = await owner_setup(client, "a@a.com", "Org A")
    b, [bb] = await owner_setup(client, "b@b.com", "Org B")
    med = await make_medicine(client, a)
    batch = await receive(client, a, ba, med)
    assert (await client.get(f"{A}/inventory/batches/{batch['id']}", headers=b)).status_code == 404
    assert (await client.post(f"{A}/inventory/batches/{batch['id']}/adjust", headers=b,
                              json={"quantity_delta": -1, "reason": "steal"})).status_code == 404
    assert (await client.get(f"{A}/inventory/batches", headers=b)).json()["total"] == 0
    # cannot receive into another tenant's branch or with another tenant's medicine
    other_med = await make_medicine(client, b)
    r = await client.post(f"{A}/inventory/receive", headers=b, json={
        "branch_id": ba["id"], "medicine_id": other_med["id"], "batch_number": "Z", "expiry_date": days(90),
        "purchase_price": "1", "selling_price": "2", "quantity": 1})
    assert r.status_code == 404
    r = await client.post(f"{A}/inventory/receive", headers=b, json={
        "branch_id": bb["id"], "medicine_id": med["id"], "batch_number": "Z", "expiry_date": days(90),
        "purchase_price": "1", "selling_price": "2", "quantity": 1})
    assert r.status_code == 404
