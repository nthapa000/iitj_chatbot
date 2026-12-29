"""The only part of `identity` other modules may import (C7)."""

from app.identity.session import current_user
from app.identity.tokens import User

__all__ = ["User", "current_user"]
