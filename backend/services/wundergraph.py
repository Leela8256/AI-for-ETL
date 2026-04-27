"""WunderGraph MCP gateway client (optional)."""
from __future__ import annotations

import os
from typing import Any

import httpx

_BASE = os.getenv("WUNDERGRAPH_BASE_URL", "http://localhost:9991")
_TOKEN = os.getenv("WUNDERGRAPH_TOKEN", "")


def is_available() -> bool:
    try:
        r = httpx.get(f"{_BASE}/health", timeout=1.5)
        return r.status_code == 200
    except Exception:
        return False


def query(operation: str, variables: dict | None = None) -> dict[str, Any]:
    """Execute a GraphQL operation through the router."""
    headers = {"Content-Type": "application/json"}
    if _TOKEN:
        headers["Authorization"] = f"Bearer {_TOKEN}"
    try:
        r = httpx.post(
            f"{_BASE}/graphql",
            headers=headers,
            json={"query": operation, "variables": variables or {}},
            timeout=10,
        )
        return r.json()
    except Exception as e:
        return {"errors": [{"message": str(e)}]}
