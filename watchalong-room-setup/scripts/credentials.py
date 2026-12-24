#!/usr/bin/env python3
"""Local-only credential helper for the refactored unified admin.

Keeps the operator account out of the skill and room files. The default file is
~/.config/watchalong-live-config-refactor/credentials.json and can be overridden
with WATCHALONG_REFACTOR_CREDENTIALS_FILE.

Usage:
  python3 scripts/credentials.py init    # create an empty template, never overwrites
  python3 scripts/credentials.py check   # report which fields are filled (no values)
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

DEFAULT_PATH = Path.home() / ".config" / "watchalong-live-config-refactor" / "credentials.json"
TEMPLATE = {
    "vivalive": {
        "base_url": "https://www.vivalive.ai/viva-live-business-admin",
        "username": "",
        "password": "",
    }
}


def credentials_path() -> Path:
    override = os.environ.get("WATCHALONG_REFACTOR_CREDENTIALS_FILE")
    return Path(override).expanduser() if override else DEFAULT_PATH


def load_credentials() -> dict:
    path = credentials_path()
    if not path.exists():
        raise FileNotFoundError(f"credentials file not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def init() -> int:
    path = credentials_path()
    if path.exists():
        print(f"exists, not overwritten: {path}")
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(TEMPLATE, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    print(f"created empty template: {path}")
    return 0


def check() -> int:
    try:
        data = load_credentials()
    except FileNotFoundError as exc:
        print(exc)
        return 1
    v = data.get("vivalive", {})
    filled = {k: bool(str(v.get(k, "")).strip()) for k in ("base_url", "username", "password")}
    print("vivalive:", ", ".join(f"{k}={'set' if ok else 'empty'}" for k, ok in filled.items()))
    return 0 if all(filled.values()) else 1


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in {"init", "check"}:
        print("usage: credentials.py init|check", file=sys.stderr)
        return 2
    return init() if argv[1] == "init" else check()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
