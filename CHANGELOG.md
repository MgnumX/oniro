# Changelog

## v1.0.0 - 2026-12-14

- Added `GET /api/dreams?q=...` text search across dream entries and interpretations.
- Added Markdown export via `GET /api/dreams/export?format=md` alongside JSON export.
- Added 4 API tests covering search, Markdown export, and invalid format validation (9 pytest + 3 JS tests).
- Added GitHub Actions CI (`Tests` workflow) and `.gitattributes` to mark vendored JS.
