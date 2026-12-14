# CF-001 and CF-002 acceptance baseline

Source: user-supplied development task CF-001, 2026-12-13.

CF-002 adds the persistent course-management acceptance criteria in the supplied
CF-002 task. See `DEVELOPMENT_STATUS.md` and the CF-002 documentation for current
implementation and verification truth.

CF-002-R1 adds mandatory offline-use, task-integrity, archival, migration, and
independent hour-qualifier requirements. `docs/OFFLINE_ARCHITECTURE.md` is the
authoritative enduring offline architecture constraint for all future work.
CF-003 adds persistent deterministic source ingestion, local text extraction,
human review, and atomic idempotent course confirmation. It does not add model calls.

## Acceptance checklist

1. Maintainable monorepo separating backend, frontend, future workers, configuration,
   templates, knowledge sources, and user workspaces.
2. Python 3.11+ FastAPI starts and exposes real `/api/v1/health` and
   `/api/v1/system/info`, explicit CORS, safe errors, JSON logs, and OpenAPI.
3. React/TypeScript/Vite/Tailwind shell builds and calls the real health endpoint,
   with observable loading, success, failure, and retry states; no invented statistics.
4. Versioned Pydantic Course, Project, Task, Agent, AgentAssignment, Artifact,
   TechnicalContext, PolicyReference, ExecutionEvidence, EvaluationResult, and
   ApprovalRequest contracts validate representative and invalid inputs.
5. Exact original Chinese titles, separate optional English titles, stable UUIDs,
   explicit ordering and lifecycle/verification/approval statuses, nullable teaching
   hours, and versioned artifact references. No binary payloads in state.
6. SQLAlchemy/PostgreSQL/Alembic wiring, Compose for current services, environment
   examples, locked dependencies, startup scripts, and no committed secrets.
7. Architecture, API, entity/state mapping, decisions, and independently testable
   future milestones documented. Status distinguishes implemented from verified.
8. Execute backend import/API/schema/Unicode/hours/invalid-input tests, frontend
   TypeScript build, and real frontend/API connectivity where tools permit.

## CF-001 boundaries

Do not implement ingestion, LangGraph agents, Redis jobs, generated-code execution,
model calls, Word generation, or advanced dashboards.
Do not install system software, alter existing course rules, share private course
data, give agents host/Docker access, or publish Git changes without authorization.

## CF-002 acceptance checklist

1. Persist courses, projects, tasks, and one course-scoped technical context per
   course in PostgreSQL; do not create unrelated future entity tables.
2. Preserve Chinese titles exactly, nullable total/practical hours, and explicit
   exact/minimum/proposed/unspecified qualifiers; retain the CF-001 course-hours
   alias compatibly.
3. Enforce UUID/FK/status/revision/timestamp constraints and unique ordered sibling
   positions. Nested course/project/task identifiers must be checked together.
4. Use an Alembic migration with complete ORM metadata; verify empty-database
   upgrade, disposable downgrade/re-upgrade, schema consistency, and no startup
   `create_all()`.
5. Keep repository/service/API boundaries, explicit transactions, rollback,
   optimistic revision conflicts, lifecycle transitions, archive semantics, and
   deterministic curriculum ordering.
6. Implement the documented course/project/task/context routes, bounded search and
   pagination, aggregate stats, process health, and independent PostgreSQL readiness.
7. Extend the existing React app with backend-derived totals, course CRUD/archive,
   curriculum navigation, technical context editing, and accessible loading/empty/
   error/conflict states.
8. Keep Compose access loopback-only; document that authentication and multi-user
   authorization are not implemented and that CORS is not authentication.
9. Verify against actual PostgreSQL with synthetic data, including Unicode,
   persistence across restart, ordering, duplicate positions, foreign keys,
   ownership mismatches, rollback, revision conflicts, and archival.
10. Document future corrections for pre-artifact approvals, 0–100 score semantics,
    detailed verification states, and artifact-policy provenance without implementing
    those workflows yet.

## CF-002 scope boundary

Do not implement LangGraph agents, model providers, automatic outline parsing,
repository imports, RAG/vector storage, Word generation, artifact registries, or
generated-code/Docker execution. Do not seed demonstration data into a normal user
database or expose services to a LAN/public network.

## CF-002-R1 acceptance checklist

1. Document the two-workstation local Ollama topology, private-LAN trust boundary,
   configurable endpoints/models, independent concurrency and availability policy,
   local embeddings, no-cloud-fallback rule, and offline dependency/image provisioning.
2. New tasks can only be created pending, not verified, and not requested; general
   task endpoints cannot set verification or approval outcomes.
3. Archived courses remain readable, while project/task creation and project/task/
   technical-context mutation are rejected.
4. Total/practical teaching hours have independent exact/minimum/proposed/unspecified
   qualifiers. Unknown hours remain null; existing shared qualifier values migrate
   to both fields. Do not rewrite migration 0001.
5. PATCH schemas reject null for non-nullable database fields and preserve omitted
   optional fields. Exact/exact hour consistency is checked without rejecting valid
   differing minimum/exact requirements.
6. Keep row locks in Course → Project → Task/Context order; do not lock read-only
   queries. Preserve partial technical-context values and transactional rollback.
7. Verify the exact official demonstration title with hyphen and the four original
   task titles, null project/task hours, minimum total 64, minimum practical 32, and
   FabriD text only. Never download FabriD or seed ordinary user databases.
8. Add and run backend/frontend tests, PostgreSQL migration upgrade/downgrade tests,
   frontend build, and actual normal-use offline verification where possible. Report
   Docker/browser blockers truthfully.

## CF-002-R1 boundaries

Do not install Ollama, download models, implement Ollama integration/gateway,
inference scheduling, RAG, course ingestion, artifact registry, generated-code
execution, or model/container execution management.

## CF-003 acceptance checklist

1. Accept pasted text and TXT, Markdown, structured JSON, DOCX, and text-PDF locally;
   bound source bytes, extracted characters, DOCX expansion, PDF page count, and JSON
   shape. Scanned PDFs remain an OCR limitation; legacy DOC files are unsupported.
2. Preserve exact source text, original uploaded bytes, SHA-256, safe filename, parser
   version, source references, warnings, reviewed curriculum, status, and revisions.
3. Parse project/task headings deterministically in source order. Preserve Chinese
   punctuation and mixed Latin text, report ambiguity/duplicates/unknown content,
   and never fabricate titles, hours, or dataset policy.
4. Keep official total/practical hour requirements independent from separately
   proposed allocations. Never distribute course hours automatically.
5. Save ingestion drafts separately from course creation. Revision-guard edits;
   confirmation creates course, projects, tasks, technical context, and ingestion
   course link in one transaction and safely returns an existing course on retries.
6. Use only local filesystem bytes and local PostgreSQL metadata. No network parsers,
   OCR service, LLM inference, cloud fallback, or ordinary-user database seeding.
7. Verify source parsing, file security, real PostgreSQL persistence/rollback,
   migration upgrade/downgrade, demo fixture 7/22 ordering, API review journey, and
   frontend test/build. Record offline network isolation and browser limitations.

## CF-003 boundaries

Do not implement Ollama integration/gateway, LLM parsing, LangGraph, agents, course
repository imports, artifact registry, RAG, Word generation, dependency graphs,
generated code execution, Docker task execution, or autonomous scheduling.

## CF-003-R1 corrections

1. Persist titles exactly as reviewed, including leading/trailing meaningful
   whitespace, full-width punctuation, and mixed-language characters. JSON titles
   remain byte-for-character equivalent at the decoded Unicode string level.
2. Keep original parsed curriculum immutable and record field-level source-to-review
   corrections. Review APIs cannot fabricate source references.
3. Run uploaded document extraction in bounded child processes with a configurable
   wall timeout, bounded concurrency, POSIX CPU/address-space limits where available,
   socket APIs disabled, and safe timeout/worker-failure outcomes. Document operating-
   system resource isolation limits accurately.
4. Move synchronous ingestion extraction, parsing, and DB service work off the async
   event loop. Each worker operation owns and closes its own SQLAlchemy session.
5. Verify SHA-256 before returning uploaded bytes or pasted text. Integrity mismatch
   returns a safe error and leaves the original recorded digest unchanged.
6. Clean incomplete temporary files and roll back a published file if storage
   publication fails. DB failures remove the just-created upload where possible.
   Confirmed/cancelled source files remain untouched; orphan cleanup is report-only.
7. Failed extraction drafts cannot be promoted to successful reviews. Use a new source
   draft for recovery. Confirmed review state is immutable and confirmation retries
   remain safe under concurrent requests.
8. Draft review can add/remove/reorder projects and tasks and move tasks between
   projects; recalculate zero-based positions, ask before removing a nonempty project,
   and warn before discarding unsaved edits. Existing courses remain untouched.

## Working plan

Inspect ? implement contracts and architecture ? add persistence/API/UI ? verify on
disposable PostgreSQL ? review documentation and outcomes. Future work is in
docs/IMPLEMENTATION_PLAN.md.

## CF-004 acceptance checklist

1. Import into an existing course through multi-file uploads, browser directory
   selection, or an operator-configured local root. Frontend requests contain only
   configured root IDs and safe relative paths; there is no filesystem browse API.
2. Inventory paths, names, sizes, timestamps, streaming checksums, deterministic
   categories, media types, duplicate content, warnings, and inspection status.
   Bound depth, file count, per-file copy size, total bytes, metadata bytes, scan
   duration, and concurrent scans.
3. Extract only bounded local static metadata. Never execute Python or notebook
   content, install dependencies, deserialize model files, run inference, fetch
   remote content, or unpack archives. Treat notebook outputs as unverified.
4. Reject traversal, symlinks/junctions, Windows device/alternate-stream paths, and
   sensitive filenames/content. Never return or log secret values.
5. Persist course-scoped import records and file metadata with managed or explicitly
   configured external references. Managed copies use generated names, atomic
   publication, hashes, no overwrite, rollback cleanup, and integrity checks.
6. Require saved human review for file actions, course/project/task associations,
   and technical facts. Validate ownership and source provenance; conflicts require
   explicit resolution and preserve existing facts by additive updates.
7. Revision technical-context updates with before/after snapshots and source file
   references. Importing evidence must not modify task work/verification/approval
   status.
8. Confirm atomically and idempotently. Provide bounded list APIs, structured errors,
   restart persistence, safe cancellation, and visible imported-file readiness states.
9. Preserve fully offline operation and test metadata extraction with networking
   disabled plus actual PostgreSQL migrations/API flows and frontend interactions.

## CF-004 scope boundaries

Do not implement model inference, Ollama, LLM extraction, RAG, artifact registry,
remote repository cloning, data/model downloads, arbitrary archives, code/notebook
execution, Docker execution, task verification, approval, or evaluation.
