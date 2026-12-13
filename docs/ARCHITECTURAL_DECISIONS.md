# Architectural decisions

## ADR-001: local-first control plane

**Decision:** Keep the browser, API, PostgreSQL metadata, and artifact storage
locally deployable with environment-based configuration.

**Rationale:** Course sources and generated artifacts are private by default;
local operation limits data movement and keeps development reproducible. External
model providers require a later explicit policy decision.

**Consequence:** Operators own local PostgreSQL and artifact backups. Provider and
worker adapters must be tested without assuming a hosted service.

## ADR-002: contracts before ORM and orchestration

**Decision:** Version Pydantic contracts before implementing database tables or
LangGraph graphs.

**Rationale:** The API, persistence, and graph state need a shared boundary while
remaining independently evolvable. Contracts make Unicode preservation, ordering,
nullable hours, provenance, and human gates testable now.

**Consequence:** CF-001 has no persistence or graph behavior; the first migration
must map and review these contracts rather than infer them from ad hoc handlers.

## ADR-003: process health is separate from readiness

**Decision:** `/health` reports only that the API process can serve requests.

**Rationale:** A dependency probe would make local development require PostgreSQL
and would falsely imply orchestration/execution readiness. Capability flags make
the current boundary inspectable without leaking connection details.

**Consequence:** A future readiness endpoint must define dependency-specific status,
timeouts, and failure semantics separately.

## ADR-004: isolated execution is a trust boundary

**Decision:** Generated course code will run only in future bounded workers.

**Rationale:** Course content and agent output are untrusted; host execution and
Docker access would create unacceptable blast radius.

**Consequence:** Worker manifests, output paths, resource limits, and evidence
contracts must be designed before autonomous execution is enabled.
