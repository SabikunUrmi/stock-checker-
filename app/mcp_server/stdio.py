"""Run the MCP server over stdio:  MCP_USER_EMAIL=owner@example.com uv run python -m app.mcp_server.stdio

stdio has no login step, so it acts as ONE configured user (MCP_USER_EMAIL) with that user's role and branch
access. Run it only on a machine you trust. Logs go to stderr so they never corrupt the protocol stream."""
import asyncio
import os
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine, get_sessionmaker
from app.mcp_server.auth import current_user_id
from app.mcp_server.server import build_mcp_server
from app.modules.auth.repositories import UserRepository


async def _main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, stream=sys.stderr)
    email = os.environ.get("MCP_USER_EMAIL", "").strip()
    if not email:
        sys.exit("MCP_USER_EMAIL is required for stdio mode (the user whose permissions the server will use).")
    async with get_sessionmaker()() as session:
        user = await UserRepository(session).get_by_email(email)
    if user is None or not user.is_active:
        sys.exit(f"No active user with email {email!r}")
    current_user_id.set(user.id)
    try:
        await build_mcp_server().run_stdio_async()
    finally:
        await dispose_engine()


if __name__ == "__main__":
    asyncio.run(_main())
