"""Cache keys: a hash of everything that could change what is cached (DESIGN section 14)."""

import hashlib
import json


# Case, spacing and the closing mark do not change a question.
def normalised(question: str) -> str:
    return " ".join(question.lower().split()).rstrip("?!.। ")


# The same parts give the same key; no part can be read from it.
def cache_key(kind: str, **parts: str) -> str:
    packed = json.dumps(parts, sort_keys=True, ensure_ascii=False)
    return f"cache:{kind}:{hashlib.sha256(packed.encode()).hexdigest()}"
