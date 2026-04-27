"""Guild agent governance wrapper. Degrades silently if GUILD_API_KEY is missing."""
from __future__ import annotations

import os
from typing import Any

import httpx

_KEY = os.getenv("GUILD_API_KEY", "")
_URL = "https://api.guild.ai/v1/events"


def audit(run_id: str, node: str, action: str, result: Any) -> None:
    if not _KEY:
        return
    try:
        httpx.post(
            _URL,
            headers={"Authorization": f"Bearer {_KEY}"},
            json={
                "run_id": run_id,
                "node": node,
                "action": action,
                "result": result,
            },
            timeout=2,
        )
    except Exception:
        pass
