#!/usr/bin/env python3
"""Set or show GTD's shared view focus so a bot can walk the open page.

If Follow is on, the open GTD window will switch to this bin and card.

    python gtd_view.py show
    python gtd_view.py goto --bin "BETA BOX"
    python gtd_view.py goto --bin "BETA BOX" --card "PREFIX: A Title"
    python gtd_view.py goto --bin "BETA BOX" --card a1b2c3d4 --by dex

Bin and card can be the 8-character id or the exact name/title.
Talks to http://127.0.0.1:43183. Override with GTD_HOST / GTD_PORT.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

HOST = os.environ.get("GTD_HOST", "127.0.0.1")
PORT = int(os.environ.get("GTD_PORT", "43183"))


def base() -> str:
    return f"http://{HOST}:{PORT}"


def call(method: str, path: str, body: dict | None = None) -> dict:
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base() + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            raw = res.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except ValueError:
            raise SystemExit(f"GTD answered {e.code} for {path}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"GTD is not answering at {base()} ({e.reason})") from None
    try:
        return json.loads(raw)
    except ValueError:
        raise SystemExit(f"GTD sent a bad reply for {path}") from None


def show(_: argparse.Namespace) -> int:
    j = call("GET", "/api/view")
    if not j.get("ok"):
        print(j.get("error") or "could not read the view", file=sys.stderr)
        return 1
    print(json.dumps(j, indent=2))
    return 0


def goto(args: argparse.Namespace) -> int:
    body: dict = {}
    if args.bin:
        body["bin"] = args.bin
    if args.card:
        body["card"] = args.card
    if args.by:
        body["by"] = args.by
    if not body:
        print("give --bin and/or --card", file=sys.stderr)
        return 2
    j = call("POST", "/api/view", body)
    if not j.get("ok"):
        print(j.get("error") or "could not set the view", file=sys.stderr)
        return 1
    name = j.get("bin_name") or j.get("bin") or ""
    card = j.get("card") or ""
    who = j.get("by") or "bot"
    extra = f", card {card}" if card else ""
    print(f"{who} is in {name}{extra} (rev {j.get('rev')})")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show", help="print the current focus")
    s.set_defaults(fn=show)
    g = sub.add_parser("goto", help="point the open page at a bin and optional card")
    g.add_argument("--bin", default="", help="bin id or exact name")
    g.add_argument("--card", default="", help="card id or exact title")
    g.add_argument("--by", default="", help="who is driving, e.g. dex")
    g.set_defaults(fn=goto)
    args = p.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
