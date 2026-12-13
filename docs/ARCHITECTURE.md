# CourseForge AI architecture

CF-002 turns the CF-001 local-first control plane into a persistent course manager.
The React/Vite frontend is the single local operator surface and calls the versioned
FastAPI backend. API handlers validate request contracts and delegate to transactional
services; repositories own SQLAlchemy queries. PostgreSQL is authoritative for
course, project, task, and course technical-context metadata. Alembic owns schema
evolution; application startup never calls `create_all()`.

The future LangGraph orchestration layer will run behind backend service boundaries.
It will consume versioned state contracts, select explicitly configured local model
providers, and emit assignment, artifact, evidence, evaluation, and approval events.
Provider adapters must be replaceable and local by default; private course content
must not be sent to external providers without a separately authorized data policy.

Approved work will be handed to isolated execution workers with immutable artifact
references and bounded resources. Workers return evidence references and never have
the host repository, Docker socket, broad filesystem, or unrestricted network. The
local filesystem stores artifact bytes; PostgreSQL stores metadata, provenance,
statuses, and references rather than binary data. Redis is a future queue/cache,
omitted until a measured background-work requirement exists.

Course, project, task, and context updates use row locks plus caller-supplied expected
revisions. A transaction commits one service operation; failed uniqueness or
validation checks roll back. Project and task positions are unique within their
parent and curriculum reads sort by position then identifier. Nested routes resolve
each parent before looking up the child, so a course ID cannot be paired with a
different course's project or task. Courses are archived rather than deleted.

The current local deployment is intended for one operator on the same machine. The
Compose frontend and API ports bind to loopback. CORS restricts browser origins but
does not authenticate API callers. Do not bind the API or reverse proxy to a LAN or
public interface until authentication and authorization are implemented.

```mermaid
flowchart LR
  UI[React frontend] -->|HTTP /api/v1 loopback| API[FastAPI control plane]
  API --> DB[(PostgreSQL metadata)]
  API --> FS[(Local artifact storage)]
  API -. future .-> LG[LangGraph orchestrator]
  LG -. local provider adapter .-> LM[Local model provider]
  LG -. approved manifest .-> EW[Isolated execution worker]
  EW -->|evidence refs| API
```

Trust boundaries are explicit: browser input is untrusted; contract validation and
authorization happen in the backend; worker manifests are narrower than agent
capabilities; artifact paths are relative references, never arbitrary host paths.
`/api/v1/health` is process liveness only. `/api/v1/ready` probes PostgreSQL
separately. Neither endpoint claims that model providers, orchestration, or execution
are ready.
