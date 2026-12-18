"""FastAPI app factory. Routers and middleware are added here as later PRs land."""

from fastapi import FastAPI

from app.shared.errors import register_error_handlers
from app.shared.logging import configure_logging
from app.shared.request_id import RequestIdMiddleware


# Build a fresh app so every test and every server start gets its own instance.
def create_app() -> FastAPI:
    app = FastAPI(title="AskIITJ API")
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)

    # Liveness: the process is up. Dependency checks belong to /readyz (PR 1.1.4).
    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


# Entry point for `uvicorn app.main:app`: JSON logs are switched on for the real server only.
configure_logging()
app = create_app()
