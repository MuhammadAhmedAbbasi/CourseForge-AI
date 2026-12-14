"""Bounded, non-executing scanner for approved local course workspaces."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import stat
import time
import tomllib
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from threading import BoundedSemaphore
from typing import Any

from app.ingestion.extractors import extract_source_isolated
from app.schemas.ingestion import IngestionSourceType


class SafeScanError(ValueError):
    """Sanitized error raised when a requested workspace cannot be scanned safely."""


@dataclass(frozen=True)
class ScanLimits:
    max_depth: int = 8
    max_files: int = 500
    max_copy_bytes: int = 10 * 1024 * 1024
    max_total_bytes: int = 100 * 1024 * 1024
    max_metadata_bytes: int = 1 * 1024 * 1024
    max_duration_seconds: float = 30
    document_timeout_seconds: float = 15
    document_memory_mb: int = 512


_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    ".cache",
    "cache",
}
_SECRET_NAME = re.compile(
    r"(^|[._-])(\.env(?:\..*)?|id_rsa|id_ed25519|authorized_keys|known_hosts|"
    r"credentials?|secrets?|tokens?|\.pem|\.key|\.p12|\.pfx)([._-]|$)",
    re.IGNORECASE,
)
_SECRET_VALUE = re.compile(
    r"(?i)[\"']?(?:api[_-]?key|access[_-]?token|password|passwd|secret|private[_-]?key|"
    r"authorization|bearer)[\"']?\s*:\s*[\"']?\S+|"
    r"(?:api[_-]?key|access[_-]?token|password|passwd|secret|private[_-]?key|"
    r"authorization|bearer)\s*=\s*\S+|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"(?:AKIA|ASIA)[A-Z0-9]{16}|(?i:https?://[^\s/:@]+:[^\s/@]+@)"
)
_SENSITIVE_KEYS = re.compile(
    r"(?i)(?:secret|password|passwd|token|api[_-]?key|credential|private[_-]?key)"
)
_SAFE_FACT_KEYS = {
    "architecture",
    "model",
    "model_name",
    "model_type",
    "framework",
    "frameworks",
    "dataset",
    "datasets",
    "data_dir",
    "dataset_path",
    "imgsz",
    "image_size",
    "input_size",
    "input_dimensions",
    "classes",
    "names",
    "device",
    "hardware",
    "epochs",
    "batch",
    "batch_size",
    "learning_rate",
}
_CATEGORY_BY_SUFFIX = {
    ".py": "source_code",
    ".ipynb": "jupyter_notebook",
    ".docx": "teaching_manual",
    ".pdf": "reference_document",
    ".md": "reference_document",
    ".markdown": "reference_document",
    ".txt": "reference_document",
    ".rst": "reference_document",
    ".json": "configuration",
    ".yaml": "model_configuration",
    ".yml": "model_configuration",
    ".toml": "configuration",
    ".ini": "configuration",
    ".cfg": "configuration",
    ".conf": "configuration",
    ".csv": "dataset_sample",
    ".tsv": "dataset_sample",
    ".parquet": "dataset_sample",
    ".onnx": "model_weights",
    ".pt": "model_weights",
    ".pth": "model_weights",
    ".tflite": "model_weights",
    ".safetensors": "model_weights",
    ".png": "screenshot_image",
    ".jpg": "screenshot_image",
    ".jpeg": "screenshot_image",
    ".gif": "screenshot_image",
    ".webp": "screenshot_image",
    ".bmp": "screenshot_image",
    ".log": "log_file",
    ".dockerfile": "deployment_configuration",
}
_MEDIA_BY_SUFFIX = {
    ".py": "text/x-python",
    ".ipynb": "application/x-ipynb+json",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".txt": "text/plain",
    ".json": "application/json",
    ".yaml": "application/yaml",
    ".yml": "application/yaml",
    ".toml": "application/toml",
    ".csv": "text/csv",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
}
_SENSITIVE_DUMP_SUFFIXES = {".sql", ".dump", ".db", ".sqlite", ".sqlite3"}


def safe_path(root: Path, relative: str) -> Path:
    """Resolve a user-supplied relative path strictly beneath an approved root."""
    if not isinstance(relative, str) or "\x00" in relative:
        raise SafeScanError("The selected local path is invalid.")
    if relative in {"", "."}:
        return _resolved_root(root)
    normalized = relative.replace("\\", "/")
    posix = PurePosixPath(normalized)
    windows_drive = re.match(r"^[A-Za-z]:", normalized)
    if (
        posix.is_absolute()
        or windows_drive
        or any(part in {"", ".", ".."} for part in normalized.split("/"))
        or any(_unsafe_windows_component(part) for part in normalized.split("/"))
    ):
        raise SafeScanError("The selected local path must stay within the approved root.")
    root_path = _resolved_root(root)
    candidate = root_path.joinpath(*posix.parts)
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SafeScanError("The selected local path is unavailable.") from exc
    if not resolved.is_relative_to(root_path):
        raise SafeScanError("The selected local path must stay within the approved root.")
    _reject_link_components(root_path, candidate)
    return resolved


def scan_directory(
    root: Path,
    relative_directory: str,
    limits: ScanLimits,
    extraction_limiter: BoundedSemaphore | None = None,
) -> list[dict[str, Any]]:
    """Inventory a directory deterministically without executing any imported file."""
    _validate_limits(limits)
    started = time.monotonic()
    directory = safe_path(root, relative_directory)
    if not directory.is_dir():
        raise SafeScanError("The selected local directory is unavailable.")
    base = _resolved_root(root)
    limiter = extraction_limiter or BoundedSemaphore(1)
    found: list[tuple[str, Path, int]] = []
    excluded: list[dict[str, Any]] = []
    stack = [(directory, 0)]
    while stack:
        current, depth = stack.pop()
        _check_scan_time(started, limits)
        try:
            entries = sorted(current.iterdir(), key=lambda item: item.name.casefold(), reverse=True)
        except OSError as exc:
            raise SafeScanError("A local directory could not be read safely.") from exc
        for entry in entries:
            _check_scan_time(started, limits)
            if _is_link(entry):
                # Symlink/junction targets are not traversed or opened.
                continue
            relative = entry.relative_to(base).as_posix()
            if entry.is_dir():
                if entry.name.casefold() in _SKIP_DIRS:
                    row = _base_record(entry, relative, 0)
                    row["category"] = "excluded_directory"
                    row["status"] = "skipped"
                    row["warnings"].append(
                        "Common generated or dependency directory excluded by default."
                    )
                    excluded.append(row)
                elif depth < limits.max_depth:
                    stack.append((entry, depth + 1))
                else:
                    row = _base_record(entry, relative, 0)
                    row["category"] = "excluded_directory"
                    row["status"] = "skipped"
                    row["warnings"].append("Directory exceeds the configured scan-depth limit.")
                    excluded.append(row)
                continue
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not stat.S_ISREG(info.st_mode):
                continue
            found.append((relative, entry, info.st_size))
            if len(found) > limits.max_files:
                raise SafeScanError("The directory exceeds the configured file-count limit.")
    found.sort(key=lambda item: item[0].casefold())
    total_size = 0
    by_hash: dict[str, str] = {}
    results: list[dict[str, Any]] = list(excluded)
    for relative, path, size in found:
        _check_scan_time(started, limits)
        if total_size + size > limits.max_total_bytes:
            result = _base_record(path, relative, size)
            result["status"] = "rejected"
            result["warnings"].append("The scan exceeds the configured total-byte limit.")
        else:
            total_size += size
            result = inspect_file(path, relative, limits, limiter, started=started)
        digest = result.get("sha256")
        if digest:
            result["duplicate_of"] = by_hash.setdefault(digest, relative)
            if result["duplicate_of"] == relative:
                result["duplicate_of"] = None
        results.append(result)
    return results


def inspect_file(
    path: Path,
    relative_path: str,
    limits: ScanLimits,
    extraction_limiter: BoundedSemaphore | None = None,
    *,
    started: float | None = None,
) -> dict[str, Any]:
    """Safely classify one already-selected regular file and extract bounded metadata."""
    _validate_limits(limits)
    started = time.monotonic() if started is None else started
    _check_scan_time(started, limits)
    if _SECRET_NAME.search(path.name) or path.name.casefold() in {".env", "id_rsa", "id_ed25519"}:
        result = _base_record(path, relative_path, _safe_size(path))
        result["status"] = "skipped"
        result["warnings"].append(
            "Sensitive-looking filename excluded from inspection and copying."
        )
        return result
    try:
        info = path.lstat()
    except OSError as exc:
        raise SafeScanError("A selected file is unavailable.") from exc
    if _is_link(path) or not stat.S_ISREG(info.st_mode):
        result = _base_record(path, relative_path, info.st_size)
        result["status"] = "rejected"
        result["warnings"].append("Symbolic links and non-regular files are not imported.")
        return result
    result = _base_record(path, relative_path, info.st_size)
    if info.st_size > limits.max_copy_bytes:
        result["status"] = "metadata_only"
        result["warnings"].append(
            "File exceeds the managed-copy size limit; reference-only review required."
        )
    try:
        digest = _stream_sha256(path, info, started, limits)
    except SafeScanError as exc:
        result["status"] = "rejected"
        result["warnings"].append(str(exc))
        return result
    result["sha256"] = digest
    suffix = path.suffix.casefold()
    if suffix in _SENSITIVE_DUMP_SUFFIXES or path.name.casefold().endswith(".sql.gz"):
        result = _base_record(path, relative_path, _safe_size(path))
        result["category"] = "database_dump"
        result["status"] = "skipped"
        result["warnings"].append(
            "Database dumps are excluded because they may contain credentials or private records."
        )
        return result
    if suffix == ".txt" and path.name.casefold() == "requirements.txt":
        result["category"] = "dependency_manifest"
    elif path.name.casefold() in {
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yml",
        "compose.yaml",
    }:
        result["category"] = "deployment_configuration"
    elif path.name.casefold() in {"classes.txt", "labels.txt", "dataset.yaml", "dataset.yml"}:
        result["category"] = "dataset_metadata"
    elif path.name.casefold() in {"report.json", "results.json", "metrics.json"}:
        result["category"] = "evaluation_report"
    if info.st_size > limits.max_metadata_bytes:
        if result["status"] == "inspected":
            result["status"] = "metadata_only"
        result["warnings"].append(
            "Content exceeds the metadata-extraction limit; only file metadata was inspected."
        )
        if suffix in {
            ".py",
            ".ipynb",
            ".json",
            ".yaml",
            ".yml",
            ".toml",
            ".ini",
            ".cfg",
            ".conf",
            ".txt",
            ".md",
            ".markdown",
            ".log",
        }:
            result["warnings"].append(
                "The full text was not inspected for sensitive values; "
                "review before external reference."
            )
        return result
    if result["status"] == "metadata_only":
        return result
    if suffix in {
        ".py",
        ".ipynb",
        ".json",
        ".toml",
        ".yaml",
        ".yml",
        ".txt",
        ".md",
        ".markdown",
        ".docx",
        ".pdf",
    }:
        try:
            payload = _read_bounded(path, info, limits.max_metadata_bytes)
            result["metadata"] = _extract_metadata(
                path, payload, limits, extraction_limiter or BoundedSemaphore(1), started
            )
            if result["metadata"].pop("_secret_detected", False):
                result["status"] = "skipped"
                result["metadata"] = {"facts": []}
                result["warnings"].append(
                    "Secret-like content detected; content metadata excluded."
                )
        except SafeScanError as exc:
            result["status"] = "rejected"
            result["warnings"].append(str(exc))
        except (
            UnicodeError,
            ValueError,
            SyntaxError,
            json.JSONDecodeError,
            tomllib.TOMLDecodeError,
        ):
            result["metadata"] = {"facts": []}
            result["warnings"].append("The file is malformed or uses unsupported metadata syntax.")
    elif suffix in {".sql", ".dump", ".ini", ".cfg", ".conf", ".properties", ".log"}:
        try:
            text = _read_bounded(path, info, limits.max_metadata_bytes).decode("utf-8", "ignore")
            if _SECRET_VALUE.search(text):
                result["status"] = "skipped"
                result["metadata"] = {"facts": []}
                result["warnings"].append(
                    "Secret-like content detected; content metadata excluded."
                )
        except SafeScanError as exc:
            result["status"] = "rejected"
            result["warnings"].append(str(exc))
    return result


def _base_record(path: Path, relative_path: str, size: int) -> dict[str, Any]:
    try:
        modified = datetime.fromtimestamp(path.lstat().st_mtime, UTC).isoformat()
    except OSError:
        modified = None
    suffix = path.suffix.casefold()
    name = path.name.casefold()
    category = _CATEGORY_BY_SUFFIX.get(suffix, "unknown")
    if name == "requirements.txt":
        category = "dependency_manifest"
    elif name in {
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yml",
        "compose.yaml",
    }:
        category = "deployment_configuration"
    elif name in {"classes.txt", "labels.txt", "dataset.yaml", "dataset.yml"}:
        category = "dataset_metadata"
    elif name in {"report.json", "results.json", "metrics.json"}:
        category = "evaluation_report"
    return {
        "relative_path": relative_path.replace("\\", "/"),
        "original_filename": path.name,
        "extension": suffix,
        "size_bytes": size,
        "modified_at": modified,
        "sha256": None,
        "category": category,
        "media_type": _MEDIA_BY_SUFFIX.get(suffix),
        "status": "inspected",
        "warnings": [],
        "metadata": {"facts": []},
        "duplicate_of": None,
    }


def _extract_metadata(
    path: Path,
    payload: bytes,
    limits: ScanLimits,
    limiter: BoundedSemaphore,
    started: float,
) -> dict[str, Any]:
    facts: list[dict[str, Any]] = []
    suffix = path.suffix.casefold()
    if suffix == ".py":
        text = payload.decode("utf-8-sig")
        if _SECRET_VALUE.search(text):
            return {"facts": [], "_secret_detected": True}
        tree = ast.parse(text, filename=path.name)
        imports: set[str] = set()
        functions: list[str] = []
        classes: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".", 1)[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".", 1)[0])
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)
            elif isinstance(node, ast.ClassDef):
                classes.append(node.name)
        _fact(facts, "module", path.stem)
        _fact(facts, "imports", sorted(imports))
        _fact(facts, "functions", sorted(set(functions)))
        _fact(facts, "classes", sorted(set(classes)))
    elif suffix == ".ipynb":
        document = json.loads(payload)
        metadata = document.get("metadata", {})
        kernel = metadata.get("kernelspec", {}).get("name")
        if kernel and not _SECRET_VALUE.search(str(kernel)):
            _fact(facts, "kernel", str(kernel)[:100])
        cells = document.get("cells", [])
        _fact(facts, "cell_count", len(cells))
        _fact(facts, "code_cell_count", sum(cell.get("cell_type") == "code" for cell in cells))
        headings = []
        imports = set()
        for cell in cells:
            source = cell.get("source", "")
            if isinstance(source, list):
                source = "".join(source)
            if cell.get("cell_type") == "markdown":
                headings.extend(
                    line.lstrip("# ").strip()
                    for line in source.splitlines()
                    if line.startswith("#")
                )
            elif cell.get("cell_type") == "code":
                if _SECRET_VALUE.search(source):
                    return {"facts": [], "_secret_detected": True}
                try:
                    tree = ast.parse(source)
                except SyntaxError:
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imports.update(alias.name.split(".", 1)[0] for alias in node.names)
                    elif isinstance(node, ast.ImportFrom) and node.module:
                        imports.add(node.module.split(".", 1)[0])
        _fact(facts, "headings", headings[:50])
        _fact(facts, "imports", sorted(imports))
    elif suffix == ".txt" and path.name.casefold() == "requirements.txt":
        text = payload.decode("utf-8-sig")
        if _SECRET_VALUE.search(text):
            return {"facts": [], "_secret_detected": True}
        dependencies = []
        for line in text.splitlines():
            value = line.strip()
            if not value or value.startswith(("#", "-", "--")):
                continue
            match = re.match(r"^([A-Za-z0-9_.-]+)\s*(.*)$", value)
            if match and not _SENSITIVE_KEYS.search(match.group(1)):
                dependencies.append({"name": match.group(1), "constraint": match.group(2)[:100]})
        _fact(facts, "dependencies", dependencies[:500])
    elif suffix == ".toml":
        text = payload.decode("utf-8-sig")
        if _SECRET_VALUE.search(text):
            return {"facts": [], "_secret_detected": True}
        data = tomllib.loads(text)
        deps = []
        for table in (data.get("project", {}).get("dependencies", []),):
            for item in table:
                if not _SECRET_VALUE.search(str(item)):
                    deps.append(str(item)[:150])
        _fact(facts, "dependencies", deps[:500])
        for key in ("name", "version"):
            value = data.get("project", {}).get(key)
            if value:
                _fact(facts, key, str(value)[:150])
    elif suffix == ".json":
        text = payload.decode("utf-8-sig")
        if _SECRET_VALUE.search(text):
            return {"facts": [], "_secret_detected": True}
        data = json.loads(text)
        _collect_declared_facts(data, facts)
        if path.name.casefold() == "package.json":
            deps = data.get("dependencies", {}) | data.get("devDependencies", {})
            _fact(
                facts,
                "dependencies",
                [{"name": k, "constraint": str(v)} for k, v in sorted(deps.items())[:500]],
            )
    elif suffix in {".yaml", ".yml"}:
        text = payload.decode("utf-8-sig")
        if _SECRET_VALUE.search(text):
            return {"facts": [], "_secret_detected": True}
        # A deliberately restricted scalar/list reader. Anchors, tags, object
        # constructors and nested YAML semantics are not interpreted.
        for line in text.splitlines():
            match = re.match(r"^\s*([A-Za-z_][\w-]*)\s*:\s*(.*?)\s*$", line)
            if not match or not _is_safe_fact_key(match.group(1)):
                continue
            value = match.group(2).strip("'\"")
            if value and len(value) <= 300:
                _fact(facts, match.group(1), value)
    elif suffix in {".md", ".markdown"}:
        text = payload.decode("utf-8-sig")
        if _SECRET_VALUE.search(text):
            return {"facts": [], "_secret_detected": True}
        headings = [
            line.lstrip("# ").strip()[:200] for line in text.splitlines() if line.startswith("#")
        ]
        _fact(facts, "headings", headings[:50])
    elif suffix in {".docx", ".pdf"}:
        source_type = IngestionSourceType.DOCX if suffix == ".docx" else IngestionSourceType.PDF
        extraction = extract_source_isolated(
            source_type,
            payload,
            timeout_seconds=limits.document_timeout_seconds,
            memory_limit_mb=limits.document_memory_mb,
            concurrency_limiter=limiter,
        )
        if _SECRET_VALUE.search(extraction.text):
            return {"facts": [], "_secret_detected": True}
        headings = [line.strip()[:200] for line in extraction.text.splitlines() if line.strip()][
            :50
        ]
        _fact(facts, "document_headings", headings)
    return {"facts": facts, "declared_only": True}


def _collect_declared_facts(value: Any, facts: list[dict[str, Any]], key: str = "") -> None:
    if isinstance(value, dict):
        for child_key, child in value.items():
            if _is_safe_fact_key(str(child_key)):
                _fact(facts, str(child_key), _bounded_value(child))
            else:
                _collect_declared_facts(child, facts, str(child_key))
    elif isinstance(value, list):
        for child in value[:100]:
            if isinstance(child, (dict, list)):
                _collect_declared_facts(child, facts, key)


def _is_safe_fact_key(key: str) -> bool:
    return key.casefold() in _SAFE_FACT_KEYS and not _SENSITIVE_KEYS.search(key)


def _bounded_value(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        value = value if not isinstance(value, str) else value[:300]
        return value
    if isinstance(value, list):
        return [_bounded_value(item) for item in value[:100] if not isinstance(item, dict)]
    return None


def _fact(facts: list[dict[str, Any]], key: str, value: Any) -> None:
    if _is_safe_fact_key(key) or key in {
        "module",
        "imports",
        "functions",
        "classes",
        "cell_count",
        "code_cell_count",
        "headings",
        "document_headings",
        "kernel",
        "dependencies",
        "name",
        "version",
    }:
        facts.append({"key": key, "value": value})


def _stream_sha256(
    path: Path, original_info: os.stat_result, started: float, limits: ScanLimits
) -> str:
    digest = hashlib.sha256()
    try:
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as source:
            opened = os.fstat(source.fileno())
            if (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != (
                original_info.st_dev,
                original_info.st_ino,
                original_info.st_size,
                original_info.st_mtime_ns,
            ) or not stat.S_ISREG(opened.st_mode):
                raise SafeScanError("The selected file changed during scanning.")
            while chunk := source.read(1024 * 1024):
                _check_scan_time(started, limits)
                digest.update(chunk)
    except SafeScanError:
        raise
    except OSError as exc:
        raise SafeScanError("A selected file could not be read safely.") from exc
    return digest.hexdigest()


def _read_bounded(path: Path, original_info: os.stat_result, maximum: int) -> bytes:
    try:
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags)
        with os.fdopen(fd, "rb") as source:
            opened = os.fstat(source.fileno())
            if (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != (
                original_info.st_dev,
                original_info.st_ino,
                original_info.st_size,
                original_info.st_mtime_ns,
            ) or not stat.S_ISREG(opened.st_mode):
                raise SafeScanError("The selected file changed during scanning.")
            data = source.read(maximum + 1)
    except SafeScanError:
        raise
    except OSError as exc:
        raise SafeScanError("A selected file could not be read safely.") from exc
    if len(data) > maximum:
        raise SafeScanError("The selected file exceeds the metadata inspection limit.")
    return data


def _resolved_root(root: Path) -> Path:
    try:
        resolved = root.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise SafeScanError("The approved local root is unavailable.") from exc
    if not resolved.is_dir() or _is_link(root):
        raise SafeScanError("The approved local root is invalid.")
    return resolved


def _reject_link_components(root: Path, candidate: Path) -> None:
    current = root.resolve(strict=True)
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise SafeScanError("The selected local path must stay within the approved root.") from exc
    for part in relative.parts:
        current = current / part
        if current.exists() and _is_link(current):
            raise SafeScanError("Symbolic links and junctions are not permitted in import paths.")


def _is_link(path: Path) -> bool:
    try:
        if path.is_symlink():
            return True
        is_junction = getattr(path, "is_junction", None)
        return bool(is_junction and is_junction())
    except OSError:
        return True


def _safe_size(path: Path) -> int:
    try:
        return path.lstat().st_size
    except OSError:
        return 0


def _check_scan_time(started: float, limits: ScanLimits) -> None:
    if time.monotonic() - started > limits.max_duration_seconds:
        raise SafeScanError("The scan exceeded its configured time limit.")


def _validate_limits(limits: ScanLimits) -> None:
    values = (
        limits.max_depth,
        limits.max_files,
        limits.max_copy_bytes,
        limits.max_total_bytes,
        limits.max_metadata_bytes,
        limits.max_duration_seconds,
        limits.document_timeout_seconds,
        limits.document_memory_mb,
    )
    if any(value <= 0 for value in values):
        raise SafeScanError("The configured scan limits are invalid.")


def _unsafe_windows_component(value: str) -> bool:
    if ":" in value or value.endswith((" ", ".")):
        return True
    device = value.split(".", 1)[0].upper()
    return device in {"CON", "PRN", "AUX", "NUL"} or bool(re.fullmatch(r"(?:COM|LPT)[1-9]", device))
