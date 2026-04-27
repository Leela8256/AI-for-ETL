"""Local artifact storage. Writes generated SQL, dbt models, and test manifests."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent / "artifacts"


def run_dir(run_id: str) -> Path:
    p = _ROOT / run_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def write_text(run_id: str, relpath: str, contents: str) -> str:
    path = run_dir(run_id) / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents, encoding="utf-8")
    return str(path)


def write_json(run_id: str, relpath: str, data: Any) -> str:
    return write_text(run_id, relpath, json.dumps(data, indent=2, default=str))


def read_text(run_id: str, relpath: str) -> str | None:
    path = run_dir(run_id) / relpath
    if not path.exists():
        return None
    return path.read_text(encoding="utf-8")


def list_artifacts(run_id: str) -> list[str]:
    base = run_dir(run_id)
    return [str(p.relative_to(base)) for p in base.rglob("*") if p.is_file()]
