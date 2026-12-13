# CF-001: repository and runtime foundation

Source: user-supplied development task CF-001, 2026-12-13.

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

## Boundaries

Do not implement ingestion, CRUD, domain database models, LangGraph agents, Redis
jobs, generated-code execution, model calls, Word generation, or advanced dashboards.
Do not install system software, alter existing course rules, share private course
data, give agents host/Docker access, or publish Git changes without authorization.

## Working plan

Inspect environment → define contracts and architecture → implement minimal API
and shell → configure database/Compose → test and review → record actual outcomes.
Future work is in docs/IMPLEMENTATION_PLAN.md. Stop at CF-001.
