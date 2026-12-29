"""The only part of `shared` other modules may import (enforced by import-linter)."""

from app.shared.alerts import Alert, tell
from app.shared.audit import purge_audit, record_audit
from app.shared.clock import now, today
from app.shared.db import get_engine, get_session
from app.shared.degrade import forced_level
from app.shared.errors import AppError, ErrorCode
from app.shared.masking import ROLL_SHAPE, mask, person_numbers
from app.shared.redis import get_redis
from app.shared.request_id import get_request_id
from app.shared.telemetry import (
    configure_telemetry,
    flush_telemetry,
    model_span,
    span,
    start_span,
    within,
)

__all__ = [
    "ROLL_SHAPE",
    "Alert",
    "AppError",
    "ErrorCode",
    "configure_telemetry",
    "forced_level",
    "get_engine",
    "get_redis",
    "get_request_id",
    "flush_telemetry",
    "get_session",
    "model_span",
    "span",
    "start_span",
    "tell",
    "within",
    "mask",
    "now",
    "person_numbers",
    "purge_audit",
    "record_audit",
    "today",
]
