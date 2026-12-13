# Development status — CF-001

**As of:** 2026-12-13 (Asia/Shanghai)  
**State:** Foundation implementation complete; independent review recommended.

## Implemented

- Monorepo boundaries: backend, frontend, future execution worker, infrastructure,
  configs, templates, knowledge base, workspaces, docs, and tests.
- FastAPI 0.168.0 app with JSON logs, request IDs, explicit CORS, redacted errors,
  OpenAPI, `/api/v1/health`, and `/api/v1/system/info`.
- Pydantic 2.14.4 v1 contracts for all eleven requested foundational entities.
- Lazy SQLAlchemy 2.1.10/PostgreSQL psycopg 3.3.10 wiring and Alembic 1.20.1
  configuration. No domain models or persistence are implemented.
- React 19.3.1 / TypeScript 7.0.2 / Vite 8.4.2 / Tailwind 4.3.5 shell that calls
  the real health endpoint and exposes loading, success, error, and retry states.
- Docker Compose for PostgreSQL, backend, and frontend; no Redis or worker service.
- Architecture, API, data mapping, decisions, and milestone documentation.

## Verification executed

- Environment inspected: Windows 10 Pro 64-bit; Python 3.12.8; Node 24.19.0;
  npm 11.7.0; Docker CLI 29.9.3 and Compose v5.7.0. Docker server was reachable.
- `py -3.12 -m venv .venv` and editable backend install with pinned dependencies.
- `npm ci` (44 packages; npm reported 0 vulnerabilities).
- `npm run build` passed.
- Backend pytest: 70 tests passed (one Starlette/httpx deprecation warning).
- Ruff lint and format checks passed; `pip check` reported no broken requirements.
- Frontend TypeScript/Vite build and Prettier format check passed.
- Live API and frontend HTTP checks passed: Uvicorn served health/system info,
  Vite returned the application shell, and the health response included the
  configured `http://127.0.0.1:5173` CORS origin. A fresh Vite launch on 5173 was
  blocked by a pre-existing listener, so the existing listener was not stopped.
  Browser QA was unavailable because the browser connector reported no browser
  access host. Docker Compose configuration validation passed with ephemeral
  process environment values; services were not started because `.env` needs a
  user-selected password and no runtime service should use an invented credential.
- `COURSE_DEVELOPMENT_RULES.md` was not present during inspection.

## Current work / next check

The API and frontend should still be run under Uvicorn/Vite for live connectivity
and inspected in a real browser before independent review.
The recommended next development task is domain persistence (milestone 1 in the
implementation plan), after independent review of this foundation.

## Not implemented by design

Course ingestion, database CRUD/domain migrations, LangGraph agents, Redis jobs,
model calls, autonomous execution, Word generation, and advanced dashboards.
