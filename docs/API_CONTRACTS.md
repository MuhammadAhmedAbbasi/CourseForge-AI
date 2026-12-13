# API contracts

The API is versioned under `/api/v1`. Course data routes are implemented against
PostgreSQL; AI, artifact, and approval workflows remain future work.

| Endpoint | Status | Meaning |
| --- | --- | --- |
| `GET /api/v1/health` | Implemented | Process liveness; no dependency checks. |
| `GET /api/v1/system/info` | Implemented | Safe version, schema, environment, and capability flags. |
| `GET /api/v1/ready` | Implemented | Bounded `SELECT 1` PostgreSQL readiness probe. |
| `GET /api/v1/docs` and `/api/v1/openapi.json` | Implemented | FastAPI-generated documentation. |
| `POST /api/v1/courses` | Implemented | Create a course and its empty technical-context record. |
| `GET /api/v1/courses` | Implemented | Search, status filter, bounded limit (1–100), offset pagination. |
| `GET /api/v1/courses/stats` | Implemented | Aggregate counts across all stored course hierarchies. |
| `GET/PATCH /api/v1/courses/{course_id}` | Implemented | Read or revision-guarded update. |
| `POST /api/v1/courses/{course_id}/archive` | Implemented | Revision-guarded lifecycle archive; no physical delete. |
| `GET/POST /api/v1/courses/{course_id}/projects` | Implemented | Ordered project list and create; omitted position appends. |
| `GET/PATCH /api/v1/courses/{course_id}/projects/{project_id}` | Implemented | Nested ownership-checked project access and update. |
| `GET/POST /api/v1/courses/{course_id}/projects/{project_id}/tasks` | Implemented | Ordered task list and create; omitted position appends. |
| `GET/PATCH /api/v1/courses/{course_id}/projects/{project_id}/tasks/{task_id}` | Implemented | Nested ownership-checked task access and update. |
| `GET /api/v1/courses/{course_id}/curriculum` | Implemented | Course, ordered projects, ordered tasks in one response. |
| `GET/PATCH /api/v1/courses/{course_id}/technical-context` | Implemented | Persistent course-scoped technologies, datasets, models, hardware, constraints, notes. |

Every response includes `X-Request-ID`. Errors use `{ "error": { "code",
"message", "request_id" } }`; validation details are deliberately not echoed in
CF-001. CORS allows only configured explicit origins, never credentials or wildcard
origins. The browser sends no credentials. CORS is not authentication.

Every create/update request has a dedicated schema. Updates require
`expected_revision`; stale writes return HTTP 409. List responses include `items`,
`total`, `limit`, and `offset`. Search uses `q`; status filtering uses `status`.
The structured error envelope remains `{ "error": { "code", "message",
"request_id" } }`. Validation messages do not echo private input. Database errors
return a redacted 503. CORS permits only the required GET, POST, PATCH, OPTIONS
methods and Accept/Content-Type headers.

Example course creation:

```json
{
  "title_zh": "工业视觉缺陷检测实训",
  "title_en": "Industrial Vision Inspection",
  "total_teaching_hours": 64,
  "practical_teaching_hours": 32,
  "total_teaching_hours_requirement": "minimum",
  "practical_teaching_hours_requirement": "exact"
}
```

Unknown hours remain `null`. Each qualifier is independently one of `exact`,
`minimum`, `proposed`, or `unspecified`. Legacy CF-002 requests with
`teaching_hours_requirement` map that value to both fields. The legacy response alias
remains the shared value only when both qualifiers match; it returns `unspecified`
when they differ. `teaching_hours` remains a compatibility response field mapped to
`total_teaching_hours`.

Course PATCH rejects explicit null for lifecycle status, required list fields, and
hour qualifiers; omit a field to preserve it and send null only to clear an optional
description/title/outline or unknown numeric hours. New task requests cannot provide
work, verification, or approval status; tasks start pending, unverified, and
unrequested. Generic task PATCH can update work status and content but cannot report
verification or approval outcomes.

Project/task updates also carry `expected_revision`. Their official `position` is a
non-negative integer unique within the parent. Omit position when creating to append
after the current last position. Mismatched nested identifiers return 404.

Planned endpoints include artifact registration, approval decisions, evidence
submission, and event streams. They are not routes in this release. Future mutations
must define idempotency where retries could duplicate side effects and preserve
ownership, revision, and stable error semantics. Planned events should include event
ID, schema version, entity ID, revision, actor, occurred-at timestamp, and provenance.

This local release has no user authentication or multi-user authorization. Keep the
API on loopback or behind an authenticated deployment boundary; CORS alone does not
protect course data.
