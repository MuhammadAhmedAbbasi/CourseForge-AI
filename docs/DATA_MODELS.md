# Data models and state mapping

Pydantic contracts in `backend/app/schemas/v1.py` define versioned domain shapes;
HTTP create/update/response contracts are in `backend/app/schemas/api.py`.
SQLAlchemy mappings in `backend/app/models/` implement only the first persistent
slice. Course, project, task, and course technical context each have UUID primary
keys, revisions, and timezone-aware created/updated timestamps. Original Chinese
titles are stored byte-for-byte as entered in `title_zh`; optional English display
text is `title_en` and never replaces them.

| Table | Key relationships and constraints | Contents |
| --- | --- | --- |
| `courses` | UUID PK; indexes on status/update time and Chinese title | Dual titles, description, positioning, objectives, deliverable, original outline, total/practical hours, independent total/practical qualifiers, lifecycle, revision, timestamps. |
| `projects` | FK to course with cascade; unique `(course_id, position)` | Dual titles, description/objectives, position, nullable hours, lifecycle, revision, timestamps. |
| `tasks` | FK to project with cascade; unique `(project_id, position)` | Dual titles, description, position, nullable hours, work/verification/approval statuses, revision, timestamps. Course ownership is derived through the project. |
| `course_technical_contexts` | FK to course with cascade; unique course ID (one-to-one) | JSONB string lists for technologies, datasets, models, hardware, constraints, plus approved notes and revision metadata. |
| `course_ingestions` | Optional FK to resulting course (`SET NULL`), status/created index | Source type/name/SHA-256, exact extracted text, private local blob reference, parser version, reviewed ParsedCourse JSONB, warnings, lifecycle status, revision, and resulting course ID. No binary bytes are stored in PostgreSQL. |
| `course_imports` | FK to course, course/created index | Upload or configured-root source label, lifecycle, revisioned review snapshot, warnings, counts/bytes, and scan/confirmation timestamps. |
| `imported_files` | FKs to import and course; unique `(import_id, relative_path)` | Inventory metadata, SHA-256, category/status, safe extracted metadata, duplicate path, selected action, managed key or configured-root relative reference, and integrity state. No file payloads in PostgreSQL. |
| `imported_file_associations` | FKs to file/course and optional project/task | Human-confirmed course, project, or task associations; service validates every nested owner before persistence. |
| `technical_context_revisions` | FKs to course/import, course/created index | Before/after structured context snapshots and source references for accepted import facts. |

Alembic revision `20261214_0005` adds the CF-004 tables. Imported files are
course-scoped and are not a general artifact registry. Managed copy keys are
generated relative identifiers beneath `CF_ARTIFACT_ROOT/course_imports/managed`;
external references store only a configured root ID and relative path. A later
artifact registry can adopt these keys and hashes without changing course association
IDs. External references are revalidated when accessed and may become missing or
changed; they are not synchronized. Staging files stay in an import-specific private
directory until confirmation or cancellation. Crash orphans require operator
inspection and are not removed automatically.

Extracted technical facts are labeled as declarations, not verified runtime results.
Import confirmation applies only accepted facts and appends them to existing context;
it does not silently replace values such as `FabriD`. Conflicts require explicit
review and the immutable context revision records the source file and origin.
Importing evidence never changes task work, verification, evaluation, or approval
status.

`course_ingestions` is introduced in Alembic revision `20261213_0003`. Drafts are
separate from courses. The local ingestion volume holds original uploaded bytes under
generated UUID paths; database records own those references. Cancelling retains
source bytes and provenance. Automatic retention cleanup is not implemented.
Confirmation inserts the course, projects/tasks, technical context, and ingestion link
within one transaction. Confirm retries return the existing course instead of making
a duplicate. Pasted text has no file reference; its exact submitted Unicode string is
retained in `source_text`.

The JSONB curriculum preserves parser-only fields that have no course columns yet,
including original numbering, source references, task requirements, industry
relevance, target roles, methodology, supporting deliverables, proposed allocations,
and unrecognized source content. Confirmation maps course/project/task fields to the
relational model; additional reviewed fields stay in the ingestion record. Proposed
allocations remain explicitly separate and are not copied to official course hours
or project/task hour columns.

Project/task positions are zero-based and ordered explicitly. The service appends
when position is omitted. PostgreSQL uniqueness constraints serialize duplicate
positions even when requests race. Nullable `NUMERIC(8,2)` values preserve unknown
hours as `NULL`; the qualifier distinguishes exact, minimum, proposed, and unspecified
requirements independently for total and practical hours. Migration 0002 copies the
legacy shared value to both qualifiers. During the compatibility window, new clients
send independent values; if they differ, the legacy response alias is `unspecified`.
Downgrade 0002 preserves the total qualifier and loses any distinct practical value.
Only when both requirements are `exact` do we enforce practical hours ≤ total hours;
valid combinations such as total minimum plus practical exact may express differing
thresholds. No binary artifacts, dataset registry, or model registry is stored.

Services own transaction boundaries and lock the course/project/task rows they edit.
Updates require `expected_revision`, increment the revision, and update timestamps;
stale clients receive 409. Nested resources are always queried with their parent
IDs, so a mismatched course/project/task path returns 404. Course archive is a
status transition; the API has no destructive delete route. FK cascade is reserved
for deliberate relational cleanup in controlled maintenance. Mutation lock order is
course, then project, then task or context. Ordinary reads do not acquire row locks.

New task APIs expose work status and descriptive metadata only. Task verification
always starts `not_verified` and approval starts `not_requested`; clients cannot
write outcome statuses through generic task APIs. A future evidence/approval service
must define reopening completed work, invalidating evidence after relevant revisions,
and requesting renewed approval after scope or artifact changes.

`CourseTechnicalContext` is persistent course-level planning data, not a dataset or
model registry. Its approved-notes field records operator-provided notes; CF-002
does not implement approval actors, workflow, or an audit trail.

The remaining contracts map to future entities/states only:

| Contract | Future relational entity | LangGraph state contribution |
| --- | --- | --- |
| Agent | agents | configured capability declaration (not permissions) |
| AgentAssignment | agent_assignments | work claim, status, approval link |
| Artifact / ArtifactReference | artifacts / artifact_versions | small immutable references only |
| TechnicalContext | task/course context extension | bounded technologies and constraints |
| PolicyReference | policy_references | required policy/version/source refs |
| ExecutionEvidence | execution_evidence | verification outcome and output refs |
| EvaluationResult | evaluation_results | rubric, evidence, score and status |
| ApprovalRequest | approval_requests | human gate and decision provenance |

Future artifact bytes remain in a separately owned filesystem or
future object store; state carries storage keys, hashes, media types, sizes, and
version references. Teaching hours are nullable decimals, so an unknown value is
never turned into zero. Position is explicit and zero-based. Verification and
approval statuses are separate so a checked artifact is not implicitly approved.
