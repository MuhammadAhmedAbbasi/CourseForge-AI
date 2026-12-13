# Development status - CF-002-R1

**As of:** 2026-12-13 (Asia/Shanghai)

**Branch:** `feat/cf-002-persistent-course-management`

**Base:** `a73f054751b15d05f37e232d74ed50aa8933c242`
**State:** R1 implementation and verification complete; commit and independent review pending.

## Corrections implemented

- Documented mandatory fully offline normal use, the primary NVIDIA workstation and
  private-LAN AMD inference workstation, local PostgreSQL/artifacts/embeddings,
  configurable Ollama endpoints and models, bounded future scheduling, no cloud
  fallback, network boundaries, and offline dependency/image provisioning in
  `docs/OFFLINE_ARCHITECTURE.md`. Updated repository guidance, requirements, README,
  architecture, decisions, and implementation plan to inherit this requirement.
- Task creation defaults to pending, not verified, and not requested. General task
  APIs reject caller-supplied verification or approval outcomes. Future evidence,
  approval, reopening, and verification invalidation requirements are documented.
- Archived courses remain readable; project/task creation and project, task, and
  technical-context mutations are rejected.
- Added migration `20261213_0002_independent_hour_requirements.py` without modifying
  migration 0001. Existing shared qualifiers populate both new fields; downgrade
  preserves the total qualifier because a shared field cannot represent differing
  values. Updated persistence, API contracts, mappers, frontend forms/types, and docs.
- PATCH contracts reject explicit null for non-nullable fields while preserving
  optional-field clearing and omission behavior. Exact/exact hours enforce practical
  hours not exceeding total; valid mixed qualifiers remain accepted.
- Updated the PostgreSQL demonstration with the exact hyphenated official Chinese
  course title and preserved all four task titles. Verified minimum total/practical
  hours of 64/32, null project/task hours, and FabriD as the selected dataset.
- Reviewed lock ordering and read-only query locks; added a concurrent revision race
  test and coverage that partial technical-context updates preserve omitted fields.

## Verification actually run

- Disposable PostgreSQL integration suite in the isolated Docker test image:
  **85 passed**. Coverage includes persistence/restart reads, archived mutations,
  invalid task outcome writes, invalid PATCH nulls, concurrent revision conflicts,
  partial context preservation, official fixture data, and the legacy migration test.
- Explicit migration downgrade to `20261213_0001`, upgrade to head, and `alembic
  check`: passed; no model/schema differences detected.
- Backend Ruff lint and format checks: passed (**25 files**). Python `pip check` in the
  isolated project image: no broken requirements.
- Frontend Vitest: **7 passed**. TypeScript/Vite production build and Prettier check:
  passed.
- Built the backend test image using the cached Python base image. The host Python
  environment has no pytest/Ruff installed; the project checks above ran in the
  isolated project image instead.
- Code and configuration inspection found no cloud inference, external database,
  embedding, or telemetry clients in the normal backend/frontend runtime. A fully
  disconnected end-to-end runtime was not simulated.
- Docker frontend image build remains unverified: an earlier attempt was blocked
  fetching Docker Hub authorization tokens for its base images. The offline image
  save/load procedure is documented; it has not been exercised as a complete bundle.
- Browser verification was unavailable because no browser access host was provided;
  no visual UI verification is claimed.
- No Ollama installation/integration, model download, FabriD download, course manual,
  or external inference was performed.

## Remaining limits and handoff

- This remains a local single-operator application without authentication or
  multi-user authorization. Keep services loopback-bound unless a separately reviewed
  authenticated LAN deployment is implemented.
- The two-endpoint Ollama gateway, AMD acceleration verification, local embeddings,
  inference queue/recovery, course ingestion, and other later milestones are
  documented requirements only; they are not implemented in CF-002-R1.
- Test output includes the existing Starlette/httpx and Alembic configuration
  deprecation warnings; they did not fail verification.
- Changes remain uncommitted. Commit on this feature branch with
  `fix(CF-002): harden persistence and enforce offline architecture`, push the branch,
  and stop for independent review. Do not merge into main.
