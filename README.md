# oniro

Local-first Spanish dream journal built with **FastAPI**, **SQLite**, and a **zero-CDN Progressive Web App**. Streams interpretations word-by-word via Server-Sent Events (SSE) from **Ollama** or any OpenAI-compatible endpoint, tracks recurring dream symbols in a local **Dream Atlas**, and includes a built-in `ONIRO_DEMO=1` mode so you can try it without an LLM.

[![Tests](https://github.com/MgnumX/oniro/actions/workflows/tests.yml/badge.svg)](https://github.com/MgnumX/oniro/actions/workflows/tests.yml)

**Case study:** [mgnumx.github.io/work/oniro](https://mgnumx.github.io/work/oniro/)

![oniro nocturnal UI showing composer, mood chips, Dream Atlas symbol tags, and local demo mode](assets/preview-desktop.png)

## Why oniro

Cloud AI journals send private notes to third-party servers and drop entries when inference times out. `oniro` writes every dream to local SQLite before contacting the model, streams the reading live over SSE, and keeps your session free of external browser requests (zero Google Fonts, zero analytics, zero CDNs).

## Key capabilities

- **Save-first SSE streaming:** `POST /api/dreams/stream` persists the dream first, streams chunks live, and falls back cleanly if the model is offline.
- **Dream Atlas & search:** Extracts recurring motifs (`#agua`, `#puerta`, `#vuelo`, `#espejo`), tracks dream streaks and lucid entries, and filters by text (`/`), mood, or symbol tag.
- **Three Spanish reading lenses:** Switch between `Simbólica`, `Poética`, and `Analítica`, each with explicit non-diagnostic guardrails.
- **Full data ownership:** Edit inline (`PATCH`), undo deletions, export to **JSON** or **Markdown**, and restore JSON backups.
- **Instant demo mode (`ONIRO_DEMO=1`):** Try the complete UI, streaming, and Pattern Atlas locally without installing Ollama.

## Quick start

### Option A: Instant local demo (no LLM needed)

Requires Python 3.11+ and [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync --dev
ONIRO_DEMO=1 uv run oniro
```

Open `http://127.0.0.1:8000` and click **Cargar 4 sueños de ejemplo**.

### Option B: With local Ollama or OpenAI-compatible endpoint

```bash
uv sync --dev
uv run uvicorn src.main:app --reload
```

Optional environment variables: `ONIRO_LLM_BASE` (default `http://localhost:11434`), `ONIRO_MODEL` (default `llama3.2`), `ONIRO_API_KEY`, `ONIRO_DB` (default `oniro.db`), and `ONIRO_DEMO=1`.

### Option C: Docker Compose

```bash
docker compose up --build
```

## API surface

| Method & path | Purpose |
| --- | --- |
| `POST /api/dreams/stream` | Save-first create + live SSE interpretation |
| `POST /api/dreams` | Save-first create (JSON response) |
| `GET /api/dreams` | List/filter dreams (`?q=`, `?tag=`, `?mood=`, `?lucid=`) |
| `PATCH /api/dreams/{id}` | Edit text, mood, lucid flag, or tags |
| `POST /api/dreams/{id}/interpret/stream` | Reinterpret via SSE with selected lens |
| `GET /api/insights` | Recurring symbols, mood counts, and streak |
| `GET /api/dreams/export?format=json\|md` | Download full journal as JSON or Markdown |
| `POST /api/dreams/import` | Restore exported JSON backup |
| `GET /api/health` | Check local LLM or demo mode status |

## Run tests

```bash
uv run pytest -v                                  # 19 backend & SSE tests
node --test tests/web-physics.test.js             # 3 swipe-physics unit tests
uv run --with playwright python tests/verify_browser.py
```

## Status & limits

Active `v2.0.0`. Single-user local architecture without authentication or multi-tenant isolation; `ONIRO_DEMO=1` generates deterministic sample readings labeled as demo mode, not LLM output.

## License

MIT — see [LICENSE](LICENSE).
