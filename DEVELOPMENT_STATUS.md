# Development status — CF-003-R1

**As of:** 2026-12-13 (Asia/Shanghai)

**Branch:** `fix/cf-003-ingestion-integrity`

**Base:** `78401f06bd45940eb1128519010e2ee8b79b00b3` (`origin/main`)

**State:** CF-003-R1 implementation and verification complete; committed and pushed.

**Commit:** `dacbe26` (`fix(CF-003): harden offline ingestion and curriculum review`)

## Implemented

- Preserved reviewed course, project, and task titles through confirmation without
  trimming valid titles. Original source bytes/text and their SHA-256 remain stored.
- Added bounded local document extraction in a child process with configurable
  timeout, concurrency, memory budget, safe worker termination, and structured
  timeout/resource errors. Python socket APIs are blocked. POSIX applies CPU and
  address-space limits; Windows currently has timeout and concurrency bounds but no
  hard per-process CPU or memory limit.
- Moved synchronous parsing, extraction, and database work off the API event loop;
  each worker owns its SQLAlchemy session. `/api/v1/health` stays responsive while
  extraction is delayed.
- Verify SHA-256 before returning uploaded or pasted source. Integrity failures
  preserve the recorded digest and return a safe structured error. File publication
  is atomic, failed temporary writes are cleaned up, and orphan cleanup remains an
  explicit operator action.
- Added immutable original parsed curriculum and revisioned source-to-review change
  records. Review may retain only references found in the original parse. Failed,
  cancelled, and confirmed records cannot be promoted or edited through review.
- Extended the ingestion workspace with task/project removal, project/task ordering,
  task movement, counts, source comparison, unsaved-change prompts, and stale-revision
  recovery. Removing a project with tasks requires confirmation.
- Added regression coverage for provenance filtering, extraction limits, integrity,
  storage cleanup, confirmation concurrency, event-loop responsiveness, and review
  operations. No cloud services, Ollama integration, model downloads, or external
  parsing were added.

## Verification actually run

- Complete backend/PostgreSQL suite in the disposable `courseforge_test` database on
  Docker's internal-only `courseforge-cf002r1_database` network: **115 passed**.
- All non-PostgreSQL tests with Docker `--network none`: **103 passed**. This includes
  parser, extractor, schema, API, and configuration tests without external networking.
- Migration 0004 was already applied to the disposable database; `alembic check`
  reported **no new upgrade operations**. Migration upgrade/downgrade/re-upgrade was
  verified during the prior CF-003-R1 run.
- Ruff lint passed for `backend` and `tests`. Ruff formatting passed for the modified
  service and PostgreSQL regression test. A repository-wide format check also reports
  the pre-existing formatting discrepancy in migration 0002.
- `pip check`: no broken requirements.
- Frontend tests: **11 passed**. TypeScript/Vite production build passed. Prettier
  check passed.
- Extraction timeout, capacity, resource-error, and worker cleanup tests passed on
  the Linux container. Windows per-process CPU/memory enforcement is not available
  in this implementation.
- Browser inventory reported the browser access host unavailable; browser/visual
  verification was not performed.
- A fresh Docker test-image build with `--network none` could not reacquire packages
  absent from the local cache. Verification used the existing dependency image with
  the current application, test, and migration files bind-mounted into it.

## Known limitations

- Windows does not enforce hard per-process CPU or memory limits for extraction.
- The child process is not a kernel sandbox; it blocks Python socket APIs and applies
  operating-system limits where supported.
- Automatic retention/orphan cleanup is not implemented. Confirmed and cancelled
  sources remain stored for provenance.
- Browser verification was unavailable in this environment.
- Deterministic parsing recognizes documented patterns and requires a human to review
  warnings and compare the draft to its source.

## Handoff

The requested feature branch is pushed and ready for independent review. Do not merge
into `main` or begin CF-004 before independent review.
