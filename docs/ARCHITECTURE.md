# CourseForge AI architecture

CF-002 turns the CF-001 local-first control plane into a persistent course manager;
CF-003 adds the offline ingestion and review workflow.
The React/Vite frontend is the single local operator surface and calls the versioned
FastAPI backend. API handlers validate request contracts and delegate to transactional
services; repositories own SQLAlchemy queries. PostgreSQL is authoritative for
course, project, task, and course technical-context metadata. Alembic owns schema
evolution; application startup never calls `create_all()`.

The future orchestration layer will run behind backend service boundaries and obey
the mandatory offline architecture in [OFFLINE_ARCHITECTURE.md](OFFLINE_ARCHITECTURE.md).
All inference is through configurable Ollama endpoints on the primary host or an
explicitly approved private-LAN workstation. There are no cloud model adapters,
external embeddings, telemetry exporters, or cloud fallback. Endpoint failure is a
visible local failure unless routing to another approved local endpoint was explicitly
configured.

Approved work will be handed to isolated execution workers with immutable artifact
references and bounded resources. Workers return evidence references and never have
the host repository, Docker socket, broad filesystem, or unrestricted network. The
local filesystem stores artifact bytes; PostgreSQL stores metadata, provenance,
statuses, and references rather than binary data. Redis is a future queue/cache,
omitted until a measured background-work requirement exists.

Course, project, task, and context updates use row locks plus caller-supplied expected
revisions. A transaction commits one service operation; failed uniqueness or
validation checks roll back. Project and task positions are unique within their
parent and curriculum reads sort by position then identifier. Nested routes resolve
each parent before looking up the child, so a course ID cannot be paired with a
different course's project or task. Courses are archived rather than deleted.

The current local deployment is intended for one operator on the same machine. The
Compose frontend and API ports bind to loopback. CORS restricts browser origins but
does not authenticate API callers. Do not bind the API or reverse proxy to a LAN or
public interface until authentication and authorization are implemented.

Course ingestion is a local deterministic pipeline. Source bytes are bounded and
stored in a dedicated ingestion volume. Untrusted DOCX/PDF/TXT/Markdown/JSON bytes
are read by a local subprocess with configurable wall timeout, bounded concurrency,
and POSIX CPU/address-space limits where the host supports them. Python socket APIs
are disabled before parser libraries load. FastAPI awaits DB/parsing operations in a
bounded worker thread, and each operation creates and closes its own SQLAlchemy
session in that thread. A versioned parser produces a human-editable JSONB draft.
Confirmation uses one
PostgreSQL transaction for the course, ordered projects/tasks, initial technical
context, and resulting course reference. There is no LLM, OCR, or external parser
dependency in this milestone. Original bytes remain owned by the ingestion record's
local storage lifecycle; cancelling does not delete them, and no retention sweeper
currently removes them automatically.

The platform boundary is explicit: Windows cannot enforce the configured POSIX
resource limits through this worker; it still has timeout-based process termination
and bounded concurrency. Python-level socket blocking is not a kernel network
namespace or general sandbox. Parser libraries are trusted pinned dependencies and
document content is never executed. After an unexpected crash, operators can compare
UUID-named files in the ingestion volume with database `source_file_reference` values
and produce an orphan report. No automatic or destructive orphan cleanup runs.

CF-004 adds a separate existing-material inventory pipeline scoped to a selected
course. The scanner accepts bounded upload staging or a relative directory beneath
operator-configured `CF_IMPORT_ROOTS`; the browser never supplies a host absolute path
and the API has no general filesystem browse route. It inventories files by streaming
checksum and deterministic classification, then extracts safe static metadata.
Imported source code and notebook cells are never executed, model weights are never
deserialized, dependencies are never installed, and archives are not unpacked. Scans
run in bounded FastAPI worker threads with bounded scan and document-extraction
concurrency.

Import confirmation locks the course context and import, checks both saved revisions,
promotes approved managed files atomically, verifies managed/reference hashes, saves
validated course/project/task associations, and appends accepted technical facts in
one PostgreSQL transaction. Managed paths use generated identifiers. External
references carry only configured root IDs and relative paths and may later report
missing or changed source. The import tables are a bounded continuity layer, not a
general artifact registry.

```mermaid
flowchart LR
  UI[React frontend] -->|HTTP /api/v1 loopback| API[FastAPI control plane]
  API --> DB[(PostgreSQL metadata)]
  API --> FS[(Local artifact storage)]
  API -. future .-> LG[LangGraph orchestrator]
  LG -. local provider adapter .-> LM[Local model provider]
  LG -. approved manifest .-> EW[Isolated execution worker]
  EW -->|evidence refs| API
```

Trust boundaries are explicit: browser input is untrusted; contract validation and
authorization happen in the backend; worker manifests are narrower than agent
capabilities; artifact paths are relative references, never arbitrary host paths.
`/api/v1/health` is process liveness only. `/api/v1/ready` probes PostgreSQL
separately. Neither endpoint claims that model providers, orchestration, or execution
are ready.
