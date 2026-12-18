"""The only part of `chat` other modules may import: its HTTP router."""

from app.chat.routes import router

__all__ = ["router"]
