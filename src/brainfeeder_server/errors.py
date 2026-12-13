"""ServiceError → JSON error responses with stable codes ({"error": code, "detail": ...})."""

from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse

from brainfeeder.services import ServiceError

STATUS_BY_CODE = {
    "unauthorized": 401,
    "invalid_credentials": 401,
    "not_found": 404,
    "nickname_taken": 409,
    "email_taken": 409,
    "google_already_linked": 409,
    "too_large": 413,
    "google_not_configured": 503,
    "connection": 502,
    "google_failed": 502,
}


async def service_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ServiceError)
    status = STATUS_BY_CODE.get(exc.code, 400)
    return JSONResponse({"error": exc.code, "detail": exc.detail}, status_code=status)
