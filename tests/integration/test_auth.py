import time

import jwt
import pytest

from app.core.config import get_settings

API = "/api/v1/auth"
USER = {"email": "Owner@Example.com", "full_name": "Rahim Uddin", "password": "Str0ngPassw0rd"}


async def register_and_login(client, user=USER):
    r = await client.post(f"{API}/register", json=user)
    assert r.status_code == 201, r.text
    r = await client.post(f"{API}/login", json={"email": user["email"], "password": user["password"]})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_register_returns_user_without_secrets(client):
    r = await client.post(f"{API}/register", json=USER)
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "owner@example.com"
    assert "password" not in body and "password_hash" not in body and "token_version" not in body


async def test_duplicate_email_is_conflict_case_insensitive(client):
    await client.post(f"{API}/register", json=USER)
    r = await client.post(f"{API}/register", json={**USER, "email": "OWNER@example.com"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "conflict"


@pytest.mark.parametrize("password", ["short1", "onlyletterslong", "1234567890123"])
async def test_weak_passwords_rejected(client, password):
    r = await client.post(f"{API}/register", json={**USER, "password": password})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


async def test_invalid_email_rejected(client):
    r = await client.post(f"{API}/register", json={**USER, "email": "nope"})
    assert r.status_code == 422


async def test_login_and_me(client):
    headers = await register_and_login(client)
    r = await client.get(f"{API}/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["full_name"] == "Rahim Uddin"


async def test_login_failures_are_indistinguishable(client):
    await client.post(f"{API}/register", json=USER)
    bad_pw = await client.post(f"{API}/login", json={"email": USER["email"], "password": "wrong-password1"})
    no_user = await client.post(f"{API}/login", json={"email": "ghost@example.com", "password": "wrong-password1"})
    assert bad_pw.status_code == no_user.status_code == 401
    assert bad_pw.json() == no_user.json()


async def test_me_requires_valid_token(client):
    assert (await client.get(f"{API}/me")).status_code == 401
    r = await client.get(f"{API}/me", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"


async def test_expired_token_rejected(client):
    headers = await register_and_login(client)
    s = get_settings()
    uid = jwt.decode(headers["Authorization"][7:], options={"verify_signature": False})["sub"]
    expired = jwt.encode({"sub": uid, "tv": 0, "exp": int(time.time()) - 5}, s.jwt_secret_key, algorithm="HS256")
    r = await client.get(f"{API}/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401


async def test_logout_invalidates_existing_tokens(client):
    headers = await register_and_login(client)
    assert (await client.get(f"{API}/me", headers=headers)).status_code == 200
    assert (await client.post(f"{API}/logout", headers=headers)).status_code == 204
    assert (await client.get(f"{API}/me", headers=headers)).status_code == 401
    # a fresh login works again
    r = await client.post(f"{API}/login", json={"email": USER["email"], "password": USER["password"]})
    new = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get(f"{API}/me", headers=new)).status_code == 200


async def test_unknown_route_and_health(client):
    assert (await client.get("/health")).json() == {"status": "ok"}
    assert (await client.get("/api/v1/nope")).status_code == 404
