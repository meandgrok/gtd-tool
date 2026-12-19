#!/usr/bin/env python3
"""GTD → The Deck Host."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

PROD = Path(__file__).resolve().parent
SYS = PROD / "gtd_sys"
# prod -> GTD -> its maker folder -> the ROM collection root
DECK = PROD.parents[2] / "Maker_CC" / "ROM_DECK" / "shell" / "deck_host.py"
PORT = os.environ.get("GTD_PORT", "43183")
URL = f"http://127.0.0.1:{PORT}/"
HEALTH = f"http://127.0.0.1:{PORT}/api/health"


def main() -> int:
    if not (SYS / "server.py").is_file():
        print("server missing", file=sys.stderr)
        return 1
    if not DECK.is_file():
        print(f"Deck Host missing: {DECK}", file=sys.stderr)
        return 1
    width = os.environ.get("GTD_WIDTH", "980")
    height = os.environ.get("GTD_HEIGHT", "680")
    cmd = [
        sys.executable,
        str(DECK),
        "--title",
        "GTD",
        "--profile",
        "desk",
        "--width",
        str(width),
        "--height",
        str(height),
        "--url",
        URL,
        "--health",
        HEALTH,
        "--health-timeout",
        "20",
        "--spawn",
        f"{sys.executable} server.py",
        "--spawn-cwd",
        str(SYS),
    ]
    print("GTD · bb.gtd · Deck Host")
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
