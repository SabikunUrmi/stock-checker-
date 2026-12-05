from tests.helpers import make_medicine, make_staff, owner_setup

A = "/api/v1"


async def test_medicine_crud_search_filter_pagination(client):
    h, _ = await owner_setup(client)
    await make_medicine(client, h, "Napa 500", brand="Napa", category="Analgesic", dosage_form="Tablet", barcode="111")
    await make_medicine(client, h, "Seclo 20", generic_name="Omeprazole", category="Antacid", dosage_form="Capsule")
    for i in range(5):
        await make_medicine(client, h, f"Filler {i}", category="Other")
    page = (await client.get(f"{A}/medicines?page_size=3&page=2", headers=h)).json()
    assert page["total"] == 7 and len(page["items"]) == 3 and page["page"] == 2
    assert (await client.get(f"{A}/medicines?q=omepra", headers=h)).json()["total"] == 1
    assert (await client.get(f"{A}/medicines?q=111", headers=h)).json()["total"] == 1
    assert (await client.get(f"{A}/medicines?category=antacid", headers=h)).json()["total"] == 1
    assert (await client.get(f"{A}/medicines?dosage_form=Tablet", headers=h)).json()["total"] == 1
    assert (await client.get(f"{A}/medicines?q=%25", headers=h)).json()["total"] == 0  # wildcard is escaped
    assert (await client.get(f"{A}/medicines?page_size=1000", headers=h)).status_code == 422
    cats = (await client.get(f"{A}/medicines/categories", headers=h)).json()
    assert cats == ["Analgesic", "Antacid", "Other"]


async def test_update_deactivate_delete(client):
    h, _ = await owner_setup(client)
    m = await make_medicine(client, h)
    r = await client.patch(f"{A}/medicines/{m['id']}", json={"strength": "500mg", "is_active": False}, headers=h)
    assert r.json()["strength"] == "500mg" and r.json()["is_active"] is False
    assert (await client.get(f"{A}/medicines?is_active=true", headers=h)).json()["total"] == 0
    assert (await client.delete(f"{A}/medicines/{m['id']}", headers=h)).status_code == 204
    assert (await client.get(f"{A}/medicines/{m['id']}", headers=h)).status_code == 404


async def test_validation_and_barcode_uniqueness_is_per_org(client):
    a, _ = await owner_setup(client, "a@a.com", "Org A")
    b, _ = await owner_setup(client, "b@b.com", "Org B")
    await make_medicine(client, a, "X", barcode="999")
    assert (await client.post(f"{A}/medicines", json={"name": "Y", "barcode": "999"}, headers=a)).status_code == 409
    assert (await client.post(f"{A}/medicines", json={"name": "Y", "barcode": "999"}, headers=b)).status_code == 201
    assert (await client.post(f"{A}/medicines", json={"name": ""}, headers=a)).status_code == 422
    assert (await client.post(f"{A}/medicines", json={"name": "Z", "min_stock_threshold": -1}, headers=a)).status_code == 422


async def test_cross_tenant_isolation(client):
    a, _ = await owner_setup(client, "a@a.com", "Org A")
    b, _ = await owner_setup(client, "b@b.com", "Org B")
    med = await make_medicine(client, a, "Secret Med")
    assert (await client.get(f"{A}/medicines/{med['id']}", headers=b)).status_code == 404
    assert (await client.patch(f"{A}/medicines/{med['id']}", json={"name": "Hacked"}, headers=b)).status_code == 404
    assert (await client.delete(f"{A}/medicines/{med['id']}", headers=b)).status_code == 404
    assert (await client.get(f"{A}/medicines?q=Secret", headers=b)).json()["total"] == 0
    assert (await client.get(f"{A}/medicines/{med['id']}", headers=a)).json()["name"] == "Secret Med"


async def test_staff_can_read_but_not_write(client):
    owner, [br] = await owner_setup(client)
    staff = await make_staff(client, owner, "s@a.com", "staff", [br["id"]])
    med = await make_medicine(client, owner)
    assert (await client.get(f"{A}/medicines", headers=staff)).json()["total"] == 1
    assert (await client.post(f"{A}/medicines", json={"name": "N"}, headers=staff)).status_code == 403
    assert (await client.patch(f"{A}/medicines/{med['id']}", json={"name": "N"}, headers=staff)).status_code == 403
    assert (await client.delete(f"{A}/medicines/{med['id']}", headers=staff)).status_code == 403


async def test_unauthenticated_requests_rejected(client):
    for path in ("/medicines", "/branches", "/organizations/current", "/audit-logs"):
        assert (await client.get(f"{A}{path}")).status_code == 401
