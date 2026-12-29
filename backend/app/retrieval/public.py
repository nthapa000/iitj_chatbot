"""The only part of `retrieval` other code may import: the search index (DESIGN section 9.2)."""

from app.retrieval.builds import (
    drop_old_builds,
    live_build,
    live_model,
    live_state,
    roll_back,
    start_build,
    swap_builds,
    writable_builds,
)
from app.retrieval.filters import Cohort
from app.retrieval.hybrid import Found, rules_for, search, student_where
from app.retrieval.points import (
    Point,
    VersionFacts,
    delete_versions,
    indexed_versions,
    input_sha,
    point_hashes,
    stored_vectors,
    write_points,
)
from app.retrieval.reranking import Ranked, Reranked, rerank
from app.retrieval.search import Hit, search_dense, search_sparse

__all__ = [
    "Cohort",
    "Found",
    "Hit",
    "Point",
    "Ranked",
    "Reranked",
    "VersionFacts",
    "delete_versions",
    "drop_old_builds",
    "indexed_versions",
    "input_sha",
    "live_build",
    "live_model",
    "live_state",
    "point_hashes",
    "rerank",
    "rules_for",
    "roll_back",
    "search",
    "search_dense",
    "search_sparse",
    "start_build",
    "stored_vectors",
    "student_where",
    "swap_builds",
    "writable_builds",
    "write_points",
]
