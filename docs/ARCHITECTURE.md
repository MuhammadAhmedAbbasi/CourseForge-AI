# CourseForge AI architecture

CF-001 establishes a local-first control plane. The React/Vite frontend is the
operator surface and calls the versioned FastAPI backend. The backend owns request
validation, contracts, policy checks, and future orchestration coordination. It
will persist relational metadata in PostgreSQL through SQLAlchemy and Alembic;
database wiring exists now, but no domain tables or CRUD are implemented.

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

```mermaid
flowchart LR
  UI[React frontend] -->|HTTPS /api/v1| API[FastAPI control plane]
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
CF-001 exposes only process health and safe build metadata, so “healthy” does not
mean that PostgreSQL, models, orchestration, or execution are ready.
