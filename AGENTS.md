# CourseForge AI repository guidance

## Scope and architecture
- CF-001 foundation, CF-002 persistence, CF-003 offline ingestion, and CF-004 existing-course import are implemented. See REQUIREMENTS.md and DEVELOPMENT_STATUS.md.
- `backend/app` owns the HTTP API, configuration, and versioned Pydantic contracts.
- PostgreSQL is authoritative for courses, projects, tasks, and course technical context. Alembic migrations are mandatory; never call `create_all()` at startup.
- `frontend` is React/TypeScript/Vite/Tailwind. It calls the real health endpoint.
- Future orchestration belongs behind backend services; untrusted execution belongs in isolated workers, never on the host.
- Preserve original Chinese titles exactly. Missing teaching hours remain null.
- Never introduce invented application data or claim configured integrations are operational.
- Normal application use must work fully offline. No cloud inference/database/vector store/embeddings/telemetry or external fallback; only configured local or explicitly approved private-LAN Ollama endpoints are allowed for future inference. See docs/OFFLINE_ARCHITECTURE.md.
- Do not hardcode private LAN addresses, install Ollama, download models, or assume AMD acceleration works. Never expose Ollama publicly.
- Course parsing/extraction must remain deterministic and local until a separately reviewed local Ollama gateway exists. Every parsed curriculum requires human review before atomic course creation. Preserve source provenance and never fabricate course content.
- Document extraction runs in a timed, memory-limited child process where supported, with bounded concurrency, socket APIs disabled, checksum verification, and no shared SQLAlchemy sessions across threads/processes. Confirmed review snapshots are immutable; failures require a replacement source.
- Existing-course imports scan only uploaded files or relative paths beneath configured `CF_IMPORT_ROOTS`; never accept unrestricted host paths, execute imported content, deserialize model weights, or infer task completion. Managed copies are hash-verified; external references remain local and are rechecked on access.
- COURSE_DEVELOPMENT_RULES.md was absent at initialization. If added, read and preserve it.

## Development
- Windows: use `py -3.12 -m venv .venv`; the system `python` is 3.10 and unsupported.
- Install backend from `backend/requirements-dev.lock` into the local virtual environment.
- Install frontend with `npm ci` in `frontend`; preserve package-lock.json.
- Root `.env` is required for persistent course routes; credentials have no defaults. `/health` is process-only and `/ready` checks PostgreSQL.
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
  requires a configured reachable PostgreSQL instance; run downgrade only against a disposable database.
- PostgreSQL integration tests require `CF_TEST_DATABASE_URL` pointed at a disposable database migrated to head.
- Use a real browser for connectivity, retry/error, keyboard, and responsive checks.
- Record actual commands/results and limitations in DEVELOPMENT_STATUS.md.
- Do not commit, push, merge, or deploy without authorization.
