#!/usr/bin/env python3
"""Check that a watch-along room asset directory has the required files.

Usage: python3 check_assets.py <room_dir>
Reads room.json (if present) plus the four-step directories and reports missing
required items. Read-only; never guesses or scans outside the given directory.
"""
import json
import os
import sys

STEPS = [
    "1_数字人信息",
    "2_直播间参数",
    "3_Agent配置",
    "4_运营配置与建房",
]
MEDIA_EXT = {".mp4", ".mov", ".webm", ".ts"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
DOC_EXT = {".txt", ".md", ".doc", ".docx", ".pdf"}


def files_in(d):
    if not os.path.isdir(d):
        return []
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, f))]


def ext(path):
    return os.path.splitext(path)[1].lower()


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 check_assets.py <room_dir>", file=sys.stderr)
        return 2
    room = sys.argv[1]
    if not os.path.isdir(room):
        print(f"Room directory not found: {room}", file=sys.stderr)
        return 2

    step_files = {s: files_in(os.path.join(room, s)) for s in STEPS}
    all_files = [f for fs in step_files.values() for f in fs]

    checks = []
    step1 = step_files["1_数字人信息"]
    checks.append(("数字人视频底板（1_数字人信息）", any(ext(f) in MEDIA_EXT and ext(f) != ".ts" for f in step1)))
    step2 = step_files["2_直播间参数"]
    checks.append(("竖屏封面（2_直播间参数）", any(ext(f) in IMAGE_EXT for f in step2)))
    checks.append(("画中画背景视频 TS（2_直播间参数）", any(ext(f) == ".ts" for f in step2)))
    step3 = step_files["3_Agent配置"]
    checks.append(("Agent 文案 soul_md/agents_md（3_Agent配置）", any(ext(f) in DOC_EXT for f in step3)))
    step4 = step_files["4_运营配置与建房"]
    checks.append(("主播头像（4_运营配置与建房）", any(ext(f) in IMAGE_EXT for f in step4)))

    room_json = os.path.join(room, "room.json")
    has_json = os.path.isfile(room_json)
    checks.append(("room.json 配置包", has_json))
    external_link = None
    if has_json:
        try:
            with open(room_json, encoding="utf-8") as fh:
                data = json.load(fh)
            external_link = data.get("external_link")
        except Exception as e:
            print(f"WARN: room.json parse failed: {e}", file=sys.stderr)
    checks.append(("陪看外链 external_link（room.json，陪看类必备）", bool(external_link)))

    print(f"Room: {room}")
    for s in STEPS:
        print(f"  {s}: {len(step_files[s])} file(s)")
    print("Checks:")
    missing = []
    for name, ok in checks:
        print(f"  [{'OK' if ok else 'MISSING'}] {name}")
        if not ok:
            missing.append(name)
    print(f"Result: {len(checks) - len(missing)}/{len(checks)} passed, {len(missing)} missing")
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main())
