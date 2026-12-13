"""Private local storage for original uploaded course-source bytes."""

from __future__ import annotations

import os
from pathlib import Path
from uuid import UUID


class SourceStorageError(OSError):
    """A local source blob could not be safely stored or read."""


class IngestionSourceStore:
    def __init__(self, root: Path):
        self.root = root

    def write(self, ingestion_id: UUID, suffix: str, payload: bytes) -> str:
        if suffix not in {".txt", ".md", ".markdown", ".json", ".docx", ".pdf"}:
            raise SourceStorageError("Unsupported source suffix")
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            if self.root.is_symlink():
                raise SourceStorageError("Ingestion storage root cannot be a symlink")
            bucket = self.root / ingestion_id.hex[:2]
            if bucket.exists() and bucket.is_symlink():
                raise SourceStorageError("Ingestion storage directory cannot be a symlink")
            bucket.mkdir(mode=0o700, exist_ok=True)
            root_resolved = self.root.resolve(strict=True)
            bucket_resolved = bucket.resolve(strict=True)
            if not bucket_resolved.is_relative_to(root_resolved):
                raise SourceStorageError("Ingestion storage path escaped its root")
            name = f"{ingestion_id.hex}{suffix}"
            destination = bucket / name
            if destination.exists() or destination.is_symlink():
                raise SourceStorageError("Ingestion storage identifier already exists")
            temporary = bucket / f".{ingestion_id.hex}.tmp"
            with temporary.open("xb") as output:
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, destination)
            return f"{bucket.name}/{name}"
        except OSError as exc:
            if isinstance(exc, SourceStorageError):
                raise
            raise SourceStorageError("Could not safely store the source file") from exc

    def delete(self, reference: str) -> None:
        path = self._resolve(reference)
        try:
            if path.is_symlink():
                raise SourceStorageError("Source file cannot be a symlink")
            path.unlink(missing_ok=True)
            parent = path.parent
            if parent.exists() and not any(parent.iterdir()):
                parent.rmdir()
        except OSError as exc:
            if isinstance(exc, SourceStorageError):
                raise
            raise SourceStorageError("Could not remove the stored source file") from exc

    def read(self, reference: str) -> bytes:
        path = self._resolve(reference)
        if path.is_symlink() or not path.is_file():
            raise SourceStorageError("Stored source file is unavailable")
        try:
            return path.read_bytes()
        except OSError as exc:
            raise SourceStorageError("Could not read the stored source file") from exc

    def _resolve(self, reference: str) -> Path:
        parts = Path(reference).parts
        if len(parts) != 2 or any(part in {"", ".", ".."} for part in parts):
            raise SourceStorageError("Invalid source reference")
        path = self.root.joinpath(*parts)
        root_resolved = self.root.resolve(strict=True)
        parent_resolved = path.parent.resolve(strict=True)
        if not parent_resolved.is_relative_to(root_resolved):
            raise SourceStorageError("Source reference escaped its root")
        return path
