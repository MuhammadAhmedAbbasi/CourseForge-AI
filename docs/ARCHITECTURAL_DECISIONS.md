# Architectural decisions

## ADR-001: local-first control plane

**Decision:** Keep the browser, API, PostgreSQL metadata, and artifact storage
locally deployable with environment-based configuration.

**Rationale:** Course sources and generated artifacts are private by default;
local operation limits data movement and keeps development reproducible. External
model providers require a later explicit policy decision.

**Consequence:** Operators own local PostgreSQL and artifact backups. Normal use must
work with no internet. Private-LAN Ollama endpoints require explicit configuration;
no cloud inference fallback is allowed. See ADR-009.

## ADR-002: versioned contracts with a bounded first persistence slice

**Decision:** Keep versioned Pydantic contracts separate from ORM entities and
implement only Course, Project, Task, and course technical context in CF-002.

**Rationale:** The API, persistence, and graph state need a shared boundary while
remaining independently evolvable. Contracts make Unicode preservation, ordering,
nullable hours, provenance, and human gates testable now.

**Consequence:** Remaining agents, artifacts, evaluations, and approvals stay
contracts only. Future migrations must map and review them independently.

## ADR-003: process health is separate from readiness

**Decision:** `/health` reports only that the API process can serve requests.

**Rationale:** A dependency probe would make local development require PostgreSQL
and would falsely imply orchestration/execution readiness. Capability flags make
the current boundary inspectable without leaking connection details.

**Consequence:** `/api/v1/ready` now probes PostgreSQL with a bounded connection
timeout and reports 503 safely. Model and orchestration readiness remain separate.

## ADR-004: isolated execution is a trust boundary

**Decision:** Generated course code will run only in future bounded workers.

**Rationale:** Course content and agent output are untrusted; host execution and
Docker access would create unacceptable blast radius.

**Consequence:** Worker manifests, output paths, resource limits, and evidence
contracts must be designed before autonomous execution is enabled.

## ADR-005: ordered relational curriculum and revision guarded writes

**Decision:** Store projects and tasks as relational children, enforce unique
positions at the database boundary, archive courses instead of exposing deletion,
and require expected revisions for updates.

**Rationale:** Course outlines are authoritative ordered structures. PostgreSQL
constraints and row locks protect them from duplicate positions and conflicting
edits; revision tokens make stale-browser conflicts visible.

**Consequence:** Position swaps need a dedicated reorder operation in a future task.
Course, project, task, and context updates are transactional. The initial schema is
intentionally limited to four tables.

## ADR-006: nullable qualified hours and CF-001 wire compatibility

**Decision:** Use nullable decimal total/practical hours plus an explicit
`exact|minimum|proposed|unspecified` qualifier. Retain `teaching_hours` as a legacy
course input/response alias while new clients use `total_teaching_hours`.

**Rationale:** A number without its qualifier changes meaning; null must continue to
mean unknown. CF-001 already exposed `teaching_hours`, so an alias avoids silently
breaking that contract.

**Consequence:** Responses may contain both fields. Once old clients are retired, a
separately versioned contract can remove the alias.

## ADR-007: local single-operator trust boundary

**Decision:** Bind container host ports to loopback and document that CF-002 has no
authentication or multi-user authorization.

**Rationale:** Persistent course outlines and technical notes are private; CORS
restricts browsers but does not authenticate API calls.

**Consequence:** Do not expose this release to a LAN or public network. Add an
authenticated boundary before expanding access beyond the local operator.

## ADR-008: future approval and evaluation contract corrections

**Decision:** Keep approval/evaluation workflows out of CF-002 and record required
contract changes for their later milestones.

**Rationale:** Roadmap/task-scope approvals can precede artifact creation; requiring
an artifact now would block legitimate approval gates. Evaluation scores need an
unambiguous 0–100 scale. Artifact policy provenance and detailed verification states
need explicit ownership and evidence contracts.

**Consequence:** CF-001's artifact-only `ApprovalRequest` and normalized 0–1 score
must be revised in the future approval/evaluation task, with migration compatibility
and tests. CF-002 does not claim these workflows are implemented.

## ADR-009: mandatory fully offline normal operation

**Decision:** CourseForge AI must support normal application use without internet
access. All future inference uses configurable local or explicitly approved private-
LAN Ollama endpoints. Cloud LLMs, external embeddings/vector stores, cloud databases,
analytics, telemetry, automatic external research, and cloud fallback are prohibited.

**Rationale:** Company course materials must remain within the operator-controlled
machines and explicitly approved private network. Internet availability must not be
a runtime dependency.

**Consequence:** Dependencies, Docker images, and model files are acquired and
verified in a separate operator-authorized provisioning step. Release bundles need
version/hash manifests and an offline install/run procedure. See
`docs/OFFLINE_ARCHITECTURE.md`.

## ADR-010: task outcome claims require dedicated evidence workflows

**Decision:** Generic task create/update endpoints own task content and work status
only. New tasks always start pending, not verified, and not requested. Until
dedicated evidence and approval services exist, clients cannot create or change
verification or approval outcomes.

**Rationale:** A general metadata write is not evidence that execution passed or a
human approved scope/artifacts. Unsupported success states undermine review.

**Consequence:** Dedicated future services must bind transitions to evidence and
actors, support pre-artifact roadmap/task-scope approvals, invalidate verification
after relevant revisions, and define how completed work is safely reopened.

## ADR-011: independent total/practical hour qualifiers

**Decision:** Store separate exact/minimum/proposed/unspecified qualifiers for total
and practical hours. Migration 0002 copies the legacy shared qualifier to both fields.

**Rationale:** Official requirements can differ; a shared qualifier loses meaning.
For exact/exact totals only, practical hours cannot exceed total hours. Minimum/exact
and other mixed qualifiers are not rejected solely because the stated thresholds
differ.

**Consequence:** The legacy shared field remains a compatibility alias for writes and
responses; when independent values differ, its response value is `unspecified`.
Downgrade to migration 0001 keeps the total qualifier and necessarily loses a
distinct practical qualifier.

## ADR-012: deterministic offline course ingestion drafts

**Decision:** Extract supported source formats locally, store immutable source
provenance and a versioned parsed curriculum draft, and require a revision-guarded
human review before atomic relational course creation.

**Rationale:** Course source material must remain local, parser uncertainty must be
visible, and course creation must not be coupled to a parsing request or model service.

**Consequence:** Migration 0003 adds the ingestion table; a dedicated local volume
stores original upload bytes. DOCX expansion, PDF pages, request bytes, and extracted
text are bounded. OCR, semantic LLM parsing, retention cleanup, and an artifact
registry remain future work. Confirmation is idempotent and transactionally creates
the relational curriculum and initial technical context.

## ADR-013: bounded local extraction and immutable review provenance

**Decision:** Run untrusted document extraction in a bounded local subprocess, keep
database sessions owned by their worker threads, verify original source checksums on
retrieval, and retain immutable parsed curriculum alongside revisioned review
changes.

**Rationale:** Request-size and format limits alone do not bound parsing time or
resource use, while editable review data must remain distinguishable from source-
derived values. Extraction and synchronous database work must not block the API event
loop.

**Consequence:** Processing timeout and concurrency are configurable. POSIX workers
also receive CPU and address-space limits; Windows currently provides timeout and
concurrency bounds without hard per-process CPU/memory enforcement. Python socket APIs
are blocked, but the worker is not a kernel sandbox. Timed-out workers are terminated.
Source integrity failures do not replace the recorded digest. Temporary/orphan files
are left for explicit operator inspection; confirmed and cancelled sources are not
automatically removed. See the API and offline architecture contracts.

## ADR-014: bounded offline inventory for existing-course continuity

**Decision:** Add a course-scoped import subsystem that scans only browser-uploaded
bytes or relative paths beneath explicitly configured local roots. Persist inventory
metadata and human-reviewed associations/context revisions separately from execution
evidence and the future artifact registry.

**Rationale:** Existing material can guide future course development, but scanning
must not execute untrusted files, grant arbitrary host filesystem access, overwrite
existing technical decisions, or imply that prior tasks were verified.

**Consequence:** Static extraction uses deterministic parsers, strict file/path/time
limits, secret exclusions, generated managed storage keys, and SHA-256 verification.
Large approved local files may remain external references and are checked again when
accessed. Confirmation is revision-guarded, ownership-checked, idempotent, and
transactional across associations, managed files, and accepted additive context
facts. Imported materials remain unverified evidence. Future artifact-registry work
can adopt the managed keys and hashes without enabling model or code execution.
