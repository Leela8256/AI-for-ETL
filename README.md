# Pipeline Copilot

Demo app that turns a natural-language prompt into a **scraped dataset**, **dbt-style SQL artifacts** (raw → staging → mart), and **live validation** in PostgreSQL, with a **React** UI that streams progress over **Server-Sent Events (SSE)**.


## What it does

1. **Scrape** — Pulls data for a fixed scenario (YC companies, Hacker News, Product Hunt, or bulk HN via Firebase API). Web scenarios use the [TinyFish](https://tinyfish.io/) CLI (`tinyfish agent run …`) when installed; `hn_bulk` uses the public HN API.
2. **Clean** — Normalizes rows for loading.
3. **Generate** — An LLM produces fenced artifacts: `raw_select`, `staging_model`, `mart_model`, `schema_yml`, and a plain-text `lineage_summary`.
4. **Validate** — Loads the raw table into **Ghost** (Postgres), materializes staging and mart SQL (with dbt macros rewritten for plain Postgres), runs checks, and writes run artifacts to disk.

The backend is a **LangGraph** `StateGraph`: `scraper` → `cleaner` → `generator` → `validator`.

## Tech stack

| Layer | Stack |
|--------|--------|
| API | [FastAPI](https://fastapi.tiangolo.com/), [sse-starlette](https://github.com/sysid/sse-starlette) |
| Orchestration | [LangGraph](https://github.com/langchain-ai/langgraph), LangChain |
| LLM | OpenAI or Groq (via `LLM_PROVIDER` and keys in `.env`) |
| Warehouse | PostgreSQL (`GHOST_DATABASE_URL`) — intended for [Ghost](https://github.com/ghostty-org/ghost) / compatible Postgres |
| Cache / history | Optional [Redis](https://redis.io/) for run metadata and instant replay |
| UI | React 18, Vite 5, TypeScript, Zustand |

Optional integrations referenced in code: WunderGraph, Guild audit hooks, local artifact `STORAGE_PROVIDER=local`.

## Repository layout

```
backend/          # FastAPI app (run from here)
  agents/         # LangGraph nodes + shared state
  services/       # LLM, Ghost, Redis, storage, etc.
  main.py         # Routes + SSE /run stream
  requirements.txt
  Dockerfile      # Chainguard Python image, uvicorn on 8000
frontend/         # Vite + React SPA
  src/
.github/          # Copilot / tooling notes
```

**Note:** The upstream repo may include a root `venv/` and `Archive.zip`. For your own clone, prefer creating `backend/venv` (or a project venv) and add/commit only source — not virtualenv binaries.

## Prerequisites

- **Python 3.10+** (repo tooling targets modern Python; verify against `requirements.txt`).
- **Node.js 18+** for the frontend.
- **PostgreSQL** reachable via `GHOST_DATABASE_URL` (example in `.env.example` uses Timescale Cloud-style host).
- **LLM API key** — `OPENAI_API_KEY` and/or `GROQ_API_KEY` per `LLM_PROVIDER`.
- **TinyFish CLI** (optional but needed for `yc`, `hackernews`, `producthunt` web extraction): install so `tinyfish` is on `PATH`, or set `TINYFISH_API_KEY` as documented in backend env.
- **Redis** (optional): enables `/runs/history`, replay, and cached run meta.

## Configuration

1. Copy env template and fill in secrets:

   ```bash
   cp backend/.env.example .env
   ```

   The API loads `.env` from the **repository root** (parent of `backend/`) first, then the process environment.

2. Important variables (see `backend/.env.example` for the full list):

   - `LLM_PROVIDER`, `OPENAI_API_KEY` / `GROQ_API_KEY`, models
   - `GHOST_DATABASE_URL` (required for load + preview)
   - `REDIS_URL` (optional)
   - `CORS_ORIGINS` — default `http://localhost:5173`
   - `PORT` — default `8000`

## Run locally

**Backend** (from `backend/`):

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Sanity check:

```bash
cd backend
python check.py
```

**Frontend** (from `frontend/`):

```bash
cd frontend
npm install
npm run dev
```

Open the URL Vite prints (default **http://127.0.0.1:5173**). The client uses `VITE_API_URL` if set, otherwise **http://127.0.0.1:8000** for the streaming `/run` call. Ensure `CORS_ORIGINS` includes your dev origin.

## Docker (backend only)

From `backend/`:

```bash
docker build -t pipeline-copilot-api .
docker run --env-file ../.env -p 8000:8000 pipeline-copilot-api
```

## HTTP API (summary)

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/health` | LLM keys present, Ghost connectivity, Redis, TinyFish |
| POST | `/run` | Start pipeline; **SSE** stream of `log` / `done` / `error` events |
| GET | `/runs/history` | Recent runs (Redis) |
| GET | `/runs/{id}/artifacts` | Saved text artifacts for a run |
| GET | `/runs/{id}/preview` | Sample rows from the raw table in Ghost |
| GET | `/runs/{id}/tables` | Raw / staging / mart previews |
| GET | `/runs/{id}/replay` | Cached meta + artifacts + preview |
| POST | `/runs/{id}/ask` | Natural language → SQL → query results |

## Scenarios

Defined in `backend/main.py` (`SCENARIO_SOURCES` / `SCENARIO_LIMITS`) and the scraper:

| ID | Source |
|----|--------|
| `yc` | Y Combinator companies |
| `hackernews` | HN front page |
| `producthunt` | Product Hunt |
| `hn_bulk` | HN Firebase `topstories` API |

Default row limits keep demos fast; `RunRequest.limit` overrides when `> 0`.

## Development notes

- **SSE parsing** in `frontend/src/sse.ts` normalizes `\r\n` so browser clients receive discrete events reliably.
- **Guild** / **WunderGraph** hooks are optional; core flows work with LLM + Ghost + storage.
- GitHub Copilot context for related “RocketRide” pipeline docs lives under `.github/copilot-instructions.md` (points to `.rocketride/docs/` if present in your checkout).

## License

No license file was present in the upstream repository at the time this README was written. Confirm with the maintainers before redistributing or reusing the code.
