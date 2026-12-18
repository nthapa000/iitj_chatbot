"""JSON logs: one object per line, with the request id on every record."""

import logging
import sys
from typing import TextIO

from pythonjsonlogger.json import JsonFormatter

from app.shared.request_id import get_request_id


# Copy the current request id onto each log record so the formatter prints it.
class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


# Send all logs to one JSON handler on the root logger (replaces any earlier one).
def configure_logging(level: int = logging.INFO, stream: TextIO | None = None) -> None:
    handler = logging.StreamHandler(stream or sys.stdout)
    handler.addFilter(RequestIdFilter())
    handler.setFormatter(
        JsonFormatter("{asctime}{levelname}{name}{message}{request_id}", style="{")
    )
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
