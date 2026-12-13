# CourseForge AI

CourseForge AI is a local-first technical course development platform. CF-001 is
the runnable foundation: a versioned FastAPI contract boundary, a React/Vite shell,
and deployment scaffolding for later persistence, orchestration, and isolated work.

## Start locally

Use Python 3.12+ (Python 3.10 is installed on the development machine but does not
meet the project requirement):

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e 'backend[dev]'
npm --prefix frontend ci
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Open `http://127.0.0.1:8000/api/v1/docs`. The frontend can be run in another
terminal with `npm --prefix frontend run dev` and opens at `http://127.0.0.1:5173`.
It calls the real API health endpoint; no course or dashboard data is fabricated.

For a containerized run, set a local `POSTGRES_PASSWORD` and matching
`CF_DATABASE_URL` in an untracked `.env`, then run:

```powershell
docker compose --env-file .env -f infrastructure/compose.yaml up --build
```

See [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md) for the verified scope and
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for boundaries. Do not execute generated
course code on the host; execution workers are intentionally future work.
