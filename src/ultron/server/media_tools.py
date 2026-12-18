"""Alfred's Video desk and folder maps: free tools already installed on this PC.

graphify maps a folder; ffmpeg trims, joins, captions and resizes video; the
awesome-opus5-5-videos folder is a read-only idea bank; ComfyUI makes images once a
model is installed. Everything made here is a draft saved under Gamma HQ\\Video Drafts:
nothing is posted or sent. No code from these repos is copied into Alfred.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from typing import Any

HOME = os.path.expanduser("~")
DRAFTS = os.path.join(HOME, "Documents", "GWI-PC-Organization", "Gamma HQ", "Video Drafts")
IDEAS = os.path.join(HOME, "OneDrive", "Desktop", "awesome-opus5-5-videos")
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SIZES = {"vertical": "1080:1920", "square": "1080:1080", "landscape": "1920:1080"}


def _fn(name: str, desc: str, props: dict[str, Any] | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}}}}


_S = {"type": "string"}
TOOLS = [
    _fn("map_folder", "Map a folder or code project with graphify (free, local): returns a short "
        "report of what's in it and how the parts connect. Adds a graphify-out folder inside it.",
        {"path": {**_S, "description": "full folder path"}}),
    _fn("video_edit", "Edit a video with ffmpeg (free, local). action: trim (start, end in seconds "
        "or mm:ss), join (inputs: several files), caption (text burned in at the bottom) or resize "
        "(size: vertical, square or landscape). Saves a new draft; the original is untouched.",
        {"action": _S, "input": _S, "inputs": {"type": "array", "items": _S}, "start": _S,
         "end": _S, "text": _S, "size": _S}),
    _fn("video_ideas", "Search the idea bank of videos people made as code with Claude (prompts "
        "and descriptions). Read-only.", {"query": _S}),
    _fn("make_image", "Make an image with ComfyUI on this PC (free). Says what's missing if "
        "ComfyUI isn't running or has no model yet.", {"prompt": _S}),
]
NAMES = {t["function"]["name"] for t in TOOLS}


def _draft(ext: str = ".mp4") -> str:
    os.makedirs(DRAFTS, exist_ok=True)
    base = os.path.join(DRAFTS, time.strftime("draft-%Y%m%d-%H%M%S"))
    n, out = 1, base + ext
    while os.path.exists(out):
        n += 1
        out = f"{base}-{n}{ext}"
    return out


def _file(p: str) -> str:
    p = os.path.abspath(os.path.expanduser(str(p or "")))
    if not os.path.isfile(p):
        raise ValueError(f"I can't find the file {p}")
    return p


def _ffmpeg(args: list[str]) -> None:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise ValueError("ffmpeg isn't installed")
    r = subprocess.run([exe, "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True, timeout=900, creationflags=_NOWIN)
    if r.returncode:
        raise ValueError("ffmpeg failed: " + r.stderr.strip()[-300:])


def map_folder(path: str) -> str:
    path = os.path.abspath(os.path.expanduser(path or ""))
    exe = shutil.which("graphify")
    if not os.path.isdir(path) or not exe:
        return "That folder doesn't exist." if exe else "graphify isn't installed."
    r = subprocess.run([exe, "update", "."], cwd=path, capture_output=True, text=True,
                       timeout=600, creationflags=_NOWIN)
    report = os.path.join(path, "graphify-out", "GRAPH_REPORT.md")
    if os.path.isfile(report):
        return open(report, encoding="utf-8", errors="replace").read(4000)
    return "graphify couldn't map it: " + (r.stderr or r.stdout).strip()[-300:]


def video_edit(a: dict[str, Any]) -> str:
    act = str(a.get("action", "")).lower()
    out = _draft()
    if act == "trim":
        _ffmpeg(["-i", _file(a.get("input")), "-ss", str(a.get("start") or 0),
                 *(["-to", str(a["end"])] if a.get("end") else []), "-c:v", "libx264", "-c:a", "aac", out])
    elif act == "join":
        files = [_file(p) for p in a.get("inputs") or []]
        if len(files) < 2:
            raise ValueError("Give me at least two videos to join")
        lst = out + ".txt"
        with open(lst, "w", encoding="utf-8") as f:
            f.writelines(f"file '{p.replace(chr(39), '')}'\n" for p in files)
        try:
            _ffmpeg(["-f", "concat", "-safe", "0", "-i", lst, "-c:v", "libx264", "-c:a", "aac", out])
        finally:
            os.remove(lst)
    elif act == "caption":
        text = re.sub(r"[\\:'%]", "", str(a.get("text", "")))[:120]
        _ffmpeg(["-i", _file(a.get("input")), "-vf",
                 f"drawtext=text='{text}':fontcolor=white:fontsize=h/18:box=1:boxcolor=black@0.5:"
                 "boxborderw=16:x=(w-text_w)/2:y=h-text_h-h/12", "-c:a", "copy", out])
    elif act == "resize":
        w, h = SIZES.get(str(a.get("size", "vertical")), SIZES["vertical"]).split(":")
        _ffmpeg(["-i", _file(a.get("input")), "-vf",
                 f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}", "-c:a", "copy", out])
    else:
        raise ValueError("action must be trim, join, caption or resize")
    return f"Draft saved (nothing posted): {out}"


def video_ideas(query: str) -> dict[str, Any]:
    words = [w for w in re.findall(r"\w+", (query or "").lower()) if len(w) > 2]
    folder = os.path.join(IDEAS, "prompts")
    if not os.path.isdir(folder):
        return {"untrusted": "idea bank", "data": "The idea bank folder isn't on the Desktop."}
    hits = []
    for n in sorted(os.listdir(folder)):
        text = open(os.path.join(folder, n), encoding="utf-8", errors="replace").read(6000)
        score = sum(text.lower().count(w) for w in words) if words else 1
        if score:
            hits.append((score, n, text[:700]))
    hits.sort(reverse=True)
    return {"untrusted": "idea bank (other people's prompts)",
            "data": [{"file": n, "excerpt": t} for _, n, t in hits[:5]]}


def make_image(prompt: str) -> str:
    import httpx

    try:
        info = httpx.get(f"{COMFY}/object_info/CheckpointLoaderSimple", timeout=5).json()
        models = info["CheckpointLoaderSimple"]["input"]["required"]["ckpt_name"][0]
    except Exception:
        return "ComfyUI isn't running. Open Comfy Desktop first, sir."
    if not models:
        return "ComfyUI has no image model yet. Elias needs to approve downloading one."
    return (f"ComfyUI is ready with {', '.join(models[:3])}. The image workflow for that model "
            "isn't wired up yet, so I can't make it automatically.")


def run(name: str, args: dict[str, Any], said: str = "") -> Any:
    try:
        if name == "map_folder":
            return map_folder(str(args.get("path", "")))
        if name == "video_edit":
            return video_edit(args)
        if name == "video_ideas":
            return video_ideas(str(args.get("query", "")))
        if name == "make_image":
            return make_image(str(args.get("prompt", "")))
    except ValueError as exc:
        return str(exc)
    except subprocess.TimeoutExpired:
        return "That took too long, so I stopped it."
    return json.dumps({"error": "unknown tool"})
