# Changelog

## v2.0.0 - 2026-12-14

- **Live SSE streaming:** Added `POST /api/dreams/stream` and `POST /api/dreams/{id}/interpret/stream` with save-first persistence and offline fallback.
- **Dream Atlas & pattern extraction:** Added `src/patterns.py` and `GET /api/insights` to extract recurring symbols, track lucid dreams, and compute writing streaks.
- **3 interpretation lenses + moods:** Added `mood`, `lucid`, `tags`, and `lens` (`simbolica`, `poetica`, `analitica`) with automatic SQLite migration (`PRAGMA table_info`).
- **Zero-CDN nocturnal UI:** Removed Google Fonts `<link>` tags, added health status pill, search/mood/tag filtering, inline editing (`PATCH`), undo delete, JSON backup import, and 1-click sample seed (`POST /api/dreams/demo-seed`).
- **Demo mode, CLI & Docker:** Added `ONIRO_DEMO=1`, `oniro` CLI entrypoint (`src/cli.py`), `Dockerfile`, and `docker-compose.yml`.
- **Testing:** Expanded to 19 `pytest` tests + 3 JS physics tests + Playwright browser verification (`0` external requests, SSE streaming, XSS guard).

## v1.0.0 - 2026-12-14

- Added `GET /api/dreams?q=` text search across dream entries and interpretations.
- Added Markdown export via `GET /api/dreams/export?format=md` alongside JSON export.
- Added 4 API tests covering search, Markdown export, and invalid format validation (9 pytest + 3 JS tests).
- Added GitHub Actions CI (`Tests` workflow) and `.gitattributes` to mark vendored JS.
