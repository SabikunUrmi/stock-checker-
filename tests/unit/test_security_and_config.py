import time
import uuid

import jwt
import pytest

from app.core import security
from app.core.config import ConfigurationError, Settings, get_settings


def test_password_hash_is_argon2_and_verifies():
    h = security.hash_password("Sup3rSecret!pw")
    assert h.startswith("$argon2")
    assert security.verify_password("Sup3rSecret!pw", h)
    assert not security.verify_password("wrong", h)
    assert not security.verify_password("x", "not-a-hash")


def test_token_roundtrip_and_claims():
    uid = uuid.uuid4()
    token, expires_in = security.create_access_token(uid, 3)
    payload = security.decode_access_token(token)
    assert payload["sub"] == str(uid) and payload["tv"] == 3
    assert expires_in == get_settings().jwt_expire_minutes * 60


def test_tampered_and_wrong_key_tokens_rejected():
    token, _ = security.create_access_token(uuid.uuid4(), 0)
    with pytest.raises(jwt.PyJWTError):
        security.decode_access_token(token[:-2] + "xx")
    forged = jwt.encode({"sub": str(uuid.uuid4()), "tv": 0, "exp": int(time.time()) + 60},
                        "another-secret-that-is-long-enough-123456", algorithm="HS256")
    with pytest.raises(jwt.PyJWTError):
        security.decode_access_token(forged)


def test_expired_token_rejected():
    s = get_settings()
    expired = jwt.encode({"sub": str(uuid.uuid4()), "tv": 0, "exp": int(time.time()) - 10},
                         s.jwt_secret_key, algorithm=s.jwt_algorithm)
    with pytest.raises(jwt.ExpiredSignatureError):
        security.decode_access_token(expired)


def test_missing_secrets_fail_clearly(monkeypatch):
    monkeypatch.delenv("JWT_SECRET_KEY")
    monkeypatch.delenv("DATABASE_URL")
    get_settings.cache_clear()
    try:
        with pytest.raises(ConfigurationError) as e:
            get_settings()
        assert "JWT_SECRET_KEY" in str(e.value) or "jwt_secret_key" in str(e.value)
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_short_secret_rejected():
    with pytest.raises(ValueError):
        Settings(DATABASE_URL="postgresql+asyncpg://u:p@h/db", JWT_SECRET_KEY="short")


@pytest.mark.parametrize("given", ["postgres://u:p@h:5432/db", "postgresql://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"])
def test_database_url_scheme_is_normalised_for_hosting_providers(given):
    s = Settings(DATABASE_URL=given, JWT_SECRET_KEY="x" * 40)
    assert s.database_url == "postgresql+asyncpg://u:p@h:5432/db"


def test_non_postgres_database_url_rejected():
    with pytest.raises(ValueError):
        Settings(DATABASE_URL="mysql://u:p@h/db", JWT_SECRET_KEY="x" * 40)
