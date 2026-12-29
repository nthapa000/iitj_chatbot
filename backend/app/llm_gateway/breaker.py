"""A circuit breaker: a provider that keeps failing is left alone for a while (p77)."""

import time
from collections import deque
from collections.abc import Callable

# DESIGN section 13: open at half failed within 30 s, try again after 30 s.
WINDOW_SECONDS = 30.0
FAILED_SHARE = 0.5
OPEN_SECONDS = 30.0
MIN_CALLS = 4  # one failed call of one says nothing (D-087)


class Breaker:
    """Kept in the memory of one instance; `clock` is replaced in tests."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.calls: deque[tuple[float, bool]] = deque()
        self.opened_at: float | None = None

    # Whether to call now. After the wait one call may try; the others still hold back.
    def allows(self) -> bool:
        if self.opened_at is None:
            return True
        if self.clock() - self.opened_at < OPEN_SECONDS:
            return False
        self.opened_at = self.clock()
        return True

    # Note how a call went, and open or close on it.
    def record(self, ok: bool) -> None:
        now = self.clock()
        if self.opened_at is not None:  # the trial call
            self.opened_at = None if ok else now
            self.calls.clear()
            return
        self.calls.append((now, ok))
        while now - self.calls[0][0] > WINDOW_SECONDS:
            self.calls.popleft()
        failed = sum(1 for _, went in self.calls if not went)
        if len(self.calls) >= MIN_CALLS and failed >= len(self.calls) * FAILED_SHARE:
            self.opened_at = now
