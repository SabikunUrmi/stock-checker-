from tests.helpers import PASSWORD, make_org, make_staff, owner_setup, signup

A = "/api/v1"


async def test_user_without_org_is_blocked_then_creates_org(client):
    h = await signup(client, "a@x.com")
    assert (await client.get(f"{A}/branches", headers=h)).status_code == 403
    org = await make_org(client, h, "Shapla")
    assert org["currency"] == "BDT" and org["timezone"] == "Asia/Dhaka"
    cur = (await client.get(f"{A}/organizations/current", headers=h)).json()
    assert cur["role"] == "owner" and cur["name"] == "Shapla"
    assert (await client.post(f"{A}/organizations", json={"name": "Second"}, headers=h)).status_code == 409


async def test_invalid_timezone_rejected(client):
    h = await signup(client, "a@x.com")
    r = await client.post(f"{A}/organizations", json={"name": "Org", "timezone": "Mars/Base"}, headers=h)
    assert r.status_code == 422


async def test_branch_crud_and_duplicate(client):
    h, [b] = await owner_setup(client)
    assert (await client.post(f"{A}/branches", json={"name": "main"}, headers=h)).status_code == 409
    r = await client.patch(f"{A}/branches/{b['id']}", json={"address": "Road 27"}, headers=h)
    assert r.status_code == 200 and r.json()["address"] == "Road 27"
    assert len((await client.get(f"{A}/branches", headers=h)).json()) == 1


async def test_manager_sees_only_assigned_branches(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    listed = (await client.get(f"{A}/branches", headers=mgr)).json()
    assert [b["id"] for b in listed] == [b1["id"]]
    assert (await client.get(f"{A}/branches/{b1['id']}", headers=mgr)).status_code == 200
    assert (await client.get(f"{A}/branches/{b2['id']}", headers=mgr)).status_code == 403
    assert (await client.post(f"{A}/branches", json={"name": "New"}, headers=mgr)).status_code == 403


async def test_other_tenants_branch_is_not_found(client):
    owner_a, [ba] = await owner_setup(client, "a@a.com", "Org A")
    owner_b, _ = await owner_setup(client, "b@b.com", "Org B")
    assert (await client.get(f"{A}/branches/{ba['id']}", headers=owner_b)).status_code == 404
    assert (await client.patch(f"{A}/branches/{ba['id']}", json={"name": "Hacked"}, headers=owner_b)).status_code == 404
    assert [b["name"] for b in (await client.get(f"{A}/branches", headers=owner_b)).json()] == ["Main"]


async def test_member_management_is_owner_only_and_validated(client):
    owner_a, [ba] = await owner_setup(client, "a@a.com", "Org A")
    owner_b, [bb] = await owner_setup(client, "b@b.com", "Org B")
    mgr = await make_staff(client, owner_a, "m@a.com", "manager", [ba["id"]])
    body = {"email": "x@a.com", "full_name": "X", "password": PASSWORD, "role": "staff", "branch_ids": []}
    assert (await client.post(f"{A}/organizations/members", json=body, headers=mgr)).status_code == 403
    assert (await client.get(f"{A}/organizations/members", headers=mgr)).status_code == 403
    # cannot assign another organization's branch
    r = await client.post(f"{A}/organizations/members", json={**body, "branch_ids": [bb["id"]]}, headers=owner_a)
    assert r.status_code == 422
    # cannot create owners
    assert (await client.post(f"{A}/organizations/members", json={**body, "role": "owner"}, headers=owner_a)).status_code == 422
    assert (await client.post(f"{A}/organizations/members", json={**body, "email": "m@a.com"}, headers=owner_a)).status_code == 409


async def test_member_update_and_deactivation(client):
    owner, [b1, b2] = await owner_setup(client, branches=("One", "Two"))
    staff = await make_staff(client, owner, "s@a.com", "staff", [b1["id"]])
    members = (await client.get(f"{A}/organizations/members", headers=owner)).json()
    sm = next(m for m in members if m["email"] == "s@a.com")
    r = await client.patch(f"{A}/organizations/members/{sm['member_id']}", headers=owner,
                           json={"role": "manager", "branch_ids": [b1["id"], b2["id"]]})
    assert r.status_code == 200 and r.json()["role"] == "manager" and len(r.json()["branch_ids"]) == 2
    assert len((await client.get(f"{A}/branches", headers=staff)).json()) == 2
    await client.patch(f"{A}/organizations/members/{sm['member_id']}", headers=owner, json={"is_active": False})
    assert (await client.get(f"{A}/branches", headers=staff)).status_code == 403
    owner_m = next(m for m in members if m["role"] == "owner")
    assert (await client.patch(f"{A}/organizations/members/{owner_m['member_id']}", headers=owner,
                               json={"is_active": False})).status_code == 422


async def test_settings_owner_only_and_audit_log(client):
    owner, [b1] = await owner_setup(client)
    mgr = await make_staff(client, owner, "m@a.com", "manager", [b1["id"]])
    assert (await client.patch(f"{A}/organizations/current", json={"expiry_warning_days": 45}, headers=mgr)).status_code == 403
    r = await client.patch(f"{A}/organizations/current", json={"expiry_warning_days": 45}, headers=owner)
    assert r.json()["expiry_warning_days"] == 45
    assert (await client.patch(f"{A}/organizations/current", json={"expiry_warning_days": 0}, headers=owner)).status_code == 422
    logs = (await client.get(f"{A}/audit-logs", headers=owner)).json()
    actions = {x["action"] for x in logs["items"]}
    assert {"organization.create", "branch.create", "member.create", "organization.update"} <= actions
    assert (await client.get(f"{A}/audit-logs", headers=mgr)).status_code == 403
