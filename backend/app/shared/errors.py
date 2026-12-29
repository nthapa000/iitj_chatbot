"""One error envelope for the whole API (DESIGN section 8.4)."""

import logging
from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared.request_id import REQUEST_ID_HEADER, get_request_id

logger = logging.getLogger("askiitj.errors")


class ErrorCode(StrEnum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    INTERNAL = "INTERNAL"


# HTTP status of each code, from the table in DESIGN section 8.4.
STATUS_OF_CODE: dict[ErrorCode, int] = {
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.UNAUTHENTICATED: 401,
    ErrorCode.FORBIDDEN: 403,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.BUDGET_EXCEEDED: 429,
    ErrorCode.UPSTREAM_UNAVAILABLE: 503,
    ErrorCode.INTERNAL: 500,
}

# Plain-language messages for errors raised by the framework (not by our code).
DEFAULT_MESSAGE: dict[ErrorCode, str] = {
    ErrorCode.VALIDATION_ERROR: "Some of the information sent is missing or not valid.",
    ErrorCode.UNAUTHENTICATED: "Please sign in to continue.",
    ErrorCode.FORBIDDEN: "You do not have access to this.",
    ErrorCode.NOT_FOUND: "We could not find what you asked for.",
    ErrorCode.RATE_LIMITED: "Too many requests. Please wait a moment and try again.",
    ErrorCode.INTERNAL: "Something went wrong on our side. Please try again.",
}


# Framework status codes we map one to one; any other 4xx is treated as a bad request.
HTTP_STATUS_TO_CODE: dict[int, ErrorCode] = {
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    429: ErrorCode.RATE_LIMITED,
}


# The exception our code raises; handlers turn it into the envelope. `headers` go with the
# response, such as Retry-After.
class AppError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        details: Any = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers or {}


# Build the JSON response: {"error": {code, message, details, request_id}}.
def error_response(
    code: ErrorCode, message: str, details: Any = None, headers: dict[str, str] | None = None
) -> JSONResponse:
    request_id = get_request_id()
    body = {
        "error": {"code": code, "message": message, "details": details, "request_id": request_id}
    }
    headers = {REQUEST_ID_HEADER: request_id} | (headers or {})
    return JSONResponse(body, status_code=STATUS_OF_CODE[code], headers=headers)


# Our own errors keep the code, message and details they were raised with.
async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.code, exc.message, exc.details, exc.headers)


# Framework HTTP errors (404 unknown path, 405, ...) map to the nearest code.
async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    # Any other 4xx (for example 405) becomes VALIDATION_ERROR: DESIGN 8.4 has no closer code.
    code = HTTP_STATUS_TO_CODE.get(exc.status_code)
    if code is None:
        code = ErrorCode.VALIDATION_ERROR if exc.status_code < 500 else ErrorCode.INTERNAL
    return error_response(code, DEFAULT_MESSAGE[code])


# Bad body or query: list each wrong field, for example "body.name".
async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = [
        {"field": ".".join(str(part) for part in item["loc"]), "problem": item["msg"]}
        for item in exc.errors()
    ]
    message = DEFAULT_MESSAGE[ErrorCode.VALIDATION_ERROR]
    return error_response(ErrorCode.VALIDATION_ERROR, message, details)


# A bug: log the full traceback with the request id, show the student nothing technical.
async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled exception", exc_info=exc)
    return error_response(ErrorCode.INTERNAL, DEFAULT_MESSAGE[ErrorCode.INTERNAL])


# Attach every handler to the app.
def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
