"""Object store for raw files, kept by sha256 and never rewritten (DESIGN section 9.4).

Only the local-folder store exists for now; the Vercel Blob store arrives in PR 2.6 (D-028).
"""

import hashlib
import os
import re
import uuid
from pathlib import Path

# A stored key is "raw/<sha256>.<extension>" or "parsed/<sha256>.<method>.json"; nothing else.
KEY_PATTERN = re.compile(
    r"^(raw/[0-9a-f]{64}\.[a-z0-9]{1,8}|parsed/[0-9a-f]{64}\.[a-z0-9_]{1,16}\.json)$"
)
EXTENSION_PATTERN = re.compile(r"^[a-z0-9]{1,8}$")


class LocalObjectStore:
    """Raw files in a local folder, keyed by the sha256 of their bytes."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    # Store the bytes and return their key; the same bytes always give the same key.
    def put(self, data: bytes, extension: str) -> str:
        extension = extension.lower().lstrip(".")
        if not EXTENSION_PATTERN.match(extension):
            raise ValueError(f"unsafe file extension: {extension!r}")
        key = f"raw/{hashlib.sha256(data).hexdigest()}.{extension}"
        path = self.root / key
        if path.exists():
            return key
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file first so a crash never leaves a half-written raw file.
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_bytes(data)
        os.replace(temporary, path)
        return key

    # Store the parsed tree of a raw file; the same file and method always give the same key.
    def put_parsed(self, data: bytes, sha256: str, method: str) -> str:
        key = f"parsed/{sha256}.{method}.json"
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        # A private temporary name: the same file at two URLs is written by two workers at once.
        temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_bytes(data)
        try:
            os.replace(temporary, path)
        except PermissionError:
            # Windows refuses while another writer replaces the same key: theirs is the same file.
            temporary.unlink(missing_ok=True)
            if not path.exists():
                raise
        return key

    # Read the bytes stored under a key.
    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    # True when a file is stored under the key.
    def exists(self, key: str) -> bool:
        return self._path(key).exists()

    # Turn a key into a file path, refusing anything that is not a key we created.
    def _path(self, key: str) -> Path:
        if not KEY_PATTERN.match(key):
            raise ValueError(f"not an object key: {key!r}")
        return self.root / key
