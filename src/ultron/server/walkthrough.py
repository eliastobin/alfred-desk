"""Record a smooth scroll-through of a demo site (desktop and phone) as draft videos.

Run as a subprocess by media_tools (Playwright's sync API can't run inside Alfred's event
loop): python -m ultron.server.walkthrough <url> <business>. Uses the installed Edge.
Adds the caption "Free preview built for <Business>" and the Gamma logo; no music.
Drafts go to Gamma HQ\\Video Drafts\\<Business>; nothing is posted or sent.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

_NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)

HOME = os.path.expanduser("~")
DRAFTS = os.path.join(HOME, "Documents", "GWI-PC-Organization", "Gamma HQ", "Video Drafts")
LOGO = os.path.join(HOME, ".openjarvis", "gamma-logo-gold.png")
MUSIC = os.path.join(HOME, ".openjarvis", "walkthrough-music.mp3")  # made locally with ACE-Music (free)
FONT = "C\\:/Windows/Fonts/seguisb.ttf"  # Segoe UI Semibold (ffmpeg needs the colon escaped)
SIZES = {"desktop": ({"width": 1920, "height": 1080}, 1), "phone": ({"width": 390, "height": 693}, 1080 / 390)}
SCROLL_S, FPS, HOLD_S = 18, 30, 1.5


def _ease(p: float) -> float:
    return 2 * p * p if p < 0.5 else 1 - (-2 * p + 2) ** 2 / 2


def _add_music(ff: str, video: str) -> None:
    """Lay the calm instrumental under the video: low volume, 2 s fade-out. Skipped if no track."""
    if not os.path.isfile(MUSIC):
        return
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                video], capture_output=True, text=True, creationflags=_NOWIN).stdout or 0)
    if dur <= 0:
        return
    tmp = video[:-4] + ".music.mp4"
    af = f"volume=0.35,afade=t=in:d=1,afade=t=out:st={max(0.0, dur - 2):.2f}:d=2"
    r = subprocess.run([ff, "-loglevel", "error", "-y", "-i", video, "-stream_loop", "-1", "-i", MUSIC,
                        "-map", "0:v", "-map", "1:a", "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                        "-t", f"{dur:.2f}", tmp], creationflags=_NOWIN)
    if r.returncode == 0:
        os.replace(tmp, video)


def record(url: str, business: str) -> list[str]:
    """Frame-by-frame: scroll a set amount, screenshot, pipe into ffmpeg (smooth and exact,
    and needs no extra Playwright download)."""
    from playwright.sync_api import sync_playwright

    safe = re.sub(r"[^\w .&-]+", "", business).strip()[:60] or "Demo"
    out_dir = os.path.join(DRAFTS, safe)
    os.makedirs(out_dir, exist_ok=True)
    caption = re.sub(r"[\\:'%]", "", f"Free preview built for {business}")[:80]
    ff = shutil.which("ffmpeg") or "ffmpeg"
    made = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for kind, (view, scale) in SIZES.items():
            ctx = browser.new_context(viewport=view, device_scale_factor=scale, reduced_motion="no-preference")
            page = ctx.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(1200)
            end = page.evaluate("document.documentElement.scrollHeight - innerHeight")
            out = os.path.join(out_dir, f"{safe} - walkthrough {kind} - {time.strftime('%Y%m%d-%H%M')}.mp4")
            w = int(view["width"] * scale) // 2 * 2
            fs, lw = ("h/26", w // 10) if kind == "desktop" else ("h/40", w // 5)
            vf = (f"[1:v]format=rgba,colorkey=black:0.18:0.12,scale={lw}:-1[lg];[0:v]scale={w}:-2[v];"
                  f"[v][lg]overlay=W-w-40:40[o];[o]drawtext=fontfile='{FONT}':text='{caption}':"
                  f"fontcolor=white:fontsize={fs}:box=1:boxcolor=black@0.55:"
                  "boxborderw=18:x=(w-text_w)/2:y=h-text_h-h/14,format=yuv420p")
            proc = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                                     "-c:v", "mjpeg", "-i", "-", "-i", LOGO, "-filter_complex", vf, "-c:v", "libx264",
                                     "-crf", "20", "-preset", "medium", "-an", out], stdin=subprocess.PIPE,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            hold, n = int(HOLD_S * FPS), int(SCROLL_S * FPS)
            frames = [0.0] * hold + [_ease(i / n) for i in range(n + 1)] + [1.0] * hold
            for f in frames:
                page.evaluate(f"scrollTo(0, {end * f:.1f})")
                proc.stdin.write(page.screenshot(type="jpeg", quality=88))
            proc.stdin.close()
            if proc.wait(timeout=600):
                raise RuntimeError("ffmpeg failed")
            ctx.close()
            _add_music(ff, out)
            made.append(out)
        browser.close()
    return made


if __name__ == "__main__":
    for f in record(sys.argv[1], sys.argv[2]):
        print(f)
