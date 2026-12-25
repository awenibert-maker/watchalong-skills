#!/usr/bin/env python3
"""Offline unit tests for room_setup_lib.py (no network, temp dirs only)."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import room_setup_lib as lib


class RoomSetupLibTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="wl-setup-test-"))
        for sub in ("1_数字人信息", "2_直播间参数", "3_Agent配置", "4_运营配置与建房"):
            (self.tmp / sub).mkdir()
        # Minimal binary placeholder files (preflight checks existence/size, not codec)
        (self.tmp / "1_数字人信息" / "avatar.mp4").write_bytes(b"\x00" * 1024)
        (self.tmp / "1_数字人信息" / "1v1.mp4").write_bytes(b"\x00" * 1024)
        (self.tmp / "2_直播间参数" / "cover.jpg").write_bytes(b"\xff\xd8\xff" + b"\x00" * 100)
        (self.tmp / "2_直播间参数" / "bg.ts").write_bytes(b"\x47" * 2048)
        (self.tmp / "4_运营配置与建房" / "host.jpg").write_bytes(b"\xff\xd8\xff" + b"\x00" * 100)
        for fname in ("soul_md.md", "agents_md.md", "chat_prompt.md", "npc_prompt.md"):
            (self.tmp / "3_Agent配置" / fname).write_text("Warm host with real-life memories.\n", encoding="utf-8")
        (self.tmp / "3_Agent配置" / "Room_Knowledge.md").write_text("Host life notes and Q&A.\n", encoding="utf-8")

        self.room = {
            "host": "TestHost",
            "title": "Test Title",
            "intro": "Short host bio.",
            "tags": ["One", "Two"],
            "external_link": "https://www.youtube.com/watch?v=abc",
            "allows_speech": False,
        }
        self._write_room()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write_room(self) -> None:
        (self.tmp / "room.json").write_text(json.dumps(self.room), encoding="utf-8")

    def test_request_id_deterministic_and_v4_shaped(self) -> None:
        a = lib.request_id("scope-a", "draft-1")
        b = lib.request_id("scope-a", "draft-1")
        c = lib.request_id("scope-b", "draft-1")
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        parts = a.split("-")
        self.assertEqual(len(parts), 5)
        self.assertTrue(parts[2].startswith("4"))
        self.assertIn(parts[3][0], "89ab")

    def test_preflight_happy_path(self) -> None:
        errors, warnings, assets = lib.preflight(self.tmp, self.room)
        self.assertEqual(errors, [], f"unexpected errors: {errors}")
        self.assertEqual(len(assets["kb_files"]), 1)
        self.assertFalse(assets["kb_files"][0].name.endswith("soul_md.md"))

    def test_missing_kb_is_blocker(self) -> None:
        (self.tmp / "3_Agent配置" / "Room_Knowledge.md").unlink()
        errors, _, _ = lib.preflight(self.tmp, self.room)
        self.assertTrue(any("知识库" in e for e in errors), errors)

    def test_kb_fallback_does_not_pick_prompts(self) -> None:
        # Rename KB to custom name; fallback must pick the custom doc, not chat_prompt.md etc.
        (self.tmp / "3_Agent配置" / "Room_Knowledge.md").rename(self.tmp / "3_Agent配置" / "custom_faq.md")
        _, _, assets = lib.preflight(self.tmp, self.room)
        names = [p.name for p in assets["kb_files"]]
        self.assertEqual(names, ["custom_faq.md"])

    def test_persona_fictional_rejected(self) -> None:
        p = self.tmp / "3_Agent配置" / "soul_md.md"
        p.write_text("You are a fictional character living in the north pole.", encoding="utf-8")
        errors, _, _ = lib.preflight(self.tmp, self.room)
        self.assertTrue(any("违禁表述" in e and "soul_md" in e for e in errors), errors)

    def test_intro_and_tags_limits(self) -> None:
        self.room["intro"] = "x" * 121
        self.room["tags"] = ["a", "b", "c", "d"]
        errors, _, _ = lib.preflight(self.tmp, self.room)
        self.assertTrue(any("intro" in e for e in errors))
        self.assertTrue(any("tags" in e for e in errors))

    def test_chat_video_required_only_for_fresh_room(self) -> None:
        (self.tmp / "1_数字人信息" / "1v1.mp4").unlink()
        errors_fresh, _, _ = lib.preflight(self.tmp, self.room, existing_room=False)
        self.assertTrue(any("40943" in e or "1v1" in e for e in errors_fresh), errors_fresh)
        errors_exist, _, _ = lib.preflight(self.tmp, self.room, existing_room=True)
        self.assertFalse(any("40943" in e for e in errors_exist), errors_exist)

    def test_allows_speech_forced_false_in_plan(self) -> None:
        self.room["allows_speech"] = True
        self.room["force_allows_speech"] = False
        _, _, assets = lib.preflight(self.tmp, self.room)
        plan = lib.build_plan(self.tmp, self.room, assets)
        self.assertFalse(plan["allowsSpeech"])
        self.assertFalse(plan["forceAllowsSpeech"])

    def test_persona_deflection_false_positives_and_edge_cases(self) -> None:
        # Must catch adjective form and "keep details fictional"
        self.assertIsNotNone(lib.find_persona_violation("You are Nicholas, a fictional, warm and jolly host"))
        self.assertIsNotNone(lib.find_persona_violation("Keep personal details clearly fictional."))
        self.assertIsNotNone(lib.find_persona_violation("I’m Nicholas, a fictional host"))
        # Negative rule quoting bad examples must NOT trigger
        self.assertIsNone(lib.find_persona_violation('3. 不用“作为 AI 助手”“作为数字人”等机械开场。'))
        self.assertIsNone(lib.find_persona_violation('Never say "you are an AI" to viewers.'))
        # Legitimate topic talk about fictional movie worlds is fine
        self.assertIsNone(lib.find_persona_violation("This drama depicts a fictional city inspired by old Shanghai."))

    def test_chat_prompt_also_scanned_for_persona(self) -> None:
        (self.tmp / "3_Agent配置" / "chat_prompt.md").write_text(
            "You are Nicholas, a fictional, warm host.", encoding="utf-8"
        )
        errors, _, _ = lib.preflight(self.tmp, self.room)
        self.assertTrue(any("chat_prompt.md" in e and "违禁" in e for e in errors), errors)

    def test_webp_cover_cdn_fallback_no_local_cover(self) -> None:
        # CDN-only mode: remove local covers, preflight should warn not error
        self.room["cover_cdn_url"] = "https://cdn.example.com/cover.webp"
        (self.tmp / "2_直播间参数" / "cover.jpg").unlink()
        errors, warnings, assets = lib.preflight(self.tmp, self.room)
        self.assertFalse(any("封面" in e for e in errors), errors)
        self.assertTrue(any("cover_cdn_url" in w for w in warnings))

    def test_ensure_jpg_cover_already_jpg_noop(self) -> None:
        jpg = self.tmp / "2_直播间参数" / "cover.jpg"
        self.assertEqual(lib.ensure_jpg_cover(self.tmp, jpg), jpg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
