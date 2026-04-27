"""LLM client with OpenAI primary / Groq fallback."""
from __future__ import annotations

import os
from typing import Optional


def _openai_complete(system: str, user: str, model: Optional[str] = None) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    resp = client.chat.completions.create(
        model=model or os.getenv("OPENAI_MODEL", "gpt-4o"),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    return resp.choices[0].message.content or ""


def _groq_complete(system: str, user: str, model: Optional[str] = None) -> str:
    from groq import Groq

    client = Groq(api_key=os.getenv("GROQ_API_KEY"))
    resp = client.chat.completions.create(
        model=model or os.getenv("GROQ_MODEL", "llama3-70b-8192"),
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    return resp.choices[0].message.content or ""


def complete(system: str, user: str) -> str:
    """Run an LLM completion. Provider is chosen by LLM_PROVIDER env var."""
    provider = os.getenv("LLM_PROVIDER", "openai").lower()
    try:
        if provider == "groq" and os.getenv("GROQ_API_KEY"):
            return _groq_complete(system, user)
        if os.getenv("OPENAI_API_KEY"):
            return _openai_complete(system, user)
        if os.getenv("GROQ_API_KEY"):
            return _groq_complete(system, user)
    except Exception as primary_err:
        # Try the other provider as a fallback.
        try:
            if provider != "groq" and os.getenv("GROQ_API_KEY"):
                return _groq_complete(system, user)
            if provider == "groq" and os.getenv("OPENAI_API_KEY"):
                return _openai_complete(system, user)
        except Exception:
            pass
        raise primary_err
    raise RuntimeError("No LLM provider configured. Set OPENAI_API_KEY or GROQ_API_KEY.")
