#!/usr/bin/env python3
"""Check that a watch-along room asset directory has the required files (v0.2.0).

Usage: python3 check_assets.py <room_dir>

Changes in 0.2.0:
- 1v1 knowledge file is REQUIRED for every room (not per-subcategory optional).
- chat_prompt.md and npc_prompt.md are checked explicitly (not "any md in step 3").
- Cover can be satisfied by a local file OR a cover-skill CDN url (cover_cdn_url / cdnUrl).
- Scans persona copy for forbidden "fictional/AI self-identification" phrases.
- Checks intro <= 120 chars and tags <= 3 items (each <= 30 chars).
Read-only; never writes or deletes files.
"""
from __future__ import annotations

import json
import os
import re
import sys

STEPS = [
    "1_数字人信息",
    "2_直播间参数",
    "3_Agent配置",
    "4_运营配置与建房",
]
VIDEO_EXT = {".mp4", ".mov", ".webm"}
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
DOC_EXT = {".txt", ".md", ".doc", ".docx", ".pdf"}

# Self-identification as fictional / AI. Avoids flagging legitimate words like a
# person's name or generic cultural text that merely mentions AI as a topic.
# Keep in sync with watchalong-room-setup/scripts/room_setup_lib.py FORBIDDEN_PERSONA_PATTERNS
FORBIDDEN_PATTERNS = [
    r"fictional\s+(character|host|persona|experience|companion|watch)",
    r"\byou\s+are\b[^\n.!?]{0,50}\bfictional\b",
    r"\byour\s+name\s+is\b[^\n.!?]{0,50}\bfictional\b",
    r"\bkeep\b[^\n.!?]{0,40}\bfictional\b",
    r"\bi\s+am\s+fictional\b",
    r"\bi['’]m\s+fictional\b",
    r"you\s+are\s+an\s+AI\b",
    r"\bi\s+am\s+an\s+AI\b",
    r"\bi['’]m\s+an\s+AI\s+(assistant|language|model)\b",
    r"\bvirtual\s+character\b",
    r"\bdigital\s+human\s+character\b",
    r"\bnot\s+a\s+real\s+person\b",
    r"虚构的陪看主播",
    r"虚构角色体验",
    r"你是虚构角色",
    r"作为数字人",
    r"作为\s*AI\s*助手",
]
FORBIDDEN_RE = re.compile("|".join(f"(?:{p})" for p in FORBIDDEN_PATTERNS), re.IGNORECASE)


def find_persona_violation(text: str) -> str | None:
    """Return first match, skipping quoted bad-example phrases on negative-rule lines (e.g. 不用“作为数字人”)."""
    cleaned_lines = []
    for line in (text or "").splitlines():
        if re.search(r"(不用|不要|禁止|避免|切勿|严禁|never\s+say|do\s+not\s+say|don't\s+say|avoid\s+saying)", line, re.I) and ("“" in line or '"' in line):
            line = re.sub(r"[“\"][^”\"]*[”\"]", "", line)
        cleaned_lines.append(line)
    m = FORBIDDEN_RE.search("\n".join(cleaned_lines))
    return m.group(0) if m else None


def files_in(d: str) -> list[str]:
    if not os.path.isdir(d):
        return []
    return [
        os.path.join(d, f)
        for f in sorted(os.listdir(d))
        if os.path.isfile(os.path.join(d, f)) and f != ".DS_Store"
    ]


def ext(path: str) -> str:
    return os.path.splitext(path)[1].lower()


def non_empty(path: str) -> bool:
    return os.path.isfile(path) and os.path.getsize(path) > 0


def find_by_ext(files: list[str], exts: set[str]) -> list[str]:
    return [f for f in files if ext(f) in exts]


def scan_persona_text(label: str, text: str, problems: list[str]) -> None:
    hit = find_persona_violation(text)
    if hit:
        problems.append(f"{label}: 命中「自称虚构/AI」违禁表述 -> {hit!r}（请按 persona-and-deflection.md 改写）")


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python3 check_assets.py <room_dir>", file=sys.stderr)
        return 2
    room = sys.argv[1]
    if not os.path.isdir(room):
        print(f"Room directory not found: {room}", file=sys.stderr)
        return 2

    sf = {s: files_in(os.path.join(room, s)) for s in STEPS}
    step3_dir = os.path.join(room, "3_Agent配置")

    room_json = os.path.join(room, "room.json")
    data = {}
    has_json = os.path.isfile(room_json)
    if has_json:
        try:
            with open(room_json, encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as e:
            print(f"ERROR: room.json parse failed: {e}", file=sys.stderr)
            has_json = False

    # Asset mapping lookup helper (supports assets[step][key].path)
    def mapped_path(step: str, keys: list[str]) -> str | None:
        assets = data.get("assets") or {}
        step_map = assets.get(step) or {}
        if not isinstance(step_map, dict):
            return None
        for k in keys:
            v = step_map.get(k)
            if isinstance(v, str) and v:
                return os.path.join(room, v)
            if isinstance(v, dict) and v.get("path"):
                return os.path.join(room, v["path"])
        return None

    checks: list[tuple[str, bool, str]] = []

    mp = mapped_path("1_数字人信息", ["数字人视频底板", "数字人视频底板_主直播", "主直播底板"])
    has_avatar_video = bool(mp and non_empty(mp)) or bool(
        any(non_empty(f) for f in find_by_ext(sf["1_数字人信息"], VIDEO_EXT))
    )
    checks.append(("数字人视频底板（1_数字人信息）", has_avatar_video, mp or ""))

    chat_cfg = data.get("chat") or {}
    if chat_cfg.get("enabled", True):
        chat_mp = mapped_path("1_数字人信息", ["数字人视频底板_1V1", "单聊视频底板", "1v1视频"])
        has_chat_video = bool(chat_mp and non_empty(chat_mp)) or any(
            "1v1" in os.path.basename(f).lower() and non_empty(f)
            for f in find_by_ext(sf["1_数字人信息"], VIDEO_EXT)
        )
        checks.append((
            "1v1 单聊视频底板 1v1.mp4（CHAT_VIDEO，新建单聊必备，缺它报 40943）",
            has_chat_video,
            chat_mp or "",
        ))

    # Cover: local image or CDN url from cover skill
    cover_map = ((data.get("assets") or {}).get("2_直播间参数") or {}).get("竖屏封面")
    cover_cdn = data.get("cover_cdn_url") or (cover_map.get("cdnUrl") if isinstance(cover_map, dict) else None)
    local_covers = find_by_ext(sf["2_直播间参数"], IMAGE_EXT)
    has_cover = bool(cover_cdn or any(non_empty(f) for f in local_covers))
    checks.append(("竖屏封面（封面 Skill 交付文件或 cover_cdn_url）", has_cover, cover_cdn or (local_covers[0] if local_covers else "缺封面，请调用封面独立 Skill")))

    bg_map = ((data.get("assets") or {}).get("2_直播间参数") or {}).get("画中画背景视频")
    bg_files = find_by_ext(sf["2_直播间参数"], {".ts"})
    has_bg = bool(bg_files and any(non_empty(f) for f in bg_files)) or bool(
        isinstance(bg_map, dict) and bg_map.get("assetId") and not bg_map.get("path")
    )
    # Always require a local TS for fresh setup unless assetId belongs to same draft; keep local TS required.
    has_bg_local = bool(bg_files and any(non_empty(f) for f in bg_files))
    checks.append(("画中画背景视频 TS（2_直播间参数）", has_bg_local or has_bg, bg_files[0] if bg_files else ""))

    for fname, field_key in [
        ("soul_md.md", "soul_md"),
        ("agents_md.md", "agents_md"),
        ("chat_prompt.md", "chat_prompt"),
        ("npc_prompt.md", "npc_prompt"),
    ]:
        rel = data.get(field_key) or f"3_Agent配置/{fname}"
        p = os.path.join(room, rel)
        ok = non_empty(p)
        checks.append((f"{fname}（{rel}）", ok, p))

    # Knowledge file: required. Prefer explicit mapping/field, fallback to any doc in step 3 excluding known prompt md files.
    kb_rel = data.get("knowledge_file")
    kb_mp = mapped_path("3_Agent配置", ["单聊知识库文件", "知识库"])
    prompt_names = {"soul_md.md", "agents_md.md", "chat_prompt.md", "npc_prompt.md"}
    candidate_docs = [
        f for f in find_by_ext(sf["3_Agent配置"], DOC_EXT)
        if os.path.basename(f).lower() not in prompt_names
    ]
    kb_path = kb_mp or (os.path.join(room, kb_rel) if kb_rel else (candidate_docs[0] if candidate_docs else None))
    kb_ok = bool(kb_path and non_empty(kb_path) and os.path.getsize(kb_path) <= 100 * 1024 * 1024)
    checks.append(("单聊知识库文件（所有陪看必备）", kb_ok, kb_path or "缺 3_Agent配置/Room_Knowledge.md"))

    avatars = find_by_ext(sf["4_运营配置与建房"], IMAGE_EXT)
    checks.append(("主播头像（4_运营配置与建房）", bool(avatars and any(non_empty(f) for f in avatars)), avatars[0] if avatars else ""))

    checks.append(("room.json 配置包", has_json, room_json))
    external_link = data.get("external_link")
    checks.append(("陪看外链 external_link（陪看类必备）", bool(external_link), str(external_link or "")))

    intro = data.get("intro") or ""
    checks.append((f"intro 长度 ≤120 字符（当前 {len(intro)}）", 0 < len(intro) <= 120, f"{len(intro)} chars"))
    tags = data.get("tags") or []
    tags_ok = 0 < len(tags) <= 3 and all(isinstance(t, str) and 0 < len(t) <= 30 for t in tags)
    checks.append((f"tags 1–3 个且每个 ≤30 字符（当前 {len(tags)} 个）", tags_ok, str(tags)))

    problems: list[str] = []
    for fname in ("soul_md.md", "agents_md.md", "chat_prompt.md"):
        p = os.path.join(step3_dir, fname)
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="ignore") as fh:
                scan_persona_text(fname, fh.read(), problems)
    if kb_path and non_empty(kb_path) and ext(kb_path) in {".md", ".txt"}:
        with open(kb_path, encoding="utf-8", errors="ignore") as fh:
            scan_persona_text("Room_Knowledge", fh.read(), problems)

    print(f"Room: {room}")
    missing = []
    for name, ok, _info in checks:
        print(f"  [{'OK' if ok else 'MISSING/INVALID'}] {name}")
        if not ok:
            missing.append(name)
    for p in problems:
        print(f"  [PERSONA-FAIL] {p}")
    print(f"Result: files/fields {len(checks) - len(missing)}/{len(checks)} passed, missing/invalid {len(missing)}, persona violations {len(problems)}")
    return 0 if not missing and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
