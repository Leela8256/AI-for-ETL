"""Redis semantic cache. Silently no-ops if Redis is unavailable."""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Optional


def _client():
    import redis

    return redis.Redis.from_url(
        os.getenv("REDIS_URL", "redis://localhost:6379"),
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )


def _key(prompt: str, scenario: str) -> str:
    h = hashlib.md5(f"{prompt}:{scenario}".encode()).hexdigest()
    return f"pipeline:cache:{h}"


def get_cached(prompt: str, scenario: str) -> Optional[dict]:
    try:
        raw = _client().get(_key(prompt, scenario))
        return json.loads(raw) if raw else None
    except Exception:
        return None


def set_cached(prompt: str, scenario: str, artifacts: dict, ttl: int = 3600) -> None:
    try:
        _client().setex(_key(prompt, scenario), ttl, json.dumps(artifacts))
    except Exception:
        pass


def store_run_meta(run_id: str, meta: dict) -> None:
    try:
        c = _client()
        c.hset("pipeline:runs", run_id, json.dumps(meta))
        c.expire("pipeline:runs", 86400)
    except Exception:
        pass


def get_run_meta(run_id: str) -> Optional[dict]:
    try:
        raw = _client().hget("pipeline:runs", run_id)
        return json.loads(raw) if raw else None
    except Exception:
        return None


def is_available() -> bool:
    try:
        return bool(_client().ping())
    except Exception:
        return False
