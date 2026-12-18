"""Request id: read or create one per request, echo it, and expose it to logs and errors."""

import re
import uuid
from contextvars import ContextVar

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
# Only safe characters and a bounded length, so a caller cannot forge log lines.
VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_request_id: ContextVar[str] = ContextVar("request_id", default="-")


# Store the id for the current request (logs and error envelopes read it back).
def set_request_id(value: str) -> None:
    _request_id.set(value)


# Return the current request id, or "-" outside a request.
def get_request_id() -> str:
    return _request_id.get()


# Make a new id such as req_3f2a9c1e5b7d4a60.
def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex[:16]}"


# Pure ASGI middleware: it keeps the id visible to exception handlers, unlike BaseHTTPMiddleware.
class RequestIdMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = MutableHeaders(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = incoming if VALID_REQUEST_ID.match(incoming) else new_request_id()
        set_request_id(request_id)

        # Add the id to the response headers as the response starts.
        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        await self.app(scope, receive, send_with_id)
