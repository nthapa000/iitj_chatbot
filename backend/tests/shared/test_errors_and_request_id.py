"""Tests for the error envelope, request id middleware and JSON logs (PR 1.1.2)."""

import io
import json
import logging

from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.main import create_app
from app.shared.errors import AppError, ErrorCode
from app.shared.logging import configure_logging
from app.shared.request_id import set_request_id


class Body(BaseModel):
    name: str


# Build an app with small routes that trigger each kind of error.
def make_client() -> TestClient:
    app = create_app()

    @app.post("/echo")
    async def echo(body: Body) -> dict[str, str]:
        return {"name": body.name}

    @app.get("/limited")
    async def limited() -> None:
        raise AppError(ErrorCode.RATE_LIMITED, "Too many requests. Try again in a minute.")

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    return TestClient(app, raise_server_exceptions=False)


# Unknown paths use the one envelope, with the request id inside and in the header.
def test_unknown_path_returns_not_found_envelope_with_request_id() -> None:
    response = make_client().get("/nope")

    error = response.json()["error"]
    assert response.status_code == 404
    assert error["code"] == "NOT_FOUND"
    assert error["message"]
    assert error["details"] is None
    assert error["request_id"] == response.headers["X-Request-ID"]


# A bad body is VALIDATION_ERROR (422) and lists which field is wrong.
def test_invalid_body_returns_validation_envelope_with_field_details() -> None:
    response = make_client().post("/echo", json={})

    error = response.json()["error"]
    assert response.status_code == 422
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"][0]["field"] == "body.name"


# Our own AppError maps its code to the HTTP status of DESIGN section 8.4.
def test_app_error_uses_the_status_of_its_code() -> None:
    response = make_client().get("/limited")

    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"


# A bug becomes INTERNAL (500) and never leaks the exception text.
def test_unhandled_exception_returns_internal_envelope_without_leaking_detail() -> None:
    response = make_client().get("/boom")

    error = response.json()["error"]
    assert response.status_code == 500
    assert error["code"] == "INTERNAL"
    assert "secret internal detail" not in response.text
    assert error["request_id"]


# A well-formed request id from the caller is echoed back unchanged.
def test_valid_incoming_request_id_is_echoed() -> None:
    response = make_client().get("/healthz", headers={"X-Request-ID": "req-abc12345"})

    assert response.headers["X-Request-ID"] == "req-abc12345"


# A malformed id (could forge log lines) is replaced by a generated one.
def test_malformed_incoming_request_id_is_replaced() -> None:
    response = make_client().get("/healthz", headers={"X-Request-ID": "bad id\nforged"})

    assert response.headers["X-Request-ID"] != "bad id\nforged"
    assert response.headers["X-Request-ID"].startswith("req_")


# Logs are one JSON object per line and carry the current request id.
def test_json_logs_include_message_and_request_id() -> None:
    stream = io.StringIO()
    configure_logging(stream=stream)
    set_request_id("req-log-0001")

    logging.getLogger("askiitj.test").info("hello")

    line = json.loads(stream.getvalue().strip().splitlines()[-1])
    assert line["message"] == "hello"
    assert line["request_id"] == "req-log-0001"
