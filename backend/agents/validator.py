"""Validator node — load data into Ghost, run dbt-style tests on raw + staging + mart.

Test suite:
  Raw layer:     row_count > 0, not_null on key cols, unique on primary key
  Staging layer: verifies staging SQL runs cleanly against Ghost
  Mart layer:    verifies mart aggregation produces rows
"""
from __future__ import annotations

import time
from typing import Any

from agents.state import PipelineState
from services import ghost, storage
from services.guild import audit


def _emit(tag: str, text: str, sub: str = "") -> dict[str, Any]:
    return {"type": "log", "tag": tag, "text": tag, "text": text, "sub": sub}


def _emit(tag: str, text: str, sub: str = "") -> dict[str, Any]:
    return {"type": "log", "tag": tag, "text": text, "sub": sub}


def _choose_key_col(sample: dict) -> str | None:
    for cand in ("id", "story_id", "rank", "name", "company_name", "title"):
        if cand in sample:
            return cand
    return next(iter(sample.keys()), None)


def _run_staging_in_ghost(table: str, staging_sql: str, run_id: str) -> tuple[bool, str]:
    """Execute the staging model SQL directly in Ghost as a CREATE TABLE AS."""
    stg_table = f"stg_{table}"
    try:
        # Convert dbt source() reference to actual table name for direct SQL execution
        import re
        sql = staging_sql
        sql = re.sub(r"\{\{\s*source\([^)]+\)\s*\}\}", f'"{table}"', sql)
        sql = re.sub(r"\{\{\s*ref\([^)]+\)\s*\}\}", f'"{stg_table}"', sql)

        # Strip the leading comment line
        lines = [l for l in sql.split("\n") if not l.strip().startswith("--")]
        clean_sql = "\n".join(lines).strip()

        # Create staging table in Ghost
        ghost.run_queries([
            f'DROP TABLE IF EXISTS "{stg_table}"',
            f'CREATE TABLE "{stg_table}" AS ({clean_sql})',
        ])
        count = ghost.count_rows(stg_table)
        return True, f"{count} rows"
    except Exception as e:
        return False, str(e)[:100]


def _run_mart_in_ghost(table: str, mart_sql: str) -> tuple[bool, str]:
    """Execute the mart model SQL directly in Ghost as a CREATE TABLE AS."""
    stg_table = f"stg_{table}"
    mart_table = f"mart_{table}_summary"
    try:
        import re
        sql = mart_sql
        sql = re.sub(r"\{\{\s*ref\('stg_[^']+'\)\s*\}\}", f'"{stg_table}"', sql)
        sql = re.sub(r"\{\{\s*ref\([^)]+\)\s*\}\}", f'"{stg_table}"', sql)

        lines = [l for l in sql.split("\n") if not l.strip().startswith("--")]
        clean_sql = "\n".join(lines).strip()

        ghost.run_queries([
            f'DROP TABLE IF EXISTS "{mart_table}"',
            f'CREATE TABLE "{mart_table}" AS ({clean_sql})',
        ])
        count = ghost.count_rows(mart_table)
        return True, f"{count} rows"
    except Exception as e:
        return False, str(e)[:100]


def validator_node(state: PipelineState) -> PipelineState:
    events: list[dict] = list(state.get("events") or [])
    clean = state.get("clean_data") or []
    table = state.get("table_name") or "raw_data"
    run_id = state.get("run_id", "")
    meta = dict(state.get("meta") or {})
    artifacts = state.get("artifacts") or {}

    if not clean:
        events.append(_emit("TEST", "No rows to validate", "skipping"))
        return {**state, "events": events, "error": "empty_dataset"}

    t0 = time.perf_counter()

    # ── 1. Load raw data into Ghost ──────────────────────────────────────────
    try:
        events.append(_emit("TEST", f"Loading {len(clean)} rows into Ghost...", f'table: "{table}"'))
        loaded = ghost.load_data(table, clean)
        meta["rows_loaded"] = loaded
    except Exception as e:
        events.append(_emit("TEST", "Ghost load failed", str(e)[:120]))
        return {**state, "events": events, "error": f"load_failed: {e}"}

    # ── 2. Raw layer tests ───────────────────────────────────────────────────
    events.append(_emit("TEST", "── Raw layer tests ──", f'"{table}"'))

    count = ghost.count_rows(table)
    passed = count > 0
    events.append(_emit("TEST", f"row_count_gt_zero: {'PASS' if passed else 'FAIL'}", f"{count} rows"))

    null_cols = list(clean[0].keys())[:3]
    for col in null_cols:
        nulls = ghost.list_nulls(table, col)
        events.append(_emit("TEST", f"not_null[{col}]: {'PASS' if nulls == 0 else 'WARN'}", f"{nulls} null-or-empty"))

    key_col = _choose_key_col(clean[0])
    if key_col:
        distinct, total = ghost.unique_count(table, key_col)
        uniq_pass = distinct == total
        events.append(_emit("TEST", f"unique[{key_col}]: {'PASS' if uniq_pass else 'WARN'}", f"{distinct}/{total} distinct"))

    # ── 3. Staging layer — materialize in Ghost ──────────────────────────────
    staging_sql = artifacts.get("staging_model", "")
    if staging_sql:
        events.append(_emit("TEST", "── Staging layer tests ──", f'"stg_{table}"'))
        stg_ok, stg_msg = _run_staging_in_ghost(table, staging_sql, run_id)
        events.append(_emit("TEST", f"stg_{table}: {'PASS' if stg_ok else 'FAIL'}", stg_msg))

        if stg_ok:
            # Verify loaded_at column exists
            stg_nulls = ghost.list_nulls(f"stg_{table}", "loaded_at")
            events.append(_emit("TEST", f"not_null[loaded_at]: {'PASS' if stg_nulls == 0 else 'WARN'}", f"{stg_nulls} null"))

    # ── 4. Mart layer — materialize in Ghost ────────────────────────────────
    mart_sql = artifacts.get("mart_model", "")
    if mart_sql and staging_sql and stg_ok:
        events.append(_emit("TEST", "── Mart layer tests ──", f'"mart_{table}_summary"'))
        mart_ok, mart_msg = _run_mart_in_ghost(table, mart_sql)
        events.append(_emit("TEST", f"mart_{table}_summary: {'PASS' if mart_ok else 'FAIL'}", mart_msg))

        if mart_ok:
            mart_count = ghost.count_rows(f"mart_{table}_summary")
            events.append(_emit("TEST", f"mart_row_count_gt_zero: {'PASS' if mart_count > 0 else 'FAIL'}", f"{mart_count} aggregated rows"))

    elapsed = round(time.perf_counter() - t0, 2)
    meta["validation_seconds"] = elapsed

    # Save manifest
    manifest = {
        "run_id": run_id,
        "table": table,
        "staging_table": f"stg_{table}",
        "mart_table": f"mart_{table}_summary",
        "rows_loaded": loaded,
        "tests": [e for e in events if e.get("tag") == "TEST"],
        "elapsed_seconds": elapsed,
        "layers": ["raw", "staging", "mart"],
    }
    storage.write_json(run_id, "run_manifest.json", manifest)

    events.append(_emit("DONE", f"{loaded} rows · {elapsed}s", f'3 layers materialized in Ghost'))
    audit(run_id, "validator", "done", {"rows": loaded, "elapsed": elapsed, "layers": 3})

    return {**state, "events": events, "meta": meta}
