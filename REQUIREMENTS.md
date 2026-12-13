# CF-001 and CF-002 acceptance baseline

Source: user-supplied development task CF-001, 2026-12-13.

CF-002 adds the persistent course-management acceptance criteria in the supplied
CF-002 task. See `DEVELOPMENT_STATUS.md` and the CF-002 documentation for current
implementation and verification truth.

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

## Working plan

Inspect ? implement contracts and architecture ? add persistence/API/UI ? verify on
disposable PostgreSQL ? review documentation and outcomes. Future work is in
docs/IMPLEMENTATION_PLAN.md. Stop after CF-002.
