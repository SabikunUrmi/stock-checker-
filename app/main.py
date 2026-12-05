import logging
import time
import uuid
from contextlib import asynccontextmanager

from starlette.routing import Route

from pathlib import Path

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, register_exception_handlers
from app.core.logging import configure_logging
from app.db.session import dispose_engine
from app.mcp_server.auth import BearerAuthASGI
from app.mcp_server.server import build_mcp_server
from app.modules.ai_agent.controllers import router as ai_router
from app.modules.analytics.controllers import router as analytics_router
from app.modules.knowledge.controllers import router as knowledge_router
from app.modules.audit.controllers import router as audit_router
from app.modules.notifications.controllers import router as notifications_router
from app.modules.restocking.controllers import router as restocking_router
from app.modules.auth.controllers import router as auth_router
from app.modules.branches.controllers import router as branches_router
from app.modules.expiry.controllers import router as expiry_router
from app.modules.inventory.controllers import router as inventory_router
from app.modules.medicines.controllers import router as medicines_router
from app.modules.purchase_orders.controllers import router as po_router
from app.modules.sales.controllers import router as sales_router
from app.modules.suppliers.controllers import router as suppliers_router
from app.modules.organizations.controllers import router as organizations_router

logger = logging.getLogger("app.request")


class _McpEndpoint:
    def __init__(self, mcp):
        self.mcp = mcp

    async def __call__(self, scope, receive, send):
        await self.mcp.session_manager.handle_request(scope, receive, send)


def create_app() -> FastAPI:
    settings = get_settings()  # fails fast with a clear message if secrets are missing
    configure_logging(settings.log_level)

    mcp = build_mcp_server()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        async with mcp.session_manager.run():  # starts the MCP streamable-HTTP session manager
            yield
        await dispose_engine()

    app = FastAPI(title="PharmaStock AI", version="0.1.0", lifespan=lifespan)
    register_exception_handlers(app)

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        request_id = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - start) * 1000, 1),
            },
        )
        response.headers["X-Request-ID"] = request_id
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    api_v1 = APIRouter(prefix="/api/v1")
    for r in (auth_router, organizations_router, branches_router, medicines_router, audit_router,
              suppliers_router, inventory_router, expiry_router, po_router, sales_router,
              analytics_router, restocking_router, notifications_router,
              ai_router, knowledge_router):
        api_v1.include_router(r)
    app.include_router(api_v1)

    # MCP over streamable HTTP at /mcp, behind bearer-token auth (same JWTs as the REST API).
    app.router.routes.append(Route("/mcp", BearerAuthASGI(_McpEndpoint(mcp))))

    @app.get("/health", tags=["system"])
    async def health():
        return {"status": "ok"}

    _mount_frontend(app, Path(settings.frontend_dist))
    return app




SPA_CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
           "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def _mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the built React app (single-container deployment). API, MCP and docs paths are never shadowed."""
    index = dist / "index.html"
    if not index.is_file():
        return
    dist = dist.resolve()
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith(("api/", "mcp", "docs", "redoc", "openapi")) or full_path in ("api", "health"):
            raise NotFoundError("Resource not found")
        candidate = (dist / full_path).resolve()
        target = candidate if full_path and candidate.is_file() and candidate.is_relative_to(dist) else index
        return FileResponse(target, headers={"Content-Security-Policy": SPA_CSP,
                                             "Cache-Control": "no-cache" if target == index else "public, max-age=3600"})


app = create_app()  # uvicorn app.main:app
