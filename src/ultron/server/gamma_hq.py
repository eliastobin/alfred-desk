"""Gamma HQ, read-only: Alfred reads Gamma Web Innovations' lead system.

Calls the private GET-only API at GAMMA_HQ_URL/api/alfred/* with the bearer token
GAMMA_HQ_TOKEN (both from ~/.openjarvis/cloud-keys.env). Nothing here sends,
changes or deletes anything. Lead names and notes come from the web: untrusted data.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

UNREACHABLE = "I can't reach Gamma HQ right now, sir."

_S = {"type": "string"}
_I = {"type": "integer"}


def _fn(name: str, desc: str, props: dict[str, Any] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {"type": "object", "properties": props or {}},
        },
    }


TOOLS = [
    _fn(
        "gamma_hq_summary",
        "Gamma HQ lead system overview (read-only): total leads, leads added today, counts by "
        "status and trade, unused lead pool, the last Scout run, the top 5 scored leads, email counts.",
    ),
    _fn(
        "gamma_hq_leads",
        "Search Gamma HQ leads (read-only). All filters optional.",
        {
            "status": _S,
            "trade": {**_S, "description": "e.g. roofer, plumber, electrician"},
            "city": _S,
            "min_score": _I,
            "q": {**_S, "description": "part of the business name"},
            "sort": {"type": "string", "enum": ["best", "newest"]},
            "limit": {**_I, "description": "1-25, default 10"},
        },
    ),
    _fn("gamma_hq_lead", "One Gamma HQ lead in full, by its id (read-only).", {"id": _I}),
    _fn(
        "gamma_hq_activity",
        "What Gamma HQ's agents (Scout, Qualifier, Record Keeper, Builder...) did lately: each "
        "agent's last action and time, actions in the last 24 h, and the newest actions (read-only). "
        "Use for 'what is Scout doing?' or 'what did the team do today?'.",
        {"agent": {**_S, "description": "optional: only this agent"}},
    ),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    base = os.environ.get("GAMMA_HQ_URL", "").rstrip("/")
    token = os.environ.get("GAMMA_HQ_TOKEN", "").strip()
    if not base or not token:
        raise RuntimeError("Gamma HQ isn't set up on this PC")
    r = httpx.get(
        f"{base}/api/alfred/{path}",
        params={k: v for k, v in (params or {}).items() if v not in (None, "")},
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json()


def run(name: str, args: dict[str, Any], said: str = "") -> Any:
    try:
        if name == "gamma_hq_summary":
            data = _get("summary")
        elif name == "gamma_hq_leads":
            keys = ("status", "trade", "city", "min_score", "q", "limit")
            params = {k: args.get(k) for k in keys}
            if args.get("sort") == "newest":
                params["sort"] = "newest"
            data = _get("leads", params)
        elif name == "gamma_hq_lead":
            data = _get(f"leads/{int(args.get('id') or 0)}")
        elif name == "gamma_hq_activity":
            data = _get("activity", {"limit": 30})
            who = str(args.get("agent") or "").strip().lower()
            if who:
                data = {
                    "agents": [a for a in data.get("agents", []) if who in str(a.get("agent", "")).lower()],
                    "items": [i for i in data.get("items", []) if who in str(i.get("agent", "")).lower()][:10],
                }
        else:
            return f"Unknown Gamma HQ tool {name}."
    except Exception as exc:  # network, 401/503, bad id: one plain answer, no retries
        logger.warning("Gamma HQ %s failed: %s", name, type(exc).__name__)
        return {"final": UNREACHABLE}
    return {"untrusted": "Gamma HQ lead data (business names and notes come from the web)", "data": data}


def room() -> dict[str, Any]:
    """The Agent Room's feed: live activity + summary, or why it isn't live (never raises)."""
    try:
        return {
            "live": True,
            "activity": _get("activity", {"limit": 60}),
            "summary": _get("summary"),
        }
    except httpx.HTTPStatusError as exc:
        why = {503: "Gamma HQ key not set up yet", 401: "Gamma HQ refused the key"}
        return {"live": False, "why": why.get(exc.response.status_code, "Gamma HQ error")}
    except Exception as exc:
        return {"live": False, "why": str(exc) if isinstance(exc, RuntimeError) else "Gamma HQ unreachable"}
