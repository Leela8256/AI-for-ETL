"""Cleaner node — normalize column names, strip whitespace, drop empty rows."""
from __future__ import annotations

import re
from typing import Any

from agents.state import PipelineState
from services.guild import audit

_IDENT = re.compile(r"[^a-z0-9]+")


def _emit(tag: str, text: str, sub: str = "") -> dict[str, Any]:
    return {"type": "log", "tag": tag, "text": text, "sub": sub}


def _norm_key(key: str) -> str:
    k = _IDENT.sub("_", key.lower()).strip("_")
    return k or "col"


def _clean_row(row: dict) -> dict:
    out: dict[str, Any] = {}
    for k, v in row.items():
        out[_norm_key(k)] = (v if v is None else str(v).strip())
    return out


def cleaner_node(state: PipelineState) -> PipelineState:
    events: list[dict] = list(state.get("events") or [])
    raw = state.get("raw_data") or []
    run_id = state.get("run_id", "")

    events.append(_emit("CLEAN", "Normalizing columns and trimming whitespace...", f"{len(raw)} input rows"))

    cleaned = [_clean_row(r) for r in raw]
    cleaned = [r for r in cleaned if any(v for v in r.values())]

    # Deduplicate on whatever looks like a name/title/id column.
    dedupe_key = None
    if cleaned:
        for candidate in ("id", "name", "company_name", "title", "rank"):
            if candidate in cleaned[0]:
                dedupe_key = candidate
                break

    if dedupe_key:
        seen: set[str] = set()
        dedup: list[dict] = []
        for r in cleaned:
            k = r.get(dedupe_key, "")
            if k and k in seen:
                continue
            if k:
                seen.add(k)
            dedup.append(r)
        cleaned = dedup

    removed = len(raw) - len(cleaned)
    events.append(
        _emit("CLEAN", f"{len(cleaned)} clean rows", f"{removed} dropped · dedup by {dedupe_key or 'n/a'}")
    )

    audit(run_id, "cleaner", "normalize", {"in": len(raw), "out": len(cleaned)})

    return {**state, "clean_data": cleaned, "events": events}
