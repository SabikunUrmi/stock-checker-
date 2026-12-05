"""Identity plumbing for the MCP server.

HTTP: an ASGI wrapper validates the bearer JWT on EVERY request and records the user id in a ContextVar.
stdio: a configured service user (MCP_USER_EMAIL) is recorded once at start-up.
Tools never trust a cached context: they rebuild the RequestContext (role, branches, org settings) from the
database on every call, so deactivated users and changed permissions take effect immediately.
The HTTP server runs in stateless mode, so no identity can ever leak from one request to another."""
import json
import logging
import uuid
from contextvars import ContextVar

from app.core.exceptions import AppError
from app.db.session import get_sessionmaker
from app.modules.auth.repositories import UserRepository
from app.modules.auth.services import AuthService

logger = logging.getLogger(__name__)
current_user_id: ContextVar[uuid.UUID | None] = ContextVar("mcp_user_id", default=None)


async def _reply(send, status: int, message: str) -> None:
    body = json.dumps({"error": {"code": "unauthorized" if status == 401 else "error", "message": message}}).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class BearerAuthASGI:
    """Wraps an ASGI app; rejects requests without a valid, current bearer token."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        auth = headers.get("authorization", "")
        if not auth.lower().startswith("bearer ") or not auth[7:].strip():
            return await _reply(send, 401, "Missing bearer token")
        try:
            async with get_sessionmaker()() as session:
                user = await AuthService(session, UserRepository(session)).authenticate_token(auth[7:].strip())
        except AppError:
            return await _reply(send, 401, "Invalid or expired token")
        except Exception:
            logger.exception("MCP authentication failed")
            return await _reply(send, 500, "Authentication unavailable")
        token = current_user_id.set(user.id)
        try:
            await self.app(scope, receive, send)
        finally:
            current_user_id.reset(token)
