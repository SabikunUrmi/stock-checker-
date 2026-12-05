from tests.helpers import (ledger, make_medicine, make_staff, make_supplier, owner_setup, receive, sell,
                           set_expiry)

A = "/api/v1"


async def _seed(client):
    h, [br] = await owner_setup(client)
    med = await make_medicine(client, h)
    sup = await make_supplier(client, h)
    expired = await receive(client, h, br, med, qty=10, cost="5.00", batch="OLD", supplier=sup)
    near20 = await receive(client, h, br, med, qty=20, cost="5.00", batch="N20", supplier=sup)
    near70 = await receive(client, h, br, med, qty=30, cost="5.00", batch="N70", supplier=sup)
    fine = await receive(client, h, br, med, qty=40, cost="5.00", batch="OK", supplier=sup)
    await set_expiry(expired["id"], -5)
    await set_expiry(near20["id"], 20)
    await set_expiry(near70["id"], 70)
    await set_expiry(fine["id"], 400)
    return h, br, med, expired, near20, near70, fine


async def test_dashboard_exposure_and_buckets(client):
    h, br, med, *_ = await _seed(client)
    d = (await client.get(f"{A}/expiry/dashboard", headers=h)).json()
    assert d["warning_days"] == 90
    assert (d["expired_batches"], d["expired_units"], d["expired_cost_exposure"]) == (1, 10, "50.00")
    assert (d["near_expiry_batches"], d["near_expiry_units"], d["near_expiry_cost_exposure"]) == (2, 50, "250.00")
    by = {b["key"]: b for b in d["buckets"]}
    assert by["d30"]["units"] == 20 and by["d90"]["units"] == 30 and by["later"]["units"] == 40
    # configurable warning period
    d = (await client.get(f"{A}/expiry/dashboard?warning_days=30", headers=h)).json()
    assert d["near_expiry_units"] == 20


async def test_expired_stock_is_not_saleable_or_counted_as_available(client):
    h, br, med, expired, *_ = await _seed(client)
    levels = (await client.get(f"{A}/inventory/stock-levels", headers=h)).json()[0]
    assert levels["saleable_quantity"] == 90 and levels["expired_quantity"] == 10
    v = (await client.get(f"{A}/inventory/valuation", headers=h)).json()
    assert v["saleable_cost_value"] == "450.00" and v["expired_cost_value"] == "50.00"
    await sell(client, h, br, med, 91, expect=422)  # 90 saleable only
    s = await sell(client, h, br, med, 90)
    assert {i["batch_number"] for i in s["items"]} == {"N20", "N70", "OK"}  # never the expired batch
    assert (await client.get(f"{A}/inventory/batches/{expired['id']}", headers=h)).json()["current_quantity"] == 10


async def test_expiry_report_lists_batchwise(client):
    h, *_ = await _seed(client)
    near = (await client.get(f"{A}/expiry/batches?status=near_expiry", headers=h)).json()
    assert [b["batch_number"] for b in near["items"]] == ["N20", "N70"]
    assert near["items"][0]["days_to_expiry"] == 20
    exp = (await client.get(f"{A}/expiry/batches?status=expired", headers=h)).json()
    assert [b["batch_number"] for b in exp["items"]] == ["OLD"] and exp["items"][0]["status"] == "expired"


async def test_removal_is_explicit_and_only_for_expired(client):
    h, br, med, expired, near20, *_ = await _seed(client)
    # nothing is disposed automatically
    assert (await client.get(f"{A}/inventory/batches/{expired['id']}", headers=h)).json()["current_quantity"] == 10
    assert (await client.post(f"{A}/expiry/batches/{near20['id']}/remove", headers=h, json={})).status_code == 422
    r = await client.post(f"{A}/expiry/batches/{expired['id']}/remove", headers=h, json={"quantity": 4, "reason": "Destroyed"})
    assert r.status_code == 200 and r.json()["quantity"] == 4 and r.json()["cost_value"] == "20.00"
    r = await client.post(f"{A}/expiry/batches/{expired['id']}/remove", headers=h, json={})
    assert r.json()["quantity"] == 6 and r.json()["batch"]["current_quantity"] == 0
    assert (await client.post(f"{A}/expiry/batches/{expired['id']}/remove", headers=h, json={})).status_code == 422
    assert [t["type"] for t in await ledger(client, h, batch_id=expired["id"])].count("expiry_removal") == 2


async def test_supplier_return_workflow(client):
    h, br, med, expired, near20, *_ = await _seed(client)
    r = await client.post(f"{A}/expiry/batches/{near20['id']}/supplier-return", headers=h,
                          json={"quantity": 5, "reason": "Near expiry, agreed return"})
    assert r.status_code == 200 and r.json()["batch"]["current_quantity"] == 15 and r.json()["cost_value"] == "25.00"
    assert (await client.post(f"{A}/expiry/batches/{near20['id']}/supplier-return", headers=h,
                              json={"quantity": 99, "reason": "too many"})).status_code == 422
    # a batch with no supplier cannot be returned
    nosup = await receive(client, h, br, med, qty=3, batch="NS", expiry_days=50)
    assert (await client.post(f"{A}/expiry/batches/{nosup['id']}/supplier-return", headers=h,
                              json={"quantity": 1, "reason": "defect"})).status_code == 422


async def test_staff_cannot_remove_or_return(client):
    owner, br, med, expired, *_ = await _seed(client)
    staff = await make_staff(client, owner, "s@a.com", "staff", [br["id"]])
    assert (await client.post(f"{A}/expiry/batches/{expired['id']}/remove", headers=staff, json={})).status_code == 403
    assert (await client.get(f"{A}/expiry/dashboard", headers=staff)).status_code == 200  # but may view
