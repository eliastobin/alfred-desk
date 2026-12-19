"""Alfred's Settings hub: the models he uses, skills from GitHub and his personality.

Everything lives in small JSON files in ~/.openjarvis, so it changes without code edits.
Paid models are saved locked until Elias approves on Telegram. Skills from GitHub are
cloned read-only into a quarantine folder, scanned, and copied (text files only) after
Elias approves on Telegram. Nothing from a repo is ever run.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from typing import Any

logger = logging.getLogger(__name__)

HOME = os.path.join(os.path.expanduser("~"), ".openjarvis")
MODELS = os.path.join(HOME, "models.json")
SKILLS_STATE = os.path.join(HOME, "skills.json")
PERSONA = os.path.join(HOME, "alfred_persona.json")
QUARANTINE = os.path.join(HOME, "skills-quarantine")
SKILLS_DIR = os.path.join(HOME, "skills")
ROLES = ("chat", "tools", "screen", "fallback", "video")

PROVIDERS = {  # name: (OpenAI-compatible base URL, key name in cloud-keys.env)
    "openrouter": ("https://openrouter.ai/api/v1", "OPENROUTER_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "NVIDIA_API_KEY"),
    "ollama": (os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/v1", ""),
    "comfyui": ("", ""),  # image/video models in ComfyUI on this PC (not chat)
    "lmstudio": ("http://localhost:1234/v1", ""),  # LM Studio's local server
    # Hermes Agent's brain: the Magnitude app on this PC (llama.cpp, OpenAI-compatible, no key)
    "hermes": (os.environ.get("MAGNITUDE_URL", "http://127.0.0.1:10100").rstrip("/") + "/inference/v1", ""),
}
LOCAL = ("ollama", "comfyui", "lmstudio", "hermes")  # run on this PC: free
BIG_GB = 11  # over this a 12 GB GPU offloads to CPU: works, but slow

# Backup order when the cloud brain drops: the first installed model wins.
# Uncensored/abliterated models are listed but never auto-picked as the brain.
# Local models are re-scanned this often so newly pulled ones appear without
# clicking Import.
FALLBACK_PREFERENCE = ("ollama:qwen3:14b", "ollama:gemma4:12b", "ollama:qwen3:8b")
AUTO_IMPORT_MINUTES = 10


def _read(path: str, default: Any) -> Any:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write(path: str, data: Any) -> None:
    os.makedirs(HOME, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


# -- models ---------------------------------------------------------------------------------
def is_free(provider: str, model: str) -> bool:
    """Ollama runs on this PC; NVIDIA's API is free-tier; OpenRouter marks free models ':free'."""
    return provider in (*LOCAL, "nvidia") or model.endswith(":free")


def models() -> dict[str, Any]:
    cfg = _read(MODELS, {})
    cfg.setdefault("models", [])
    cfg.setdefault("roles", {})
    for m in cfg["models"]:
        m["free"] = is_free(m["provider"], m["model"])
        m["usable"] = m["free"] or bool(m.get("approved"))
    return cfg


def add_model(provider: str, model: str) -> dict[str, Any]:
    provider, model = provider.strip().lower(), model.strip()
    if provider not in PROVIDERS or not re.fullmatch(r"[\w./:@+-]{2,120}", model):
        raise ValueError("Pick a provider and paste a model id")
    cfg = models()
    mid = f"{provider}:{model}"
    if not any(m["id"] == mid for m in cfg["models"]):
        cfg["models"].append({"id": mid, "provider": provider, "model": model, "approved": False})
        _write(MODELS, cfg)
        if not is_free(provider, model):
            _ask_elias(
                f"Paid model added in Settings: {model} ({provider}). It costs money, so it stays "
                f"locked. Reply 'approve model {model}' to unlock it, or ignore to keep it off."
            )
    return models()


def _get(url: str) -> Any:
    import httpx

    try:
        r = httpx.get(url, timeout=4)
        r.raise_for_status()
        return r.json()
    except Exception:
        return {}


_SKIP = re.compile(r"mmproj|ngram|dflash|embed|-0000[2-9]-of-", re.I)  # helper files, not chat models


def _gguf_files() -> list[str]:
    """.gguf files in the usual folders (a few levels deep, skipping code folders)."""
    home = os.path.expanduser("~")
    roots = [os.path.join(home, p) for p in (".lmstudio", ".cache/huggingface", ".magnitude/models",
                                              "Downloads", "Documents/Dev")]
    out = []
    for root in roots:
        base = root.count(os.sep)
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in ("node_modules", ".git", ".venv", "dist", "blobs")]
            if d.count(os.sep) - base >= 7:
                dirs[:] = []
            out += [os.path.join(d, f) for f in files if f.lower().endswith(".gguf") and not _SKIP.search(f)]
    return out


def _gb(path: str) -> float:
    """Size of a .gguf, adding up every part of a split model."""
    m = re.search(r"-00001-of-(\d+)\.gguf$", path)
    parts = [path] if not m else [path.replace("-00001-of-", f"-{i:05d}-of-") for i in range(1, int(m[1]) + 1)]
    return round(sum(os.path.getsize(p) for p in parts if os.path.exists(p)) / 1e9, 1)


def scan_local() -> list[dict[str, Any]]:
    """Every model on this PC: Ollama, LM Studio, Hermes (Magnitude) and loose .gguf files."""
    found: list[dict[str, Any]] = []
    files = {os.path.basename(p).lower(): p for p in _gguf_files()}
    for m in _get(PROVIDERS["ollama"][0][:-3] + "/api/tags").get("models", []):
        found.append({"provider": "ollama", "model": m["name"], "gb": round(m.get("size", 0) / 1e9, 1)})
    for m in _get(PROVIDERS["lmstudio"][0] + "/models").get("data", []):
        hit = next((p for n, p in files.items() if m["id"].split("/")[-1].lower() in n), "")
        found.append({"provider": "lmstudio", "model": m["id"], "gb": _gb(hit) if hit else 0})
    for m in _get(PROVIDERS["hermes"][0] + "/models").get("data", []):
        if m.get("owned_by") == "ollama":  # Magnitude re-serving an Ollama model: already listed
            continue
        hit = files.get(m["id"].split("/")[-1].lower(), "")
        found.append({"provider": "hermes", "model": m["id"], "name": m.get("name", ""), "gb": _gb(hit) if hit else 0})
    served = " ".join(f["model"].lower() for f in found)
    lms = os.path.join(os.path.expanduser("~"), ".lmstudio", "models")
    for name, path in files.items():
        if ".magnitude" in path or os.path.splitext(name)[0] in served:
            continue
        # LM Studio can serve its own folder once its server is on; elsewhere it's a file only
        found.append({"provider": "lmstudio", "model": os.path.splitext(name)[0], "gb": _gb(path),
                      "file": path, "offline": not path.startswith(lms)})
    for f in found:
        f["big"] = f["gb"] > BIG_GB
    return found


def import_local() -> dict[str, Any]:
    """Register every local model (loads nothing). Returns how many were new."""
    cfg = models()
    have = {m["id"] for m in cfg["models"]}
    found = scan_local()
    new = 0
    for f in found:
        mid = f"{f['provider']}:{f['model']}"
        entry = {"id": mid, "provider": f["provider"], "model": f["model"], "approved": False,
                 "gb": f["gb"], "big": f["big"], "label": f.get("name", ""), "file": f.get("file", "")}
        if mid in have:
            next(m for m in cfg["models"] if m["id"] == mid).update(gb=f["gb"], big=f["big"])
            continue
        cfg["models"].append(entry)
        have.add(mid)
        new += 1
    _write(MODELS, cfg)
    return {"found": len(found), "new": new, "big": [f["model"] for f in found if f["big"]]}


_UNCENSORED = re.compile(r"abliterated|uncensored", re.I)


def _pick_fallback(cfg: dict[str, Any]) -> str | None:
    """First installed local chat model to keep as the safety net. Uncensored and
    abliterated models are listed like any other but are never picked automatically
    as Alfred's brain; Elias can still choose one himself in Settings."""
    ids = {m["id"] for m in cfg["models"]}
    for mid in FALLBACK_PREFERENCE:
        if mid in ids and not _UNCENSORED.search(mid):
            return mid
    for m in cfg["models"]:
        if m["provider"] == "ollama" and m["usable"] and not _UNCENSORED.search(m["model"]):
            return m["id"]
    return None


def ensure_fallback() -> str | None:
    """Keep a working safety net: set the fallback role when it is unset or its
    model is gone. Elias's own pick is left alone. Returns the model set, or None."""
    cfg = models()
    cur = cfg["roles"].get("fallback", "")
    if cur and any(m["id"] == cur for m in cfg["models"]):
        return None  # his pick still stands
    pick = _pick_fallback(cfg)
    if pick and pick != cur:
        cfg["roles"]["fallback"] = pick
        _write(MODELS, cfg)
        logger.info("Fallback safety net set to %s", pick)
        return pick
    return None


def _auto_import_once() -> None:
    """Import every local model and keep the fallback net fresh. Never raises."""
    try:
        res = import_local()
        logger.info("Auto-import: %s local models, %s new", res["found"], res["new"])
    except Exception as exc:
        logger.info("Auto-import skipped: %s", type(exc).__name__)
    try:
        ensure_fallback()
    except Exception as exc:
        logger.info("Fallback check skipped: %s", type(exc).__name__)


_AUTO_STARTED = False


def start_auto_import() -> None:
    """Background thread: import now, then every AUTO_IMPORT_MINUTES. Lives in the
    desktop process; the server re-reads models.json on each request, so the
    imported models and the fallback pick apply without a restart."""
    global _AUTO_STARTED
    if _AUTO_STARTED:
        return
    _AUTO_STARTED = True
    import threading

    def loop() -> None:
        while True:
            _auto_import_once()
            time.sleep(AUTO_IMPORT_MINUTES * 60)

    threading.Thread(target=loop, daemon=True, name="hub-auto-import").start()


def remove_model(mid: str) -> dict[str, Any]:
    cfg = models()
    cfg["models"] = [m for m in cfg["models"] if m["id"] != mid]
    cfg["roles"] = {r: v for r, v in cfg["roles"].items() if v != mid}
    _write(MODELS, cfg)
    return models()


def set_roles(roles: dict[str, str]) -> dict[str, Any]:
    cfg = models()
    ids = {m["id"]: m for m in cfg["models"]}
    for role, mid in roles.items():
        if role not in ROLES:
            continue
        if not mid:
            cfg["roles"].pop(role, None)
        elif mid in ids and ids[mid]["usable"]:
            cfg["roles"][role] = mid
    _write(MODELS, cfg)
    return models()


def approve_model(model: str) -> bool:
    cfg = models()
    hit = False
    for m in cfg["models"]:
        if m["model"] == model or m["id"] == model:
            m["approved"] = hit = True
    if hit:
        _write(MODELS, cfg)
    return hit


def _key(name: str) -> str:
    if not name:
        return "ollama"
    from ultron.server.cloud_router import _load_keys

    return os.environ.get(name) or _load_keys().get(name, "")


def endpoint_for(role: str) -> tuple[str, dict[str, str], str] | None:
    """(chat URL, headers, model) for a role picked in Settings, or None to keep the default."""
    cfg = models()
    mid = cfg["roles"].get(role)
    m = next((x for x in cfg["models"] if x["id"] == mid and x["usable"]), None)
    if not m or m["provider"] == "comfyui":
        return None
    base, key_name = PROVIDERS[m["provider"]]
    return f"{base}/chat/completions", {"Authorization": f"Bearer {_key(key_name)}"}, m["model"]


def test_model(mid: str) -> dict[str, Any]:
    import httpx

    m = next((x for x in models()["models"] if x["id"] == mid), None)
    if not m:
        return {"ok": False, "error": "not found"}
    if not m["usable"]:
        return {"ok": False, "error": "Locked: needs Elias's Approve on Telegram"}
    if m["provider"] == "comfyui":
        return {"ok": True, "ms": 0, "note": "Test it by asking Alfred to make a clip."}
    base, key_name = PROVIDERS[m["provider"]]
    t = time.time()
    try:
        r = httpx.post(
            f"{base}/chat/completions",
            json={"model": m["model"], "messages": [{"role": "user", "content": "Say OK."}], "max_tokens": 200},
            headers={"Authorization": f"Bearer {_key(key_name)}"},
            timeout=240 if m.get("big") else 60,  # big models take minutes to load
        )
        r.raise_for_status()
        return {"ok": True, "ms": int((time.time() - t) * 1000)}
    except Exception as exc:
        code = getattr(getattr(exc, "response", None), "status_code", "")
        return {"ok": False, "error": f"{type(exc).__name__} {code}".strip()}


# -- skills from GitHub ---------------------------------------------------------------------
_RISKS = {
    "scripts": re.compile(r"\.(sh|ps1|bat|cmd|exe|dll|py|js|mjs|ts)$", re.I),
    "installers": re.compile(r"(^|/)(package\.json|setup\.py|pyproject\.toml|requirements.*\.txt|install[^/]*)$", re.I),
}
_CONTENT = {
    "network calls": re.compile(r"\b(curl|wget|requests\.|httpx\.|fetch\(|urllib|Invoke-WebRequest)", re.I),
    "secrets access": re.compile(r"(api[_-]?key|token|password|\.ssh|\.env\b|credentials)", re.I),
    "runs commands": re.compile(r"\b(subprocess|os\.system|exec\(|eval\(|child_process|Start-Process)", re.I),
}


def skills() -> dict[str, Any]:
    st = _read(SKILLS_STATE, {"pending": {}})
    installed = []
    if os.path.isdir(SKILLS_DIR):
        for name in sorted(os.listdir(SKILLS_DIR)):
            md = os.path.join(SKILLS_DIR, name, "SKILL.md")
            if os.path.isfile(md):
                installed.append({"name": name, "about": _about(md)})
    return {"pending": st.get("pending", {}), "installed": installed}


def _about(md: str) -> str:
    try:
        text = open(md, encoding="utf-8", errors="replace").read(4000)
    except OSError:
        return ""
    m = re.search(r"^description:[ \t]*[>|]?-?[ \t]*\n?((?:.+\n?)(?:[ \t]+.+\n?)*)", text, re.M)
    about = " ".join(m.group(1).split()) if m else (text.strip().splitlines() or [""])[0]
    return about.strip("'\"")[:200]


def add_skill_repo(url: str) -> dict[str, Any]:
    m = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?", url.strip())
    if not m:
        raise ValueError("Paste a GitHub repo link like https://github.com/owner/repo")
    sid = f"{m[1]}-{m[2]}".lower()
    dest = os.path.join(QUARANTINE, sid)
    if os.path.isdir(dest):
        shutil.rmtree(dest, ignore_errors=True)
    os.makedirs(QUARANTINE, exist_ok=True)
    r = subprocess.run(
        ["git", "clone", "--depth", "1", "--no-tags", "-c", "core.hooksPath=/dev/null", url.strip(), dest],
        capture_output=True, text=True, timeout=180, stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode != 0:
        raise ValueError("Couldn't download that repo (is it public?)")
    shutil.rmtree(os.path.join(dest, ".git"), ignore_errors=True)
    found, flags, files = [], {}, 0
    for root, _dirs, names in os.walk(dest):
        for n in names:
            files += 1
            rel = os.path.relpath(os.path.join(root, n), dest).replace("\\", "/")
            if n.upper() == "SKILL.MD":
                found.append(os.path.dirname(rel) or ".")
            for label, rx in _RISKS.items():
                if rx.search(rel):
                    flags.setdefault(label, []).append(rel)
            if n.lower().endswith((".md", ".txt", ".py", ".js", ".sh", ".ps1", ".json", ".toml")):
                try:
                    text = open(os.path.join(root, n), encoding="utf-8", errors="replace").read(200_000)
                except OSError:
                    continue
                for label, rx in _CONTENT.items():
                    if rx.search(text):
                        flags.setdefault(label, []).append(rel)
    summary = (
        f"{len(found)} skill(s) in {files} files. "
        + ("; ".join(f"{k}: {len(v)} file(s)" for k, v in flags.items()) or "no risky files found")
        + ". Only the skills' text files would be copied; nothing gets run."
    )
    st = _read(SKILLS_STATE, {"pending": {}})
    st.setdefault("pending", {})[sid] = {"url": url.strip(), "skills": found, "summary": summary,
                                         "at": time.strftime("%Y-%m-%d %H:%M")}
    _write(SKILLS_STATE, st)
    _ask_elias(
        f"New skill to check: {url.strip()}\n{summary}\n"
        f"Reply 'approve skill {sid}' to add it, or 'skip skill {sid}'."
        if found else f"Checked {url.strip()}: it has no SKILL.md, so there's nothing to add. Skipped."
    )
    if not found:
        skip_skill(sid)
    return skills()


def approve_skill(sid: str) -> str:
    st = _read(SKILLS_STATE, {"pending": {}})
    p = st.get("pending", {}).pop(sid, None)
    if not p:
        return f"There's no pending skill called {sid}."
    src_root = os.path.join(QUARANTINE, sid)
    added = []
    for rel in p["skills"]:
        src = os.path.join(src_root, rel)
        name = re.sub(r"[^\w.-]+", "-", os.path.basename(os.path.normpath(src)) if rel != "." else sid)
        dst = os.path.join(SKILLS_DIR, name)
        for root, _d, names in os.walk(src):
            for n in names:
                if n.lower().endswith((".md", ".txt")):  # text only: nothing executable comes in
                    out = os.path.join(dst, os.path.relpath(root, src))
                    os.makedirs(out, exist_ok=True)
                    shutil.copyfile(os.path.join(root, n), os.path.join(out, n))
        added.append(name)
    _write(SKILLS_STATE, st)
    shutil.rmtree(src_root, ignore_errors=True)
    return f"Added {len(added)} skill(s): {', '.join(added)}."


def skip_skill(sid: str) -> str:
    st = _read(SKILLS_STATE, {"pending": {}})
    st.get("pending", {}).pop(sid, None)
    _write(SKILLS_STATE, st)
    shutil.rmtree(os.path.join(QUARANTINE, sid), ignore_errors=True)
    return f"Skipped {sid}; its download was removed."


def remove_skill(name: str) -> dict[str, Any]:
    path = os.path.join(SKILLS_DIR, os.path.basename(name))
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    return skills()


def read_skill(name: str) -> str:
    path = os.path.join(SKILLS_DIR, os.path.basename(name), "SKILL.md")
    try:
        return open(path, encoding="utf-8", errors="replace").read(12000)
    except OSError:
        return f"No installed skill called {name}."


# -- personality and rules ------------------------------------------------------------------
def persona() -> dict[str, str]:
    p = _read(PERSONA, {})
    return {"personality": str(p.get("personality", "")), "rules": str(p.get("rules", ""))}


def set_persona(personality: str, rules: str) -> dict[str, str]:
    _write(PERSONA, {"personality": personality[:2000], "rules": rules[:4000]})
    return persona()


def persona_prompt() -> str:
    p = persona()
    out = ""
    if p["personality"].strip():
        out += "\nPersonality set by Elias: " + p["personality"].strip()
    if p["rules"].strip():
        out += "\nExtra rules set by Elias (follow them): " + p["rules"].strip()
    sk = skills()["installed"]
    if sk:
        out += "\nInstalled skills (read one with the alfred_skill tool): " + "; ".join(
            f"{s['name']}: {s['about'][:80]}" for s in sk[:20]
        )
    return out


# -- Telegram approvals ---------------------------------------------------------------------
def _ask_elias(text: str) -> None:
    try:
        from ultron.server import gamma_hq

        gamma_hq.send(text, to="elias")
    except Exception as exc:
        logger.info("Couldn't message Elias: %s", type(exc).__name__)


_APPROVAL = re.compile(r"^\s*(approve|skip)\s+(model|skill)\s+(\S+)\s*$", re.I)


def handle_reply(body: str) -> str | None:
    """Elias's 'approve model X' / 'approve skill X' / 'skip skill X' on Telegram."""
    m = _APPROVAL.match(body)
    if not m:
        return None
    verb, kind, name = m[1].lower(), m[2].lower(), m[3]
    if kind == "model":
        if verb == "skip":
            return f"Left {name} locked, sir."
        return f"Unlocked {name}, sir. Pick it in Settings > Models." if approve_model(name) else f"I can't find a model called {name}."
    return approve_skill(name) if verb == "approve" else skip_skill(name)
