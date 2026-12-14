"""Atomic managed copies and safe staged upload storage for course imports."""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from uuid import UUID, uuid4


class ImportStorageError(OSError):
    """Safe storage operation failed."""


class ImportStore:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.staging = self.root / ".staging"
        self.managed = self.root / "managed"

    def _write_atomic(self, directory: Path, final_name: str, chunks) -> Path:
        temp: Path | None = None
        destination = directory / final_name
        published = False
        try:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            if _is_link_or_junction(directory) or not directory.resolve().is_relative_to(self.root):
                raise ImportStorageError("Import storage path is unsafe")
            temp = directory / f".{uuid4().hex}.tmp"
            digest = hashlib.sha256()
            with temp.open("xb") as stream:
                if os.name == "posix":
                    os.chmod(temp, 0o600)
                for chunk in chunks:
                    digest.update(chunk)
                    stream.write(chunk)
                stream.flush()
                os.fsync(stream.fileno())
            os.link(temp, destination)
            published = True
            temp.unlink()
            temp = None
            return destination
        except OSError as exc:
            if published:
                destination.unlink(missing_ok=True)
            if isinstance(exc, ImportStorageError):
                raise
            raise ImportStorageError("Import source could not be stored safely") from exc
        finally:
            if temp is not None:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass

    def stage_bytes(self, import_id: UUID, relative_path: str, payload: bytes) -> Path:
        self._validate_relative(relative_path)
        relative = Path(relative_path)
        target_dir = self.staging / import_id.hex / relative.parent
        target_dir.mkdir(parents=True, exist_ok=True)
        if _is_link_or_junction(target_dir) or not target_dir.resolve().is_relative_to(
            (self.staging / import_id.hex).resolve()
        ):
            raise ImportStorageError("Staged upload path is unsafe")
        return self._write_atomic(target_dir, relative.name, (payload,))

    def stage_path(self, import_id: UUID, staged_path: Path) -> str:
        if _is_link_or_junction(staged_path) or not staged_path.resolve().is_relative_to(
            self.staging.resolve()
        ):
            raise ImportStorageError("Staged import file is unsafe")
        relative = staged_path.relative_to(self.staging / import_id.hex).as_posix()
        self._validate_relative(relative)
        return relative

    def promote(self, import_id: UUID, relative_path: str) -> tuple[str, str]:
        self._validate_relative(relative_path)
        source = self.staging / import_id.hex / relative_path
        if _is_link_or_junction(source) or not source.resolve().is_relative_to(
            (self.staging / import_id.hex).resolve()
        ):
            raise ImportStorageError("Staged import file is unsafe")
        identifier = uuid4().hex
        destination_dir = self.managed / import_id.hex[:2]
        target_name = f"{identifier}-{Path(relative_path).name}"
        target = self._write_atomic(
            destination_dir,
            target_name,
            _file_chunks(source),
        )
        digest = hashlib.sha256()
        for chunk in _file_chunks(target):
            digest.update(chunk)
        return target.relative_to(self.managed).as_posix(), digest.hexdigest()

    def read_managed(self, reference: str):
        path = self._resolve_managed(reference)
        if _is_link_or_junction(path) or not path.is_file():
            raise ImportStorageError("Managed import file is unavailable")
        return path

    def delete_managed(self, reference: str) -> None:
        path = self._resolve_managed(reference)
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise ImportStorageError("Managed import cleanup failed") from exc

    def cleanup_staging(self, import_id: UUID) -> None:
        directory = self.staging / import_id.hex
        if _is_link_or_junction(directory):
            raise ImportStorageError("Staging directory cannot be a symlink")
        if directory.exists() and directory.resolve().is_relative_to(self.staging.resolve()):
            import shutil

            try:
                shutil.rmtree(directory)
            except OSError as exc:
                raise ImportStorageError("Staged import cleanup failed") from exc

    def _resolve_managed(self, reference: str) -> Path:
        self._validate_relative(reference)
        path = self.root / "managed" / reference
        if _is_link_or_junction(path) or not path.resolve().is_relative_to(self.managed.resolve()):
            raise ImportStorageError("Managed import reference is unsafe")
        return path

    @staticmethod
    def _validate_relative(value: str) -> None:
        if (
            not value
            or "\x00" in value
            or "\\" in value
            or value.startswith("/")
            or re.match(r"^[A-Za-z]:", value)
            or any(part in {"", ".", ".."} for part in value.split("/"))
            or any(_unsafe_windows_component(part) for part in value.split("/"))
        ):
            raise ImportStorageError("Import path must be a safe relative path")


def _file_chunks(path: Path):
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            yield chunk


def _is_link_or_junction(path: Path) -> bool:
    return path.is_symlink() or bool(getattr(path, "is_junction", lambda: False)())


def _unsafe_windows_component(value: str) -> bool:
    if ":" in value or value.endswith((" ", ".")):
        return True
    device = value.split(".", 1)[0].upper()
    return device in {"CON", "PRN", "AUX", "NUL"} or bool(re.fullmatch(r"(?:COM|LPT)[1-9]", device))
