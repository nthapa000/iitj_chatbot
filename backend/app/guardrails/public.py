"""The only part of `guardrails` other modules may import (C12)."""

from app.guardrails.verify import verify_answer

__all__ = ["verify_answer"]
