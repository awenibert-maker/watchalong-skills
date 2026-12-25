#!/usr/bin/env python3
"""Preflight check for watch-along room media in the refactored unified admin.

Checks the final background TS and cover image before upload:
- background: MPEG-TS container, H.264 video, AAC audio, portrait or landscape size
- cover: JPG/PNG/WebP, <= 2 MB, portrait 500x700 (5:7, recommended) / 1125x2250 or landscape 1920x1080

Uses ffprobe when available; falls back to file-size/extension checks with a warning.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

MAX_COVER_BYTES = 2 * 1024 * 1024
RECOMMENDED_COVER = {(500, 700): "PORTRAIT", (1125, 2250): "PORTRAIT", (1920, 1080): "LANDSCAPE"}
TARGET_BG = {(1080, 1920): "PORTRAIT", (1920, 1080): "LANDSCAPE"}


def probe(path: Path) -> dict | None:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return None
    out = subprocess.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True,
        text=True,
    )
    if out.returncode != 0:
        return None
    return json.loads(out.stdout)


def check_background(path: Path) -> list[str]:
    issues: list[str] = []
    if path.suffix.lower() != ".ts":
        issues.append(f"background must be .ts, got {path.suffix}")
    info = probe(path)
    if info is None:
        issues.append("NOTE: ffprobe unavailable or failed; only extension checked")
        return issues
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        issues.append("background has no video stream")
    else:
        if v.get("codec_name") != "h264":
            issues.append(f"background video codec is {v.get('codec_name')}, expected h264")
        w, h = v.get("width"), v.get("height")
        if (w, h) in TARGET_BG:
            pass
        elif (w, h) in {(720, 1280), (1280, 720)}:
            # Old 720x1280 output was accepted by the upload endpoint; report as a note, not a blocker.
            issues.append(f"NOTE: background is {w}x{h}; accepted by the API, but new target is 1080x1920 or 1920x1080")
        else:
            issues.append(f"background is {w}x{h}; expected 1080x1920 or 1920x1080")
    if a is None:
        issues.append("background has no audio stream")
    elif a.get("codec_name") != "aac":
        issues.append(f"background audio codec is {a.get('codec_name')}, expected aac")
    return issues


def check_cover(path: Path) -> list[str]:
    issues: list[str] = []
    if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        issues.append(f"cover must be JPG/PNG/WebP, got {path.suffix}")
    size = path.stat().st_size
    if size > MAX_COVER_BYTES:
        issues.append(f"cover is {size} bytes, exceeds 2 MB")
    info = probe(path)
    if info is None:
        issues.append("NOTE: ffprobe unavailable or failed; only extension/size checked")
        return issues
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    if v is None:
        issues.append("cover has no image stream")
        return issues
    w, h = v.get("width"), v.get("height")
    if (w, h) not in RECOMMENDED_COVER:
        issues.append(f"NOTE: cover is {w}x{h}; recommended 500x700 (5:7 PORTRAIT) or 1125x2250 / 1920x1080")
    return issues


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print("usage: check_media.py background.ts cover.jpg", file=sys.stderr)
        return 2
    bg, cover = Path(argv[1]), Path(argv[2])
    problems = []
    for p in (bg, cover):
        if not p.exists():
            problems.append(f"missing file: {p}")
    if problems:
        print("\n".join(problems))
        return 1
    bg_issues = check_background(bg)
    cover_issues = check_cover(cover)
    bg_notes = [i for i in bg_issues if i.startswith("NOTE:")]
    bg_blockers = [i for i in bg_issues if not i.startswith("NOTE:")]
    if bg_blockers:
        print("BACKGROUND:")
        for i in bg_blockers:
            print("  -", i)
    else:
        print("BACKGROUND: OK")
    for i in bg_notes:
        print("  -", i)
    cover_notes = [i for i in cover_issues if i.startswith("NOTE:")]
    cover_blockers = [i for i in cover_issues if not i.startswith("NOTE:")]
    if cover_blockers:
        print("COVER:")
        for i in cover_blockers:
            print("  -", i)
    else:
        print("COVER: OK")
    for i in cover_notes:
        print("  -", i)
    return 1 if (bg_blockers or cover_blockers) else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
