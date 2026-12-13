# Data models and state mapping

The Pydantic contracts in `backend/app/schemas/v1.py` are the current source of
truth for accepted shape, lifecycle defaults, and provenance. They intentionally do
not pretend to be ORM models. Every entity has a UUID, schema version, revision,
and timezone-aware creation/update timestamps. Original Chinese titles are in
`title_zh`; optional English display text is `title_en` and never replaces it.

| Contract | Future relational entity | LangGraph state contribution |
| --- | --- | --- |
| Course | courses | course identity, ordered project IDs, policy refs |
| Project | projects | course ID, position, ordered task IDs |
| Task | tasks | task identity, status, assignment/evidence refs |
| Agent | agents | configured capability declaration (not permissions) |
| AgentAssignment | agent_assignments | work claim, status, approval link |
| Artifact / ArtifactReference | artifacts / artifact_versions | small immutable references only |
| TechnicalContext | technical_contexts | bounded technologies and constraints |
| PolicyReference | policy_references | required policy/version/source refs |
| ExecutionEvidence | execution_evidence | verification outcome and output refs |
| EvaluationResult | evaluation_results | rubric, evidence, score and status |
| ApprovalRequest | approval_requests | human gate and decision provenance |

PostgreSQL will own relationships, uniqueness, and revision constraints when these
tables are introduced. Artifact bytes remain in a separately owned filesystem or
future object store; state carries storage keys, hashes, media types, sizes, and
version references. Teaching hours are nullable decimals, so an unknown value is
never turned into zero. Position is explicit and zero-based. Verification and
approval statuses are separate so a checked artifact is not implicitly approved.
