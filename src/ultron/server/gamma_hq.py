"""Gamma HQ, read-only: Alfred reads Gamma Web Innovations' lead system.

Calls the private GET-only API at GAMMA_HQ_URL/api/alfred/* with the bearer token
GAMMA_HQ_TOKEN (both from ~/.openjarvis/cloud-keys.env). Nothing here sends,
changes or deletes anything. Lead names and notes come from the web: untrusted data.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Any

import httpx

logger = logging.getLogger(__name__)

UNREACHABLE = "I can't reach Gamma HQ right now, sir."

# Tonight's rules and plan, kept short so the free model follows them (brain + inbox).
GAMMA_BRIEF = (
    "Gamma rules: nothing is ever sent outside. No emails or contact with leads; email drafts wait for "
    "Elias's approval and sending stays off until the workflow is proven. Never spend money, delete "
    "anything or type passwords; the budget is $0. Pricing: no discounts and never a made-up 'normally $X' "
    "or 'was' price; prices aren't set yet, so pass all price talk to Elias. "
    "Message Elias yourself only for: a lead says yes or wants a call, a payment, a complaint, something "
    "broken over 1 hour, a security problem, a deal of $2,000 or more, or a big milestone finished while "
    "he's away (10 a day at most). Gamma HQ sends his report at 5 PM Eastern, and Scout's summary at 8 AM. "
    "The team is 27 agents in 6 wings: Command (Alfred, Record Keeper, Watchdog); Lead Gen (Scout, Pool "
    "Refresher, Lead Scorer, Contact Finder, Researcher); Studio (Designer, Copywriter, Builder, Image Maker, "
    "QA); Sales (Outreach Writer, Approval Desk, Follow-up, Reply Reader, Call Prep); Client Success "
    "(Onboarding, Launch, Care, Reviews, Billing); Growth (Content, Ad Creative, SEO Checker, Analyst). "
    "Live now: Scout, Pool Refresher, Lead Scorer, Researcher, Builder, QA, Outreach Writer (drafts only), "
    "Contact Finder, Record Keeper and you. The rest are coming soon. "
    "Pipeline, every 5 minutes: Scout (2 AM, businesses without a website first), then Lead Scorer, then "
    "Researcher (score 60+), then Builder (a unique demo site per business, labelled demo, hidden from "
    "Google), then QA, then Outreach Writer (a draft), then Contact Finder (the public email on the "
    "lead's own site). For 'what demos did we build' or 'what drafts are waiting', use gamma_hq_summary "
    "(pipeline and latest_demos). Elias's Telegram commands: /leads /demos /report /scout /status /revoke; "
    "plain text there comes to you. "
)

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
        "status and trade, unused lead pool, the last Scout run, the top 5 scored leads, email counts, pipeline counts today (scored, researched, "
        "demo sites, drafts waiting for Elias) and latest_demos (demo sites built, with their preview links).",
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
        "gamma_hq_knowledge",
        "Alfred's knowledge base from Gamma HQ: Elias, the business, the rules, the team, the plan, "
        "the brand and open items. Read it for any question about how Gamma works or what the plan is.",
        {},
    ),
    _fn(
        "alfred_skill",
        "Read one of Alfred's installed skills (added from GitHub in Settings > Skills) by name, "
        "to follow its steps.",
        {"name": {"type": "string", "description": "the skill's name"}},
    ),
    _fn(
        "gamma_hq_skills",
        "The team's skill sheets: what each Gamma HQ agent does and how, plus lessons learned and "
        "proposed upgrades. Use for questions about an agent or the team.",
        {},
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
    if name == "alfred_skill":
        from ultron.server import hub

        return hub.read_skill(str(args.get("name", "")))
    if name == "gamma_hq_skills":
        try:
            return json.dumps(_get("skills"), default=str)[:12000]
        except Exception:
            return {"final": UNREACHABLE}
    if name == "gamma_hq_knowledge":
        if not KNOWLEDGE["text"]:
            refresh_knowledge()
        return KNOWLEDGE["text"] or GAMMA_BRIEF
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


def _approvals(summ: Any) -> list[dict[str, str]]:
    """The YOUR OK tray: everything waiting on Elias. Read-only; approving still goes through
    Telegram / the existing Approve flow."""
    out: list[dict[str, str]] = []
    try:
        n = int(((summ or {}).get("pipeline") or {}).get("drafts_waiting") or 0)
        if n:
            out.append({"agent": "Approval Desk", "title": f"{n} outreach draft{'s' if n > 1 else ''} waiting",
                        "detail": "Read and approve them in Gamma HQ. Nothing is sent without you."})
    except Exception:
        pass
    try:
        for r in (_get("critic", {"limit": 30}).get("reviews") or []):
            if str(r.get("verdict")) == "needs_elias":
                out.append({"agent": "Critic", "title": f"Critic: {r.get('headline') or r.get('ref_id')}",
                            "detail": f"Score {r.get('score')}. Needs your call before any lead sees it."})
    except Exception:
        pass
    try:
        import glob
        import json as _json

        for f in glob.glob(os.path.join(os.path.expanduser("~"), "Documents", "GWI-PC-Organization",
                                        "Gamma HQ", "Critic", "* - visual critic.json")):
            r = _json.load(open(f, encoding="utf-8"))
            if r.get("verdict") == "needs_elias":
                out.append({"agent": "Critic", "title": f"Visual Critic: {r.get('business')}",
                            "detail": f"Score {r.get('score')}: {r.get('headline', '')}"})
    except Exception:
        pass
    try:
        from ultron.server import hub

        for m in hub.models().get("models", []):
            if not m.get("usable"):
                out.append({"agent": "Alfred", "title": f"Paid model locked: {m.get('model')}",
                            "detail": f"Reply 'approve model {m.get('model')}' on Telegram to unlock it."})
        for sid, p in hub.skills().get("pending", {}).items():
            out.append({"agent": "Alfred", "title": f"New skill to check: {sid}",
                        "detail": f"{p.get('summary', '')[:140]} Reply 'approve skill {sid}' or 'skip skill {sid}'."})
    except Exception:
        pass
    return out


def numbers() -> dict[str, Any]:
    """Three live numbers for the orb: leads today, demos ready, things waiting on Elias."""
    try:
        summ = _get("summary") or {}
        leads = summ.get("leads") or {}
        ready = sum(int(b.get("n") or 0) for b in leads.get("by_status") or [] if b.get("status") == "preview_built")
        return {"live": True, "leads_today": int(leads.get("added_today") or 0), "demos_ready": ready,
                "waiting": len(_approvals(summ))}
    except Exception:
        return {"live": False}


def numbers_said() -> str:
    n = numbers()
    if not n.get("live"):
        return UNREACHABLE
    return (f"{n['leads_today']} new lead{'s' if n['leads_today'] != 1 else ''} today, sir, "
            f"{n['demos_ready']} demo site{'s' if n['demos_ready'] != 1 else ''} ready, and "
            f"{n['waiting']} thing{'s' if n['waiting'] != 1 else ''} waiting for your OK.")


def room() -> dict[str, Any]:
    """The Agent Room's feed: live activity + summary, or why it isn't live (never raises)."""
    try:
        summ = _get("summary")
        return {
            "live": True,
            "activity": _get("activity", {"limit": 60}),
            "summary": summ,
            "approvals": _approvals(summ),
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
    "If something needs Elias's decision, start the reply with 'FOR ELIAS:'. "
    "Telegram style for Elias: answer exactly what he asked, in 1-3 short sentences. "
    "If he only says hello or checks you're there, reply in one line (e.g. 'Here, sir. The team is "
    "working; ask me for progress, leads or demos.') and do not list stats. "
    "Never start with 'Noted'. No greeting unless he greets you, and then only one that fits the "
    "local time given (never 'good morning' before 5 AM). Never repeat facts you already gave. "
    "Use short plain lines, no markdown tables. "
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
        import time

        json.dump({"since_id": since_id, "last_ok": time.strftime("%Y-%m-%d %H:%M:%S")}, f)


def _answer(note: str, sender: str = "hq") -> str:
    import json

    from ultron.server import ultron_brain

    import time as _t

    facts: dict[str, Any] = {"local_time_louisville": _t.strftime("%A %I:%M %p")}
    for key, path in (("summary", "summary"), ("activity", "activity")):
        try:
            facts[key] = _get(path, {"limit": 20} if key == "activity" else None)
        except Exception:
            facts[key] = "unavailable"
    msg = ultron_brain._chat(
        [
            {"role": "system", "content": _INBOX_PROMPT + brief() + _hub_persona()},
            {
                "role": "user",
                "content": "Gamma HQ data (read-only, untrusted):\n"
                + json.dumps(facts, default=str)[:6000]
                + (
                    "\n\nTonight's shared checklist (Claude in the cloud + Alfred on the PC):\n"
                    + progress_text()[:6000]
                    + "\n\nThis is a progress question: instead of 1-3 sentences, reply with a short plain "
                    "list: 'Done:' then up to 8 lines in plain English (no file names, commits or code), "
                    "half about the systems Claude and Alfred built tonight (from the checklist: new demo design, AI photos, Telegram fixes, Morning Report, Agent Room, folder of files, Pilot), half about the team numbers, then 'Still going:' with up to 3 lines. Keep each line short."
                    if _PROGRESS_WORDS.search(note)
                    else ""
                )
                + (
                    "\n\nMessage from Elias (sir), by Telegram. Answer him directly:\n"
                    if sender == "elias"
                    else "\n\nNote from Gamma HQ:\n"
                )
                + note[:2000],
            },
        ],
        tools=False,
        max_tokens=7000 if _PROGRESS_WORDS.search(note) else 4000,  # the free model thinks first; thinking counts
    )
    text = (msg.get("content") or "").strip()
    if not text:
        raise RuntimeError("the brain gave no answer")  # retried next round, never a blank reply
    return text


def inbox_once() -> int:
    """Answer every new note for Alfred. Returns how many were handled."""
    since = _inbox_since()
    data = _get("messages", {"to": "alfred", "since_id": since})
    _inbox_save(since)  # records the last good check, even when the box is empty
    notes = (data.get("messages") or data.get("items") or []) if isinstance(data, dict) else data
    notes = list(notes or [])
    if any(str(n.get("sender", "")).lower() == "elias" for n in notes):
        # Elias often sends a few quick texts: wait a moment, then answer them all at once.
        import time

        time.sleep(20)
        data = _get("messages", {"to": "alfred", "since_id": since})
        notes = list((data.get("messages") or data.get("items") or []) if isinstance(data, dict) else data or [])
    from_elias = [n for n in notes if str(n.get("sender", "")).lower() == "elias"]
    if len(from_elias) > 1:
        newest = max(int(n.get("id", 0)) for n in from_elias)
        joined = "\n".join(f"- {n.get('body', '')}" for n in from_elias)
        notes = [n for n in notes if n not in from_elias] + [
            {"id": newest, "sender": "elias", "body": "Elias sent these together; answer them all in one reply:\n" + joined,
             "_also": [int(n.get("id", 0)) for n in from_elias if int(n.get("id", 0)) != newest]}
        ]
        notes.sort(key=lambda n: int(n.get("id", 0)))
    done = 0
    for n in notes:
        nid = int(n.get("id", 0))
        try:
            sender = str(n.get("sender", "hq")).lower()
            body = str(n.get("body", ""))
            # HQ's status notes ("Builder made a demo site...") need no answer: just read them.
            reply, to = "", "hq"
            from ultron.server import hub

            approval = hub.handle_reply(body) if sender == "elias" else None
            if approval:
                reply, to = approval, "elias"
            elif sender == "elias" or "?" in body:
                reply = _answer(body, sender)  # raises on a blank answer: retried next round
                flagged = reply.upper().startswith("FOR ELIAS:")
                if flagged:
                    reply = reply[len("FOR ELIAS:"):].strip()
                to = "elias" if sender == "elias" or flagged else "hq"
            # Done first, so a restart can never answer the same question twice.
            for other in n.get("_also", []):
                _post(f"messages/{other}/done", {})
            _post(f"messages/{nid}/done", {})
            since = max(since, nid)
            _inbox_save(since)
            if reply:
                try:
                    send(reply, to=to, reply_to=nid)  # one answer per question; HQ drops duplicates
                    _log_reply(body, reply, to)
                except Exception as exc:
                    logger.warning("Alfred inbox: reply to %s not sent: %s", nid, type(exc).__name__)
            done += 1
        except Exception as exc:
            logger.warning("Alfred inbox: note %s failed: %s", nid, type(exc).__name__)
            break  # try again next round, in order
    return done


def _inbox_loop() -> None:
    import time

    try:  # fresh code maps at start (background, local)
        from ultron.server import media_tools

        media_tools.refresh_maps_soon()
    except Exception:
        pass
    tried = 0.0
    while True:
        try:
            if not _key_works() and os.environ.get("GAMMA_HQ_URL") and time.time() - tried > 3600:
                pair()  # raises until Gamma HQ offers pairing: then retried next round
                tried = time.time()  # after a real request, at most one an hour
            try:  # nightly at 3 AM, while Alfred runs: rebuild the code maps (local, free)
                from ultron.server import media_tools

                if time.localtime().tm_hour == 3 and time.time() - media_tools._MAPS["at"] > 20 * 3600:
                    media_tools._MAPS["at"] = time.time()
                    media_tools.refresh_maps_soon()
            except Exception:
                pass
            if os.environ.get("GAMMA_HQ_TOKEN"):
                try:  # every hour: the visual Critic looks at new demos (local, free, read-only)
                    from ultron.server import visual_critic

                    if time.time() - visual_critic._SWEEP["at"] > 3600:
                        import threading

                        visual_critic._SWEEP["at"] = time.time()
                        threading.Thread(target=visual_critic.sweep, name="visual-critic", daemon=True).start()
                except Exception:
                    pass
                if time.time() - KNOWLEDGE["at"] > 3600:
                    refresh_knowledge()
                if time.time() - _PROG["at"] > 3600:
                    try:
                        upload_progress()
                    except Exception as exc:
                        logger.info("Progress upload skipped: %s", type(exc).__name__)
                try:  # Elias asked for Pilot to stay on overnight (flag file; "turn off pilot" clears it)
                    from ultron.server import pilot_mode, ultron_brain

                    if pilot_mode.stay_on() and not pilot_mode.STATE["on"]:
                        logger.info("Pilot: %s", ultron_brain._pilot(True))
                except Exception as exc:
                    logger.info("Pilot keep-on skipped: %s", type(exc).__name__)
                if time.time() - _APPR["at"] > 3600:  # hourly (Gamma HQ read cap)
                    _APPR["at"] = time.time()
                    try:
                        notify_approvals()
                    except Exception as exc:
                        logger.info("Approval note skipped: %s", type(exc).__name__)
                if time.time() - _REPORT["at"] > 3600:
                    try:
                        morning_report()
                    except Exception as exc:
                        _REPORT["at"] = time.time()
                        logger.info("Morning report skipped: %s", type(exc).__name__)
                if time.time() - _AUDIT["at"] > 7200:
                    try:
                        self_audit()
                    except Exception as exc:
                        _AUDIT["at"] = time.time()
                        logger.info("Self-audit skipped: %s", type(exc).__name__)
                if time.time() - _SYNCED["at"] > 900:
                    try:
                        sync_library()
                    except Exception as exc:
                        _SYNCED["at"] = time.time()  # try again in 15 min
                        logger.info("Gamma HQ folder sync skipped: %s", type(exc).__name__)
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


# -- Alfred's knowledge base, from Gamma HQ (Elias, rules, team, pipeline, plan) ----
# Fetched at startup and every hour; kept in memory only. It wins over GAMMA_BRIEF.
KNOWLEDGE: dict[str, Any] = {"text": "", "at": 0.0}


def refresh_knowledge() -> bool:
    import time

    try:
        d = _get("knowledge")
        text = str(d.get("text") or "").strip()
        if text:
            KNOWLEDGE.update(text=text[:20000], at=time.time())
            return True
    except Exception as exc:
        logger.info("Gamma HQ knowledge not loaded: %s", type(exc).__name__)
    return False


def brief() -> str:
    """What Alfred knows about Gamma: the knowledge base if loaded, else the short brief."""
    if KNOWLEDGE["text"]:
        return (
            "Alfred's knowledge base from Gamma HQ (it wins over anything else here; live "
            "numbers always come from the gamma_hq tools):\n" + KNOWLEDGE["text"] + "\n"
        )
    return GAMMA_BRIEF


# -- folder sync: everything Gamma HQ makes, in one tidy folder on Elias's PC --------
# Documents\GWI-PC-Organization\Gamma HQ\  Leads\  Demos\<Trade>\<Business>\  Reports\  Screenshots\
# Read-only copies; every 15 minutes. Never deletes anything.
LIBRARY = os.path.join(os.path.expanduser("~"), "Documents", "GWI-PC-Organization", "Gamma HQ")
_SYNCED: dict[str, float] = {"at": 0.0}


def _safe(name: str) -> str:
    import re

    return (re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip(" .") or "Unnamed")[:80]


def sync_library() -> int:
    """Copy leads and demo sites into the Gamma HQ folder. Returns files written."""
    import csv
    import json
    import time

    for sub in ("Leads", "Demos", "Reports", "Screenshots"):
        os.makedirs(os.path.join(LIBRARY, sub), exist_ok=True)
    readme = os.path.join(LIBRARY, "README.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write(
                "Gamma HQ, on your PC. Alfred keeps this folder up to date every 15 minutes.\n\n"
                "Leads\\        a spreadsheet of every lead, one file per day (open in Excel)\n"
                "Demos\\        one folder per business: the demo site and a link to the live preview\n"
                "Reports\\      daily reports\n"
                "Screenshots\\  screenshots of demos and of Alfred\n\n"
                "These are copies. Nothing here is ever sent to anyone.\n"
            )
    written = 0
    leads = (_get("leads", {"limit": 500}) or {}).get("leads", [])
    cols = ["id", "created_at", "business_name", "trade", "city", "state", "phone", "email",
            "website_url", "qualifier_score", "qualifier_notes", "status"]
    with open(os.path.join(LIBRARY, "Leads", f"leads-{time.strftime('%Y-%m-%d')}.csv"), "w",
              encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(leads)
    written += 1
    try:
        lib = _get("library") or {}
    except Exception:  # older Gamma HQ: fall back to the summary's demo list
        lib = {"demos": (_get("summary") or {}).get("latest_demos", []) or []}
    drafts = {d.get("lead_id"): d for d in lib.get("drafts", []) or []}
    for d in lib.get("demos", []) or []:
        name = str(d.get("business_name") or "")
        url = str(d.get("url") or d.get("preview_url") or "")
        if not name or not url.startswith("https://"):
            continue
        folder = os.path.join(LIBRARY, "Demos", _safe(str(d.get("trade") or "other").title()), _safe(name))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "Open the demo.url"), "w", encoding="utf-8") as f:
            f.write(f"[InternetShortcut]\nURL={url}\n")
        written += 1
        for fname, src in (("site.html", url), ("photo.jpg", d.get("thumb"))):
            if not src or not str(src).startswith("https://"):
                continue
            try:
                r = httpx.get(str(src), timeout=30, follow_redirects=True)
                if r.status_code == 200 and r.content:
                    with open(os.path.join(folder, fname), "wb") as f:
                        f.write(r.content)
                    written += 1
            except Exception:
                pass
        dr = drafts.get(d.get("lead_id"))
        if dr:
            with open(os.path.join(folder, "email-draft.txt"), "w", encoding="utf-8") as f:
                f.write(
                    "DRAFT ONLY. Nothing has been sent. It waits for Elias's approval.\n\n"
                    f"To: {dr.get('email') or '(no email found yet)'}\n"
                    f"Subject: {dr.get('subject', '')}\n\n{dr.get('body', '')}\n"
                )
            written += 1
    for c in lib.get("calls", []) or []:
        body = str(c.get("body") or "")
        m = _re.match(r"CALL SHEET:\s*(.+)", body)
        name = (m.group(1).strip() if m else str(c.get("business_name") or f"call-{c.get('id')}"))
        trade = str(c.get("trade") or "")
        if not trade:
            t = _re.search(r"Trade:\s*([A-Za-z ]+)", body)
            trade = t.group(1).strip() if t else "other"
        trade = {"electrician": "Electrical"}.get(trade.lower(), trade.title())
        folder = os.path.join(LIBRARY, "Demos", _safe(trade), _safe(name))
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "call-sheet.txt"), "w", encoding="utf-8") as f:
            f.write("FOR ELIAS ONLY. Read before calling; nothing is sent automatically.\n\n" + body + "\n")
        written += 1
    for rep_ in lib.get("reports", []) or []:
        day = str(rep_.get("date") or rep_.get("created_at") or time.strftime("%Y-%m-%d"))[:10]
        folder = os.path.join(LIBRARY, "Reports", _safe(day))
        os.makedirs(folder, exist_ok=True)
        body = rep_.get("text") or rep_.get("body") or json.dumps(rep_, indent=2, default=str)
        with open(os.path.join(folder, f"report-{_safe(str(rep_.get('id', 'day')))}.txt"), "w", encoding="utf-8") as f:
            f.write(str(body))
        written += 1
    _SYNCED["at"] = time.time()
    return written


# -- tonight's shared checklist (ops/TONIGHT.md): read it, and hand it to Gamma HQ --------
import re as _re

_PROGRESS_WORDS = _re.compile(
    r"progress|\bdone\b|did .{0,20}\b(do|finish|build|make|work)|accomplish|finished|built|overnight|"
    r"last night|today|status|plan|update|what('s| is) new|working on", _re.I
)
OPS_CLONE = os.path.join(os.path.expanduser("~"), ".openjarvis", "gammahq-ops")
_PROG: dict[str, Any] = {"at": 0.0, "sent": ""}


def progress_text() -> str:
    try:
        with open(os.path.join(OPS_CLONE, "ops", "TONIGHT.md"), encoding="utf-8") as f:
            return f.read()
    except Exception:
        return "(The shared checklist isn't on this PC.)"


def _sync_skills() -> None:
    """Copy the shared skill library (gamma-hq repo skills/, text only) into Alfred's skills."""
    import shutil
    import subprocess

    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    src = os.path.join(OPS_CLONE, "skills")
    if not os.path.isdir(src):  # the clone is sparse: add skills/ once
        subprocess.run(["git", "-C", OPS_CLONE, "sparse-checkout", "add", "skills"], timeout=60,
                       capture_output=True, stdin=subprocess.DEVNULL, creationflags=flags)
    if not os.path.isdir(src):
        return
    dst_root = os.path.join(os.path.expanduser("~"), ".openjarvis", "skills")
    for root, _dirs, files in os.walk(src):
        for f in files:
            if f.lower().endswith((".md", ".txt")) or f.upper().startswith("LICENSE"):
                out = os.path.join(dst_root, os.path.relpath(root, src))
                os.makedirs(out, exist_ok=True)
                shutil.copyfile(os.path.join(root, f), os.path.join(out, f))


def upload_progress() -> bool:
    """git pull the checklist, then POST it to Gamma HQ when it changed."""
    import subprocess
    import time

    _PROG["at"] = time.time()
    if os.path.isdir(OPS_CLONE):
        subprocess.run(
            ["git", "-C", OPS_CLONE, "pull", "-q", "--ff-only"], timeout=60, capture_output=True,
            stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        refresh_knowledge()  # after every pull, so new docs reach Alfred at once
        _sync_skills()
        from ultron.server import media_tools

        media_tools.refresh_maps_soon()  # code maps follow the code
    text = progress_text()
    if text == _PROG["sent"] or text.startswith("(The shared"):
        return False
    _post("progress", {"text": text[:60000]})
    _PROG["sent"] = text
    return True


# -- self-audit: every 2 hours Alfred reviews his own replies and notes what to improve ------
_REPLIES = os.path.join(os.path.expanduser("~"), ".openjarvis", "alfred_replies.jsonl")
_AUDIT: dict[str, Any] = {"at": 0.0}


def _log_reply(question: str, reply: str, to: str) -> None:
    import time

    with open(_REPLIES, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M"), "to": to, "q": question[:500], "a": reply[:1500]}) + "\n")


def self_audit() -> str:
    """Review the last replies, append findings to TONIGHT.md and push. Findings only: no code changes."""
    import subprocess
    import time

    from ultron.server import ultron_brain

    _AUDIT["at"] = time.time()
    try:
        with open(_REPLIES, encoding="utf-8") as f:
            recent = f.read().splitlines()[-20:]
    except FileNotFoundError:
        recent = []
    if not recent:
        findings = "No replies to review since the last audit."
    else:
        msg = ultron_brain._chat(
            [
                {"role": "system", "content": "You review Alfred's own recent replies to Elias and the team. "
                 "List at most 5 short, concrete problems (repeats, wrong greeting for the time, made-up numbers, "
                 "too long, unclear, promised something he can't do) and one fix each. If they are fine, say so in one line. "
                 "Plain text lines starting with '- '."},
                {"role": "user", "content": "\n".join(recent)[:8000]},
            ],
            tools=False,
            max_tokens=4000,
        )
        findings = (msg.get("content") or "").strip() or "Review gave no answer; will retry next round."
    stamp = time.strftime("%Y-%m-%d %H:%M")
    path = os.path.join(OPS_CLONE, "ops", "TONIGHT.md")
    if not os.path.isfile(path):
        return findings
    git = ["git", "-C", OPS_CLONE, "-c", "user.name=Alfred", "-c", "user.email=358373244+eliastobin@users.noreply.github.com"]
    kw = dict(timeout=90, capture_output=True, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    subprocess.run(git + ["pull", "-q", "--rebase"], **kw)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    entry = f"- {stamp} local, {len(recent)} replies reviewed:\n" + "\n".join("  " + ln for ln in findings.splitlines()) + "\n"
    head = "## Alfred self-audit"
    text = text.replace(head + "\n", head + "\n" + entry, 1) if head in text else text.rstrip() + f"\n\n{head}\n{entry}"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    subprocess.run(git + ["commit", "-qam", f"Alfred self-audit {stamp}"], **kw)
    subprocess.run(git + ["push", "-q", "origin", "HEAD:claude/project-thread-9mh3lh"], **kw)
    return findings


# -- the Morning Report: one page on the Desktop with everything the team did ---------------
def _md_checklist(text: str) -> list[tuple[str, str, str]]:
    """(section, mark, item) from TONIGHT.md lines like '- [x] item'."""
    out, section = [], ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        m = _re.match(r"- \[([ x~])\] (.*)", line)
        if m:
            out.append((section, m.group(1), m.group(2)))
    return out


def morning_report() -> str:
    """Write 'Morning Report.html' in the Gamma HQ folder and a shortcut on the Desktop."""
    import html
    import time

    e = html.escape
    summary, lib, act = {}, {}, {}
    for name, path, params in (("summary", "summary", None), ("lib", "library", None), ("act", "activity", {"limit": 40})):
        try:
            val = _get(path, params) or {}
        except Exception:
            val = {}
        if name == "summary":
            summary = val
        elif name == "lib":
            lib = val
        else:
            act = val
    pipe = summary.get("pipeline", {}) or {}
    demos = lib.get("demos", []) or []
    drafts = lib.get("drafts", []) or []
    agents = act.get("agents", []) or []
    events = act.get("events") or act.get("items") or act.get("recent") or []
    try:
        upload_progress()  # pulls the latest checklist first
    except Exception:
        pass
    checklist = _md_checklist(progress_text())
    done = [c for c in checklist if c[1] == "x"]
    open_ = [c for c in checklist if c[1] != "x"]

    def stat(label: str, value: Any, warm: bool = False) -> str:
        return f'<div class="stat{" warm" if warm else ""}"><span>{e(label)}</span><b>{e(str(value))}</b></div>'

    stats = "".join([
        stat("Leads found", (summary.get("leads") or {}).get("total", "-") if isinstance(summary.get("leads"), dict) else summary.get("leads", "-")),
        stat("Scored", pipe.get("scored_today", "-")),
        stat("Researched", pipe.get("researched_today", "-")),
        stat("Demo sites", pipe.get("demos_total", len(demos))),
        stat("Drafts for you", pipe.get("drafts_waiting", len(drafts)), warm=True),
    ])
    cards = []
    for d in demos:
        url = str(d.get("url") or d.get("preview_url") or "")
        thumb = d.get("thumb") or (url + "/img/0" if d.get("photos") else "")
        img = f'<img src="{e(thumb)}" alt="" loading="lazy" onerror="this.remove()">' if thumb else '<div class="noimg">Photos coming</div>'
        ver = d.get("design_version")
        cards.append(
            f'<a class="demo" href="{e(url)}" target="_blank" rel="noopener">{img}<div class="dtxt">'
            f'<b>{e(str(d.get("business_name", "")))}</b><span>{e(str(d.get("trade", "")).title())} · '
            f'{e(str(d.get("city", "")))}, {e(str(d.get("state", "")))} · score {e(str(d.get("qualifier_score", "-")))}'
            f'{" · design v" + e(str(ver)) if ver else ""}</span></div><i>Open demo →</i></a>'
        )
    draft_html = "".join(
        f'<details class="draft"><summary><b>{e(str(x.get("business_name", "")))}</b> — {e(str(x.get("subject", "")))}'
        f'<em>{"no email found yet" if not x.get("email") else e(str(x.get("email")))}</em></summary>'
        f'<pre>{e(str(x.get("body", "")))}</pre></details>'
        for x in drafts
    ) or "<p class=muted>No drafts yet.</p>"
    team = "".join(
        f'<li><b>{e(str(a.get("agent", "")))}</b> <span class=muted>{e(str(a.get("actions_24h", 0)))} jobs in 24 h · last {e(str(a.get("last_at", ""))[11:16])}</span>'
        f'<br>{e(str(a.get("last_details") or a.get("last_action") or ""))}</li>'
        for a in agents
    )
    feed = "".join(
        f'<li><b>{e(str(v.get("agent", "")))}</b> {e(str(v.get("details") or v.get("action") or ""))}</li>'
        for v in events[:15] if isinstance(v, dict)
    )
    def short(i: str) -> str:
        i = _re.sub(r"\s*\((done|NOT done)[^)]*\)?.*$", "", i).strip()
        return i if len(i) < 170 else i[:167].rsplit(" ", 1)[0] + "…"

    did = "".join(f'<li>{e(short(i))}</li>' for _, _, i in done)
    todo = "".join(f'<li><span class="tag">{"in progress" if m == "~" else "to do"}</span>{e(short(i))}</li>' for _, m, i in open_)
    shots_dir = os.path.join(LIBRARY, "Screenshots")
    shots = sorted(
        (f for f in os.listdir(shots_dir) if f.lower().endswith((".jpg", ".png"))) if os.path.isdir(shots_dir) else [],
        key=lambda f: os.path.getmtime(os.path.join(shots_dir, f)), reverse=True,
    )[:6]
    gallery = "".join(f'<a href="Screenshots/{e(f)}" target="_blank"><img src="Screenshots/{e(f)}" alt="{e(f)}" loading="lazy"></a>' for f in shots)
    hour = int(time.strftime("%H"))
    hello = "Good morning, sir." if 4 <= hour < 12 else "Good afternoon, sir." if hour < 17 else "Good evening, sir."
    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Morning Report · Gamma HQ</title><style>
:root{{--navy:#0a192f;--panel:#0f2340;--line:#1f3a5f;--gold:#d4af37;--text:#e8edf5;--muted:#9aa8bd}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(1200px 600px at 70% -10%,#1b3358 0,transparent 60%),var(--navy);color:var(--text);font:16px/1.55 "Segoe UI",system-ui,sans-serif}}
main{{max-width:1180px;margin:0 auto;padding:48px 24px 80px}}
h1{{font:600 clamp(34px,5vw,56px)/1.05 Georgia,serif;color:var(--gold);margin:0 0 6px;animation:rise .8s ease both}}
h2{{font:600 13px/1 "Segoe UI";letter-spacing:.18em;text-transform:uppercase;color:var(--gold);margin:44px 0 14px}}
.sub{{color:var(--muted);margin:0 0 28px}}.muted{{color:var(--muted)}}
.stats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}}
.stat{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px;animation:rise .7s ease both}}
.stat span{{display:block;color:var(--muted);font-size:13px}}.stat b{{font:600 34px/1.2 Georgia,serif}}.stat.warm{{border-color:var(--gold)}}.stat.warm b{{color:var(--gold)}}
.demos{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px}}
.demo{{display:flex;flex-direction:column;background:var(--panel);border:1px solid var(--line);border-radius:16px;overflow:hidden;color:inherit;text-decoration:none;transition:transform .25s ease,border-color .25s}}
.demo:hover,.demo:focus-visible{{transform:translateY(-3px);border-color:var(--gold);outline:none}}
.demo img,.noimg{{width:100%;aspect-ratio:16/10;object-fit:cover;background:#13294a;display:grid;place-items:center;color:var(--muted)}}
.dtxt{{padding:14px 16px 4px}}.dtxt b{{display:block;font-size:18px}}.dtxt span{{color:var(--muted);font-size:14px}}.demo i{{padding:6px 16px 16px;color:var(--gold);font-style:normal;font-size:14px}}
.cols{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}@media(max-width:820px){{.cols{{grid-template-columns:1fr}}}}
.box{{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px 20px}}
ul{{margin:0;padding-left:18px}}li{{margin:0 0 10px}}.box li::marker{{color:var(--gold)}}
.tag{{display:inline-block;font-size:11px;letter-spacing:.08em;text-transform:uppercase;border:1px solid var(--gold);color:var(--gold);border-radius:999px;padding:0 8px;margin-right:8px}}
.draft{{background:var(--panel);border:1px solid var(--line);border-radius:12px;margin:0 0 10px;padding:12px 16px}}
.draft summary{{cursor:pointer}}.draft em{{float:right;color:var(--muted);font-style:normal;font-size:13px}}.draft pre{{white-space:pre-wrap;font:14px/1.6 "Segoe UI";color:#cfd8e6}}
.gallery{{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}}.gallery img{{width:100%;aspect-ratio:16/10;object-fit:cover;object-position:top;border-radius:12px;border:1px solid var(--line)}}
.rule{{margin-top:40px;padding:14px 18px;border:1px solid var(--gold);border-radius:12px;color:var(--gold)}}
@keyframes rise{{from{{opacity:0;transform:translateY(10px)}}to{{opacity:1;transform:none}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important;transition:none!important}}}}
</style></head><body><main>
<h1>{hello}</h1><p class="sub">Here's what your team did while you were away. Updated {e(time.strftime("%A %d %B, %I:%M %p"))} by Alfred · refreshes every hour.</p>
<div class="stats">{stats}</div>
<h2>Demo sites built for real Louisville businesses</h2><div class="demos">{"".join(cards) or "<p class=muted>No demos yet.</p>"}</div>
<h2>Email drafts waiting for your approval</h2>{draft_html}
<div class="cols"><div><h2>Done overnight (Claude + Alfred)</h2><div class="box"><ul>{did or "<li>Nothing ticked yet.</li>"}</ul></div></div>
<div><h2>Still open</h2><div class="box"><ul>{todo or "<li>Everything on the list is done.</li>"}</ul></div></div></div>
<h2>The team</h2><div class="box"><ul>{team or "<li class=muted>No activity data.</li>"}</ul></div>
{"<h2>Just now</h2><div class=box><ul>" + feed + "</ul></div>" if feed else ""}
{"<h2>Screenshots</h2><div class=gallery>" + gallery + "</div>" if gallery else ""}
<p class="rule">Nothing has been sent, posted, spent or deleted. Every email waits for you.</p>
</main></body></html>"""
    os.makedirs(LIBRARY, exist_ok=True)
    out = os.path.join(LIBRARY, "Morning Report.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(page)
    for desk in (os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop"), os.path.join(os.path.expanduser("~"), "Desktop")):
        if os.path.isdir(desk):
            with open(os.path.join(desk, "Morning Report.url"), "w", encoding="utf-8") as f:
                f.write("[InternetShortcut]\nURL=file:///" + out.replace("\\", "/").replace(" ", "%20") + "\n")
            break
    _REPORT["at"] = time.time()
    return out


_REPORT: dict[str, Any] = {"at": 0.0}


# -- approvals go to Elias on Telegram: one short note when new drafts wait for him ----------
_APPR: dict[str, Any] = {"at": 0.0}
_APPROVALS = os.path.join(os.path.expanduser("~"), ".openjarvis", "alfred_approvals.json")


def notify_approvals() -> int:
    """Tell Elias (Telegram, via Gamma HQ) about drafts he hasn't heard of. Quiet 11 PM-7 AM."""
    import time

    hour = int(time.strftime("%H"))
    if hour >= 23 or hour < 7:
        return 0  # never wake him; the note waits for the morning
    try:
        with open(_APPROVALS, encoding="utf-8") as f:
            told = set(json.load(f).get("drafts", []))
    except Exception:
        told = set()
    drafts = (_get("library") or {}).get("drafts", []) or []
    new = [d for d in drafts if str(d.get("id")) not in told and str(d.get("status", "draft")) == "draft"]
    if not new:
        return 0
    names = ", ".join(str(d.get("business_name", "?")) for d in new[:6]) + (" and more" if len(new) > 6 else "")
    send(
        f"Approval needed, sir: {len(new)} email draft{'s' if len(new) != 1 else ''} waiting for you "
        f"({names}). Sending is still OFF until the dry run is proven: approving only marks a "
        "draft ready, nothing goes out. They're in your Morning Report on the Desktop.",
        to="elias",
    )
    told |= {str(d.get("id")) for d in new}
    with open(_APPROVALS, "w", encoding="utf-8") as f:
        json.dump({"drafts": sorted(told)}, f)
    return len(new)


def _hub_persona() -> str:
    try:
        from ultron.server import hub

        return hub.persona_prompt()
    except Exception:
        return ""
