"""FastAPI app factory. Routers and middleware are added here as later PRs land."""

from fastapi import FastAPI

from app.chat.public import router as chat_router
from app.config import Settings
from app.identity.public import router as identity_router
from app.shared.errors import register_error_handlers
from app.shared.health import router as health_router
from app.shared.logging import configure_logging
from app.shared.request_id import RequestIdMiddleware
from ingestion.public import schedule_router


# Build a fresh app so every test and every server start gets its own instance.
def create_app() -> FastAPI:
    # Read the settings now so a bad configuration stops the app at start-up.
    Settings()
    app = FastAPI(title="AskIITJ API")
    app.add_middleware(RequestIdMiddleware)
    register_error_handlers(app)
    app.include_router(health_router)
    app.include_router(chat_router)
    app.include_router(identity_router)
    app.include_router(schedule_router)

    # Liveness: the process is up. Dependency checks are in /readyz (shared.health).
    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


# Entry point for `uvicorn app.main:app`: JSON logs are switched on for the real server only.
configure_logging()
app = create_app()
