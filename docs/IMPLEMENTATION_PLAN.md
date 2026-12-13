# Implementation plan after CF-001

Each milestone should be independently reviewed and tested.

1. **Domain persistence** — map the v1 contracts to SQLAlchemy entities, add an
   Alembic migration and repository/service layer, and test ordering, revisions,
   ownership, and rollback against PostgreSQL.
2. **Course/project/task API** — add authenticated or local-operator scoped CRUD,
   cursor pagination, idempotent mutations, and contract-compatible error codes.
3. **Artifact registry** — implement safe per-workspace storage, hash/size checks,
   immutable versions, path/symlink defenses, and provenance APIs.
4. **Policy and approval gates** — store policy references, approval transitions,
   audit events, and explicit human decision requirements.
5. **Provider abstraction** — add a local model adapter interface, bounded calls,
   redaction policy, timeout/retry metrics, and offline contract tests.
6. **LangGraph orchestration** — introduce graph state from versioned references,
   resumability, bounded retries, cancellation, and event observability.
7. **Isolated execution worker** — choose and threat-model the sandbox, enforce
   resource/network/filesystem limits, and return evidence without host execution.
8. **Course authoring UX** — build import/review workflows with empty, loading,
   error, approval, and responsive states, then browser-test critical journeys.

No milestone should silently enable autonomous execution, external data transfer,
or a new infrastructure service without a reviewed decision and acceptance tests.
