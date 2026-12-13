# Development status — CF-002

**As of:** 2026-12-13 (Asia/Shanghai)  
**State:** CF-002 implementation and PostgreSQL integration verification complete; independent review recommended.

## Implemented

- PostgreSQL ORM models for `courses`, `projects`, `tasks`, and
  `course_technical_contexts`; UUID primary keys, foreign keys, status checks,
  timestamp/revision metadata, indexes, one-context-per-course, and unique sibling
  positions.
- Alembic revision `20261213_0001` imports model metadata and creates/drops all four
  tables. Application startup does not auto-create schema.
- Separate repository/service/API layers with explicit service transactions,
  PostgreSQL row locks, optimistic revision checks, lifecycle/work transitions,
  deterministic ordering, archive semantics, nested ownership checks, and redacted
  errors.
- Persistent course descriptions, positioning, objectives, deliverable, original
  outline, total/practical hours, and exact/minimum/proposed/unspecified qualifier.
  The legacy `teaching_hours` course field remains as a wire-compatibility alias.
- Course CRUD/archive, project/task create/read/update, ordered curriculum, technical
  context, paginated/searchable/status-filtered course listing, aggregate statistics,
  process health, and database readiness endpoints.
- React course overview and aggregate stats, paginated/searchable/filtered course
  library, course creation, curriculum navigation/editing, project/task creation,
  revision conflict messages, archival confirmation, and editable technical context.
- Local-only Compose port bindings, single-operator security documentation, and
  explicit non-goals for authentication, agents, registries, and execution.

## Verification actually run

- PostgreSQL 17 container started under isolated Compose project
  `courseforge-cf002`; backend container reached healthy state.
- Created a separate empty `courseforge_test` database. Alembic `upgrade head`,
  `downgrade base`, and `upgrade head` succeeded on that disposable database.
  Inspected the version row, four tables, foreign keys, unique constraints, and
  status checks. Alembic `check` reported no model/schema differences. `GET
  /api/v1/ready` returned PostgreSQL readiness.
- Ran the complete suite from an ephemeral test image attached to the Compose
  database network, with `CF_TEST_DATABASE_URL` targeting only `courseforge_test`:
  **78 passed**, including actual PostgreSQL CRUD, Unicode round-trip, null hours,
  ordering, duplicate positions, foreign keys, cross-course mismatches, stale
  revisions, technical context, archival, readiness, and data reads through a new
  application instance.
- Host unit/API/schema suite: **75 passed, 3 PostgreSQL integration tests skipped**
  because the host cannot reach the Docker-published database port; the same full
  suite passed inside Docker against PostgreSQL.
- Frontend Vitest: **7 passed**. `npm run build` passed TypeScript and Vite. Prettier
  check passed.
- Ruff lint/format passed; `pip check` passed.
- Compose configuration validation passed. Backend and PostgreSQL runtime started.
- Created a synthetic course through the live Uvicorn container, restarted that
  backend container, and retrieved the same Chinese title and teaching-hour value
  afterward. A local Vite server on `127.0.0.1:5174` served the frontend shell; the
  API accepted its CORS preflight and `/ready` was healthy. The browser-based UI
  fetch itself was not exercised because browser tooling was unavailable.
- Docker frontend image build was blocked while fetching Docker Hub authorization
  tokens for `node:24-alpine` and `nginx:1.28-alpine`. Frontend-to-Compose-browser
  verification therefore remains pending.
- Browser connector was unavailable (no browser access host). No visual browser QA
  is claimed. A pre-existing process also owned port 5173 earlier in the task; it was
  left untouched.
- The CF-002 integration demonstration used synthetic data; no external dataset was
  downloaded. `COURSE_DEVELOPMENT_RULES.md` remains absent; none was invented.

## Known limits

- This is a local single-operator release; authentication and multi-user authorization
  are not implemented. Keep services bound to loopback.
- Technical-context notes have no approval actor/workflow/audit trail yet.
- Course/project/task evaluation and approval systems, artifacts, model integrations,
  orchestration, import, and execution are not implemented.
- PostgreSQL integration verification passed inside Docker. Host pytest skipped its
  three PostgreSQL tests because no host-reachable `CF_TEST_DATABASE_URL` was set;
  browser verification is pending.
- One Starlette deprecation warning notes `httpx`-backed `TestClient` will need the
  supported replacement dependency in a future compatible upgrade.

## Manual browser verification (pending)

After configuring a local `.env`, start the services with Compose and apply Alembic
head. Open `http://127.0.0.1:8080`, create a synthetic Chinese-titled course with
unknown hours left blank, add an ordered project and task, edit technical context,
refresh the page, verify all values and ordering remain, then archive the course and
confirm it appears under the archived status filter. Verify loading/error recovery by
stopping and restarting the backend. Browser inspection was not run because the
computer-use browser connector had no browser access host.

## Next recommended task

Independent review of CF-002. Later milestones are in `docs/IMPLEMENTATION_PLAN.md`.
No pull request, merge, or deployment has been performed. The feature-branch commit
is recorded in the delivery handoff.
