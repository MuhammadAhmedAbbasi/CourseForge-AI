"""Isolated child entry point for local document extraction."""

from __future__ import annotations

import json
import os
import socket
import sys


def _deny_network(*args, **kwargs):
    raise OSError("Network access is disabled in the document extraction worker")


# Prevent accidental network-capable parser behavior before importing document libraries.
socket.socket = _deny_network  # type: ignore[assignment]
socket.create_connection = _deny_network  # type: ignore[assignment]

if os.name == "posix":
    import resource

    memory_bytes = int(os.environ["CF_INGESTION_MEMORY_MB"]) * 1024 * 1024
    cpu_seconds = int(os.environ["CF_INGESTION_CPU_SECONDS"])
    resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))

from app.ingestion.extractors import SourceExtractionError, extract_source  # noqa: E402
from app.schemas.ingestion import IngestionSourceType  # noqa: E402


def main() -> int:
    try:
        source_type = IngestionSourceType(sys.argv[1])
        payload = sys.stdin.buffer.read(5 * 1024 * 1024 + 1)
        result = extract_source(source_type, payload)
        sys.stdout.write(json.dumps({"text": result.text}, ensure_ascii=True))
        return 0
    except SourceExtractionError as exc:
        sys.stdout.write(
            json.dumps({"error": {"code": exc.code, "message": exc.message}}, ensure_ascii=True)
        )
        return 0
    except BaseException:
        sys.stdout.write(
            json.dumps(
                {
                    "error": {
                        "code": "extraction_worker_failed",
                        "message": "The local document processor failed safely.",
                    }
                }
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
