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
logger = __import__("logging").getLogger(__name__)
SIZES = {"vertical": "1080:1920", "square": "1080:1080", "landscape": "1920:1080"}


def _fn(name: str, desc: str, props: dict[str, Any] | None = None) -> dict:
    return {"type": "function", "function": {"name": name, "description": desc,
            "parameters": {"type": "object", "properties": props or {}}}}


_S = {"type": "string"}
TOOLS = [
    _fn("map_folder", "Map a folder or code project with graphify (free, local): returns a short "
        "report of what's in it and how the parts connect. Adds a graphify-out folder inside it.",
        {"path": {**_S, "description": "full folder path"}}),
    _fn("project_map", "Code Map: check this BEFORE reading any code file. Asks the graphify maps of "
        "Alfred's code (alfred-desk) and Gamma HQ's code. mode: query (a question, the default), "
        "path (from X to Y: 'X -> Y'), explain (one name), def (where a name is defined), callers "
        "(who calls a name). Read-only; returns files and line numbers.",
        {"question": _S, "mode": _S}),
    _fn("video_edit", "Edit a video with ffmpeg (free, local). action: trim (start, end in seconds "
        "or mm:ss), join (inputs: several files), caption (text burned in at the bottom) or resize "
        "(size: vertical, square or landscape). Saves a new draft; the original is untouched.",
        {"action": _S, "input": _S, "inputs": {"type": "array", "items": _S}, "start": _S,
         "end": _S, "text": _S, "size": _S}),
    _fn("video_ideas", "Search the idea bank of videos people made as code with Claude (prompts "
        "and descriptions). Read-only.", {"query": _S}),
    _fn("demo_walkthrough", "Record smooth scroll-through videos (desktop and phone) of a demo "
        "site with the caption 'Free preview built for <business>' and the Gamma logo. Saves drafts "
        "in Gamma HQ\\Video Drafts\\<business>; nothing is posted or sent. Takes about 2 minutes.",
        {"url": _S, "business": _S}),
    _fn("make_video", "Make a short AI video clip (about 3 seconds) with Wan 2.2 in ComfyUI on this "
        "PC (free, takes a few minutes). Saves a draft; nothing is posted.", {"prompt": _S}),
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


ALFRED_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
GAMMA_MAIN = os.path.join(HOME, ".openjarvis", "gammahq-main")  # read-only clone of gamma-hq main
GRAPHS = {"Alfred (alfred-desk)": ALFRED_REPO, "Gamma HQ (gamma-hq)": GAMMA_MAIN}
_MAPS: dict[str, Any] = {"busy": False, "at": 0.0}


def _graphify(args: list[str], cwd: str | None = None, timeout: int = 180) -> str:
    exe = shutil.which("graphify") or os.path.join(HOME, ".local", "bin", "graphify.exe")
    r = subprocess.run([exe, *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=_NOWIN,
                       stdin=subprocess.DEVNULL)
    return (r.stdout or r.stderr or "").strip()


def project_map(question: str, mode: str = "query") -> dict[str, Any] | str:
    mode = (mode or "query").strip().lower()
    q = (question or "").strip()[:300]
    if not q:
        return "Tell me what to look for in the code."
    out = []
    for label, root in GRAPHS.items():
        g = os.path.join(root, "graphify-out", "graph.json")
        if not os.path.isfile(g):
            continue
        if mode == "path" and "->" in q:
            a, b = (x.strip() for x in q.split("->", 1))
            args = ["path", a, b]
        elif mode in ("explain", "def", "callers"):
            args = [mode, q]
        else:
            args = ["query", q, "--budget", "1200"]
        try:
            out.append(f"## {label}\n" + _graphify(args + ["--graph", g])[:4500])
        except Exception as exc:
            out.append(f"## {label}\n(map lookup failed: {type(exc).__name__})")
    if not out:
        return "The code maps aren't built yet; they rebuild at start and after every pull."
    return {"untrusted": "code map", "data": "\n\n".join(out)}


def refresh_maps() -> bool:
    """Pull gamma-hq main (read-only clone) and rebuild both code maps. Local, free, no LLM."""
    if _MAPS["busy"]:
        return False
    _MAPS["busy"] = True
    try:
        git = ["git", "-c", "core.hooksPath=NUL"]
        if not os.path.isdir(os.path.join(GAMMA_MAIN, ".git")):
            subprocess.run(git + ["clone", "-q", "--depth", "1", "--branch", "main",
                                  "https://github.com/eliastobin/gamma-hq.git", GAMMA_MAIN],
                           capture_output=True, timeout=300, creationflags=_NOWIN, stdin=subprocess.DEVNULL)
        else:
            # read-only clone: our map rebuild touches its tracked graphify-out, so match main exactly
            for cmd in (["fetch", "-q", "origin", "main"], ["reset", "-q", "--hard", "origin/main"]):
                subprocess.run(git + ["-C", GAMMA_MAIN, *cmd], capture_output=True,
                               timeout=120, creationflags=_NOWIN, stdin=subprocess.DEVNULL)
        for root in GRAPHS.values():
            if os.path.isdir(root):
                _graphify(["update", "."], cwd=root, timeout=1500)
        _MAPS["at"] = time.time()
        return True
    except Exception as exc:
        logger.info("Code map refresh skipped: %s", type(exc).__name__)
        return False
    finally:
        _MAPS["busy"] = False


def refresh_maps_soon() -> None:
    import threading

    threading.Thread(target=refresh_maps, name="code-maps", daemon=True).start()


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


def _zimage(prompt: str, seed: int) -> dict[str, Any]:
    """ComfyUI's Z-Image Turbo graph: 8 steps, cfg 1, 1024x1024 (fits a 12 GB card)."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "z_image_turbo_bf16.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_3_4b_fp8_mixed.safetensors", "type": "lumina2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["1", 0], "shift": 3}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "6": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["5", 0]}},
        "7": {"class_type": "EmptySD3LatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0],
              "latent_image": ["7", 0], "seed": seed, "steps": 8, "cfg": 1, "sampler_name": "res_multistep",
              "scheduler": "simple", "denoise": 1}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "alfred"}},
    }


def make_image(prompt: str) -> str:
    import httpx

    prompt = (prompt or "").strip()[:800]
    if not prompt:
        return "Tell me what the image should show."
    try:
        info = httpx.get(f"{COMFY}/object_info/UNETLoader", timeout=5).json()
        models = info["UNETLoader"]["input"]["required"]["unet_name"][0]
    except Exception:
        return "ComfyUI isn't running. Open Comfy Desktop first, sir."
    if "z_image_turbo_bf16.safetensors" not in models:
        return "ComfyUI doesn't have the Z-Image Turbo model yet."
    r = httpx.post(f"{COMFY}/prompt", json={"prompt": _zimage(prompt, int(time.time()) % 2**31)}, timeout=30)
    if r.status_code != 200:
        return "ComfyUI refused the job: " + r.text[:300]
    pid = r.json()["prompt_id"]
    for _ in range(300):
        time.sleep(2)
        h = httpx.get(f"{COMFY}/history/{pid}", timeout=10).json().get(pid)
        if h and h.get("outputs"):
            img = next(iter(h["outputs"].values()))["images"][0]
            data = httpx.get(f"{COMFY}/view", params=img, timeout=30).content
            out = _draft(".png")
            with open(out, "wb") as f:
                f.write(data)
            return f"Image draft saved: {out}"
        if h and h.get("status", {}).get("status_str") == "error":
            return "ComfyUI hit an error making that image."
    return "The image took too long, so I stopped waiting."


NEG = ("blurry, low quality, distorted, watermark, text, subtitles, static, overexposed, "
       "deformed, extra limbs, jpeg artifacts")


def _wan(prompt: str, seed: int) -> dict[str, Any]:
    """ComfyUI's Wan 2.2 TI2V 5B graph at 832x480, 81 frames (about 3.4 s at 24 fps)."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "4": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": prompt}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": NEG}},
        "7": {"class_type": "Wan22ImageToVideoLatent", "inputs": {"vae": ["3", 0], "width": 832, "height": 480, "length": 81, "batch_size": 1}},
        "8": {"class_type": "KSampler", "inputs": {"model": ["4", 0], "positive": ["5", 0], "negative": ["6", 0],
              "latent_image": ["7", 0], "seed": seed, "steps": 20, "cfg": 5, "sampler_name": "uni_pc",
              "scheduler": "simple", "denoise": 1}},
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
        "10": {"class_type": "CreateVideo", "inputs": {"images": ["9", 0], "fps": 24}},
        "11": {"class_type": "SaveVideo", "inputs": {"video": ["10", 0], "filename_prefix": "alfred/clip", "format": "mp4", "codec": "h264"}},
    }


def _comfy_job(graph: dict[str, Any], ext: str, wait_s: int) -> str:
    import httpx

    r = httpx.post(f"{COMFY}/prompt", json={"prompt": graph}, timeout=30)
    if r.status_code != 200:
        return "ComfyUI refused the job: " + r.text[:300]
    pid = r.json()["prompt_id"]
    for _ in range(wait_s // 2):
        time.sleep(2)
        h = httpx.get(f"{COMFY}/history/{pid}", timeout=10).json().get(pid)
        if h and h.get("status", {}).get("status_str") == "error":
            return "ComfyUI hit an error: " + json.dumps(h["status"].get("messages", []))[-300:]
        if h and h.get("outputs"):
            files = [f for o in h["outputs"].values() for v in o.values() if isinstance(v, list)
                     for f in v if isinstance(f, dict) and "filename" in f]
            if not files:
                return "ComfyUI finished but saved nothing."
            data = httpx.get(f"{COMFY}/view", params=files[0], timeout=60).content
            out = _draft(ext)
            with open(out, "wb") as f:
                f.write(data)
            return f"Draft saved (nothing posted): {out}"
    return "That took too long, so I stopped waiting."


def make_video(prompt: str) -> str:
    import httpx

    prompt = (prompt or "").strip()[:800]
    if not prompt:
        return "Tell me what the clip should show."
    try:
        info = httpx.get(f"{COMFY}/object_info/UNETLoader", timeout=5).json()
        models = info["UNETLoader"]["input"]["required"]["unet_name"][0]
    except Exception:
        return "ComfyUI isn't running. Open Comfy Desktop first, sir."
    if "wan2.2_ti2v_5B_fp16.safetensors" not in models:
        return "ComfyUI doesn't have the Wan 2.2 video model yet."
    return _comfy_job(_wan(prompt, int(time.time()) % 2**31), ".mp4", 1800)


def demo_walkthrough(url: str, business: str) -> str:
    import sys

    if not re.match(r"https?://", url or ""):
        return "Give me the demo's web address."
    r = subprocess.run([sys.executable, "-m", "ultron.server.walkthrough", url, business or "Demo"],
                       capture_output=True, text=True, timeout=1200, creationflags=_NOWIN)
    files = [ln for ln in r.stdout.splitlines() if ln.endswith(".mp4")]
    if not files:
        return "The walkthrough didn't record: " + r.stderr.strip()[-300:]
    return "Drafts saved (nothing posted): " + "; ".join(files)


def run(name: str, args: dict[str, Any], said: str = "") -> Any:
    try:
        if name == "project_map":
            return project_map(str(args.get("question", "")), str(args.get("mode", "query")))
        if name == "map_folder":
            return map_folder(str(args.get("path", "")))
        if name == "video_edit":
            return video_edit(args)
        if name == "video_ideas":
            return video_ideas(str(args.get("query", "")))
        if name == "demo_walkthrough":
            return demo_walkthrough(str(args.get("url", "")), str(args.get("business", "")))
        if name == "make_video":
            return make_video(str(args.get("prompt", "")))
        if name == "make_image":
            return make_image(str(args.get("prompt", "")))
    except ValueError as exc:
        return str(exc)
    except subprocess.TimeoutExpired:
        return "That took too long, so I stopped it."
    return json.dumps({"error": "unknown tool"})
