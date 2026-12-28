"""Object store for raw files, kept by sha256 and never rewritten (DESIGN section 9.4).

Only the local-folder store exists for now; the Vercel Blob store arrives in PR 2.6 (D-028).
"""

import hashlib
import os
import re
import time
import uuid
from pathlib import Path

# A stored key is "raw/<sha256>.<extension>", "parsed/<sha256>.<method>.json" or
# "ocr/<sha256>.<engine>.json"; nothing else.
KEY_PATTERN = re.compile(
    r"^(raw/[0-9a-f]{64}\.[a-z0-9]{1,8}"
    r"|parsed/[0-9a-f]{64}\.[a-z0-9_]{1,16}\.json"
    r"|ocr/[0-9a-f]{64}\.[a-z0-9][a-z0-9.-]{0,39}\.json)$"
)
REPLACE_ATTEMPTS = 5
RETRY_SECONDS = 0.05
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
        self._replace(self._path(key), data)
        return key

    # Store what an OCR engine returned for a raw file, once: re-chunking never re-runs the OCR.
    def put_ocr(self, data: bytes, sha256: str, engine: str) -> str:
        key = f"ocr/{sha256}.{engine}.json"
        path = self._path(key)
        if not path.exists():
            self._replace(path, data)
        return key

    # Write a whole file in one step, so a reader never sees half of it.
    def _replace(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # A private temporary name: the same file at two URLs is written by two workers at once.
        temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
        temporary.write_bytes(data)
        # Windows refuses while somebody reads or replaces the file, so try a few times.
        for attempt in range(REPLACE_ATTEMPTS):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if attempt + 1 < REPLACE_ATTEMPTS:
                    time.sleep(RETRY_SECONDS)
        temporary.unlink(missing_ok=True)
        # Another writer may have stored the same content; anything else must fail and be retried.
        if not path.exists() or path.read_bytes() != data:
            raise PermissionError(f"could not replace {path.name}")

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
