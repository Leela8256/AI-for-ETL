"""FastAPI entrypoint — streams pipeline events over SSE."""
from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

# Load .env from repo root (one directory up) and from backend/.env as fallback.
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv()

from agents.orchestrator import GRAPH  # noqa: E402
from services import redis_cache, storage  # noqa: E402
from services.ghost import count_rows  # noqa: E402

app = FastAPI(title="Pipeline Copilot", version="0.1.0")

cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Source URL map — shown in UI so judges see what raw unstructured data we scraped
SCENARIO_SOURCES = {
    "yc":          "https://www.ycombinator.com/companies",
    "hackernews":  "https://news.ycombinator.com",
    "producthunt": "https://www.producthunt.com",
    "hn_bulk":     "https://hacker-news.firebaseio.com/v0/topstories.json",
}


class RunRequest(BaseModel):
    prompt: str
    scenario: str = "yc"
    warehouse: str = "ghost"


class AskRequest(BaseModel):
    question: str


@app.get("/health")
def health() -> dict[str, Any]:
    providers = {
        "openai": bool(os.getenv("OPENAI_API_KEY")),
        "groq": bool(os.getenv("GROQ_API_KEY")),
    }
    ghost_ok = False
    try:
        from services import ghost as ghost_svc
        with ghost_svc.get_conn():
            ghost_ok = True
    except Exception:
        ghost_ok = False

    return {
        "status": "ok",
        "llm_providers": providers,
        "ghost": ghost_ok,
        "redis": redis_cache.is_available(),
        "tinyfish": bool(os.getenv("TINYFISH_API_KEY")) or _tinyfish_cli_present(),
    }


def _tinyfish_cli_present() -> bool:
    import shutil
    return shutil.which("tinyfish") is not None


@app.get("/runs/{run_id}/artifacts")
def get_artifacts(run_id: str) -> dict[str, Any]:
    files = storage.list_artifacts(run_id)
    contents = {f: storage.read_text(run_id, f) for f in files}
    return {"run_id": run_id, "files": files, "contents": contents}


@app.get("/runs/{run_id}/preview")
def get_preview(run_id: str, limit: int = 50) -> dict[str, Any]:
    meta = redis_cache.get_run_meta(run_id) or {}
    table = meta.get("table_name")
    scenario = meta.get("scenario", "")

    if not table:
        manifest = storage.read_text(run_id, "run_manifest.json")
        if manifest:
            try:
                table = json.loads(manifest).get("table")
            except Exception:
                table = None
    if not table:
        return {"run_id": run_id, "rows": [], "columns": [], "count": 0}
    try:
        from services.ghost import run_query_with_columns, safe_ident
        safe = safe_ident(table)
        result = run_query_with_columns(f'SELECT * FROM "{safe}" LIMIT {int(limit)}')
        total = count_rows(safe)
        return {
            "run_id": run_id,
            "table": safe,
            "count": total,
            "columns": result["columns"],
            "rows": result["rows"],
            "source_url": SCENARIO_SOURCES.get(scenario, ""),
            "scenario": scenario,
        }
    except Exception as e:
        return {"run_id": run_id, "error": str(e)}


@app.post("/runs/{run_id}/ask")
def ask_data(run_id: str, req: AskRequest) -> dict[str, Any]:
    """Natural language query — LLM generates SQL, runs against Ghost, returns results."""
    meta = redis_cache.get_run_meta(run_id) or {}
    table = meta.get("table_name")

    if not table:
        return {"error": "No table found for this run."}

    try:
        from services.ghost import run_query_with_columns, safe_ident, get_conn
        from services.llm import complete
        safe = safe_ident(table)

        # Get schema from Ghost
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute(f"""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = '{safe}'
                ORDER BY ordinal_position
            """)
            schema_rows = cur.fetchall()

        schema_desc = "\n".join(f"  {r[0]} ({r[1]})" for r in schema_rows)

        system = f"""You are a Postgres SQL expert. Given a question, write a single SQL SELECT query.
Table name: "{safe}"
Columns:
{schema_desc}

Rules:
- Return ONLY the raw SQL query — no explanation, no markdown, no backticks
- Use double quotes for all column and table identifiers
- LIMIT to 20 rows unless question asks for aggregation (then no limit needed)
- For numeric text columns like score/upvotes, cast to INTEGER: "score"::INTEGER
- Keep it simple and correct"""

        sql = complete(system, f"Question: {req.question}").strip()
        sql = sql.replace("```sql", "").replace("```", "").strip()

        result = run_query_with_columns(sql)

        return {
            "question": req.question,
            "sql": sql,
            "columns": result["columns"],
            "rows": result["rows"],
            "row_count": len(result["rows"]),
        }

    except Exception as e:
        return {"error": str(e), "question": req.question}


@app.post("/run")
async def run_pipeline(req: RunRequest):
    """Start a pipeline and stream events over SSE as they happen."""
    run_id = uuid.uuid4().hex[:12]
    initial: dict[str, Any] = {
        "run_id": run_id,
        "prompt": req.prompt,
        "scenario": req.scenario,
        "warehouse": req.warehouse,
        "events": [],
        "meta": {"started_at": time.time()},
    }

    async def event_stream():
        yield _sse({
            "type": "log",
            "tag": "INIT",
            "text": "Pipeline starting",
            "sub": f"run_id: {run_id}",
            "run_id": run_id,
        })

        emitted = 0
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def drain_events(state: dict[str, Any]) -> None:
            nonlocal emitted
            all_events = state.get("events") or []
            for ev in all_events[emitted:]:
                ev = dict(ev)
                ev.setdefault("run_id", run_id)
                loop.call_soon_threadsafe(queue.put_nowait, ev)
            emitted = len(all_events)

        def run_graph_sync() -> dict[str, Any]:
            result: dict[str, Any] = {}
            for step_state in GRAPH.stream(initial, stream_mode="values"):
                drain_events(step_state)
                result = step_state
            loop.call_soon_threadsafe(queue.put_nowait, {"__done__": True, "state": result})
            return result

        graph_task = asyncio.create_task(asyncio.to_thread(run_graph_sync))

        final: dict[str, Any] = {}
        try:
            while True:
                item = await queue.get()
                if isinstance(item, dict) and item.get("__done__"):
                    final = item.get("state") or {}
                    break
                yield _sse(item)
        except asyncio.CancelledError:
            graph_task.cancel()
            raise

        await graph_task

        meta = final.get("meta") or {}
        table = final.get("table_name")
        if table:
            meta["table_name"] = table
        redis_cache.store_run_meta(run_id, {
            "table_name": table,
            **meta,
            "prompt": req.prompt,
            "scenario": req.scenario,
        })

        if final.get("error"):
            yield _sse({"type": "error", "message": final["error"], "run_id": run_id})
        else:
            yield _sse({"type": "done", "run_id": run_id, "table": table, "meta": meta})

    return EventSourceResponse(event_stream())


def _sse(payload: dict[str, Any]) -> dict[str, str]:
    return {"data": json.dumps(payload)}
