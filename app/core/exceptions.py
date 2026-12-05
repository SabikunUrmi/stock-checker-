import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str = "Internal server error"):
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code, code = 404, "not_found"

    def __init__(self, message: str = "Resource not found"):
        super().__init__(message)


class ConflictError(AppError):
    status_code, code = 409, "conflict"


class AuthenticationError(AppError):
    status_code, code = 401, "unauthorized"

    def __init__(self, message: str = "Could not validate credentials"):
        super().__init__(message)


class PermissionDeniedError(AppError):
    status_code, code = 403, "forbidden"

    def __init__(self, message: str = "You do not have permission to perform this action"):
        super().__init__(message)


class ExternalServiceError(AppError):
    status_code, code = 502, "external_service_error"

    def __init__(self, message: str = "An upstream service failed"):
        super().__init__(message)


class ServiceUnavailableError(AppError):
    status_code, code = 503, "service_unavailable"

    def __init__(self, message: str = "This feature is not available"):
        super().__init__(message)


class BusinessRuleError(AppError):
    status_code, code = 422, "business_rule_violation"


def _body(code: str, message: str, details=None) -> dict:
    err = {"code": code, "message": message}
    if details is not None:
        err["details"] = details
    return {"error": err}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        return JSONResponse(_body(exc.code, exc.message), exc.status_code, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError):
        details = [
            {"field": ".".join(str(p) for p in e["loc"] if p != "body"), "message": e["msg"]}
            for e in exc.errors()
        ]
        return JSONResponse(_body("validation_error", "Invalid request", details), 422)

    @app.exception_handler(SQLAlchemyError)
    async def _db(_: Request, exc: SQLAlchemyError):
        logger.exception("Database error")  # full detail in logs only
        return JSONResponse(_body("database_error", "A database error occurred"), 500)

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception):
        logger.exception("Unhandled error")
        return JSONResponse(_body("internal_error", "Internal server error"), 500)
