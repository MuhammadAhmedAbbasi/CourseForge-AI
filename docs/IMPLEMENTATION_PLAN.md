# Implementation plan after CF-002

CF-001 foundation and CF-002 persistent course management are implemented. The
remaining milestones should be independently reviewed and tested.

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
5. **Provider abstraction** — add a local model adapter interface, bounded calls,
   redaction policy, timeout/retry metrics, and offline contract tests.
6. **LangGraph orchestration** — introduce graph state from versioned references,
   resumability, bounded retries, cancellation, and event observability.
7. **Isolated execution worker** — choose and threat-model the sandbox, enforce
   resource/network/filesystem limits, and return evidence without host execution.
8. **Course authoring UX expansion** — add import/review workflows with empty,
   loading, error, approval, and responsive states, then browser-test journeys.

No milestone should silently enable autonomous execution, external data transfer,
or a new infrastructure service without a reviewed decision and acceptance tests.
