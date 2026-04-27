"""Shared pipeline state types."""
from __future__ import annotations

from typing import Any, TypedDict


class Event(TypedDict, total=False):
    type: str          # "log" | "done" | "error"
    tag: str           # "FETCH" | "CLEAN" | "GEN" | "TEST" | "DONE"
    text: str
    sub: str
    run_id: str


class PipelineState(TypedDict, total=False):
    run_id: str
    prompt: str
    scenario: str              # "yc" | "hackernews" | "producthunt" | custom
    warehouse: str             # "ghost" | "postgres" | "snowflake"
    table_name: str
    raw_data: list[dict]
    clean_data: list[dict]
    artifacts: dict[str, Any]  # {"sql": "...", "staging_model": "...", ...}
    events: list[Event]
    error: str
    meta: dict[str, Any]       # counts, timings, etc.
