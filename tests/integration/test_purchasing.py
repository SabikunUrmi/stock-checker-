
from tests.helpers import (days, ledger, make_medicine, make_staff, make_supplier, owner_setup)

A = "/api/v1"


async def _po(client, h, br, sup, items, **kw):
    r = await client.post(f"{A}/purchase-orders", headers=h, json={
        "branch_id": br["id"], "supplier_id": sup["id"],
        "items": [{"medicine_id": m["id"], "quantity": q, "unit_price": p} for m, q, p in items], **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _line(item, qty, batch="B1", expiry=300, price="3.00"):
    return {"item_id": item["id"], "quantity": qty, "batch_number": batch, "expiry_date": days(expiry), "selling_price": price}


async def test_full_workflow_draft_to_received(client):
    h, [br] = await owner_setup(client)
    m1, m2 = await make_medicine(client, h, "A"), await make_medicine(client, h, "B")
    sup = await make_supplier(client, h)
    po = await _po(client, h, br, sup, [(m1, 100, "2.00"), (m2, 50, "4.50")])
    assert po["status"] == "draft" and po["total_amount"] == "425.00" and po["po_number"].startswith("PO-")
    # cannot receive a draft
    i1, i2 = po["items"]
    r = await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h, json={"lines": [_line(i1, 10)]})
    assert r.status_code == 422
    po = (await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)).json()
    assert po["status"] == "submitted"
    # partial receipt
    r = await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h,
                          json={"lines": [_line(i1, 60, "A-1")]})
    assert r.status_code == 200 and r.json()["status"] == "partially_received"
    batches = (await client.get(f"{A}/inventory/batches", headers=h)).json()["items"]
    assert [(b["batch_number"], b["current_quantity"], b["purchase_price"]) for b in batches] == [("A-1", 60, "2.00")]
    # complete receipt
    r = await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h,
                          json={"lines": [_line(i1, 40, "A-2"), _line(i2, 50, "B-1", price="6.00")]})
    assert r.json()["status"] == "received"
    assert (await client.get(f"{A}/inventory/batches?in_stock_only=true", headers=h)).json()["total"] == 3
    tx = [t for t in await ledger(client, h) if t["reference_type"] == "purchase_order"]
    assert len(tx) == 3 and all(t["type"] == "receive" and t["reference_id"] == po["id"] for t in tx)
    # nothing more to receive
    assert (await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h,
                              json={"lines": [_line(i1, 1)]})).status_code == 422


async def test_over_receipt_and_failed_receipt_are_atomic(client):
    h, [br] = await owner_setup(client)
    m1, m2 = await make_medicine(client, h, "A"), await make_medicine(client, h, "B")
    sup = await make_supplier(client, h)
    po = await _po(client, h, br, sup, [(m1, 10, "2.00"), (m2, 10, "2.00")])
    await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)
    i1, i2 = po["items"]
    # first line is valid, second exceeds outstanding -> NOTHING must be received
    r = await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h,
                          json={"lines": [_line(i1, 10, "OK1"), _line(i2, 11, "BAD")]})
    assert r.status_code == 422
    assert (await client.get(f"{A}/inventory/batches", headers=h)).json()["total"] == 0
    assert await ledger(client, h) == []
    after = (await client.get(f"{A}/purchase-orders/{po['id']}", headers=h)).json()
    assert after["status"] == "submitted" and all(i["received_quantity"] == 0 for i in after["items"])
    # an already-expired line also aborts the whole receipt
    r = await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h,
                          json={"lines": [_line(i1, 5, "OK2"), _line(i2, 5, "EXP", expiry=-3)]})
    assert r.status_code == 422 and (await client.get(f"{A}/inventory/batches", headers=h)).json()["total"] == 0


async def test_cancel_rules_and_edit_rules(client):
    h, [br] = await owner_setup(client)
    m = await make_medicine(client, h)
    sup = await make_supplier(client, h)
    po = await _po(client, h, br, sup, [(m, 10, "2.00")])
    edited = (await client.patch(f"{A}/purchase-orders/{po['id']}", headers=h, json={
        "items": [{"medicine_id": m["id"], "quantity": 20, "unit_price": "2.50"}], "notes": "urgent"})).json()
    assert edited["total_amount"] == "50.00" and edited["notes"] == "urgent"
    await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)
    assert (await client.patch(f"{A}/purchase-orders/{po['id']}", headers=h, json={"notes": "x"})).status_code == 422
    po2 = await _po(client, h, br, sup, [(m, 10, "2.00")])
    assert (await client.post(f"{A}/purchase-orders/{po2['id']}/cancel", headers=h)).json()["status"] == "cancelled"
    assert (await client.post(f"{A}/purchase-orders/{po2['id']}/submit", headers=h)).status_code == 422
    # partially received orders cannot be cancelled
    item = edited["items"][0]  # editing a draft replaces its items, so use the current ids
    await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h, json={"lines": [_line(item, 5)]})
    assert (await client.post(f"{A}/purchase-orders/{po['id']}/cancel", headers=h)).status_code == 422


async def test_payments_tracking(client):
    h, [br] = await owner_setup(client)
    m = await make_medicine(client, h)
    sup = await make_supplier(client, h)
    po = await _po(client, h, br, sup, [(m, 100, "2.00")])  # total 200
    pay = {"amount": "50.00", "method": "bank_transfer", "reference": "TRX1"}
    assert (await client.post(f"{A}/purchase-orders/{po['id']}/payments", headers=h, json=pay)).status_code == 422  # draft
    await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)
    r = (await client.post(f"{A}/purchase-orders/{po['id']}/payments", headers=h, json=pay)).json()
    assert r["paid_amount"] == "50.00" and r["outstanding_amount"] == "150.00" and r["payment_status"] == "partial"
    assert (await client.post(f"{A}/purchase-orders/{po['id']}/payments", headers=h,
                              json={**pay, "amount": "150.01"})).status_code == 422
    r = (await client.post(f"{A}/purchase-orders/{po['id']}/payments", headers=h, json={**pay, "amount": "150.00"})).json()
    assert r["payment_status"] == "paid" and r["outstanding_amount"] == "0.00"
    assert len((await client.get(f"{A}/purchase-orders/{po['id']}/payments", headers=h)).json()) == 2
    assert (await client.post(f"{A}/purchase-orders/{po['id']}/payments", headers=h,
                              json={**pay, "amount": "0"})).status_code == 422


async def test_supplier_catalog_and_price_history(client):
    h, [br] = await owner_setup(client)
    m = await make_medicine(client, h)
    sup = await make_supplier(client, h)
    await client.put(f"{A}/suppliers/{sup['id']}/medicines", headers=h, json={"medicine_id": m["id"], "unit_price": "2.00"})
    po = await _po(client, h, br, sup, [(m, 10, "2.40")])
    await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=h)
    await client.post(f"{A}/purchase-orders/{po['id']}/receive", headers=h, json={"lines": [_line(po["items"][0], 10)]})
    cat = (await client.get(f"{A}/suppliers/{sup['id']}/medicines", headers=h)).json()
    assert cat[0]["last_unit_price"] == "2.40"
    hist = (await client.get(f"{A}/suppliers/{sup['id']}/price-history?medicine_id={m['id']}", headers=h)).json()
    assert sorted(x["unit_price"] for x in hist) == ["2.00", "2.40"]
    assert {x["source"] for x in hist} == {"manual", "purchase_order"}


async def test_po_validation_and_isolation(client):
    a, [ba] = await owner_setup(client, "a@a.com", "Org A")
    b, [bb] = await owner_setup(client, "b@b.com", "Org B")
    ma, sa = await make_medicine(client, a), await make_supplier(client, a)
    mb, sb = await make_medicine(client, b), await make_supplier(client, b, "Other")
    r = await client.post(f"{A}/purchase-orders", headers=a, json={"branch_id": ba["id"], "supplier_id": sa["id"], "items": []})
    assert r.status_code == 422
    dup = {"medicine_id": ma["id"], "quantity": 1, "unit_price": "1"}
    r = await client.post(f"{A}/purchase-orders", headers=a, json={"branch_id": ba["id"], "supplier_id": sa["id"], "items": [dup, dup]})
    assert r.status_code == 422
    # other tenant's supplier / medicine / branch are all "not found"
    r = await client.post(f"{A}/purchase-orders", headers=b, json={"branch_id": bb["id"], "supplier_id": sa["id"],
                                                                    "items": [{"medicine_id": mb["id"], "quantity": 1, "unit_price": "1"}]})
    assert r.status_code == 404
    po = await _po(client, a, ba, sa, [(ma, 5, "1.00")])
    assert (await client.get(f"{A}/purchase-orders/{po['id']}", headers=b)).status_code == 404
    assert (await client.post(f"{A}/purchase-orders/{po['id']}/submit", headers=b)).status_code == 404
    assert (await client.get(f"{A}/suppliers/{sa['id']}", headers=b)).status_code == 404


async def test_staff_cannot_create_orders_but_manager_sees_only_own_branches(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    m, sup = await make_medicine(client, owner), await make_supplier(client, owner)
    staff = await make_staff(client, owner, "s@a.com", "staff", [b1["id"]])
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    body = {"branch_id": b1["id"], "supplier_id": sup["id"], "items": [{"medicine_id": m["id"], "quantity": 1, "unit_price": "1"}]}
    assert (await client.post(f"{A}/purchase-orders", headers=staff, json=body)).status_code == 403
    assert (await client.post(f"{A}/purchase-orders", headers=mgr, json={**body, "branch_id": b2["id"]})).status_code == 403
    await client.post(f"{A}/purchase-orders", headers=owner, json={**body, "branch_id": b2["id"]})
    await client.post(f"{A}/purchase-orders", headers=mgr, json=body)
    assert (await client.get(f"{A}/purchase-orders", headers=mgr)).json()["total"] == 1
    assert (await client.get(f"{A}/purchase-orders", headers=owner)).json()["total"] == 2
