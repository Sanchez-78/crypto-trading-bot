"""Content-addressed checkpoints with an atomic, fsynced commit manifest."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Callable, Mapping


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def strict_child(root: Path, relative: str) -> Path:
    candidate = root / relative
    if Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("unsafe_artifact_path")
    for path in (candidate, *candidate.parents):
        if path.is_symlink():
            raise ValueError("symlink_artifact_path")
    if not candidate.resolve().is_relative_to(root.resolve()):
        raise ValueError("artifact_path_escape")
    return candidate


def _sync_directory(path: Path) -> None:
    if os.name == "posix":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def atomic_json(path: Path, value: object) -> None:
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    fd, temp = tempfile.mkstemp(prefix=".commit-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        _sync_directory(path.parent)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class CheckpointStore:
    """Single model-owner use only. A failed save leaves the previous commit intact."""

    def __init__(self, directory: Path, identity: Mapping[str, str], *, max_bytes: int = 1024 ** 3):
        self.directory = directory
        self.identity = dict(identity)
        self.max_bytes = max_bytes
        self.manifest = strict_child(directory, "checkpoint.json")

    def load(self) -> dict | None:
        if not self.manifest.exists():
            return None
        if self.manifest.stat().st_size > 16_384:
            raise ValueError("checkpoint_manifest_too_large")
        record = json.loads(self.manifest.read_text())
        if record.get("identity") != self.identity or record.get("schema_version") != 1:
            raise ValueError("checkpoint_identity_mismatch")
        sha = record.get("sha256", "")
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError("invalid_checkpoint_hash")
        path = strict_child(self.directory, sha + ".npz")
        size = path.stat().st_size
        if not 0 < size <= self.max_bytes or size != record.get("bytes") or digest_file(path) != sha:
            raise ValueError("checkpoint_corrupt")
        return {**record, "path": path}

    def save(self, writer: Callable[[Path], None]) -> dict:
        strict_child(self.directory, "checkpoint.json")
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, name = tempfile.mkstemp(prefix=".checkpoint-", suffix=".npz", dir=self.directory)
        os.close(fd)
        path = Path(name)
        try:
            writer(path)
            if path.is_symlink() or not 0 < path.stat().st_size <= self.max_bytes:
                raise ValueError("invalid_checkpoint_output")
            with path.open("r+b") as stream:
                os.fsync(stream.fileno())
            sha = digest_file(path)
            target = strict_child(self.directory, sha + ".npz")
            os.replace(path, target)
            record = {"schema_version": 1, "identity": self.identity, "sha256": sha,
                      "bytes": target.stat().st_size, "created_at": time.time()}
            atomic_json(self.manifest, record)
            # Keep current and previous state. Never erase evidence outside this store.
            retained = sorted(self.directory.glob("*.npz"), key=lambda p: p.stat().st_mtime, reverse=True)
            for old in retained[2:]:
                if old.name != target.name and len(old.stem) == 64 and all(c in "0123456789abcdef" for c in old.stem):
                    strict_child(self.directory, old.name).unlink()
            return record
        finally:
            if path.exists():
                path.unlink()
