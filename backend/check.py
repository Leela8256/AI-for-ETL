"""Sanity check for Pipeline Copilot backend setup.

Run from the backend/ directory inside the venv:
    python check.py

Exits 0 if the required bits are reachable, 1 otherwise.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv


def _ok(msg: str) -> None:
    print(f"  ✓ {msg}")


def _warn(msg: str) -> None:
    print(f"  ⚠ {msg}")


def _err(msg: str) -> None:
    print(f"  ✗ {msg}")


def main() -> int:
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    load_dotenv()  # backend/.env fallback

    required = 0
    passed = 0

    print("== Pipeline Copilot check ==")

    # LLM
    required += 1
    if os.getenv("OPENAI_API_KEY") or os.getenv("GROQ_API_KEY"):
        try:
            from services.llm import complete

            resp = complete("Respond with exactly: OK", "ping")
            if "OK" in resp.upper():
                _ok("LLM reachable (OpenAI or Groq)")
                passed += 1
            else:
                _warn(f"LLM reachable but unexpected reply: {resp[:60]}")
                passed += 1
        except Exception as e:
            _err(f"LLM call failed: {e}")
    else:
        _err("No LLM key — set OPENAI_API_KEY or GROQ_API_KEY in .env")

    # Ghost
    required += 1
    if os.getenv("GHOST_DATABASE_URL"):
        try:
            from services.ghost import run_query

            v = run_query("SELECT version();")
            _ok(f"Ghost Postgres connected — {v[0][0][:40] if v else 'ok'}")
            passed += 1
        except Exception as e:
            _err(f"Ghost connection failed: {e}")
    else:
        _err("GHOST_DATABASE_URL not set — run `ghost create --name pipeline-copilot --json`")

    # TinyFish
    required += 1
    if shutil.which("tinyfish"):
        _ok("TinyFish CLI present on PATH")
        passed += 1
    else:
        _warn("TinyFish CLI missing — scraper will use fallback data")
        passed += 1  # not strictly blocking

    # Redis (optional)
    try:
        from services.redis_cache import is_available

        if is_available():
            _ok("Redis reachable (caching enabled)")
        else:
            _warn("Redis not reachable — caching disabled (ok)")
    except Exception as e:
        _warn(f"Redis check errored: {e}")

    # WunderGraph (optional)
    try:
        from services.wundergraph import is_available as wg_up

        if wg_up():
            _ok("WunderGraph router reachable")
        else:
            _warn("WunderGraph router not reachable — using direct service calls (ok)")
    except Exception as e:
        _warn(f"WunderGraph check errored: {e}")

    # Graph import sanity
    try:
        from agents.orchestrator import GRAPH  # noqa: F401

        _ok("LangGraph compiled successfully")
    except Exception as e:
        _err(f"LangGraph import failed: {e}")
        return 1

    print(f"\n{passed}/{required} required checks passed.")
    return 0 if passed == required else 1


if __name__ == "__main__":
    sys.exit(main())
