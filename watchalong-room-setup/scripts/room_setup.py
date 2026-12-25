#!/usr/bin/env python3
"""CLI for watchalong-room-setup v0.2.0.

Subcommands:
  check <room_dir> [--room-id ID]               Offline preflight (assets, KB, cover, intro/tags, persona).
  plan  <room_dir> [--room-id ID]               Build setup_plan.json (no network) and print summary.
  apply <room_dir> --env prod|test [--room-id ID] [--user-id HEX] [--enabled true|false]
                                              Preflight -> build plan -> run ego_runner.js via ego-browser nodejs.
  run-js <room_dir> --env prod|test            Print the JS runner path/env for manual `ego-browser nodejs` execution.

Idempotency: state, deterministic requestIds, uploaded file hashes and draft/room IDs are persisted in
<room_dir>/setup_state.json. Re-running `apply` resumes safely instead of creating duplicate rooms/uploads.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from room_setup_lib import (  # noqa: E402
    build_plan,
    load_room,
    preflight,
    read_state,
    save_json_atomic,
)


def prepare_plan(room_dir: Path, args: argparse.Namespace, write: bool = True) -> tuple[dict, list[str], list[str]]:
    data = load_room(room_dir)
    existing_room_id = getattr(args, "room_id", None) or None
    # Only resume existing ops room via --room-id or state.opsRoomId; ignore draftRoomId here (dirty drafts skipped intentionally)
    state = read_state(room_dir)
    if not existing_room_id and state.get("opsRoomId"):
        existing_room_id = state["opsRoomId"]
    errors, warnings, assets = preflight(room_dir, data, existing_room=bool(existing_room_id))
    plan = build_plan(room_dir, data, assets, existing_room_id=existing_room_id)
    if getattr(args, "user_id", None):
        plan["userId"] = args.user_id
    if getattr(args, "enabled", None) is not None:
        plan["enabled"] = args.enabled == "true"
    plan["existingRoomId"] = existing_room_id
    if write:
        save_json_atomic(room_dir / "setup_plan.json", plan)
    return plan, errors, warnings


def cmd_check(args: argparse.Namespace) -> int:
    room_dir = Path(args.room_dir)
    data = load_room(room_dir)
    state = read_state(room_dir)
    existing = bool(args.room_id or state.get("opsRoomId"))
    errors, warnings, assets = preflight(room_dir, data, existing_room=existing)
    print(f"Preflight for: {room_dir} (env check offline, existing_room={existing})")
    for w in warnings:
        print(f"  [WARN] {w}")
    for e in errors:
        print(f"  [FAIL] {e}")
    if not errors:
        print("  [OK] 全部必备项通过（含单聊知识库、封面、背景、口播策略、intro/tags 长度）")
    print(f"Summary: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 0 if not errors else 1


def cmd_plan(args: argparse.Namespace) -> int:
    room_dir = Path(args.room_dir)
    plan, errors, warnings = prepare_plan(room_dir, args, write=True)
    print(f"Plan written to {room_dir / 'setup_plan.json'}")
    print(json.dumps({
        "host": plan["host"], "title": plan["title"], "category": plan["category"],
        "enabled": plan["enabled"], "allowsSpeech": plan["allowsSpeech"], "npcEnabled": plan["npcEnabled"],
        "kbFiles": [k["name"] for k in plan["kbFiles"]], "existingRoomId": plan["existingRoomId"],
        "warnings": warnings, "errors": errors,
    }, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def cmd_apply(args: argparse.Namespace) -> int:
    room_dir = Path(args.room_dir).resolve()
    if args.env not in {"prod", "test"}:
        print("apply requires --env prod or --env test explicitly", file=sys.stderr)
        return 2
    plan, errors, warnings = prepare_plan(room_dir, args, write=True)
    for w in warnings:
        print(f"[WARN] {w}")
    if errors and not args.skip_preflight:
        for e in errors:
            print(f"[FAIL] {e}", file=sys.stderr)
        print("预检未通过，未发起任何平台写请求。修正后重跑，或用 --skip-preflight 强制（不推荐）。", file=sys.stderr)
        return 1

    ego = shutil.which("ego-browser") or str(Path.home() / ".local" / "bin" / "ego-browser")
    if not Path(ego).exists():
        print("未找到 ego-browser，请先安装并加入 PATH。", file=sys.stderr)
        return 2

    env = os.environ.copy()
    home_bin = str(Path.home() / ".local" / "bin")
    if home_bin not in env.get("PATH", ""):
        env["PATH"] = home_bin + ":" + env.get("PATH", "")
    env["ROOM_DIR"] = str(room_dir)
    env["TARGET_ENV"] = args.env
    if args.task_space:
        env["TASK_SPACE"] = args.task_space
    if args.keep_space:
        env["KEEP_SPACE"] = "1"

    js_path = HERE / "ego_runner.js"
    script_text = js_path.read_text(encoding="utf-8")
    print(f"Starting Ego deployment for {room_dir.name} -> {args.env} environment...")
    # `ego-browser nodejs` reads the script from stdin (it does NOT accept a file path argument).
    proc = subprocess.Popen(
        [ego, "nodejs"],
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    assert proc.stdin is not None and proc.stdout is not None

    def _feed_stdin() -> None:
        try:
            proc.stdin.write(script_text)
            proc.stdin.close()
        except BrokenPipeError:
            pass

    feeder = threading.Thread(target=_feed_stdin, daemon=True)
    feeder.start()

    summary_line = None
    for line in proc.stdout:
        print(line.rstrip())
        if line.startswith("SETUP_SUMMARY_JSON "):
            summary_line = line.strip()
    rc = proc.wait()
    feeder.join(timeout=5)
    if summary_line:
        summary = json.loads(summary_line.split(" ", 1)[1])
        save_json_atomic(room_dir / "4_运营配置与建房" / "部署结果汇总.json", summary)
        problems = summary.get("problems") or []
        if problems:
            print(f"\n完成但有 {len(problems)} 条问题记录（详见 4_运营配置与建房/部署结果汇总.json），已写入的平台配置保留。")
        else:
            print(f"\n全流程完成且无问题记录。运营房：{summary.get('opsRoomId')}，vivaliveRoomId：{summary.get('vivaliveRoomId')}")
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(description="watchalong-room-setup CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_chk = sub.add_parser("check")
    p_chk.add_argument("room_dir")
    p_chk.add_argument("--room-id", default=None)
    p_chk.set_defaults(func=cmd_check)

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("room_dir")
    p_plan.add_argument("--room-id", default=None)
    p_plan.add_argument("--user-id", default=None)
    p_plan.add_argument("--enabled", choices=["true", "false"], default=None)
    p_plan.set_defaults(func=cmd_plan)

    p_apply = sub.add_parser("apply")
    p_apply.add_argument("room_dir")
    p_apply.add_argument("--env", required=True, choices=["prod", "test"])
    p_apply.add_argument("--room-id", default=None, help="在已有运营房/草稿上更新，不走新建")
    p_apply.add_argument("--user-id", default=None, help="指定运营 UserId（不填则自动生成未占用的 16 位 hex 并持久化）")
    p_apply.add_argument("--enabled", choices=["true", "false"], default=None, help="覆盖 room.json 的 enabled")
    p_apply.add_argument("--task-space", default=None)
    p_apply.add_argument("--keep-space", action="store_true")
    p_apply.add_argument("--skip-preflight", action="store_true")
    p_apply.set_defaults(func=cmd_apply)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
