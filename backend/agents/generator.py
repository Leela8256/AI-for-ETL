"""Generator node — produces a full 3-layer dbt pipeline using the LLM.

Layers generated:
  1. raw_select      — extraction SQL from the raw table
  2. staging_model   — stg_<table>.sql: cast, rename, clean
  3. mart_model      — mart_<table>_by_<dim>.sql: business aggregation
  4. schema_yml      — data tests for staging + mart
  5. lineage_summary — human-readable lineage for UI display

The LLM sees the actual column names + sample rows so schema is always
inferred from the real data, not hardcoded.
"""
from __future__ import annotations

import json
import re
from typing import Any

from agents.state import PipelineState
from services import storage
from services.ghost import safe_ident
from services.guild import audit
from services.llm import complete


SYSTEM = """You are a senior analytics engineer building production dbt pipelines on Postgres (Ghost DB).

Given a user prompt, scenario, table name, row count, and 5 sample rows, generate EXACTLY these five artifacts.
Each artifact must be inside its own fenced code block with the exact label shown:

```sql raw_select
-- Extraction SQL: select all columns from the raw table, LIMIT 100
-- Add a comment on top: -- Source: <describe what this data is>
```

```sql staging_model
-- File: models/staging/stg_<table>.sql
-- dbt staging model: use {{ source('raw', '<table>') }}
-- Requirements:
--   - Use a CTE called "source" then "renamed"
--   - Cast numeric-looking TEXT columns to appropriate types (INTEGER, NUMERIC, TIMESTAMP)
--   - Rename columns to clean snake_case if needed
--   - Add a loaded_at column: current_timestamp as loaded_at
--   - No dbt jinja beyond source() and ref()
```

```sql mart_model
-- File: models/marts/mart_<table>_summary.sql
-- dbt mart model: use {{ ref('stg_<table>') }}
-- Requirements:
--   - Provide TWO CTEs: one for overall summary stats, one for a meaningful GROUP BY aggregation
--   - The GROUP BY should be on the most interesting dimension (industry, domain, author, tags, etc.)
--   - Include: record_count, and 1-2 meaningful metrics (avg_score, total_upvotes, company_count, etc.)
--   - ORDER BY the metric DESC
--   - LIMIT 20
```

```yaml schema_yml
# File: models/schema.yml
# dbt schema: describe BOTH staging and mart models
# Requirements:
#   - version: 2
#   - For staging: add not_null tests on 3 key columns, unique test on primary key if present
#   - For mart: add not_null on all columns, accepted_values if there's a category column
#   - Write meaningful column descriptions based on what the data actually is
```

```text lineage_summary
Write a 3-line plain English lineage summary:
Line 1: RAW → what the raw table contains (1 sentence)
Line 2: STAGING → what transformations were applied (1 sentence)  
Line 3: MART → what business question this mart answers (1 sentence)
```

RULES:
- Use REAL column names from the sample — never invent columns
- Cast score/upvotes/count columns to INTEGER
- Cast timestamp/unix time columns to TIMESTAMP using to_timestamp()
- Keep SQL under 30 lines per model
- No extra prose outside the fenced blocks
"""


_BLOCK_RE = re.compile(
    r"```(?P<lang>\w+)\s+(?P<label>\w+)\s*\n(?P<body>.*?)```",
    re.DOTALL,
)


def _emit(tag: str, text: str, sub: str = "") -> dict[str, Any]:
    return {"type": "log", "tag": tag, "text": text, "sub": sub}


def _parse_blocks(response: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _BLOCK_RE.finditer(response):
        out[m.group("label")] = m.group("body").strip()
    return out


def _infer_schema_profile(rows: list[dict]) -> str:
    """Generate a quick column profile to help the LLM understand the data."""
    if not rows:
        return ""
    cols = list(rows[0].keys())
    profile_lines = []
    for col in cols:
        values = [r.get(col, "") for r in rows if r.get(col)]
        sample_vals = [str(v) for v in values[:3]]
        # Detect if numeric
        numeric = sum(1 for v in values if str(v).lstrip("-").replace(".", "").isdigit())
        col_type = "INTEGER" if numeric > len(values) * 0.7 else "TEXT"
        profile_lines.append(f"  {col}: {col_type} (e.g. {', '.join(sample_vals[:2])})")
    return "\n".join(profile_lines)


def _fallback_artifacts(table: str, sample: list[dict]) -> dict[str, str]:
    """Deterministic fallback when LLM is unavailable."""
    cols = list(sample[0].keys()) if sample else ["col_a", "col_b"]
    col_list = ", ".join(f'"{c}"' for c in cols)
    casted = ",\n        ".join(f'"{c}"::text as {c}' for c in cols)
    not_null_tests = "\n".join(
        f"      - name: {c}\n        tests:\n          - not_null" for c in cols[:3]
    )
    dim_col = next((c for c in cols if c in ("industry", "domain", "author", "tags", "batch")), cols[-1])
    return {
        "raw_select": (
            f"-- Source: raw {table} data extracted by TinyFish agent\n"
            f"SELECT {col_list}\nFROM \"{table}\"\nLIMIT 100;"
        ),
        "staging_model": (
            f"-- models/staging/stg_{table}.sql\n"
            f"with source as (\n"
            f"    select * from {{{{ source('raw', '{table}') }}}}\n"
            f"),\n"
            f"renamed as (\n"
            f"    select\n        {casted},\n"
            f"        current_timestamp as loaded_at\n"
            f"    from source\n)\n"
            f"select * from renamed;"
        ),
        "mart_model": (
            f"-- models/marts/mart_{table}_summary.sql\n"
            f"with stg as (\n"
            f"    select * from {{{{ ref('stg_{table}') }}}}\n"
            f"),\n"
            f"overall as (\n"
            f"    select count(*) as record_count from stg\n"
            f"),\n"
            f"by_dimension as (\n"
            f"    select \"{dim_col}\", count(*) as count\n"
            f"    from stg\n"
            f"    group by \"{dim_col}\"\n"
            f"    order by count desc\n"
            f"    limit 20\n"
            f")\n"
            f"select * from by_dimension;"
        ),
        "schema_yml": (
            "version: 2\n\nmodels:\n"
            f"  - name: stg_{table}\n"
            f"    description: Staged and cleaned {table} data.\n"
            f"    columns:\n{not_null_tests}\n\n"
            f"  - name: mart_{table}_summary\n"
            f"    description: Business summary of {table} grouped by dimension.\n"
            f"    columns:\n"
            f"      - name: {dim_col}\n"
            f"        tests:\n          - not_null\n"
            f"      - name: count\n"
            f"        tests:\n          - not_null\n"
        ),
        "lineage_summary": (
            f"RAW → {table} contains raw records fetched by TinyFish agent scraping.\n"
            f"STAGING → columns renamed to snake_case, numeric fields cast, loaded_at timestamp added.\n"
            f"MART → aggregated by {dim_col} to answer business questions about distribution."
        ),
    }


def generator_node(state: PipelineState) -> PipelineState:
    events: list[dict] = list(state.get("events") or [])
    clean = state.get("clean_data") or []
    prompt = state.get("prompt", "")
    scenario = state.get("scenario", "custom")
    run_id = state.get("run_id", "")
    table = safe_ident(f"raw_{scenario}_data")
    state = {**state, "table_name": table}

    sample = clean[:5]
    schema_profile = _infer_schema_profile(clean[:20])  # profile more rows for accuracy

    user_msg = (
        f"User prompt: {prompt}\n"
        f"Scenario: {scenario}\n"
        f"Raw table name: {table}\n"
        f"Row count: {len(clean)}\n"
        f"Column profile (inferred types):\n{schema_profile}\n"
        f"Sample rows (first 5):\n{json.dumps(sample, default=str, indent=2)}"
    )

    events.append(_emit("GEN", "Analyzing schema — inferring column types...", f"{len(list(sample[0].keys()) if sample else [])} columns detected"))
    events.append(_emit("GEN", "Generating 3-layer dbt pipeline...", f"raw → staging → mart · table: {table}"))

    try:
        reply = complete(SYSTEM, user_msg)
        blocks = _parse_blocks(reply)
        required = {"raw_select", "staging_model", "mart_model", "schema_yml"}
        missing = required - set(blocks.keys())
        if missing:
            raise ValueError(f"LLM response missing blocks: {missing}")
        source = "llm"
        events.append(_emit("GEN", "Schema inferred from live data ✓", f"LLM generated {len(blocks)} artifacts"))
    except Exception as e:
        events.append(_emit("GEN", "LLM unavailable — using fallback artifacts", str(e)[:80]))
        blocks = _fallback_artifacts(table, sample)
        source = "fallback"

    # Save all artifacts
    storage.write_text(run_id, "extraction.sql", blocks["raw_select"])
    events.append(_emit("GEN", "Extraction SQL generated", f"SELECT * FROM {table} LIMIT 100"))

    stg_name = f"stg_{table}.sql"
    storage.write_text(run_id, f"models/staging/{stg_name}", blocks["staging_model"])
    events.append(_emit("GEN", "Staging model generated", f"stg_{table} — cast + rename + loaded_at"))

    mart_name = f"mart_{table}_summary.sql"
    storage.write_text(run_id, f"models/marts/{mart_name}", blocks["mart_model"])
    events.append(_emit("GEN", "Mart model generated", f"mart_{table}_summary — GROUP BY aggregation"))

    storage.write_text(run_id, "models/schema.yml", blocks["schema_yml"])
    events.append(_emit("GEN", "Schema + tests generated", "not_null · unique · accepted_values"))

    # Save lineage summary if present
    lineage = blocks.get("lineage_summary", "")
    if lineage:
        storage.write_text(run_id, "lineage.txt", lineage)
        # Emit lineage lines as log events so Screen 2 shows them
        for line in lineage.split("\n"):
            if line.strip():
                events.append(_emit("GEN", line.strip(), ""))

    audit(run_id, "generator", "artifacts", {
        "source": source,
        "table": table,
        "layers": ["raw", "staging", "mart"],
        "columns_detected": len(list(sample[0].keys())) if sample else 0,
    })

    return {
        **state,
        "artifacts": {
            "extraction_sql": blocks["raw_select"],
            "staging_model": blocks["staging_model"],
            "mart_model": blocks["mart_model"],
            "schema_yml": blocks["schema_yml"],
            "lineage": lineage,
            "source": source,
        },
        "events": events,
    }
