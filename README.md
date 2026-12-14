# CourseForge AI

CourseForge AI is a local-first technical course development workspace. CF-002 adds
persistent course, project, task, and course technical-context management. CF-003
adds deterministic offline outline ingestion, local document extraction, review, and
atomic course confirmation. LLM parsing, agents, artifact registries, and generated-
code execution remain out of scope.

Normal operation must work fully offline. Future inference is restricted to configured
local or explicitly approved private-LAN Ollama endpoints; cloud inference and
fallback, external embeddings, cloud persistence, and telemetry are prohibited. See
[the mandatory offline architecture](docs/OFFLINE_ARCHITECTURE.md).

Course ingestion supports pasted text, UTF-8 TXT, Markdown, structured JSON, DOCX,
and text-based PDF. It preserves the original source and checksum, produces a
revision-guarded review draft, and creates the course only after explicit confirmation.
See [the ingestion API and security contract](docs/API_CONTRACTS.md#offline-course-ingestion).
Document extraction runs in a local subprocess with configurable timeout, memory
budget, and concurrency (`CF_INGESTION_PROCESSING_*`). On POSIX systems the worker
also applies CPU/address-space limits; Windows currently enforces timeout and
concurrency but has no hard per-process memory/CPU limit. Source retrieval verifies
the recorded SHA-256, and review corrections remain separately recorded from the
original parsed curriculum.

Existing courses can inventory uploaded files, browser-selected directories, or
directories beneath operator-configured `CF_IMPORT_ROOTS`. Inventory is static and
offline: imported code and notebooks are never run, model weights are never loaded,
archives are not unpacked, and secret-like files are skipped. Approved files can be
copied into managed storage or explicitly referenced under configured local roots,
then associated with course/project/task records and reviewed technical context.
Import does not verify task completion. Configure roots as a JSON array of absolute
paths in `.env`; blank configuration disables local directory imports.

## Local development

Requires Python 3.11+ and Node.js 24. The development machine uses Python 3.12.
Create the backend environment and install the pinned development dependencies:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --requirement backend\requirements-dev.lock
Copy-Item .env.example .env
```

Set `CF_DATABASE_URL` in `.env` to a PostgreSQL database you control. The value must
use the `postgresql+psycopg://` scheme. Then apply the schema migration:

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
```

Start the API and frontend in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open `http://127.0.0.1:5173`. API documentation is at
`http://127.0.0.1:8000/api/v1/docs`.

## Docker Compose

Choose a local PostgreSQL password and put it only in the untracked `.env`. Set
`POSTGRES_PASSWORD` and set `CF_DATABASE_URL` to a PostgreSQL URL using that same
password, with any URL-reserved characters percent-encoded. Compose publishes the
frontend at `http://127.0.0.1:8080` and the API at `http://127.0.0.1:8000`; both host
bindings use loopback. Compose itself does not pull in offline mode; provision all
pinned base images and application images ahead of time, then start with
`docker compose --pull never`. See `docs/OFFLINE_ARCHITECTURE.md` for the offline
package/image/model provisioning procedure. Apply migrations in the running API container:

```powershell
docker compose --env-file .env -f infrastructure/compose.yaml up --build -d
docker compose --env-file .env -f infrastructure/compose.yaml exec backend python -m alembic -c alembic.ini upgrade head
```

To stop the services without deleting course data, use `docker compose ... down`.
The PostgreSQL named volume persists data. Never run `alembic downgrade base` against
a database containing user data; migration rollback verification must use a
disposable database.

## Persistence and API

The first migration creates `courses`, `projects`, `tasks`, and
`course_technical_contexts`. Courses preserve Chinese titles exactly and represent
unknown hours as null with a separate exact/minimum/proposed/unspecified qualifier.
Projects and tasks have unique ordered positions under their parents. Updates require
the current `expected_revision`; conflicts return 409. Course archival preserves its
curriculum. See [API contracts](docs/API_CONTRACTS.md) and
[data models](docs/DATA_MODELS.md) for route details and constraints.

CF-002 is a local single-operator release. It does not provide authentication or
multi-user authorization. CORS is not authentication; keep host ports on loopback and
do not expose this service to a LAN or public network. The API liveness endpoint does
not imply database readiness; `/api/v1/ready` probes PostgreSQL separately.

## Verification

Run unit/API tests and static checks from the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check backend tests
.\.venv\Scripts\ruff.exe format --check backend tests
npm --prefix frontend run test
npm --prefix frontend run build
```

PostgreSQL integration tests run with `CF_TEST_DATABASE_URL` set to a disposable,
migrated PostgreSQL database. For a Compose database, build the isolated runner and
attach it to that Compose project's internal database network (adjust the network
name if you use a non-default Compose project name):

```powershell
docker build -f infrastructure/backend-test.Dockerfile -t courseforge-test:local .
docker run --rm --network courseforge_database `
  -e CF_ENVIRONMENT=test `
  -e CF_DATABASE_URL=$env:CF_TEST_DATABASE_URL `
  -e CF_TEST_DATABASE_URL=$env:CF_TEST_DATABASE_URL `
  courseforge-test:local
```

Create and migrate `courseforge_test` separately before running the suite. Never use
the normal course database for destructive migration verification. See
[development status](DEVELOPMENT_STATUS.md) for actual CF-003 results and
environment-specific verification gaps.
