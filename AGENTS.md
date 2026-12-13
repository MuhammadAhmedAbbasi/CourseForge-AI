# CourseForge AI repository guidance

## Scope and architecture
- CF-001 is a foundation only. See REQUIREMENTS.md and DEVELOPMENT_STATUS.md.
- `backend/app` owns the HTTP API, configuration, and versioned Pydantic contracts.
- PostgreSQL connection wiring and Alembic exist; no domain tables or persistence yet.
- `frontend` is React/TypeScript/Vite/Tailwind. It calls the real health endpoint.
- Future orchestration belongs behind backend services; untrusted execution belongs in isolated workers, never on the host.
- Preserve original Chinese titles exactly. Missing teaching hours remain null.
- Never introduce invented application data or claim configured integrations are operational.
- COURSE_DEVELOPMENT_RULES.md was absent at initialization. If added, read and preserve it.

## Development
- Windows: use `py -3.12 -m venv .venv`; the system `python` is 3.10 and unsupported.
- Install backend from `backend/requirements-dev.lock` into the local virtual environment.
- Install frontend with `npm ci` in `frontend`; preserve package-lock.json.
- Root `.env` is optional for API liveness; database credentials have no defaults.
- PowerShell launchers: `scripts/start-backend.ps1`, `scripts/start-frontend.ps1`.
- Compose: `docker compose --env-file .env -f infrastructure/compose.yaml up --build`.
- Keep secrets, local artifacts, dependencies, and generated output ignored.

## Verification commands (from repository root unless noted)
- `.venv\Scripts\python.exe -m pytest`
- `.venv\Scripts\ruff.exe check backend tests`
- `.venv\Scripts\ruff.exe format --check backend tests`
- `.venv\Scripts\python.exe -m pip check`
- `npm run build`, `npm run format:check` in `frontend`
- `.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head`
  requires a configured reachable PostgreSQL instance; an empty migration chain creates no domain tables.
- Use a real browser for connectivity, retry/error, keyboard, and responsive checks.
- Record actual commands/results and limitations in DEVELOPMENT_STATUS.md.
- Do not commit, push, merge, or deploy without authorization.
