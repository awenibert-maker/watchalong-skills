#!/usr/bin/env python3
"""Pure-Python helpers for watchalong-room-setup (v0.2.0).

- Asset resolution from room.json + four-step directories (with sensible fallbacks)
- Preflight validation (required KB, cover from cover skill, intro/tags limits, persona)
- Deterministic UUID5 requestIds (idempotent per draft/scope) and state persistence
- WebP -> JPG fallback conversion (for material/upload ROOM_COVER which rejects WebP)
No network calls here; safe to unit-test offline.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".webm"}
KB_EXT = {".md", ".txt", ".doc", ".docx", ".pdf"}
PROMPT_FILENAMES = {"soul_md.md", "agents_md.md", "chat_prompt.md", "npc_prompt.md"}

# Same persona self-identification patterns as gen's check_assets.py (keep both in sync).
FORBIDDEN_PERSONA_PATTERNS = [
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
FORBIDDEN_PERSONA_RE = re.compile("|".join(f"(?:{p})" for p in FORBIDDEN_PERSONA_PATTERNS), re.IGNORECASE)


def find_persona_violation(text: str) -> str | None:
    """Return first forbidden self-identification match, ignoring quoted examples on negative-rule lines."""
    cleaned_lines = []
    for line in (text or "").splitlines():
        if re.search(r"(不用|不要|禁止|避免|切勿|严禁|never\s+say|do\s+not\s+say|don't\s+say|avoid\s+saying)", line, re.I) and ("“" in line or '"' in line):
            line = re.sub(r"[“\"][^”\"]*[”\"]", "", line)
        cleaned_lines.append(line)
    m = FORBIDDEN_PERSONA_RE.search("\n".join(cleaned_lines))
    return m.group(0) if m else None

DEFAULT_PROGRAMME = (
    "Default watch-along format: no programme schedule. Keep the atmosphere warm and unhurried; "
    "let the video lead. Respond to viewers' specific comments and questions, and leave comfortable "
    "pauses instead of filling silence. Do not respond to every casual exclamation or greeting; keep "
    "comments brief so the room never feels noisy. You have your own life, tastes and opinions—never "
    "break character to describe or judge a live frame you cannot see."
)

STATE_FILENAME = "setup_state.json"


def load_room(room_dir: str | Path) -> dict:
    p = Path(room_dir) / "room.json"
    if not p.is_file():
        raise FileNotFoundError(f"room.json not found in {room_dir}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_json_atomic(path: Path, data: dict) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def request_id(scope: str, draft_key: str = "default") -> str:
    """Deterministic UUID4-shaped UUID5 for idempotent retries on the same logical target."""
    u = uuid.uuid5(uuid.NAMESPACE_URL, f"watchalong-room-setup-v2:{draft_key}:{scope}")
    # Format as a version-4-style UUID (some validators require v4 nibble layout)
    hexs = u.hex
    return f"{hexs[:8]}-{hexs[8:12]}-4{hexs[13:16]}-{(int(hexs[16], 16) & 0x3 | 0x8):x}{hexs[17:20]}-{hexs[20:32]}"


def step_files(room_dir: Path, step: str) -> list[Path]:
    d = room_dir / step
    if not d.is_dir():
        return []
    return sorted(p for p in d.iterdir() if p.is_file() and p.name != ".DS_Store")


def ext(p: Path | str) -> str:
    return Path(p).suffix.lower()


def mapped_file(room_dir: Path, data: dict, step: str, keys: list[str]) -> Path | None:
    m = (data.get("assets") or {}).get(step) or {}
    if not isinstance(m, dict):
        return None
    for k in keys:
        v = m.get(k)
        val = v if isinstance(v, str) else (v.get("path") if isinstance(v, dict) else None)
        if val:
            p = Path(val)
            return p if p.is_absolute() else (room_dir / p)
    return None


def pick_file(room_dir: Path, data: dict, step: str, keys: list[str], exts: set[str]) -> Path | None:
    mp = mapped_file(room_dir, data, step, keys)
    if mp and mp.is_file():
        return mp
    for p in step_files(room_dir, step):
        if ext(p) in exts and p.name not in PROMPT_FILENAMES:
            return p
    return None


def ensure_jpg_cover(room_dir: Path, cover: Path) -> Path:
    """ROOM_COVER in material/upload only accepts JPG/PNG; convert WebP via sips or ffmpeg."""
    if ext(cover) in {".jpg", ".jpeg", ".png"}:
        return cover
    out_dir = room_dir / ".setup_tmp"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / (cover.stem + "_upload.jpg")
    if out.is_file() and out.stat().st_mtime >= cover.stat().st_mtime:
        return out
    sips = shutil.which("sips")
    if sips:
        r = subprocess.run([sips, "-s", "format", "jpeg", str(cover), "--out", str(out)], capture_output=True, text=True)
        if r.returncode == 0 and out.is_file():
            return out
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        r = subprocess.run([ffmpeg, "-y", "-i", str(cover), str(out)], capture_output=True, text=True)
        if r.returncode == 0 and out.is_file():
            return out
    raise RuntimeError(f"无法把封面 {cover} 转为 JPG（缺 sips/ffmpeg），请让封面 Skill 同时提供 JPG 版本")


def resolve_assets(room_dir: str | Path, data: dict) -> dict:
    root = Path(room_dir)
    rel = lambda v: (lambda p: p if p.is_absolute() else (root / p))(Path(v)) if isinstance(v, str) and v else None

    avatar_video = pick_file(root, data, "1_数字人信息", ["数字人视频底板", "数字人视频底板_主直播", "主直播底板"], VIDEO_EXT)
    avatar_cover = mapped_file(root, data, "1_数字人信息", ["avatar图片或头像", "数字人头像", "头像"])
    if avatar_cover and not avatar_cover.is_file():
        avatar_cover = None
    chat_video = mapped_file(root, data, "1_数字人信息", ["数字人视频底板_1V1", "单聊视频底板", "1v1视频"])
    if not chat_video:
        for p in step_files(root, "1_数字人信息"):
            if "1v1" in p.name.lower() and ext(p) in VIDEO_EXT:
                chat_video = p
                break

    cover_file = pick_file(root, data, "2_直播间参数", ["竖屏封面", "封面"], IMAGE_EXT)
    cover_map = ((data.get("assets") or {}).get("2_直播间参数") or {}).get("竖屏封面")
    cover_cdn = data.get("cover_cdn_url") or (cover_map.get("cdnUrl") if isinstance(cover_map, dict) else None)
    cover_jpg = ensure_jpg_cover(root, cover_file) if cover_file and ext(cover_file) == ".webp" else cover_file

    bg_ts = pick_file(root, data, "2_直播间参数", ["画中画背景视频", "背景视频"], {".ts"})
    host_avatar = pick_file(root, data, "4_运营配置与建房", ["主播头像"], IMAGE_EXT)

    # Text prompts (prefer explicit room.json field or default names)
    def text_file(field: str, default_name: str) -> Path:
        p = rel(data.get(field)) if data.get(field) else (root / "3_Agent配置" / default_name)
        return p

    soul_p = text_file("soul_md", "soul_md.md")
    agents_p = text_file("agents_md", "agents_md.md")
    chat_p = text_file("chat_prompt", "chat_prompt.md")
    npc_p = text_file("npc_prompt", "npc_prompt.md")

    # KB files (mandatory): explicit knowledge_file or asset mapping first, plus any extra non-prompt docs in step 3
    kb_paths: list[Path] = []
    for cand in [
        rel(data.get("knowledge_file")) if data.get("knowledge_file") else None,
        mapped_file(root, data, "3_Agent配置", ["单聊知识库文件", "知识库"]),
    ]:
        if cand and cand.is_file() and cand not in kb_paths:
            kb_paths.append(cand)
    if not kb_paths:
        for p in step_files(root, "3_Agent配置"):
            if ext(p) in KB_EXT and p.name.lower() not in PROMPT_FILENAMES:
                kb_paths.append(p)

    return {
        "avatar_video": avatar_video,
        "avatar_cover": avatar_cover,
        "chat_video": chat_video,
        "cover_file": cover_file,
        "cover_jpg": cover_jpg,
        "cover_cdn_url": cover_cdn,
        "bg_ts": bg_ts,
        "host_avatar": host_avatar,
        "soul_md": soul_p,
        "agents_md": agents_p,
        "chat_prompt": chat_p,
        "npc_prompt": npc_p,
        "kb_files": kb_paths,
    }


def preflight(room_dir: str | Path, data: dict, existing_room: bool = False) -> tuple[list[str], list[str], dict]:
    """Return (errors, warnings, resolved_assets). existing_room skips fresh-avatar-only requirements."""
    root = Path(room_dir)
    errors: list[str] = []
    warnings: list[str] = []
    try:
        a = resolve_assets(root, data)
    except RuntimeError as e:
        return [str(e)], [], {}

    def need(label: str, p: Path | None) -> None:
        if not p or not p.is_file() or p.stat().st_size == 0:
            errors.append(f"缺少必备项：{label}" + (f"（{p}）" if p else ""))

    if not existing_room:
        need("数字人视频底板（1_数字人信息）", a["avatar_video"])
        chat_cfg = data.get("chat") or {}
        if chat_cfg.get("enabled", True) and not a["chat_video"]:
            errors.append("单聊开启但未找到 1v1 视频底板（1_数字人信息/1v1.mp4，CHAT_VIDEO；新建单聊缺它会报 40943）")
    if not a["cover_jpg"] and not a["cover_cdn_url"]:
        errors.append("缺少竖屏封面 JPG/PNG 或 cover_cdn_url（请让封面独立 Skill 交付到 2_直播间参数/）")
    elif a["cover_cdn_url"] and not a["cover_jpg"]:
        warnings.append("只有 cover_cdn_url、没有本地封面 JPG，roomConfig.covers 将直接用 CDN URL 作为 assetId")
    if a["cover_jpg"] and a["cover_jpg"].stat().st_size > 2 * 1024 * 1024:
        errors.append("封面超过 2 MB 上限")
    need("画中画背景视频 TS（2_直播间参数）", a["bg_ts"])
    need("主播头像（4_运营配置与建房）", a["host_avatar"])
    need("soul_md.md", a["soul_md"] if a["soul_md"].is_file() else None)
    need("agents_md.md", a["agents_md"] if a["agents_md"].is_file() else None)
    need("chat_prompt.md", a["chat_prompt"] if a["chat_prompt"].is_file() else None)
    npc_enabled = data.get("npc_enabled", True)
    if npc_enabled:
        need("npc_prompt.md（npc_enabled=true 时必须存在）", a["npc_prompt"] if a["npc_prompt"].is_file() else None)
    if not a["kb_files"]:
        errors.append("缺少单聊知识库文件（所有陪看必备，默认 3_Agent配置/Room_Knowledge.md）")
    for k in a["kb_files"]:
        if k.stat().st_size > 100 * 1024 * 1024:
            errors.append(f"知识库文件超过 100 MB：{k.name}")
        if ext(k) not in KB_EXT:
            errors.append(f"知识库格式不支持（须 TXT/MD/DOC/DOCX/PDF）：{k.name}")

    # Field limits (avoid 21007)
    intro = data.get("intro") or ""
    if not intro or len(intro) > 120:
        errors.append(f"intro 长度须为 1–120 字符（当前 {len(intro)}）")
    tags = data.get("tags") or []
    if not (1 <= len(tags) <= 3) or any(not isinstance(t, str) or not (1 <= len(t) <= 30) for t in tags):
        errors.append(f"tags 须为 1–3 个且每个 1–30 字符（当前 {tags}）")
    if not data.get("external_link") and not data.get("socialLinks"):
        errors.append("缺少陪看外链 external_link（陪看类必带）")
    if data.get("title") is None and data.get("topic") is None:
        errors.append("缺少直播间标题 title/topic")

    # Persona self-identification scan on soul/agents/chat/kb
    for label, p in [
        ("soul_md.md", a["soul_md"]),
        ("agents_md.md", a["agents_md"]),
        ("chat_prompt.md", a["chat_prompt"]),
    ]:
        if p and p.is_file():
            hit = find_persona_violation(p.read_text(encoding="utf-8", errors="ignore"))
            if hit:
                errors.append(f"{label} 含「自称虚构/AI」违禁表述：{hit!r}")
    for k in a["kb_files"]:
        if ext(k) in {".md", ".txt"}:
            hit = find_persona_violation(k.read_text(encoding="utf-8", errors="ignore"))
            if hit:
                errors.append(f"知识库 {k.name} 含「自称虚构/AI」违禁表述：{hit!r}")

    if data.get("allows_speech") is True:
        warnings.append("room.json 中 allows_speech=true；按陪看口径 setup 仍会强制写 false（如需口播请显式说明并关闭强制）")

    return errors, warnings, a


def read_state(room_dir: Path) -> dict:
    p = Path(room_dir) / STATE_FILENAME
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"version": 2, "completed": [], "uploads": {}, "draftAssets": {}, "kbUploads": {}, "publicUploads": {}, "problems": []}


def write_state(room_dir: Path, state: dict) -> None:
    save_json_atomic(Path(room_dir) / STATE_FILENAME, state)


def build_plan(room_dir: str | Path, data: dict, assets: dict, existing_room_id: str | None = None) -> dict:
    """Serializable plan passed to ego_runner.js via room_dir files (no credentials in plan)."""
    root = Path(room_dir)
    voice = data.get("voice") or {}
    chat_cfg = data.get("chat") or {}

    def fmeta(p: Path | None):
        if not p or not p.is_file():
            return None
        return {"path": str(p.resolve()), "name": p.name, "size": p.stat().st_size, "sha256": sha256_file(p)}

    files = {
        "avatar_video": fmeta(assets["avatar_video"]),
        "avatar_cover": fmeta(assets["avatar_cover"]),
        "chat_video": fmeta(assets["chat_video"]),
        "cover_jpg": fmeta(assets["cover_jpg"]),
        "cover_raw": fmeta(assets["cover_file"]),
        "bg_ts": fmeta(assets["bg_ts"]),
        "host_avatar": fmeta(assets["host_avatar"]),
    }

    kb_files = [fmeta(k) for k in assets["kb_files"] if k and k.is_file()]
    read_txt = lambda p: p.read_text(encoding="utf-8") if p and p.is_file() else ""

    social_links = data.get("socialLinks")
    if not social_links and data.get("external_link"):
        social_links = [{"name": (data.get("link_title") or data.get("title") or "Source Video")[:80], "url": data["external_link"]}]

    programme = data.get("programme") or DEFAULT_PROGRAMME
    npc_prompt = read_txt(assets["npc_prompt"]).strip()
    title = data.get("title") or data.get("topic") or ""

    return {
        "version": 2,
        "roomDir": str(root.resolve()),
        "existingRoomId": existing_room_id or data.get("platform_ids", {}).get("roomId") or None,
        "reuseDraftRoomId": data.get("platform_ids", {}).get("draftRoomId") or None,
        "host": data.get("host") or data.get("userName") or title,
        "title": title,
        "tags": (data.get("tags") or [])[:3],
        "intro": (data.get("intro") or "")[:120],
        "category": data.get("category") or "learn-with-me",
        "sortNum": data.get("sortNum", 100),
        "enabled": bool(data.get("enabled", False)),
        "broadcastMode": data.get("broadcastMode", "CLICK"),
        "socialLinks": social_links or [],
        "coverCdnUrl": assets["cover_cdn_url"] or None,
        "userId": data.get("user_id") or None,
        "speechLanguage": data.get("speech_language", "en"),
        "speechEmotionEnabled": data.get("speech_emotion_enabled", True),
        # Watch-along policy: 允许口播 fixed false unless explicit force_allows_speech=true override
        "allowsSpeech": False,
        "forceAllowsSpeech": data.get("force_allows_speech", False) is True,
        "npcEnabled": bool(data.get("npc_enabled", True)),
        "npcPrompt": npc_prompt,
        "programme": programme,
        "interactions": data.get("interactions") or [],
        "soulMd": read_txt(assets["soul_md"]),
        "agentsMd": read_txt(assets["agents_md"]),
        "chatPrompt": read_txt(assets["chat_prompt"]),
        "voice": {"name": voice.get("name") or "", "ttsUid": voice.get("ttsUid") or "", "voiceId": voice.get("voiceId") or ""},
        "chat": {
            "enabled": chat_cfg.get("enabled", True),
            "modelName": chat_cfg.get("model_name") or "GPT-5.5",
            "modelId": chat_cfg.get("modelId") or None,
            "voiceName": chat_cfg.get("voice_name") or None,
            "greetingEnabled": chat_cfg.get("greeting_enabled", True),
            "greeting": (chat_cfg.get("greeting") or "")[:400],
        },
        "bgResolution": data.get("backgroundVideoResolution") or "1080x1920",
        "templateDoc": data.get("template_document") or f"{data.get('host') or '主播'} 主直播陪看底板，播放原声视频",
        "files": files,
        "kbFiles": kb_files,
    }
