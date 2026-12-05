"""Small API helpers shared by integration tests."""
PASSWORD = "Str0ngPassw0rd!"


async def signup(client, email: str, name: str = "Test User") -> dict:
    r = await client.post("/api/v1/auth/register", json={"email": email, "full_name": name, "password": PASSWORD})
    assert r.status_code == 201, r.text
    return await login(client, email)


async def login(client, email: str, password: str = PASSWORD) -> dict:
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def make_org(client, headers, name="Shapla Pharmacy") -> dict:
    r = await client.post("/api/v1/organizations", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def make_branch(client, headers, name="Dhanmondi") -> dict:
    r = await client.post("/api/v1/branches", json={"name": name}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def make_medicine(client, headers, name="Napa 500", **extra) -> dict:
    body = {"name": name, "generic_name": "Paracetamol", "min_stock_threshold": 10, **extra}
    r = await client.post("/api/v1/medicines", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def make_staff(client, owner_headers, email, role="staff", branch_ids=()) -> dict:
    r = await client.post("/api/v1/organizations/members", headers=owner_headers, json={
        "email": email, "full_name": email.split("@")[0], "password": PASSWORD, "role": role,
        "branch_ids": list(branch_ids)})
    assert r.status_code == 201, r.text
    return await login(client, email)


async def owner_setup(client, email="owner@a.com", org="Org A", branches=("Main",)):
    """Register an owner, create the org and branches. Returns (headers, [branch dicts])."""
    h = await signup(client, email)
    await make_org(client, h, org)
    return h, [await make_branch(client, h, b) for b in branches]


from datetime import date, datetime, timedelta  # noqa: E402
from zoneinfo import ZoneInfo  # noqa: E402


def today() -> date:
    return datetime.now(ZoneInfo("Asia/Dhaka")).date()


def days(n: int) -> str:
    return (today() + timedelta(days=n)).isoformat()


async def make_supplier(client, headers, name="Square Distributors", lead=5, **extra) -> dict:
    r = await client.post("/api/v1/suppliers", json={"name": name, "lead_time_days": lead, **extra}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


async def receive(client, headers, branch, med, qty=100, expiry_days=365, batch="B1", cost="2.00", price="3.00",
                  supplier=None, expect=201):
    body = {"branch_id": branch["id"], "medicine_id": med["id"], "batch_number": batch, "expiry_date": days(expiry_days),
            "purchase_price": cost, "selling_price": price, "quantity": qty}
    if supplier:
        body["supplier_id"] = supplier["id"]
    r = await client.post("/api/v1/inventory/receive", json=body, headers=headers)
    assert r.status_code == expect, r.text
    return r.json()


async def sell(client, headers, branch, med, qty, expect=201, **extra):
    r = await client.post("/api/v1/sales", headers=headers, json={
        "branch_id": branch["id"], "items": [{"medicine_id": med["id"], "quantity": qty}], **extra})
    assert r.status_code == expect, r.text
    return r.json()


async def ledger(client, headers, **params):
    q = "&".join(f"{k}={v}" for k, v in params.items())
    return (await client.get(f"/api/v1/inventory/transactions?page_size=100&{q}", headers=headers)).json()["items"]


async def set_expiry(batch_id: str, expiry_days: int) -> None:
    """Test-only: age a batch by rewriting its expiry date (the API refuses to receive expired stock)."""
    from sqlalchemy import text

    from app.db.session import get_engine

    async with get_engine().begin() as conn:
        await conn.execute(text("UPDATE medicine_batches SET expiry_date = :d, manufacturing_date = NULL WHERE id = :i"),
                           {"d": today() + timedelta(days=expiry_days), "i": batch_id})


async def backdate_sale(sale_id: str, days_ago: int) -> None:
    """Test-only: move a sale (and its ledger rows) into the past."""
    from sqlalchemy import text

    from app.db.session import get_engine

    async with get_engine().begin() as conn:
        await conn.execute(text("UPDATE sales SET sold_at = sold_at - make_interval(days => :d) WHERE id = :i"),
                           {"d": days_ago, "i": sale_id})
        await conn.execute(text("UPDATE inventory_transactions SET occurred_at = occurred_at - make_interval(days => :d) "
                                "WHERE reference_id = :i AND type = 'sale'"), {"d": days_ago, "i": sale_id})


async def set_sale_time(sale_id: str, iso_ts: str) -> None:
    from sqlalchemy import text

    from app.db.session import get_engine

    async with get_engine().begin() as conn:
        await conn.execute(text("UPDATE sales SET sold_at = :t WHERE id = :i"),
                           {"t": datetime.fromisoformat(iso_ts), "i": sale_id})


async def backdate_batch(batch_id: str, days_ago: int) -> None:
    from sqlalchemy import text

    from app.db.session import get_engine

    async with get_engine().begin() as conn:
        await conn.execute(text("UPDATE medicine_batches SET created_at = created_at - make_interval(days => :d) WHERE id = :i"),
                           {"d": days_ago, "i": batch_id})
