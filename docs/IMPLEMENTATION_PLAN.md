# Implementation plan after CF-003

CF-001 foundation, CF-002 persistence, CF-003 offline ingestion, and CF-004
existing-course import are implemented. The remaining milestones should be
independently reviewed and tested.

All milestones inherit the fully offline constraint documented in
`docs/OFFLINE_ARCHITECTURE.md`; do not introduce online provider fallbacks.

1. **Local authentication and operator boundary** — add session protection before
   exposing beyond loopback; define recovery and migration without changing the
   current single-operator deployment silently.
2. **Approval and evaluation contract revision** — support pre-artifact roadmap/task
   approvals, explicit 0–100 evaluation score semantics, detailed verification
   states, and artifact policy provenance.
3. **Artifact registry** — implement safe per-workspace storage, hash/size checks,
   immutable versions, path/symlink defenses, and provenance APIs.
4. **Policy and approval gates** — store policy references, approval transitions,
   audit events, and explicit human decision requirements.
5. **Local Ollama gateway** — configure two or more Ollama endpoints, local-only
   model profiles, independent endpoint concurrency limits, availability/model
   checks, bounded queues, cancellation, and explicit local-only failure routing.
6. **Offline LangGraph orchestration** — introduce graph state from versioned
   references, resumability, bounded retries, cancellation, and local observability.
7. **Isolated execution worker** — choose and threat-model the sandbox, enforce
   resource/network/filesystem limits, and return evidence without host execution.
8. **Course authoring UX expansion** — extend ingestion review for unresolved parser
   patterns with approval and responsive states, then browser-test journeys.

No milestone should silently enable autonomous execution, external data transfer,
or a new infrastructure service without a reviewed decision and acceptance tests.
