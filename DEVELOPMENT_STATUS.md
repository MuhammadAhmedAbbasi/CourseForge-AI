# Development status — CF-004

**As of:** 2026-12-14 (Asia/Shanghai)

**Branch:** `feat/cf-004-existing-course-import`

**Base:** accepted CF-003-R1 commit `0ef91e4` on `main`

**State:** implementation complete, verified, committed, and pushed.

**Commit:** `8d511cc` (`feat(CF-004): implement offline existing course import and technical continuity`)

## Implemented

- Added configured-root and browser upload import drafts for existing courses. Local
  scans accept only opaque root IDs and relative directories beneath configured
  `CF_IMPORT_ROOTS`; there is no unrestricted filesystem browser endpoint.
- Added deterministic, bounded inventory of paths, sizes, timestamps, streaming
  SHA-256, media types, categories, duplicate content, skip/reject warnings, and
  `inspected`, `metadata_only`, `skipped`, or `rejected` states. Limits cover depth,
  file count, individual copy size, total bytes, metadata bytes, scan duration, and
  concurrent scans.
- Added non-executing local metadata extraction for Python AST, notebooks, dependency
  manifests, JSON/TOML, restricted scalar YAML, Markdown, and bounded DOCX/PDF text.
  Model weights are only classified and checksummed; archives are not unpacked.
  Secret-looking names/content and database dumps are excluded without returning
  secret values. Common generated directories appear as reviewable skipped rows.
- Added course-scoped import/file/association/context-revision models and Alembic
  revision `20261214_0005_course_imports`. Human review controls managed copies,
  approved-root references, course/project/task associations, and technical facts.
  Cross-course associations are rejected. Context conflicts require explicit review;
  accepted values append to context and preserve existing selections such as FabriD.
- Added atomic generated-name managed storage, source checksums, integrity-checked
  attachment downloads, external-reference rechecks, and rollback cleanup if the
  database commit fails after file publication. Confirmation is revision-guarded and
  idempotent. Imports never change task completion, verification, or approval.
- Added Existing Materials in the course workspace: upload/file-folder selection,
  approved local roots, inventory filters, task mapping, context review, saved review,
  explicit confirmation/cancellation, readiness labels, import history, integrity
  status, and context provenance revisions.
- Added a synthetic test-only project fixture with preprocessing code, requirements,
  YAML configuration, docs, dataset/training metadata, a placeholder non-model file,
  a minimal DOCX, a PNG, and a synthetic secret-like file. No real dataset/model or
  execution evidence was added.

## Verification actually run

- Full backend suite on a clean disposable PostgreSQL database on Docker's internal
  network: **129 passed**.
- Non-PostgreSQL configuration/schema/parser/extractor/import scanner/API suite with
  Docker `--network none`: **114 passed**.
- Migration 0005 upgrade, downgrade to 0004, re-upgrade, and `alembic check` passed
  on the disposable database; no ORM/schema drift.
- Ruff lint passed for `backend` and `tests`. Ruff formatting passed for changed
  backend/test files. `pip check` reported no broken requirements.
- Frontend tests: **15 passed**. TypeScript/Vite production build passed. Prettier
  passed for all changed TypeScript files. A repository-wide Prettier check also
  reports unformatted pre-existing files outside the changed frontend files.
- The scanner checks did not use external networking. No model download, dataset
  download, repository clone, code execution, notebook execution, or inference ran.
- Browser inventory returned no browsers and reported the browser access host
  unavailable; visual/browser verification was not performed.

## Remaining limitations

- Existing external references can become missing or change after confirmation;
  they are rechecked when verified or downloaded and are not synchronized.
- Native Windows CF-003 extraction workers retain timeout/concurrency bounds but lack
  hard CPU/memory enforcement. Python socket blocking is not a kernel sandbox.
- The full offline dependency/image installation bundle remains unverified.
- The local single-operator service still has no authentication/multi-user access
  control. Keep it bound to loopback.
- The full general artifact registry, task verification, model inference, execution,
  and archive ingestion remain out of scope.

## Handoff

The accepted CF-003-R1 baseline is fast-forwarded to `main`; CF-004 is pushed on its
feature branch for independent review. Do not merge CF-004 into `main` or start
CF-005 before independent review.
