# API contracts

The API is versioned under `/api/v1`. Course data routes are implemented against
PostgreSQL; AI, artifact, and approval workflows remain future work.

| Endpoint | Status | Meaning |
| --- | --- | --- |
| `GET /api/v1/health` | Implemented | Process liveness; no dependency checks. |
| `GET /api/v1/system/info` | Implemented | Safe version, schema, environment, and capability flags. |
| `GET /api/v1/ready` | Implemented | Bounded `SELECT 1` PostgreSQL readiness probe. |
| `GET /api/v1/docs` and `/api/v1/openapi.json` | Implemented | FastAPI-generated documentation. |
| `POST /api/v1/courses` | Implemented | Create a course and its empty technical-context record. |
| `GET /api/v1/courses` | Implemented | Search, status filter, bounded limit (1–100), offset pagination. |
| `GET /api/v1/courses/stats` | Implemented | Aggregate counts across all stored course hierarchies. |
| `GET/PATCH /api/v1/courses/{course_id}` | Implemented | Read or revision-guarded update. |
| `POST /api/v1/courses/{course_id}/archive` | Implemented | Revision-guarded lifecycle archive; no physical delete. |
| `GET/POST /api/v1/courses/{course_id}/projects` | Implemented | Ordered project list and create; omitted position appends. |
| `GET/PATCH /api/v1/courses/{course_id}/projects/{project_id}` | Implemented | Nested ownership-checked project access and update. |
| `GET/POST /api/v1/courses/{course_id}/projects/{project_id}/tasks` | Implemented | Ordered task list and create; omitted position appends. |
| `GET/PATCH /api/v1/courses/{course_id}/projects/{project_id}/tasks/{task_id}` | Implemented | Nested ownership-checked task access and update. |
| `GET /api/v1/courses/{course_id}/curriculum` | Implemented | Course, ordered projects, ordered tasks in one response. |
| `GET/PATCH /api/v1/courses/{course_id}/technical-context` | Implemented | Persistent course-scoped technologies, datasets, models, hardware, constraints, notes. |

Every response includes `X-Request-ID`. Errors use `{ "error": { "code",
"message", "request_id" } }`; validation details are deliberately not echoed in
CF-001. CORS allows only configured explicit origins, never credentials or wildcard
origins. The browser sends no credentials. CORS is not authentication.

Every create/update request has a dedicated schema. Updates require
`expected_revision`; stale writes return HTTP 409. List responses include `items`,
`total`, `limit`, and `offset`. Search uses `q`; status filtering uses `status`.
The structured error envelope remains `{ "error": { "code", "message",
"request_id" } }`. Validation messages do not echo private input. Database errors
return a redacted 503. CORS permits only the required GET, POST, PATCH, OPTIONS
methods and Accept/Content-Type headers.

Example course creation:

```json
{
  "title_zh": "工业视觉缺陷检测实训",
  "title_en": "Industrial Vision Inspection",
  "total_teaching_hours": 64,
  "practical_teaching_hours": 32,
  "total_teaching_hours_requirement": "minimum",
  "practical_teaching_hours_requirement": "exact"
}
```

Unknown hours remain `null`. Each qualifier is independently one of `exact`,
`minimum`, `proposed`, or `unspecified`. Legacy CF-002 requests with
`teaching_hours_requirement` map that value to both fields. The legacy response alias
remains the shared value only when both qualifiers match; it returns `unspecified`
when they differ. `teaching_hours` remains a compatibility response field mapped to
`total_teaching_hours`.

Course PATCH rejects explicit null for lifecycle status, required list fields, and
hour qualifiers; omit a field to preserve it and send null only to clear an optional
description/title/outline or unknown numeric hours. New task requests cannot provide
work, verification, or approval status; tasks start pending, unverified, and
unrequested. Generic task PATCH can update work status and content but cannot report
verification or approval outcomes.

Project/task updates also carry `expected_revision`. Their official `position` is a
non-negative integer unique within the parent. Omit position when creating to append
after the current last position. Mismatched nested identifiers return 404.

Planned endpoints include artifact registration, approval decisions, evidence
submission, and event streams. They are not routes in this release. Future mutations
must define idempotency where retries could duplicate side effects and preserve
ownership, revision, and stable error semantics. Planned events should include event
ID, schema version, entity ID, revision, actor, occurred-at timestamp, and provenance.

This local release has no user authentication or multi-user authorization. Keep the
API on loopback or behind an authenticated deployment boundary; CORS alone does not
protect course data.

## Offline course ingestion

All ingestion routes are local deterministic operations and remain independent of
Ollama availability. `POST /api/v1/ingestions/text` accepts `{ "text": "..." }` up
to 1,000,000 characters. `POST /api/v1/ingestions/file?filename=...` accepts raw
file bytes up to 5 MiB; supported suffixes are `.txt`, `.md`, `.markdown`, `.json`,
`.docx`, and `.pdf`. Text files must be UTF-8. DOCX paragraphs/tables and selectable
PDF text are extracted locally. Scanned PDFs produce a failed ingestion explaining
that OCR is not available. Legacy `.doc` is unsupported.

- `POST /api/v1/ingestions/text` — create and parse a pasted-text review draft.
- `POST /api/v1/ingestions/file?filename=...` — preserve uploaded bytes locally,
  extract text, and create a review draft.
- `GET /api/v1/ingestions?limit=25&offset=0` — list summaries.
- `GET /api/v1/ingestions/{id}` — get source text, curriculum, warnings, and provenance.
- `GET /api/v1/ingestions/{id}/source` — download original upload bytes.
- `PATCH /api/v1/ingestions/{id}/review` — replace the reviewed curriculum using
  `{ "expected_revision": 1, "curriculum": { ... } }`.
- `POST /api/v1/ingestions/{id}/confirm` — explicitly confirm a saved valid review.
- `POST /api/v1/ingestions/{id}/cancel` — mark a draft cancelled, retaining source.

The record retains SHA-256 of original text bytes or uploaded bytes, source type and
safe original filename, original extracted text, local file reference, parser version,
curriculum JSON, warnings, status, revision, and resulting course ID. Uploaded file
paths are generated from UUIDs under `CF_INGESTION_ROOT`; filenames never select a
storage destination. The dedicated Compose volume is mounted only at this path.
Archives are not unpacked, DOCX expansion and PDF pages are bounded, and documents
are never executed or fetched remotely.

Uploaded-source retrieval recomputes SHA-256 before returning bytes. A mismatch
returns the structured `source_integrity_error` response and logs only the ingestion
identifier; missing or invalid stored references fail safely. Pasted-source retrieval
also verifies the recorded checksum over the original UTF-8 text. The recorded digest
is never rewritten after a mismatch. Source publication uses a temporary file and
atomic replacement; abandoned temporary/orphan files are retained for operator-led
inspection and cleanup rather than automatically deleting confirmed or cancelled
sources.

Document extraction runs in a bounded local child process. `CF_INGESTION_PROCESSING_TIMEOUT_SECONDS`,
`CF_INGESTION_PROCESSING_CONCURRENCY`, and `CF_INGESTION_PROCESSING_MEMORY_MB` configure
the processing timeout, concurrent operations, and worker memory budget. POSIX
workers apply CPU and address-space limits where supported and are terminated on
timeout. Windows enforces timeout and concurrency but does not currently enforce a
hard per-process CPU or memory limit. This worker blocks Python socket APIs; it is
not a kernel sandbox. Extraction failures, timeout, and available resource-limit
failures produce safe local error states.

Text/Markdown parsing recognizes labeled course facts, Chinese/English project and
task headings, numbered Markdown headings/lists, simple extracted tables, and
Chinese/Arabic numbering. JSON accepts the `ParsedCourse` shape with optional
zero-based positions or `{ "schema_version": "1.0", "course": ... }`. The
deterministic parser reports missing titles, duplicate identifiers, orphan headings,
hour inconsistencies, and unrecognized content. Original text and title punctuation
remain unchanged. This is not a general-purpose Chinese semantic parser; inspect the
source and edit the structured draft before confirmation.

Course creation is separate from parsing. Review writes require `expected_revision`;
stale writes return 409. Confirmation locks the ingestion, validates the saved
curriculum, then inserts one course, its ordered projects/tasks, one technical context,
and the resulting course link in a single transaction. Repeating confirmation returns
the existing course. Any failed insert rolls the entire transaction back. Dataset
names are preserved as user-selected labels; no licensing, class mapping, or data
availability is inferred. Original uploads remain stored after cancellation and
confirmation; automatic retention cleanup is not implemented. The initial parsed
curriculum remains immutable, while review changes record source and reviewed values
with the revision. Only references present in the initial parse may remain in review.
Failed, cancelled, and confirmed records cannot be promoted or edited through review;
failed sources require a new ingestion. Confirmation uses the saved current revision.

## Existing-course material imports

CF-004 imports materials into an existing course and never creates another course.
All content handling is local. Directory scans accept only a configured `root_id`
and relative directory; there is no API that browses arbitrary host paths. Configure
approved absolute roots with `CF_IMPORT_ROOTS` as a JSON array in `.env`. An empty
array disables local-directory scans. Browser file/directory selection uploads the
selected file bytes instead of sending its original host path.

| Endpoint | Meaning |
| --- | --- |
| `GET /api/v1/courses/{course_id}/imports/options` | Return configured opaque roots and scan/copy limits. |
| `POST /api/v1/courses/{course_id}/imports` | Create an upload or approved-local-source draft. |
| `GET /api/v1/courses/{course_id}/imports?limit=25&offset=0` | List import drafts and confirmations. |
| `GET /api/v1/courses/{course_id}/imports/{import_id}` | Read inventory, provenance, review, facts, and statuses. |
| `POST /api/v1/courses/{course_id}/imports/{import_id}/files?relative_path=...&expected_revision=1` | Upload one raw file (10 MiB maximum) into private staging. Each successful upload advances the import revision. |
| `POST /api/v1/courses/{course_id}/imports/{import_id}/scan` | Scan staged uploads or the configured relative directory. |
| `PATCH /api/v1/courses/{course_id}/imports/{import_id}/review` | Save human file actions, associations, and fact decisions with both import/context revisions. |
| `POST /api/v1/courses/{course_id}/imports/{import_id}/confirm` | Atomically persist managed copies/references, associations, and accepted context facts. Retries return the confirmed import. |
| `POST /api/v1/courses/{course_id}/imports/{import_id}/cancel` | Cancel a draft and remove staging data where possible. |
| `GET /api/v1/courses/{course_id}/imported-files?limit=50&offset=0` | List confirmed managed or external references. |
| `GET /api/v1/courses/{course_id}/imported-files/{file_id}/content` | Stream file bytes only after SHA-256 verification; response is an attachment. |
| `POST /api/v1/courses/{course_id}/imported-files/{file_id}/verify` | Recheck managed or external source integrity. |
| `GET /api/v1/courses/{course_id}/technical-context/revisions?limit=25&offset=0` | List before/after snapshots and source references for context changes. |

Default scan limits are depth 8, 500 files, 10 MiB per managed copy, 2 GiB total
scan bytes, 1 MiB metadata extraction, and 30 seconds per scan. They are configurable
through `CF_IMPORT_MAX_DEPTH`, `CF_IMPORT_MAX_FILES`, `CF_IMPORT_MAX_FILE_BYTES`,
`CF_IMPORT_MAX_TOTAL_BYTES`, `CF_IMPORT_MAX_METADATA_BYTES`, and
`CF_IMPORT_MAX_SCAN_SECONDS`. Upload requests have a fixed 10 MiB per-file transport
limit. Large external-root model/data files can be referenced without copying after
streamed checksum inventory. Browser-selected uploads above the file limit are not
accepted. Archives are listed as ordinary unsupported files and never expanded.

The scanner reports `inspected`, `metadata_only`, `skipped`, and `rejected` states.
Source code uses bounded Python AST parsing; notebooks expose static metadata only;
requirements, JSON, TOML, and a restricted YAML subset are read without installing
or executing content. DOCX/PDF metadata reuses the bounded CF-003 extraction worker.
Model weights are only classified and checksummed; Python pickle and framework
deserialization are never used. Notebook outputs are not execution evidence.
Secret-like names/content and database dump files are skipped; values are not included
in results or logs. Common generated/dependency directories appear in inventory as
skipped exclusions so the operator can review them.

Review actions are `skip`, `managed`, or `reference`. Managed copies use generated
storage identifiers and atomic, no-overwrite publication. External references are
allowed only under configured roots and persist a root ID plus relative path, never
an unrestricted absolute path. SHA-256 is rechecked before confirmation and access.
Every course/project/task association is checked for ownership. Extracted context
facts are labeled declared-only; no facts are applied until explicitly accepted.
Conflicting facts require explicit resolution and existing values are preserved by
additive updates. Context updates create an immutable before/after revision linked
to source files. Imported materials never update task completion, verification,
evaluation, or approval.
