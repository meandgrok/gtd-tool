#!/usr/bin/env python3
"""GTD verbs — talk to the running rom, or a scratch store.

Read (talks to http://127.0.0.1:43183 by default):

    python gtd.py find "team scope quality" [--bin NAME]
    python gtd.py next [--bin NAME]
    python gtd.py dashboard [--bin NAME]
    python gtd.py review
    python gtd.py card show --card TITLE [--bin NAME] [--focus]
    python gtd.py bin list [--all]
    python gtd.py view show

Write (one confirmation line; the open page follows unless --no-focus):

    python gtd.py capture --title "CARD TITLE" [--bin NAME] \\
        [--outcome "..."] [--capture "..."] [--step "..." ...] \\
        [--next N] [--tag TAG ...] [--by NAME] [--for NAME] [--source chat]
    python gtd.py done [--bin NAME] [--card TITLE]
    python gtd.py step add --card TITLE --text "..." [--bin NAME] [--next] [--by NAME] [--for NAME] [--source chat]
    python gtd.py step check --card TITLE --step TEXT_OR_ID [--bin NAME] [--by NAME] [--for NAME] [--source chat]
    python gtd.py step next --card TITLE --step TEXT_OR_ID [--bin NAME] [--by NAME] [--for NAME] [--source chat]
    python gtd.py step remove --card TITLE --step TEXT_OR_ID [--bin NAME] [--by NAME] [--for NAME] [--source chat]
    python gtd.py card show --card TITLE [--bin NAME]
    python gtd.py card priority --card TITLE [--bin NAME] --level high|normal|low
    python gtd.py card priority --card TITLE [--bin NAME] --clear
    python gtd.py card due --card TITLE [--bin NAME] --on YYYY-MM-DD
    python gtd.py card due --card TITLE [--bin NAME] --clear
    python gtd.py card follow-up --card TITLE [--bin NAME] --on YYYY-MM-DD
    python gtd.py card follow-up --card TITLE [--bin NAME] --clear
    python gtd.py card defer --card TITLE [--bin NAME] --on YYYY-MM-DD
    python gtd.py card defer --card TITLE [--bin NAME] --clear
    python gtd.py card finish --card TITLE [--bin NAME]
    python gtd.py card reopen --card TITLE [--bin NAME]
    python gtd.py card move --card TITLE --to BIN [--bin NAME]
    python gtd.py card rename --card TITLE --title NEW [--bin NAME]
    python gtd.py tag add --card TITLE --tag TAG [--bin NAME]
    python gtd.py tag remove --card TITLE --tag TAG [--bin NAME]
    python gtd.py bin add --name NAME
    python gtd.py bin rename --bin NAME --name NEW
    python gtd.py bin close --bin NAME
    python gtd.py bin reopen --bin NAME
    python gtd.py bin archive --bin NAME
    python gtd.py view goto --bin NAME [--card TITLE] [--by NAME]
    python gtd.py view goto --dashboard [--by NAME]
    python gtd.py view goto

Bin and card take an 8-character id, the exact name, or a loose phrase.
Writes default to --focus (the following page jumps to the touched card).
Pass --no-focus to leave the view alone. --by is stored on the change and
on new cards/steps as added_by; --source is stored where the chip allows
(chat, phone, call, or any short label); --for is stored as added_for,
the person the change is for. With no --for, attribution reads as it does now.
view goto with no --bin and no --card, or with --dashboard, opens the all-bins dashboard.
card show and bin list are read-only and do not move focus unless you pass --focus.

Point the CLI at a scratch store with --store PATH or GTD_STORE (in-process,
does not talk to the running rom). Host/port: --host, --port, GTD_HOST, GTD_PORT.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any
from urllib.parse import quote, urlencode

ID_RE = re.compile(r"^[0-9a-f]{8}$")
CANONICAL = "prod/gtd_sys/gtd.py"
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))


class CanonicalHelp(argparse.RawDescriptionHelpFormatter):
    def format_help(self) -> str:
        text = super().format_help()
        if text.startswith(CANONICAL):
            return text
        return CANONICAL + "\n\n" + text



def base_url(args: argparse.Namespace) -> str:
    host = args.host or os.environ.get("GTD_HOST", "127.0.0.1")
    port = int(args.port or os.environ.get("GTD_PORT", "43183"))
    return f"http://{host}:{port}"


def use_direct(args: argparse.Namespace) -> bool:
    return bool(args.store or os.environ.get("GTD_STORE"))


def setup_direct(args: argparse.Namespace):
    store = args.store or os.environ.get("GTD_STORE")
    os.environ["GTD_STORE"] = str(store)
    # Import only after the store path is set (CHIPS binds at import).
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
    import server  # noqa: E402
    server.load_view()
    return server


def http_call(args: argparse.Namespace, method: str, path: str, body: dict | None = None) -> dict:
    import urllib.error
    import urllib.request
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base_url(args) + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as res:
            raw = res.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except ValueError:
            raise SystemExit(f"GTD answered {e.code} for {path}") from None
    except urllib.error.URLError as e:
        raise SystemExit(f"GTD is not answering at {base_url(args)} ({e.reason})") from None
    try:
        return json.loads(raw)
    except ValueError:
        raise SystemExit(f"GTD sent a bad reply for {path}") from None


def apply_flags(args: argparse.Namespace, body: dict[str, Any]) -> dict[str, Any]:
    if getattr(args, "by", None):
        body["by"] = args.by
    if getattr(args, "source", None):
        body["source"] = args.source
    if getattr(args, "added_for", None):
        body["for"] = args.added_for
    if getattr(args, "focus", True) is False:
        body["focus"] = False
    elif getattr(args, "focus", True):
        body["focus"] = True
    return body


def call(args: argparse.Namespace, method: str, path: str, body: dict | None = None) -> dict:
    if use_direct(args):
        return direct_call(args, method, path, body)
    return http_call(args, method, path, body)


def direct_call(args: argparse.Namespace, method: str, path: str, body: dict | None = None) -> dict:
    server = setup_direct(args)
    from urllib.parse import urlparse, parse_qs
    parsed = urlparse(path)
    q = {k: v[0] for k, v in parse_qs(parsed.query).items() if v}
    body = dict(body or {})
    route = parsed.path
    server.set_focus_flags(body, q)
    bid = q.get("b") or body.get("bin") or ""
    cid = q.get("c") or body.get("card") or ""
    if route == "/api/find":
        return server.api_find(q.get("q") or "", q.get("b") or "")
    if route == "/api/next":
        return server.api_next(q.get("b") or "")
    if route == "/api/dashboard":
        return server.api_dashboard(q.get("b") or "")
    if route == "/api/review":
        return server.api_review()
    if route == "/api/bins" and method == "GET":
        return server.list_bins()
    if route == "/api/card" and method == "GET":
        return server.api_show_card(str(bid), str(cid))
    m = server.CARD_RE.match(route)
    if m and method == "GET":
        return server.api_show_card(str(bid), m.group(1))
    if route == "/api/view" and method == "GET":
        return server.get_view()
    if route == "/api/view" and method == "POST":
        return server.set_view(body)
    if route == "/api/capture" or (route == "/api/cards" and method == "POST"):
        return server.capture(body, str(bid))
    if route == "/api/done":
        return server.api_done(str(bid), str(cid))
    if route == "/api/bins" and method == "POST":
        return server.add_bin(str(body.get("name") or ""))
    m = server.BIN_ACT_RE.match(route)
    if m:
        if m.group(2) == "close":
            return server.close_bin(m.group(1), False)
        if m.group(2) == "archive":
            return server.close_bin(m.group(1), True)
        return server.reopen_bin(m.group(1))
    m = server.BIN_RE.match(route)
    if m and method == "PUT":
        return server.rename_bin(m.group(1), str(body.get("name") or ""), body.get("color"))
    m = server.CARD_TAGS_RE.match(route)
    if m:
        return server.change_tags(str(bid), m.group(1), body.get("add") or body.get("tag"), body.get("remove"))
    m = server.CARD_ACT_RE.match(route)
    if m:
        cid, kind = m.group(1), m.group(2)
        if kind == "move":
            return server.move_card(cid, str(bid), str(body.get("to") or ""))
        if kind == "priority":
            clear = bool(body.get("clear")) or str(body.get("level") or "").strip().lower() in ("clear", "none")
            return server.set_priority(str(bid), cid, body.get("level") or "", clear)
        if kind == "schedule":
            return server.set_schedule(str(bid), cid, body)
        if kind == "finish":
            return server.finish_card(str(bid), cid)
        if kind == "rename":
            return server.rename_card(str(bid), cid, str(body.get("title") or ""))
        return server.reopen_card(str(bid), cid)
    if route == "/api/steps" and method == "POST":
        raw_next = body.get("next")
        as_next = bool(raw_next) and str(raw_next).strip().lower() not in ("0", "false", "off", "no")
        return server.add_step(str(bid), str(cid), str(body.get("text") or ""), as_next)
    m = server.STEP_ACT_RE.match(route)
    if m:
        sid, kind = m.group(1), m.group(2)
        if kind == "next":
            return server.mark_next(str(bid), str(cid), sid)
        if kind == "check":
            return server.check_step(str(bid), str(cid), sid)
        return {"ok": False, "error": "no such route"}
    m = server.STEP_RE.match(route)
    if m and method == "DELETE":
        return server.remove_step(str(bid), str(cid), m.group(1))
    return {"ok": False, "error": "no such route"}


def emit(result: dict[str, Any], ok_line: str | None = None) -> int:
    if result.get("runners") and not result.get("ok"):
        print(result.get("error") or "not sure which one you mean", file=sys.stderr)
        for h in result.get("runners") or []:
            kind = h.get("kind") or ""
            title = h.get("title") or ""
            bname = h.get("bin_name") or ""
            if kind == "card":
                print(f"  {title}  ({bname})", file=sys.stderr)
            else:
                print(f"  {title}", file=sys.stderr)
        return 2
    if not result.get("ok"):
        print(result.get("note") or result.get("error") or "that did not work", file=sys.stderr if not result.get("exception") else sys.stdout)
        return 1
    line = result.get("note") or ok_line
    if line:
        print(line)
    return 0


def fmt_hit(h: dict[str, Any]) -> str:
    if not h:
        return "(no match)"
    if h.get("kind") == "bin":
        closed = "  [closed]" if h.get("closed") else ""
        return f"{h.get('title') or ''}  (bin {h.get('bin')}){closed}"
    closed = "  [closed]" if h.get("closed") else ""
    return f"{h.get('title') or ''}  [{h.get('bin_name') or ''}]{closed}"


def cmd_find(args: argparse.Namespace) -> int:
    q = urlencode({"q": args.query, **({"b": args.bin} if args.bin else {})})
    result = call(args, "GET", f"/api/find?{q}")
    if not result.get("ok"):
        return emit(result)
    match = result.get("match")
    if not match:
        print("No match.")
        return 1
    print("Best: " + fmt_hit(match))
    for h in result.get("runners") or []:
        print("      " + fmt_hit(h))
    return 0


def cmd_next(args: argparse.Namespace) -> int:
    q = urlencode({"b": args.bin} if args.bin else {})
    path = "/api/next" + (("?" + q) if q else "")
    result = call(args, "GET", path)
    if not result.get("ok"):
        return emit(result)
    items = result.get("items") or []
    if not items:
        print("No next actions.")
        return 0
    for it in items:
        closed = "  [closed]" if it.get("closed") else ""
        flag = "! " if (it.get("priority") or "") == "high" else ""
        extra = _date_bits(it)
        print(f"{flag}{it.get('text')}  — {it.get('title')}  [{it.get('bin_name')}]{closed}{extra}")
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    result = call(args, "GET", "/api/review")
    if not result.get("ok"):
        return emit(result)
    items = result.get("items") or []
    if not items:
        print("Nothing to review.")
        return 0
    for it in items:
        why = ", ".join(it.get("reasons") or [])
        flag = "! " if (it.get("priority") or "") == "high" else ""
        print(f"{flag}{it.get('title')}  [{it.get('bin_name')}]  {why}")
    return 0


def cmd_capture(args: argparse.Namespace) -> int:
    body: dict[str, Any] = {"title": args.title}
    if args.bin:
        body["bin"] = args.bin
    if args.outcome:
        body["outcome"] = args.outcome
    if args.capture:
        body["capture"] = args.capture
    if args.step:
        body["steps"] = list(args.step)
    if args.next:
        body["next"] = args.next
    if args.tag:
        body["tags"] = list(args.tag)
    if args.source:
        body["source"] = args.source
    apply_flags(args, body)
    return emit(call(args, "POST", "/api/capture", body))


def cmd_done(args: argparse.Namespace) -> int:
    body: dict[str, Any] = {}
    if args.bin:
        body["bin"] = args.bin
    if args.card:
        body["card"] = args.card
    apply_flags(args, body)
    return emit(call(args, "POST", "/api/done", body))


def resolve_ids(args: argparse.Namespace, want_card: bool = False, want_bin: bool = False) -> dict[str, Any] | int:
    """Find bin/card ids via /api/find or /api/view when the caller passed names.

    For HTTP we let the server resolve. For step check we still need a step id,
    so we load the card from /api/bins or by finding first.
    """
    return 0


def get_bins(args: argparse.Namespace) -> list[dict[str, Any]]:
    if use_direct(args):
        server = setup_direct(args)
        return server.list_bins().get("bins") or []
    result = http_call(args, "GET", "/api/bins")
    return result.get("bins") or []


def pick_bin_card(args: argparse.Namespace, need_card: bool = True) -> tuple[dict, dict] | int:
    import gtdlib
    rows = get_bins(args)
    bin_tok = getattr(args, "bin", None) or ""
    card_tok = getattr(args, "card", None) or ""
    if need_card and not card_tok:
        print("give --card", file=sys.stderr)
        return 2
    if bin_tok:
        got = gtdlib.resolve_named(bin_tok, rows, "bin")
        if not got.get("ok"):
            emit(got)
            return 2
        row = got["bin"]
    else:
        row = None
    if need_card:
        got = gtdlib.resolve_named(card_tok, rows, "card", row["id"] if row else "")
        if not got.get("ok"):
            emit(got)
            return 2
        return got["bin"], got["card"]
    if row is None:
        print("give --bin", file=sys.stderr)
        return 2
    return row, {}


def pick_step(card: dict[str, Any], token: str) -> dict[str, Any] | None:
    import gtdlib
    token = (token or "").strip()
    if not token:
        return None
    if ID_RE.fullmatch(token.lower()):
        return next((s for s in card.get("steps") or [] if s.get("id") == token.lower()), None)
    exact = [s for s in card.get("steps") or [] if (s.get("text") or "").casefold() == token.casefold()]
    if len(exact) == 1:
        return exact[0]
    scored = []
    for s in card.get("steps") or []:
        sc = gtdlib.score_text(token, s.get("text") or "")
        if sc > 0:
            scored.append((sc, s))
    scored.sort(key=lambda x: -x[0])
    if not scored:
        return None
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 6:
        return None
    return scored[0][1]


def cmd_step_add(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    body = apply_flags(args, {"text": args.text, "next": bool(args.next)})
    path = f"/api/steps?b={quote(row['id'])}&c={quote(card['id'])}"
    return emit(call(args, "POST", path, body))


def cmd_step_act(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    step = pick_step(card, args.step)
    if step is None:
        print("no such to-do", file=sys.stderr)
        return 1
    apply_flags(args, {})
    if args.action == "remove":
        path = f"/api/steps/{step['id']}?b={quote(row['id'])}&c={quote(card['id'])}"
        # DELETE needs focus flags as query
        if getattr(args, "focus", True) is False:
            path += "&focus=0"
        if args.by:
            path += "&by=" + quote(args.by)
        if getattr(args, "source", None):
            path += "&source=" + quote(args.source)
        if getattr(args, "added_for", None):
            path += "&for=" + quote(args.added_for)
        return emit(call(args, "DELETE", path))
    kind = "check" if args.action == "check" else "next"
    path = f"/api/steps/{step['id']}/{kind}?b={quote(row['id'])}&c={quote(card['id'])}"
    return emit(call(args, "POST", path, apply_flags(args, {})))


def _stamp(epoch: Any) -> str:
    try:
        n = int(epoch or 0)
    except (TypeError, ValueError):
        return ""
    if n <= 0:
        return ""
    import datetime as dt
    return dt.datetime.fromtimestamp(n).astimezone().isoformat(timespec="seconds")


def _lane_name(lane: str, finished: bool = False) -> str:
    if finished or lane == "done":
        return "Got It Done"
    if lane == "doing":
        return "Get Things Done"
    return "Going To Do"


def cmd_card_show(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    result = call(args, "GET", f"/api/card?b={quote(row['id'])}&c={quote(card['id'])}")
    if not result.get("ok"):
        return emit(result)
    card = result.get("card") or card
    row_pub = result.get("bin") or row
    title = card.get("title") or ""
    print(title)
    print(f"Bin: {row_pub.get('name') or row.get('name') or ''}")
    finished = bool(card.get("finished") or card.get("lane") == "done")
    lane = _lane_name(card.get("lane") or "", finished)
    status = "Got It Done" if finished else f"open  ·  {lane}"
    print(f"Status: {status}")
    pri = (card.get("priority") or "").strip()
    if pri:
        print(f"Priority: {pri}")
    if card.get("due"):
        print(f"Due: {card.get('due')}")
    if card.get("follow_up"):
        print(f"Follow-up: {card.get('follow_up')}")
    if card.get("defer_until"):
        print(f"Defer until: {card.get('defer_until')}")
    if card.get("outcome"):
        print(f"Outcome: {card.get('outcome')}")
    if card.get("capture"):
        print("Capture:")
        for line in str(card.get("capture") or "").splitlines() or [""]:
            print(f"  {line}")
    tags = card.get("tags") or []
    if tags:
        print("Tags: " + ", ".join(tags))
    import gtdlib
    who = gtdlib.provenance_line(card)
    if who:
        print(who[0].upper() + who[1:] if who else who)
    created, updated = _stamp(card.get("created")), _stamp(card.get("updated"))
    if created:
        print(f"Created: {created}")
    if updated:
        print(f"Updated: {updated}")
    print("")
    print("To-dos:")
    steps = card.get("steps") or []
    if not steps:
        print("  (none)")
    for step in steps:
        mark = "[x]" if step.get("done") else "[ ]"
        nxt = " NEXT" if step.get("next") and not step.get("done") else ""
        print(f"  {mark}{nxt}  {step.get('text') or ''}")
    if getattr(args, "focus_explicit", False):
        body: dict[str, Any] = {"bin": row_pub.get("id") or row.get("id"), "card": card.get("id")}
        if args.by:
            body["by"] = args.by
        call(args, "POST", "/api/view", body)
    return 0


def cmd_bin_list(args: argparse.Namespace) -> int:
    rows = get_bins(args)
    show_all = bool(getattr(args, "all", False))
    shown = 0
    width = max((len(r.get("name") or "") for r in rows), default=8)
    for row in rows:
        closed = bool(row.get("closed") or row.get("archived"))
        if closed and not show_all:
            continue
        cards = row.get("cards") or []
        going = sum(1 for c in cards if (c.get("lane") or "going") == "going")
        doing = sum(1 for c in cards if c.get("lane") == "doing")
        done = sum(1 for c in cards if c.get("lane") == "done" or c.get("finished"))
        open_n = going + doing
        flag = ""
        if row.get("archived"):
            flag = "  [archived]"
        elif closed:
            flag = "  [closed]"
        name = (row.get("name") or "").ljust(width)
        print(f"{name}  {open_n} open  ({doing} doing · {going} going · {done} done){flag}")
        shown += 1
    if not shown:
        print("No bins." if show_all or not rows else "No open bins.")
    return 0


def _date_bits(it: dict[str, Any]) -> str:
    bits = []
    if it.get("due"):
        bits.append(f"due {it['due']}")
    if it.get("follow_up"):
        bits.append(f"follow-up {it['follow_up']}")
    if it.get("defer_until"):
        bits.append(f"defer {it['defer_until']}")
    return ("  " + " · ".join(bits)) if bits else ""


def cmd_dashboard(args: argparse.Namespace) -> int:
    q = urlencode({"b": args.bin} if getattr(args, "bin", "") else {})
    path = "/api/dashboard" + (("?" + q) if q else "")
    result = call(args, "GET", path)
    if not result.get("ok"):
        return emit(result)
    print(f"Today {result.get('today') or ''}")
    def block(title: str, items: list) -> None:
        print("")
        print(title)
        if not items:
            print("  (none)")
            return
        for it in items:
            flag = "! " if (it.get("priority") or "") == "high" else ""
            nxt = it.get("text") or ""
            mid = f"{nxt}  — {it.get('title')}" if nxt else (it.get("title") or "")
            closed = "  [closed]" if it.get("closed") else ""
            print(f"  {flag}{mid}  [{it.get('bin_name')}]{closed}{_date_bits(it)}")
    block("Overdue", result.get("overdue") or [])
    block("Due today", result.get("due_today") or [])
    block("This week", result.get("this_week") or [])
    block("Follow-ups due", result.get("follow_ups") or [])
    for row in result.get("bins") or []:
        if row.get("closed") or row.get("archived"):
            continue
        counts = row.get("counts") or {}
        print("")
        print(f"{row.get('name') or ''}  ·  {counts.get('next') or 0} next  ({counts.get('doing') or 0} doing · {counts.get('going') or 0} going · {counts.get('done') or 0} done)")
        items = row.get("next") or []
        if not items:
            print("  (no next items)")
            continue
        for it in items:
            flag = "! " if (it.get("priority") or "") == "high" else ""
            print(f"  {flag}{it.get('title')}")
            nxt = it.get("text") or ""
            if nxt:
                print(f"      {nxt}{_date_bits(it)}")
            elif _date_bits(it):
                print(f"     {_date_bits(it)}")
    return 0


def cmd_card_schedule(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    kind = args.action  # due, follow-up, defer
    key = {"due": "due", "follow-up": "follow_up", "defer": "defer_until"}[kind]
    body: dict[str, Any] = {}
    if getattr(args, "clear", False):
        body[key] = ""
    else:
        body[key] = args.on
    path = f"/api/cards/{card['id']}/schedule?b={quote(row['id'])}"
    return emit(call(args, "POST", path, apply_flags(args, body)))


def cmd_card_priority(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    body: dict[str, Any] = {}
    if getattr(args, "clear", False):
        body["clear"] = True
        body["level"] = "clear"
    else:
        body["level"] = args.level
    path = f"/api/cards/{card['id']}/priority?b={quote(row['id'])}"
    return emit(call(args, "POST", path, apply_flags(args, body)))


def cmd_card_rename(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    body = apply_flags(args, {"title": args.title})
    path = f"/api/cards/{card['id']}/rename?b={quote(row['id'])}"
    return emit(call(args, "POST", path, body))


def cmd_card_act(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    if args.action == "move":
        body = apply_flags(args, {"to": args.to})
        path = f"/api/cards/{card['id']}/move?b={quote(row['id'])}"
        return emit(call(args, "POST", path, body))
    path = f"/api/cards/{card['id']}/{args.action}?b={quote(row['id'])}"
    return emit(call(args, "POST", path, apply_flags(args, {})))


def cmd_tag(args: argparse.Namespace) -> int:
    got = pick_bin_card(args)
    if isinstance(got, int):
        return got
    row, card = got
    body: dict[str, Any] = {}
    if args.action == "add":
        body["add"] = list(args.tag)
    else:
        body["remove"] = list(args.tag)
    path = f"/api/cards/{card['id']}/tags?b={quote(row['id'])}"
    return emit(call(args, "POST", path, apply_flags(args, body)))


def cmd_bin_add(args: argparse.Namespace) -> int:
    return emit(call(args, "POST", "/api/bins", apply_flags(args, {"name": args.name})))


def cmd_bin_rename(args: argparse.Namespace) -> int:
    got = pick_bin_card(args, need_card=False)
    if isinstance(got, int):
        return got
    row, _ = got
    return emit(call(args, "PUT", f"/api/bins/{row['id']}", apply_flags(args, {"name": args.name})))


def cmd_bin_act(args: argparse.Namespace) -> int:
    got = pick_bin_card(args, need_card=False)
    if isinstance(got, int):
        return got
    row, _ = got
    return emit(call(args, "POST", f"/api/bins/{row['id']}/{args.action}", apply_flags(args, {})))


def cmd_view_show(args: argparse.Namespace) -> int:
    result = call(args, "GET", "/api/view")
    if not result.get("ok"):
        return emit(result)
    by = result.get("by") or ""
    who = f"  by {by}" if by else ""
    if result.get("dashboard") or not (result.get("bin") or result.get("bin_name")):
        print(f"Dashboard{who}  rev {result.get('rev')}")
        return 0
    name = result.get("bin_name") or result.get("bin") or "(no bin)"
    card = result.get("card") or ""
    extra = f"  card {card}" if card else ""
    print(f"{name}{extra}{who}  rev {result.get('rev')}")
    return 0


def cmd_view_goto(args: argparse.Namespace) -> int:
    body: dict[str, Any] = {}
    dash = bool(getattr(args, "dashboard", False))
    if dash and (args.bin or args.card):
        print("dashboard does not take a bin or a card", file=sys.stderr)
        return 2
    if dash or (not args.bin and not args.card):
        body["dashboard"] = True
    if args.bin:
        body["bin"] = args.bin
    if args.card:
        body["card"] = args.card
    apply_flags(args, body)
    result = call(args, "POST", "/api/view", body)
    if not result.get("ok"):
        return emit(result)
    if result.get("dashboard") or not (result.get("bin") or result.get("bin_name")):
        print("View is set. Dashboard")
        return 0
    name = result.get("bin_name") or result.get("bin") or ""
    card = result.get("card") or ""
    print(f"View is set. {name}" + (f"  card {card}" if card else ""))
    return 0


def shared_flags() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("--store", default="", help="scratch store path (in-process; also GTD_STORE)")
    p.add_argument("--host", default="", help="rom host (default 127.0.0.1)")
    p.add_argument("--port", default="", help="rom port (default 43183)")
    p.add_argument("--by", default="", help="who is making the change")
    p.add_argument("--for", dest="added_for", default="", help="who the change is for")
    p.add_argument("--source", default="", help="how the change arrived (chat, phone, call, …)")
    focus = p.add_mutually_exclusive_group()
    focus.add_argument("--focus", dest="focus", action="store_true", default=True)
    focus.add_argument("--no-focus", dest="focus", action="store_false")
    return p


def build() -> argparse.ArgumentParser:
    shared = shared_flags()
    p = argparse.ArgumentParser(prog="gtd.py", description="GTD verbs for the bb.gtd rom.",
                                formatter_class=CanonicalHelp, parents=[shared])
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("find", help="fuzzy-match bins and card titles")
    f.add_argument("query")
    f.add_argument("--bin", default="")
    f.set_defaults(func=cmd_find)

    n = sub.add_parser("next", help="list next actions")
    n.add_argument("--bin", default="")
    n.set_defaults(func=cmd_next)

    dash = sub.add_parser("dashboard", help="next items by bin, plus due and follow-up dates")
    dash.add_argument("--bin", default="")
    dash.set_defaults(func=cmd_dashboard)

    r = sub.add_parser("review", help="cards with no next step, plus stale cards")
    r.set_defaults(func=cmd_review)

    c = sub.add_parser("capture", help="capture a card in one call")
    c.add_argument("--bin", default="")
    c.add_argument("--title", required=True)
    c.add_argument("--outcome", default="")
    c.add_argument("--capture", default="")
    c.add_argument("--step", action="append", default=[])
    c.add_argument("--next", type=int, default=0)
    c.add_argument("--tag", action="append", default=[])
    c.set_defaults(func=cmd_capture)

    d = sub.add_parser("done", help="check off the current next step")
    d.add_argument("--bin", default="")
    d.add_argument("--card", default="")
    d.set_defaults(func=cmd_done)

    st = sub.add_parser("step")
    st_sub = st.add_subparsers(dest="action", required=True)
    sa = st_sub.add_parser("add")
    sa.add_argument("--bin", default="")
    sa.add_argument("--card", required=True)
    sa.add_argument("--text", required=True)
    sa.add_argument("--next", action="store_true")
    sa.set_defaults(func=cmd_step_add)
    for act in ("check", "next", "remove"):
        sp = st_sub.add_parser(act)
        sp.add_argument("--bin", default="")
        sp.add_argument("--card", required=True)
        sp.add_argument("--step", required=True)
        sp.set_defaults(func=cmd_step_act)

    cd = sub.add_parser("card")
    cd_sub = cd.add_subparsers(dest="action", required=True)
    sh = cd_sub.add_parser("show", help="print a card (read-only)")
    sh.add_argument("--bin", default="")
    sh.add_argument("--card", required=True)
    sh.set_defaults(func=cmd_card_show)
    pr = cd_sub.add_parser("priority", help="set or clear a card's priority")
    pr.add_argument("--bin", default="")
    pr.add_argument("--card", required=True)
    pg = pr.add_mutually_exclusive_group(required=True)
    pg.add_argument("--level", choices=("high", "normal", "low"))
    pg.add_argument("--clear", action="store_true")
    pr.set_defaults(func=cmd_card_priority)
    for act, help_s in (
        ("due", "set or clear a card's due date"),
        ("follow-up", "set or clear a follow-up date"),
        ("defer", "hide from Next until this date"),
    ):
        sp = cd_sub.add_parser(act, help=help_s)
        sp.add_argument("--bin", default="")
        sp.add_argument("--card", required=True)
        sg = sp.add_mutually_exclusive_group(required=True)
        sg.add_argument("--on", metavar="YYYY-MM-DD")
        sg.add_argument("--clear", action="store_true")
        sp.set_defaults(func=cmd_card_schedule)
    for act in ("finish", "reopen"):
        cp = cd_sub.add_parser(act)
        cp.add_argument("--bin", default="")
        cp.add_argument("--card", required=True)
        cp.set_defaults(func=cmd_card_act)
    mv = cd_sub.add_parser("move")
    mv.add_argument("--bin", default="")
    mv.add_argument("--card", required=True)
    mv.add_argument("--to", required=True)
    mv.set_defaults(func=cmd_card_act)
    rn = cd_sub.add_parser("rename", help="change a card's title")
    rn.add_argument("--bin", default="")
    rn.add_argument("--card", required=True)
    rn.add_argument("--title", required=True)
    rn.set_defaults(func=cmd_card_rename)

    tg = sub.add_parser("tag")
    tg_sub = tg.add_subparsers(dest="action", required=True)
    for act in ("add", "remove"):
        tp = tg_sub.add_parser(act)
        tp.add_argument("--bin", default="")
        tp.add_argument("--card", required=True)
        tp.add_argument("--tag", action="append", required=True)
        tp.set_defaults(func=cmd_tag)

    bn = sub.add_parser("bin")
    bn_sub = bn.add_subparsers(dest="action", required=True)
    bl = bn_sub.add_parser("list", help="list bins and card counts")
    bl.add_argument("--all", action="store_true", help="include closed and archived bins")
    bl.set_defaults(func=cmd_bin_list)
    ba = bn_sub.add_parser("add")
    ba.add_argument("--name", required=True)
    ba.set_defaults(func=cmd_bin_add)
    br = bn_sub.add_parser("rename")
    br.add_argument("--bin", required=True)
    br.add_argument("--name", required=True)
    br.set_defaults(func=cmd_bin_rename)
    for act in ("close", "reopen", "archive"):
        bp = bn_sub.add_parser(act)
        bp.add_argument("--bin", required=True)
        bp.set_defaults(func=cmd_bin_act)

    vw = sub.add_parser("view")
    vw_sub = vw.add_subparsers(dest="action", required=True)
    vs = vw_sub.add_parser("show")
    vs.set_defaults(func=cmd_view_show)
    vg = vw_sub.add_parser("goto")
    vg.add_argument("--bin", default="")
    vg.add_argument("--card", default="")
    vg.add_argument("--dashboard", action="store_true", help="open the all-bins dashboard")
    vg.set_defaults(func=cmd_view_goto)
    return p


def peel_globals(argv: list[str]) -> list[str]:
    """Let --store/--by/--focus sit before or after the verb."""
    flags = {"--store", "--host", "--port", "--by", "--for", "--source"}
    bare = {"--focus", "--no-focus"}
    global_args: list[str] = []
    rest: list[str] = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in bare:
            global_args.append(a)
            i += 1
        elif a in flags and i + 1 < len(argv):
            global_args.extend([a, argv[i + 1]])
            i += 2
        elif any(a.startswith(f + "=") for f in flags):
            global_args.append(a)
            i += 1
        else:
            rest.append(a)
            i += 1
    return global_args + rest


def main() -> int:
    parser = build()
    raw = sys.argv[1:]
    args = parser.parse_args(peel_globals(raw))
    args.focus_explicit = "--focus" in raw
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
