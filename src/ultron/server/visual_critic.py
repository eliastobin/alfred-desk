"""Visual Critic: a free local vision model (gemma4:12b) looks at each demo's desktop and phone
screenshots and scores what it can see against the Gamma Critic rubric. Read-only: it never
edits, sends or approves. Results go to Gamma HQ\\Critic on this PC, and to Gamma HQ's
Critic log when the Worker accepts POST /api/alfred/critic (otherwise they stay local).

Run: python -m ultron.server.visual_critic <preview url> <business>
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
from typing import Any

HOME = os.path.expanduser("~")
OUT = os.path.join(HOME, "Documents", "GWI-PC-Organization", "Gamma HQ", "Critic")
MODEL = os.environ.get("VISUAL_CRITIC_MODEL", "gemma4:12b")
OLLAMA = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
BANNED = ("elevate", "seamless", "top-notch", "look no further", "your trusted partner",
          "we pride ourselves", "unparalleled", "second to none", "one-stop shop",
          "state-of-the-art", "cutting-edge", "unmatched")

RUBRIC = """You are Gamma's Critic, a harsh creative director. You see two screenshots of a demo
website for a local business: the first is the desktop view, the second the phone view.
Score ONLY what you can see. Rubric (100):
- Hero hook (20): what they do and where, clear in 3 seconds
- Call to action (15): one obvious next step, phone number up top
- Visual quality (20): looks like a $5,000 custom site, not a template; photos are real and fill their frames
- Phone layout (15): readable, nothing cut off or overlapping, tap targets clear
- Trade fit (15): the look fits this exact trade
- Proud test (15): the owner would be impressed
Pass is 75+. Redo 50-74. Under 50 needs Elias.
Reply with JSON only: {"score": int, "headline": "one line", "problems": ["..."],
"fixes": ["one concrete fix per problem"], "roast": "one blunt sentence"}"""


def _shots(url: str) -> tuple[bytes, bytes, str]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True)
        try:
            d = b.new_page(viewport={"width": 1440, "height": 900})
            d.goto(url, wait_until="networkidle", timeout=60000)
            d.wait_for_timeout(1500)
            desk = d.screenshot(type="jpeg", quality=80)
            text = d.inner_text("body")[:20000]
            ph = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
            ph.goto(url, wait_until="networkidle", timeout=60000)
            ph.wait_for_timeout(1500)
            phone = ph.screenshot(type="jpeg", quality=80)
        finally:
            b.close()
    return desk, phone, text


def _ask(desk: bytes, phone: bytes, business: str) -> dict[str, Any]:
    import httpx

    r = httpx.post(f"{OLLAMA}/api/chat", timeout=600, json={
        "model": MODEL, "stream": False, "format": "json", "keep_alive": 0,
        "options": {"temperature": 0.2, "num_ctx": 8192},
        "messages": [{"role": "user", "content": f"Business: {business}\n\n{RUBRIC}",
                      "images": [base64.b64encode(desk).decode(), base64.b64encode(phone).decode()]}],
    })
    r.raise_for_status()
    raw = r.json()["message"]["content"]
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)


def review(url: str, business: str) -> dict[str, Any]:
    desk, phone, text = _shots(url)
    low = text.lower()
    hard = []
    if "tel:" not in text and not re.search(r"\(\d{3}\)\s?\d{3}-\d{4}", text):
        hard.append("No phone number visible (click-to-call missing)")
    hard += [f'Banned phrase on the page: "{w}"' for w in BANNED if w in low]
    if text.count("!") > 0:
        hard.append("Exclamation marks on the page")
    v = _ask(desk, phone, business)
    score = max(0, min(100, int(v.get("score", 0))))
    verdict = "redo" if hard else ("pass" if score >= 75 else "redo" if score >= 50 else "needs_elias")
    res = {
        "kind": "demo_visual", "ref_id": url.rstrip("/").rsplit("/", 1)[-1], "business": business,
        "url": url, "score": score, "verdict": verdict, "headline": str(v.get("headline", ""))[:200],
        "problems": hard + [str(x) for x in v.get("problems", [])][:8],
        "fixes": [str(x) for x in v.get("fixes", [])][:8], "roast": str(v.get("roast", ""))[:300],
        "model": MODEL, "at": time.strftime("%Y-%m-%d %H:%M"),
    }
    os.makedirs(OUT, exist_ok=True)
    stem = os.path.join(OUT, re.sub(r"[^\w -]", "", business).strip() or res["ref_id"])
    with open(stem + " - visual critic.json", "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    for name, img in (("desktop", desk), ("phone", phone)):
        with open(f"{stem} - {name}.jpg", "wb") as f:
            f.write(img)
    res["sent"] = _send(res)
    if res["sent"]:
        with open(stem + " - visual critic.json", "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
    return res


def _send(res: dict[str, Any]) -> bool:
    """Write the review to Gamma HQ's Critic log; False when the Worker doesn't accept it yet."""
    try:
        from ultron.server import gamma_hq

        gamma_hq._post("critic", {k: res[k] for k in ("kind", "ref_id", "headline", "score", "verdict",
                                                      "problems", "fixes", "roast", "model")})
        return True
    except Exception:
        return False


if __name__ == "__main__":
    print(json.dumps(review(sys.argv[1], " ".join(sys.argv[2:]) or "this business"), indent=2))


_SWEEP: dict[str, Any] = {"at": 0.0}


def sweep(limit: int = 3) -> list[dict[str, Any]]:
    """Review new demos (from Gamma HQ's call sheets) that have no visual review on this PC yet,
    and resend reviews Gamma HQ didn't accept before. A few per run, so the GPU stays free."""
    from ultron.server import gamma_hq

    _SWEEP["at"] = time.time()
    done: list[dict[str, Any]] = []
    try:
        lib = gamma_hq._get("library")
    except Exception:
        return done
    seen = set()
    for c in lib.get("calls", []) if isinstance(lib, dict) else []:
        m = re.search(r"https?://\S+/preview/\w+", str(c.get("body", "")))
        name = str(c.get("business_name") or "").strip()
        if not m or not name or m.group(0) in seen:
            continue
        seen.add(m.group(0))
        f = os.path.join(OUT, (re.sub(r"[^\w -]", "", name).strip() or "demo") + " - visual critic.json")
        if os.path.isfile(f):
            old = json.load(open(f, encoding="utf-8"))
            if not old.get("sent") and _send(old):
                old["sent"] = True
                json.dump(old, open(f, "w", encoding="utf-8"), indent=2)
            continue
        if len(done) >= limit:
            break
        try:
            done.append(review(m.group(0), name))
        except Exception as exc:
            done.append({"business": name, "error": type(exc).__name__})
    return done
