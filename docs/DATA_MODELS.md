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
| `courses` | UUID PK; indexes on status/update time and Chinese title | Dual titles, description, positioning, objectives, deliverable, original outline, total/practical hours, qualifier, lifecycle, revision, timestamps. |
| `projects` | FK to course with cascade; unique `(course_id, position)` | Dual titles, description/objectives, position, nullable hours, lifecycle, revision, timestamps. |
| `tasks` | FK to project with cascade; unique `(project_id, position)` | Dual titles, description, position, nullable hours, work/verification/approval statuses, revision, timestamps. Course ownership is derived through the project. |
| `course_technical_contexts` | FK to course with cascade; unique course ID (one-to-one) | JSONB string lists for technologies, datasets, models, hardware, constraints, plus approved notes and revision metadata. |

Project/task positions are zero-based and ordered explicitly. The service appends
when position is omitted. PostgreSQL uniqueness constraints serialize duplicate
positions even when requests race. Nullable `NUMERIC(8,2)` values preserve unknown
hours as `NULL`; the qualifier distinguishes exact, minimum, proposed, and unspecified
requirements. No binary artifacts, dataset registry, or model registry is stored.

Services own transaction boundaries and lock the course/project/task rows they edit.
Updates require `expected_revision`, increment the revision, and update timestamps;
stale clients receive 409. Nested resources are always queried with their parent
IDs, so a mismatched course/project/task path returns 404. Course archive is a
status transition; the API has no destructive delete route. FK cascade is reserved
for deliberate relational cleanup in controlled maintenance.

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
