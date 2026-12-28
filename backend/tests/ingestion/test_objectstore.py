"""Tests for the local object store (PR 2.1.3): raw files are kept by sha256 and never rewritten."""

import hashlib

import pytest

from ingestion.objectstore import LocalObjectStore

PDF_BYTES = b"%PDF-1.7 a small fake regulation"


# Same bytes give the same key, and the key is made of the sha256 of the content.
def test_same_bytes_give_the_same_key(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)

    first = store.put(PDF_BYTES, "pdf")
    second = store.put(PDF_BYTES, "pdf")

    assert first == second
    assert first == f"raw/{hashlib.sha256(PDF_BYTES).hexdigest()}.pdf"


# Different bytes give a different key.
def test_different_bytes_give_a_different_key(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)

    assert store.put(PDF_BYTES, "pdf") != store.put(PDF_BYTES + b"!", "pdf")


# What was put in comes back unchanged.
def test_get_returns_the_stored_bytes(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)
    key = store.put(PDF_BYTES, "pdf")

    assert store.get(key) == PDF_BYTES
    assert store.exists(key)


# Files are immutable: a second put leaves the stored file untouched.
def test_a_second_put_does_not_rewrite_the_file(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)
    key = store.put(PDF_BYTES, "pdf")
    stored_file = tmp_path / key
    before = stored_file.stat().st_mtime_ns

    store.put(PDF_BYTES, "pdf")

    assert stored_file.stat().st_mtime_ns == before


# The extension is normalised, so ".PDF" and "pdf" are the same key.
def test_the_extension_is_normalised(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)

    assert store.put(PDF_BYTES, ".PDF") == store.put(PDF_BYTES, "pdf")


# A strange extension or key is refused, so no path can escape the store folder.
def test_unsafe_extensions_and_keys_are_refused(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)

    with pytest.raises(ValueError):
        store.put(PDF_BYTES, "../x")
    with pytest.raises(ValueError):
        store.get("raw/../../secret.txt")


# Asking for a key that was never stored is a clear error.
def test_get_of_a_missing_key_raises_file_not_found(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)
    key = f"raw/{'0' * 64}.pdf"

    assert not store.exists(key)
    with pytest.raises(FileNotFoundError):
        store.get(key)


def test_many_writers_of_the_same_parsed_key_never_collide(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    store = LocalObjectStore(tmp_path)
    sha = "a" * 64
    # The same file at two URLs gives one key; eight writers repeat the write 40 times each.
    with ThreadPoolExecutor(8) as pool:
        keys = list(pool.map(lambda _: store.put_parsed(b"{}", sha, "html"), range(320)))
    assert set(keys) == {f"parsed/{sha}.html.json"}
    assert [path.name for path in (tmp_path / "parsed").iterdir()] == [f"{sha}.html.json"]


# The raw OCR output of a file is stored once per engine; a second import never rewrites it.
def test_ocr_output_is_stored_once_per_file_and_engine(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)
    sha = "a" * 64

    key = store.put_ocr(b"[1]", sha, "mineru-3.4.5")

    assert key == f"ocr/{sha}.mineru-3.4.5.json"
    assert store.put_ocr(b"[2]", sha, "mineru-3.4.5") == key
    assert store.get(key) == b"[1]"
    assert store.put_ocr(b"[3]", sha, "mineru-api") != key


# An engine or sha256 that could leave the store folder is refused before anything is written.
def test_unsafe_ocr_keys_are_refused(tmp_path) -> None:
    store = LocalObjectStore(tmp_path)

    for sha, engine in (("a" * 64, "../../x"), ("../x", "mineru-3.4.5"), ("a" * 64, "")):
        with pytest.raises(ValueError):
            store.put_ocr(b"[]", sha, engine)
    assert list(tmp_path.iterdir()) == []


# When the old tree cannot be replaced, the job must fail and be retried, not look finished.
def test_a_new_tree_that_cannot_be_written_is_an_error(tmp_path, monkeypatch) -> None:
    store = LocalObjectStore(tmp_path)
    sha = "a" * 64
    store.put_parsed(b"old", sha, "mineru")

    def refuse(*_):
        raise PermissionError("the file is open")

    monkeypatch.setattr("ingestion.objectstore.os.replace", refuse)
    monkeypatch.setattr("ingestion.objectstore.RETRY_SECONDS", 0)

    assert store.put_parsed(b"old", sha, "mineru")
    with pytest.raises(PermissionError):
        store.put_parsed(b"new", sha, "mineru")
    assert [path.name for path in (tmp_path / "parsed").iterdir()] == [f"{sha}.mineru.json"]
