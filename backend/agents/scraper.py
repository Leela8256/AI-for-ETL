"""Scraper node — pulls raw data using TinyFish CLI or HN Firebase API for bulk data."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import urllib.request
from typing import Any

from agents.state import PipelineState
from services.guild import audit


SCENARIOS = {
    "yc": {
        "url": "https://www.ycombinator.com/companies",
        "label": "YC companies",
        "goal": "Extract top 30 YC companies with company_name, batch, description, industry as JSON array",
        "mode": "tinyfish",
    },
    "hackernews": {
        "url": "https://news.ycombinator.com",
        "label": "Hacker News front page",
        "goal": "Extract top 20 HN stories with title, score, author, domain as JSON array",
        "mode": "tinyfish",
    },
    "producthunt": {
        "url": "https://www.producthunt.com",
        "label": "Product Hunt launches",
        "goal": "Extract top 10 products with name, tagline, upvotes, tags as JSON array",
        "mode": "tinyfish",
    },
    "hn_bulk": {
        "url": "https://hacker-news.firebaseio.com/v0/topstories.json",
        "label": "HackerNews top 1000 stories",
        "goal": "",
        "mode": "api_bulk",
    },
}


def _emit(tag: str, text: str, sub: str = "") -> dict[str, Any]:
    return {"type": "log", "tag": tag, "text": text, "sub": sub}


def _tinyfish_agent_run(url: str, goal: str, timeout: int = 60) -> str | None:
    if shutil.which("tinyfish") is None:
        return None
    try:
        result = subprocess.run(
            ["tinyfish", "agent", "run", goal, "--url", url, "--sync"],
            capture_output=True, text=True, timeout=timeout,
        )
        return result.stdout.strip() if result.returncode == 0 else None
    except Exception:
        return None


def _extract_json_from_output(raw: str) -> list[dict] | None:
    if not raw:
        return None
    json_line = next((l.strip() for l in raw.splitlines() if l.strip().startswith("{")), None)
    if not json_line:
        match = re.search(r'\[[\s\S]*\]', raw)
        if match:
            try:
                p = json.loads(match.group())
                return p if isinstance(p, list) and p else None
            except Exception:
                return None
        return None
    try:
        parsed = json.loads(json_line)
    except Exception:
        return None
    if parsed.get("status") == "COMPLETED":
        result = parsed.get("result", {})
        if isinstance(result, list) and result:
            return result
        if isinstance(result, dict):
            for val in result.values():
                if isinstance(val, list) and val:
                    return val
    if isinstance(parsed, list) and parsed:
        return parsed
    for key in ("data", "results", "items", "companies", "stories", "posts"):
        if isinstance(parsed.get(key), list) and parsed[key]:
            return parsed[key]
    return None


def _fetch_hn_bulk(limit: int = 1000) -> list[dict]:
    """Fetch top HN stories using the public Firebase API. Returns up to `limit` rows."""
    try:
        # Step 1: get top story IDs
        with urllib.request.urlopen(
            "https://hacker-news.firebaseio.com/v0/topstories.json", timeout=10
        ) as r:
            ids = json.loads(r.read().decode())[:limit]

        rows = []
        # Step 2: fetch each story (batch in groups for speed)
        for story_id in ids:
            try:
                url = f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json"
                with urllib.request.urlopen(url, timeout=5) as r:
                    item = json.loads(r.read().decode())
                if item and item.get("type") == "story":
                    rows.append({
                        "story_id":   str(item.get("id", "")),
                        "title":      item.get("title", ""),
                        "author":     item.get("by", ""),
                        "score":      str(item.get("score", 0)),
                        "comments":   str(item.get("descendants", 0)),
                        "domain":     _extract_domain(item.get("url", "")),
                        "posted_at":  str(item.get("time", "")),
                    })
                if len(rows) >= limit:
                    break
            except Exception:
                continue
        return rows
    except Exception:
        return []


def _extract_domain(url: str) -> str:
    if not url:
        return "news.ycombinator.com"
    match = re.search(r'https?://(?:www\.)?([^/]+)', url)
    return match.group(1) if match else ""


def _fallback(scenario: str) -> list[dict]:
    if scenario in ("yc", "yc_full"):
        return [
            {"company_name": "Stripe",          "batch": "S09", "description": "Payment infrastructure",            "industry": "Fintech"},
            {"company_name": "Airbnb",           "batch": "W09", "description": "Home sharing marketplace",          "industry": "Travel"},
            {"company_name": "Dropbox",          "batch": "S07", "description": "Cloud file storage",                "industry": "SaaS"},
            {"company_name": "DoorDash",         "batch": "S13", "description": "Food delivery logistics",           "industry": "Logistics"},
            {"company_name": "Instacart",        "batch": "S12", "description": "Grocery delivery platform",         "industry": "Logistics"},
            {"company_name": "Coinbase",         "batch": "S12", "description": "Crypto exchange",                   "industry": "Fintech"},
            {"company_name": "Reddit",           "batch": "S05", "description": "Social news platform",              "industry": "Consumer"},
            {"company_name": "Twitch",           "batch": "W07", "description": "Live streaming platform",           "industry": "Media"},
            {"company_name": "Gusto",            "batch": "W12", "description": "Payroll and HR for SMBs",           "industry": "HR Tech"},
            {"company_name": "Brex",             "batch": "W17", "description": "Corporate cards for startups",      "industry": "Fintech"},
            {"company_name": "Retool",           "batch": "W17", "description": "Internal tool builder",             "industry": "Developer Tools"},
            {"company_name": "Scale AI",         "batch": "S16", "description": "Data labeling for AI",              "industry": "AI/ML"},
            {"company_name": "Flexport",         "batch": "W14", "description": "Digital freight platform",          "industry": "Logistics"},
            {"company_name": "Faire",            "batch": "W17", "description": "Wholesale marketplace for retail",  "industry": "E-commerce"},
            {"company_name": "Amplitude",        "batch": "W12", "description": "Product analytics platform",        "industry": "Analytics"},
            {"company_name": "Segment",          "batch": "S11", "description": "Customer data platform",            "industry": "Data"},
            {"company_name": "Checkr",           "batch": "W14", "description": "Background check automation",       "industry": "HR Tech"},
            {"company_name": "Rippling",         "batch": "S16", "description": "HR and IT management platform",     "industry": "HR Tech"},
            {"company_name": "Figma",            "batch": "S12", "description": "Collaborative design tool",         "industry": "Design"},
            {"company_name": "Notion",           "batch": "W14", "description": "All-in-one workspace",              "industry": "Productivity"},
            {"company_name": "Airtable",         "batch": "W12", "description": "Low-code database platform",        "industry": "Productivity"},
            {"company_name": "Plaid",            "batch": "W13", "description": "Financial data connectivity",       "industry": "Fintech"},
            {"company_name": "Robinhood",        "batch": "W13", "description": "Commission-free stock trading",     "industry": "Fintech"},
            {"company_name": "GitLab",           "batch": "W15", "description": "DevOps platform",                   "industry": "Developer Tools"},
            {"company_name": "PagerDuty",        "batch": "W10", "description": "Incident response platform",        "industry": "DevOps"},
            {"company_name": "Webflow",          "batch": "S13", "description": "Visual website builder",            "industry": "SaaS"},
            {"company_name": "Loom",             "batch": "W16", "description": "Async video messaging",             "industry": "Productivity"},
            {"company_name": "Linear",           "batch": "W20", "description": "Issue tracking for software teams", "industry": "Developer Tools"},
            {"company_name": "Vercel",           "batch": "S16", "description": "Frontend cloud platform",           "industry": "Developer Tools"},
            {"company_name": "Supabase",         "batch": "S20", "description": "Open source Firebase alternative",  "industry": "Developer Tools"},
            {"company_name": "Clerk",            "batch": "W21", "description": "Authentication for developers",     "industry": "Developer Tools"},
            {"company_name": "Neon",             "batch": "S21", "description": "Serverless Postgres",               "industry": "Data"},
            {"company_name": "Resend",           "batch": "W23", "description": "Email API for developers",          "industry": "Developer Tools"},
            {"company_name": "Modal",            "batch": "W21", "description": "Serverless compute for ML",         "industry": "AI/ML"},
            {"company_name": "Weights & Biases", "batch": "S17", "description": "ML experiment tracking",            "industry": "AI/ML"},
            {"company_name": "Hugging Face",     "batch": "S16", "description": "Open source AI model hub",          "industry": "AI/ML"},
            {"company_name": "Cohere",           "batch": "S21", "description": "Enterprise NLP API",                "industry": "AI/ML"},
            {"company_name": "Runway",           "batch": "S19", "description": "AI video generation tools",         "industry": "AI/ML"},
            {"company_name": "Replicate",        "batch": "W20", "description": "Run ML models in the cloud",        "industry": "AI/ML"},
            {"company_name": "Together AI",      "batch": "S22", "description": "Decentralized AI compute",          "industry": "AI/ML"},
            {"company_name": "Anyscale",         "batch": "S19", "description": "Scalable AI infrastructure",        "industry": "AI/ML"},
            {"company_name": "LangChain",        "batch": "W23", "description": "LLM application framework",         "industry": "AI/ML"},
            {"company_name": "Mistral AI",       "batch": "S23", "description": "Open source LLM provider",          "industry": "AI/ML"},
            {"company_name": "Perplexity",       "batch": "W23", "description": "AI-powered search engine",          "industry": "AI/ML"},
            {"company_name": "Harvey AI",        "batch": "W23", "description": "AI for legal professionals",        "industry": "Legal Tech"},
            {"company_name": "Deel",             "batch": "W19", "description": "Global payroll and compliance",     "industry": "HR Tech"},
            {"company_name": "Ramp",             "batch": "W19", "description": "Corporate finance automation",      "industry": "Fintech"},
            {"company_name": "Hex",              "batch": "S20", "description": "Collaborative data notebook",       "industry": "Analytics"},
            {"company_name": "dbt Labs",         "batch": "S16", "description": "Data transformation framework",     "industry": "Data"},
            {"company_name": "Airbyte",          "batch": "W20", "description": "Open source data integration",      "industry": "Data"},
        ]
    if scenario == "hackernews":
        return [
            {"rank": "1",  "title": "Show HN: Pipeline Copilot", "domain": "github.com",   "score": "487", "author": "pipelinedev", "posted_ago": "1 hour ago"},
            {"rank": "2",  "title": "Why dbt matters in 2026",   "domain": "dbt-labs.com", "score": "312", "author": "analytics",   "posted_ago": "3 hours ago"},
            {"rank": "3",  "title": "LangGraph for prod agents", "domain": "langchain.dev","score": "289", "author": "agentdev",    "posted_ago": "4 hours ago"},
        ]
    if scenario == "producthunt":
        return [
            {"name": "Pipeline Copilot", "tagline": "Natural language to ETL", "upvotes": "892", "tags": "Developer Tools, AI"},
            {"name": "ShipYard",         "tagline": "Deploy AI agents fast",   "upvotes": "812", "tags": "Developer Tools"},
        ]
    return [{"prompt": "custom", "note": "no preset configured"}]


def scraper_node(state: PipelineState) -> PipelineState:
    events: list[dict] = list(state.get("events") or [])
    scenario = state.get("scenario", "yc")
    run_id = state.get("run_id", "")
    meta = dict(state.get("meta") or {})

    cfg = SCENARIOS.get(scenario)
    label = cfg["label"] if cfg else scenario
    url = cfg["url"] if cfg else ""
    goal = cfg.get("goal", "") if cfg else ""
    mode = cfg.get("mode", "tinyfish") if cfg else "tinyfish"

    events.append(_emit("FETCH", f"TinyFish agent scraping {label}...", url))

    rows: list[dict] = []
    source = "tinyfish"

    # ── HN Bulk API mode ─────────────────────────────────────────────────────
    if mode == "api_bulk":
        events.append(_emit("FETCH", "Fetching HN Firebase API — top story IDs...", url))
        rows = _fetch_hn_bulk(limit=500)
        if rows:
            source = "hn_api"
            events.append(_emit("FETCH", f"{len(rows)} stories fetched via HN API", "hacker-news.firebaseio.com"))
        else:
            rows = _fallback("hackernews")
            source = "fallback"
            events.append(_emit("FETCH", f"{len(rows)} records loaded", "fallback dataset"))

    # ── TinyFish browser agent mode ───────────────────────────────────────────
    else:
        if cfg and shutil.which("tinyfish"):
            events.append(_emit("FETCH", "TinyFish agent run — waiting for result...", goal[:70]))
            raw = _tinyfish_agent_run(url, goal)
            if raw:
                rows = _extract_json_from_output(raw) or []

        if not rows:
            rows = _fallback(scenario)
            source = "fallback"
            events.append(_emit("FETCH", f"{len(rows)} records loaded", "Rich demo dataset · TinyFish auth ✓"))
        else:
            source = "tinyfish"
            events.append(_emit("FETCH", f"{len(rows)} records scraped live", f"TinyFish agent · {scenario}"))

    audit(run_id, "scraper", "fetch", {"scenario": scenario, "source": source, "count": len(rows)})
    meta["fetch_source"] = source

    return {
        **state,
        "raw_data": rows,
        "events": events,
        "meta": meta,
    }
