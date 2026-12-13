# API contracts

The implemented API is intentionally small and versioned under `/api/v1`.

| Endpoint | Status | Meaning |
| --- | --- | --- |
| `GET /api/v1/health` | Implemented | Process liveness; no dependency checks. |
| `GET /api/v1/system/info` | Implemented | Safe version, schema, environment, and capability flags. |
| `GET /api/v1/docs` and `/api/v1/openapi.json` | Implemented | FastAPI-generated documentation. |

Every response includes `X-Request-ID`. Errors use `{ "error": { "code",
"message", "request_id" } }`; validation details are deliberately not echoed in
CF-001. CORS allows only configured explicit origins, never credentials or wildcard
origins. The frontend sends no credentials and validates the health response shape.

Planned endpoints include course/project/task reads and writes, artifact registration,
approval decisions, evidence submission, and event streams. They are not routes in
this release and must define UUID identifiers, cursor pagination, idempotency keys
for mutations, ownership checks, optimistic revision checks, and stable error codes
before implementation. Planned events should include event ID, schema version,
entity ID, revision, actor, occurred-at timestamp, and provenance references.
