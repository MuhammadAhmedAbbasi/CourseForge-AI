# Development status - CF-003

**As of:** 2026-12-13 (Asia/Shanghai)

**Branch:** `feat/cf-003-chinese-course-ingestion`

**Base:** `3795d3b07995f877e70cc36da6145ec738a2e157` (accepted `origin/main`)

**State:** Implementation and verification complete; local commit pending.

## Implemented

- Added deterministic local ingestion for pasted text, UTF-8 TXT, Markdown, a
  documented structured JSON shape, DOCX paragraphs/tables, and text-based PDF.
  Image-only PDFs receive an explicit OCR-unavailable failure. No model or external
  parser is used.
- Added staged parsing contracts for course, project, task, requirements, source
  references, warnings, proposed hours, and preserved unrecognized source content.
  The parser recognizes Chinese/Arabic numbering, English/Chinese headings, Markdown,
  simple tables, and common labeled course facts. It preserves original source text
  and title punctuation; uncertainty and duplicate identifiers produce review notes.
- Added source SHA-256 and original upload preservation under generated UUID paths
  in `CF_INGESTION_ROOT`, with size/expansion/page bounds, suffix checks, symlink and
  traversal defenses, and a dedicated Compose volume.
- Added Alembic revision `20261213_0003_course_ingestions`, revision-guarded review,
  cancellation, original file retrieval, and atomic, idempotent course confirmation.
  Confirmation maps course/project/task fields into PostgreSQL and maps selected
  datasets and required technologies/hardware into the initial technical context.
  Additional reviewed parser fields remain in the ingestion JSONB record.
- Added course import UI with text/file source input, warnings, source comparison,
  editable course/project/task fields, ordering controls, explicit save and human
  confirmation, and navigation to the persisted course workspace.
- Corrected official-hour validation for legacy shared qualifiers: an exact total
  cannot be below a practical minimum, while a minimum total can be below an exact
  practical amount. Legacy required qualifier PATCH nulls are rejected. Proposed
  allocations are represented separately from official hour requirements.
- Added a test-only demonstration fixture extracted directly from the supplied
  CF-003 request and a separate exact title reference fixture.

## Verification actually run

- Full test suite against the isolated disposable PostgreSQL database in the
  `courseforge-cf002r1_database` internal Docker network: **108 passed**. This
  includes the exact seven-project/22-task demonstration, review revisions,
  idempotent confirmation, restart persistence, uploaded-byte preservation, and
  injected rollback after a task write failure.
- Targeted parser/extractor/schema suite with Docker networking disabled:
  **77 passed** using `docker run --network none`. Parsing does not need Ollama or
  internet access.
- Migration 0003 `upgrade head`, `downgrade 20261213_0002`, re-upgrade to head, and
  `alembic check` passed against the disposable database; no ORM/schema drift.
- Frontend tests: **9 passed**. TypeScript/Vite production build and Prettier check
  passed.
- Ruff lint and format checks passed for 36 backend/test files; `pip check` reported
  no broken requirements.
- `docker compose -f infrastructure/compose.yaml config -q` passed with temporary
  validation-only local environment values.
- Backend test image built with pinned python-docx and pypdf dependencies using
  Docker's connected package acquisition. The host Python 3.12 is not provisioned
  with project requirements, so Python checks ran inside the project container.
- Browser inventory returned no browsers and reported that the browser access host
  is unavailable. No visual/browser verification is claimed.
- PostgreSQL integration tests ran on Docker network
  `courseforge-cf002r1_database`, which Docker reports as `Internal=true`; it has no
  external internet route. Offline parsing/extraction tests separately ran with
  Docker `--network none`. No Ollama service is configured or required.
- No FabriD download, model installation, generated manuals, or course task
  implementation code was created.

## Known limitations

- Deterministic parsing recognizes common heading and labeled-field patterns; it is
  not a general semantic parser. The user must compare source and draft and resolve
  warnings before confirmation.
- Legacy `.doc`, scanned PDF OCR, macros, remote document assets, LLM parsing, and
  arbitrary table semantics are unsupported.
- `industry_relevance`, target roles, methodology, supporting deliverables, source
  numbering/references, proposals, and unmapped content are retained in the ingestion
  curriculum record because existing course/project/task tables have no dedicated
  columns for each field.
- Uploaded files remain stored after cancel/confirm to preserve provenance. A reviewed
  retention and cleanup workflow is not implemented.
- The frontend currently allows editing values and ordering and adding projects/tasks;
  deletion and task/project move operations are intentionally limited to avoid
  implicit destructive edits. Project/task descriptions and hours are reviewable.
- The application remains a local single-operator deployment without authentication.

## Handoff

The verified implementation is ready for the requested commit on
`feat/cf-003-chinese-course-ingestion`. Do not merge or begin CF-004 before
independent review.
