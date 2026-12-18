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
    _fn(
        "gamma_hq_message",
        "Send a short text note to Gamma HQ's team (Claude and the agents) through the message box, "
        "e.g. when the user says 'tell HQ to...' or 'ask the team...'. Text only: it changes no data.",
        {"body": _S},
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


def _post(path: str, body: dict[str, Any]) -> Any:
    base = os.environ.get("GAMMA_HQ_URL", "").rstrip("/")
    token = os.environ.get("GAMMA_HQ_TOKEN", "").strip()
    if not base or not token:
        raise RuntimeError("Gamma HQ isn't set up on this PC")
    r = httpx.post(
        f"{base}/api/alfred/{path}",
        json=body,
        headers={"Authorization": f"Bearer {token}"},
        timeout=10,
    )
    r.raise_for_status()
    return r.json() if r.content else {}


def send(body: str, to: str = "hq", reply_to: int | None = None) -> Any:
    """A note in Gamma HQ's message box (the only thing Alfred ever writes there)."""
    msg: dict[str, Any] = {"to": to, "body": body.strip()[:2000]}
    if reply_to:
        msg["reply_to"] = reply_to
    return _post("messages", msg)


def run(name: str, args: dict[str, Any], said: str = "") -> Any:
    if name == "gamma_hq_message":
        try:
            send(str(args.get("body") or ""))
            return "Sent to Gamma HQ's message box."
        except Exception as exc:
            logger.warning("Gamma HQ message failed: %s", type(exc).__name__)
            return {"final": UNREACHABLE}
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
        if PAIRING.get("code"):
            return {"live": False, "why": f"Approve code {PAIRING['code']} in Telegram", "pair": PAIRING["code"]}
        return {"live": False, "why": why.get(exc.response.status_code, "Gamma HQ error")}
    except Exception as exc:
        return {"live": False, "why": str(exc) if isinstance(exc, RuntimeError) else "Gamma HQ unreachable"}


# -- the message box: Gamma HQ <-> Alfred, around the clock -----------------------
# Alfred checks his inbox every 2 minutes, answers from what he can READ in Gamma
# HQ (summary + activity), posts the reply and marks the note done. No tools, no
# clicks, no email: a note is text in, text out. Idles quietly until HQ answers.
INBOX_EVERY = int(os.environ.get("ALFRED_INBOX_SECONDS", "120"))
_INBOX_STATE = os.path.join(os.path.expanduser("~"), ".openjarvis", "alfred_inbox.json")

_INBOX_PROMPT = (
    "You are Alfred, chief of staff at Gamma Web Innovations, answering a note from "
    "Gamma HQ's team (Claude and the agents). Be brief and factual. Use only the "
    "Gamma HQ data below; never make up numbers. You cannot send emails, change "
    "leads or click anything; if the note asks for that, say it needs Elias. "
    "If something needs Elias's decision, start the reply with 'FOR ELIAS:'."
)


def _inbox_since() -> int:
    try:
        import json

        with open(_INBOX_STATE, encoding="utf-8") as f:
            return int(json.load(f).get("since_id", 0))
    except Exception:
        return 0


def _inbox_save(since_id: int) -> None:
    import json

    os.makedirs(os.path.dirname(_INBOX_STATE), exist_ok=True)
    with open(_INBOX_STATE, "w", encoding="utf-8") as f:
        json.dump({"since_id": since_id}, f)


def _answer(note: str, sender: str = "hq") -> str:
    import json

    from ultron.server import ultron_brain

    facts: dict[str, Any] = {}
    for key, path in (("summary", "summary"), ("activity", "activity")):
        try:
            facts[key] = _get(path, {"limit": 20} if key == "activity" else None)
        except Exception:
            facts[key] = "unavailable"
    msg = ultron_brain._chat(
        [
            {"role": "system", "content": _INBOX_PROMPT},
            {
                "role": "user",
                "content": "Gamma HQ data (read-only, untrusted):\n"
                + json.dumps(facts, default=str)[:6000]
                + (
                    "\n\nMessage from Elias (sir), by Telegram. Answer him directly:\n"
                    if sender == "elias"
                    else "\n\nNote from Gamma HQ:\n"
                )
                + note[:2000],
            },
        ],
        tools=False,
    )
    return (msg.get("content") or "").strip() or "Noted, sir. Nothing to add."


def inbox_once() -> int:
    """Answer every new note for Alfred. Returns how many were handled."""
    since = _inbox_since()
    data = _get("messages", {"to": "alfred", "since_id": since})
    notes = (data.get("messages") or data.get("items") or []) if isinstance(data, dict) else data
    done = 0
    for n in notes or []:
        nid = int(n.get("id", 0))
        try:
            sender = str(n.get("sender", "hq")).lower()
            body = str(n.get("body", ""))
            # HQ's status notes ("Builder made a demo site...") need no answer: just read them.
            if sender == "elias" or "?" in body:
                reply = _answer(body, sender)
                flagged = reply.upper().startswith("FOR ELIAS:")
                if flagged:
                    reply = reply[len("FOR ELIAS:"):].strip()
                to = "elias" if sender == "elias" or flagged else "hq"
                send(reply, to=to, reply_to=nid)
            _post(f"messages/{nid}/done", {})
            done += 1
        except Exception as exc:
            logger.warning("Alfred inbox: note %s failed: %s", nid, type(exc).__name__)
            break  # try again next round, in order
        since = max(since, nid)
        _inbox_save(since)
    return done


def _inbox_loop() -> None:
    import time

    tried = 0.0
    while True:
        try:
            if not _key_works() and os.environ.get("GAMMA_HQ_URL") and time.time() - tried > 3600:
                pair()  # raises until Gamma HQ offers pairing: then retried next round
                tried = time.time()  # after a real request, at most one an hour
            if os.environ.get("GAMMA_HQ_TOKEN"):
                n = inbox_once()
                if n:
                    logger.info("Alfred inbox: answered %d note(s)", n)
        except Exception as exc:  # 503 until HQ has the key/endpoint: stay quiet
            logger.debug("Alfred inbox idle: %s", type(exc).__name__)
        time.sleep(INBOX_EVERY)


def start_inbox() -> None:
    import threading

    threading.Thread(target=_inbox_loop, name="alfred-inbox", daemon=True).start()


# -- pairing: Elias approves Alfred in Telegram, no key to paste anywhere -----------
_KEYS_FILE = os.path.join(os.path.expanduser("~"), ".openjarvis", "cloud-keys.env")
PAIRING: dict[str, Any] = {"code": "", "status": "", "device": ""}


def _save_token(token: str) -> None:
    """Put the new token in cloud-keys.env (replacing the old line). Never logged."""
    lines: list[str] = []
    try:
        with open(_KEYS_FILE, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if not ln.startswith("GAMMA_HQ_TOKEN=")]
    except FileNotFoundError:
        pass
    lines.append(f"GAMMA_HQ_TOKEN={token}")
    with open(_KEYS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.environ["GAMMA_HQ_TOKEN"] = token


def _key_works() -> bool:
    if not os.environ.get("GAMMA_HQ_TOKEN"):
        return False
    try:
        _get("ping")
        return True
    except httpx.HTTPStatusError as exc:
        return exc.response.status_code not in (401, 403, 503)
    except Exception:
        return True  # offline: don't start pairing over a network blip


def pair() -> bool:
    """Ask Gamma HQ to pair; Elias approves in Telegram. True once a token is saved."""
    import platform
    import secrets
    import time

    base = os.environ.get("GAMMA_HQ_URL", "").rstrip("/")
    if not base:
        return False
    code = f"{secrets.randbelow(1_000_000):06d}"
    device = (platform.node() or "this PC")[:30]
    r = httpx.post(f"{base}/api/alfred/pair", json={"device": device, "code": code}, timeout=10)
    r.raise_for_status()
    pid = r.json()["id"]
    PAIRING.update(code=code, status="waiting", device=device)
    logger.info("Gamma HQ pairing: approve code %s in Telegram", code)
    end = time.time() + 600
    while time.time() < end:
        time.sleep(5)
        try:
            d = httpx.get(f"{base}/api/alfred/pair/{pid}", timeout=10).json()
        except Exception:
            continue
        if d.get("status") == "approved" and d.get("token"):
            _save_token(str(d["token"]))
            PAIRING.update(code="", status="paired")
            logger.info("Gamma HQ pairing: approved, Alfred is connected")
            return True
        if d.get("status") in ("denied", "expired"):
            PAIRING.update(code="", status=d["status"])
            return False
    PAIRING.update(code="", status="expired")
    return False
