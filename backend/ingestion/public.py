"""The part of `ingestion` other code uses: queue work and run the worker (DESIGN section 6)."""

from ingestion.jobs.queue import enqueue
from ingestion.jobs.worker import run_worker

__all__ = ["enqueue", "run_worker"]
