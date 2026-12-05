import os
import subprocess
import sys

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://pharma:pharma_dev_pw@localhost:5432/pharmastock_test",
)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["JWT_SECRET_KEY"] = "test-secret-key-that-is-at-least-32-characters-long"
os.environ["ENVIRONMENT"] = "test"

import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import text  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_database():
    """Build the schema with Alembic migrations (never create_all)."""
    env = {**os.environ, "ALEMBIC_DATABASE_URL": TEST_DB}
    for args in (["downgrade", "base"], ["upgrade", "head"]):
        r = subprocess.run([sys.executable, "-m", "alembic", *args], env=env,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    yield


@pytest_asyncio.fixture(scope="session")
async def app(migrated_database):
    from app.main import create_app

    return create_app()


@pytest_asyncio.fixture
async def client(app):
    from app.db.session import get_engine

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    async with get_engine().begin() as conn:  # isolate tests from each other
        await conn.execute(text("TRUNCATE users, organizations CASCADE"))


@pytest.fixture(autouse=True)
def _clear_ai_overrides():
    from app.integrations.llm.factory import set_overrides

    set_overrides()
    yield
    set_overrides()
