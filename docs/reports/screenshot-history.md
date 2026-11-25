# Screenshot History Delivery Evidence

Status: implementation, automated verification, and Windows desktop acceptance complete. The user confirmed acceptance on 2026-11-21; this documentation update did not repeat interactive testing.

## Delivered behavior

- Successful user-selected region captures are archived immediately as full resolution PNG files, independent of OCR success. Cancelled and failed captures are not archived.
- SQLite stores a generated ID, capture timestamp, relative path, and dimensions. The original image stays under the application local data directory; neither OCR text nor question/answer content is stored or uploaded.
- History opens from the extensible pet popup. Users can browse recent records, open the original image, and delete one record after confirmation. There is no clear-all action. Settings and appearance entries remain disabled placeholders.
- Records older than 90 days are pruned during save/list access. Delete and startup recovery use a same-directory tombstone so interrupted metadata/file updates can be recovered.
- Database and file operations run on one owned Qt worker thread. Application shutdown waits asynchronously for both OCR and history workers to stop.

## Storage location

On the current Windows environment, after setting organization and application names to `ZhihuKanshanPet`, `QStandardPaths.AppLocalDataLocation` resolved to:

`C:/Users/wei/AppData/Local/ZhihuKanshanPet/ZhihuKanshanPet`

Images are stored below `screenshots/`; the SQLite database is `history.sqlite3`. This path is environment-specific and may differ for another Windows account or packaged application identity.

## Verification evidence

- Baseline before implementation: `uv run --locked pytest -q` — 135 passed.
- Final automated regression: `uv run --locked pytest -q` — 166 passed in 21.77 seconds on Windows, Python 3.12.13, pytest 9.2.0, Qt offscreen platform.
- `uv run --locked ruff check .` — passed.
- `uv run --locked ruff format --check .` — passed, 60 files already formatted.
- `uv lock --check` — passed; no dependency or lockfile changes.
- Focused tests cover domain validation, PNG round-trip, exact 90-day retention boundary, single-record deletion, corrupt/missing image visibility, database delete failure rollback, interrupted delete recovery, thread confinement, worker shutdown, capture cancellation/failure, OCR failure independence, popup placement/Escape/outside dismissal, history refresh and unreadable-image feedback, preview, and delete confirmation/cancellation.
- Synthetic local I/O measurement used a generated 1920 × 1080 RGB noise image (6,232,972 byte PNG) in a temporary local directory: save 235.4 ms, list 0.2 ms, load 15.1 ms, delete 10.2 ms. This is a single synthetic measurement, not a performance guarantee; it does not measure steady-state CPU or memory.
- The final full pytest run includes existing real OCR worker and capture/OCR regressions. No production screenshot or user data was used.

## Windows desktop acceptance

The user confirmed that Windows manual acceptance passed. This report records that confirmation; it does not claim a new interactive test was run during this documentation update. Automated Qt tests do not replace interactive desktop checks for other display configurations, packaging, or future UI changes.

## Follow-on extensions and dependencies

- Menu visual polish can build on the existing custom popup and is independent of OCR and history persistence as long as the existing actions remain wired.
- History thumbnails can be derived from the persisted original PNG. Thumbnail deletion/rebuild must follow the source record's single-delete and 90-day expiry lifecycle.
- Question/answer history depends on the future knowledge-service integration and an approved data-retention policy. Link those fields to the screenshot record ID and reuse its original image rather than duplicating it.
- General settings need a separately approved setting schema, defaults, persistence format, validation, and UI before the placeholder becomes active.
- Pet appearance/dress-up needs an authorized asset catalog and an approved selection/switching contract; it should use the existing character/animation subsystem, not the screenshot-history repository.

## Change inventory

New implementation: `domain/history.py`, `application/history_controller.py`, `infrastructure/history/sqlite_history_repository.py`, `ui/pet_action_menu.py`, and `ui/screenshot_history_window.py`.

Integration: `app.py`, `application/app_controller.py`, `application/question_controller.py`, and `ui/pet_window.py`.

Tests: history domain/repository/controller, capture-history integration, menu/history UI, app lifecycle, app entrypoint, and pet window regressions.
