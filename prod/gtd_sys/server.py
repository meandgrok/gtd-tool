#!/usr/bin/env python3
"""GTD (bb.gtd) — bins of index cards.

A bin is its own space (Work, the house, a creative project).
A card is captured into Going To Do. Extracted to-dos live on the card.
Marking one as the next step moves the card to Get Things Done.
The lane is not a column you drag into. It follows the work:

  finished            -> Got It Done
  an open next step   -> Get Things Done
  otherwise           -> Going To Do

Binds 127.0.0.1 (the desk, port 43183). GTD_POCKET 20261201: LAN only when GTD_HOST is set AND
prod/lan.local holds a passphrase (run-lan.bat, port 43195). A LAN viewer meets lan_gate.py
(cookie gtd_lan) and only gets /pocket (the phone page) and /api/. From the LAN this slice
reads, and writes only /api/capture, always into a named bin and never moving the desk's focus.
view.yaml (focus + change rev) is read from disk on every request, so the desk copy and the
LAN copy share it instead of overwriting each other.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from chipstore import Conflict, Store, _Q, dump, parse_yaml, read_file, to_color, to_date, to_id, write_atomic
import binprofiles
import gtdlib
import lan_gate

ROOT = Path(__file__).resolve().parent  # gtd_sys
ROM = ROOT.parent.parent  # GTD
STORE = Path(os.environ.get("GTD_STORE") or (ROM / "store"))

# ---- DEX skins: served on GTD's own origin (was http://127.0.0.1:43170/skins/dsc-load.js).
# Looked up in order: DECK_BUILTIN_SKINS, a parent .mypi/skins folder (Surface layout),
# Maker_CC/ROM_DECK/skins above the app (the Pocket ROM collection), then the bundled
# vendor/skins copy (standalone checkout). Nothing writes a .mypi/ folder.
def _skins_dir(start: Path) -> Path:
    env = os.environ.get("DECK_BUILTIN_SKINS", "").strip()
    if env:
        cand = Path(os.path.expandvars(os.path.expanduser(env)))
        if (cand / "dsc_serve.py").is_file():
            return cand
    for q in [start, *start.resolve().parents]:
        for rel in (
            (".mypi", "skins"),
            ("skins",),
            ("_hostdata", "skins"),
            ("Maker_CC", "ROM_DECK", "skins"),
        ):
            cand = q.joinpath(*rel)
            if (cand / "dsc_serve.py").is_file():
                return cand
    bundled = start / "vendor" / "skins"
    if (bundled / "dsc_serve.py").is_file():
        return bundled
    return Path()


_SK = _skins_dir(ROOT)
if _SK.is_dir() and str(_SK) not in sys.path:
    sys.path.insert(0, str(_SK))
try:
    import dsc_serve as _dsc_serve  # noqa: E402
except ImportError:
    _dsc_serve = None
try:
    import spell_serve as _spell_serve  # noqa: E402
except ImportError:
    _spell_serve = None

DOC = STORE / "gtd.json"  # v1 file, only read once to copy into store/
HOST = os.environ.get("GTD_HOST", "127.0.0.1").strip() or "127.0.0.1"
PORT = int(os.environ.get("GTD_PORT", "43183"))
PROD = ROOT.parent  # prod
LAN_FILE = Path(os.environ.get("GTD_LAN_FILE", "").strip() or (PROD / "lan.local"))  # tests point this at scratch
COOKIE = "gtd_lan"
TITLE = "GTD"
SECRET = ""
POCKET_DIR = ROOT / "pocket"
POCKET_FILES = {  # GTD_POCKET 20261201: the only files /pocket serves
    "index.html": "text/html; charset=utf-8",
    "app.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "manifest.webmanifest": "application/manifest+json; charset=utf-8",
    "icon-192.png": "image/png",
    "icon-512.png": "image/png",
    "apple-touch-icon.png": "image/png",
    "favicon.svg": "image/svg+xml",
}
PUBLIC_ICONS = frozenset(("icon-192.png", "icon-512.png", "apple-touch-icon.png", "favicon.svg"))
LAN_WRITES = frozenset(("/api/capture",))  # GTD_POCKET 20261201: the only write a LAN viewer may make this slice
SKU = "bb.gtd"
SCHEMA = "bb.gtd.v2"
LOCK = threading.RLock()
CHIPS = Store(STORE, DOC)
PROFILES = binprofiles.Profiles(STORE)  # store/bin-profiles.yaml + store/bin-images/
VIEW_PATH = STORE / "view.yaml"
VIEW_LOG = 200
_view: dict[str, Any] = {"rev": 0, "bin": "", "card": "", "by": "", "log": []}
_FOCUS = threading.local()
ID_RE = re.compile(r"^[0-9a-f]{8}$")
BIN_RE = re.compile(r"^/api/bins/([0-9a-f]{8})$")
CARD_RE = re.compile(r"^/api/cards/([0-9a-f]{8})$")
CARD_ACT_RE = re.compile(r"^/api/cards/([0-9a-f]{8})/(finish|reopen|move|priority|schedule|rename)$")
CARD_TAGS_RE = re.compile(r"^/api/cards/([0-9a-f]{8})/tags$")
BIN_ACT_RE = re.compile(r"^/api/bins/([0-9a-f]{8})/(close|reopen|archive)$")
BIN_PROFILE_RE = re.compile(r"^/api/bins/([0-9a-f]{8})/profile$")  # bin identity 20261208: lane, picture
BIN_IMAGE_RE = re.compile(r"^/api/bins/([0-9a-f]{8})/image$")
BIN_PIC_RE = re.compile(r"^/api/bin-image/([0-9a-f]{8})$")
STEP_RE = re.compile(r"^/api/steps/([0-9a-f]{8})$")
STEP_ACT_RE = re.compile(r"^/api/steps/([0-9a-f]{8})/(next|check|up|down)$")
MAX_BINS = 40
MAX_CARDS = 400
MAX_STEPS = 80


def one_line(text: Any, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def many_lines(text: Any, limit: int) -> str:
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")[:limit]


def now() -> int:
    return int(time.time())


def mint(taken: set[str]) -> str:
    for _ in range(8):
        made = secrets.token_hex(4)
        if made not in taken:
            return made
    return secrets.token_hex(4)


def _view_lock_path() -> Path:
    try:
        key = str(STORE.resolve())
    except OSError:
        key = str(STORE)
    return Path(tempfile.gettempdir()) / f"gtd-view-{hashlib.sha1(key.lower().encode('utf-8')).hexdigest()[:12]}.lock"


@contextlib.contextmanager
def view_file_lock(wait: float = 2.0):
    """GTD_POCKET 20261201: the desk copy and the LAN copy both bump view.yaml. A tiny lock file in the
    temp folder (never in store/) keeps two bumps from landing on the same rev. A lock older than 10s
    is a crash leftover and is cleared; after `wait` we go ahead rather than hang a request."""
    path = _view_lock_path()
    fd = None
    deadline = time.monotonic() + wait
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - os.stat(path).st_mtime > 10:
                    os.unlink(path)
                    continue
            except OSError:
                pass
            if time.monotonic() > deadline:
                break
            time.sleep(0.01)
        except OSError:
            break
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)
            try:
                os.unlink(path)
            except OSError:
                pass


def read_view_file() -> dict[str, Any] | None:
    """view.yaml as {rev, bin, card, by}, or None when it is missing or does not parse."""
    if not VIEW_PATH.is_file():
        return None
    try:
        text, _, _ = read_file(VIEW_PATH)
        data = parse_yaml(text)
    except Exception as e:
        sys.stderr.write(f"gtd: view.yaml skipped: {type(e).__name__}: {e}\n")
        return None
    try:
        rev = max(0, int(data.get("rev") or 0))
    except (TypeError, ValueError):
        rev = 0
    return {"rev": rev, "bin": to_id(data.get("bin")), "card": to_id(data.get("card")),
            "by": one_line(data.get("by"), 48)}


def load_view() -> None:
    """Take the shared focus and rev from view.yaml. Called on every request (GTD_POCKET 20261201),
    so a change made by the other copy (desk or LAN) is seen here. This copy's change log is kept."""
    disk = read_view_file()
    if disk is None:
        return
    _view["rev"] = max(int(_view["rev"]), disk["rev"])
    _view["bin"] = disk["bin"]
    _view["card"] = disk["card"]
    _view["by"] = disk["by"]


def _write_view_file() -> None:
    body = {
        "rev": int(_view["rev"]),
        "bin": _Q(_view["bin"]) if _view["bin"] else "",
        "card": _Q(_view["card"]) if _view["card"] else "",
        "by": _view.get("by") or "",
    }
    write_atomic(VIEW_PATH, dump(body))


def persist_view() -> None:
    """Write this copy's focus. The rev never goes backwards past what the other copy wrote."""
    with view_file_lock():
        disk = read_view_file()
        if disk is not None:
            _view["rev"] = max(int(_view["rev"]), disk["rev"])
        _write_view_file()


def _uniq(ids: list[str] | None) -> list[str]:
    out: list[str] = []
    for i in ids or []:
        s = to_id(i) if not (isinstance(i, str) and ID_RE.fullmatch(i)) else i
        if not s:
            s = i if isinstance(i, str) and i else ""
        if s and s not in out:
            out.append(s)
    return out


def touch(bins: list[str] | None = None, cards: list[str] | None = None,
          steps: list[str] | None = None, persist: bool = True) -> None:
    """Bump the change rev. Caller must already hold LOCK.
    GTD_POCKET 20261201: the rev is bumped from whatever view.yaml says now (the other copy may have
    moved it). A write that does not move focus keeps the focus view.yaml already holds."""
    with view_file_lock():
        disk = read_view_file()
        if disk is not None:
            _view["rev"] = max(int(_view["rev"]), disk["rev"])
            if not getattr(_FOCUS, "on", True):
                _view["bin"], _view["card"], _view["by"] = disk["bin"], disk["card"], disk["by"]
        _view["rev"] = int(_view["rev"]) + 1
        _view["log"].append({
            "rev": _view["rev"],
            "bins": _uniq(bins),
            "cards": _uniq(cards),
            "steps": _uniq(steps),
        })
        _view["log"] = _view["log"][-VIEW_LOG:]
        if persist:
            try:
                _write_view_file()
            except OSError as e:
                sys.stderr.write(f"gtd: could not write view.yaml: {e}\n")


def touch_result(result: dict[str, Any], row: dict[str, Any] | None = None,
                 step_id: str = "") -> dict[str, Any]:
    if not result or not result.get("ok"):
        return result
    bins: list[str] = []
    cards: list[str] = []
    steps: list[str] = []
    if row and row.get("id"):
        bins.append(str(row["id"]))
    got = result.get("bin")
    if isinstance(got, dict) and got.get("id"):
        bins.append(str(got["id"]))
    got = result.get("card")
    if isinstance(got, dict) and got.get("id"):
        cards.append(str(got["id"]))
    if result.get("gone"):
        cards.append(str(result["gone"]))
    if result.get("removed"):
        bins.append(str(result["removed"]))
    if result.get("step"):
        sid = result["step"]
        steps.append(str(sid.get("id") if isinstance(sid, dict) else sid))
    if step_id:
        steps.append(step_id)
    if getattr(_FOCUS, "on", True):
        by = one_line(getattr(_FOCUS, "by", ""), 48)
        if by:
            _view["by"] = by
        removed = str(result.get("removed") or "")
        if removed and _view.get("bin") == removed:
            _view["bin"] = ""
            _view["card"] = ""
        else:
            bid = bins[0] if bins else ""
            cid = cards[0] if cards else ""
            if bid:
                if bid != _view.get("bin"):
                    _view["card"] = cid or ""
                elif cid:
                    _view["card"] = cid
                _view["bin"] = bid
    touch(bins, cards, steps)
    return result


def focus_public() -> dict[str, Any]:
    name = ""
    bid = _view.get("bin") or ""
    if bid:
        row = CHIPS.find_bin(bid)
        if row:
            name = row.get("name") or ""
    out = {
        "bin": bid,
        "card": _view.get("card") or "",
        "by": _view.get("by") or "",
        "bin_name": name,
        "dashboard": not bid,
    }
    if bid and row:
        prof = PROFILES.decorate({"id": bid, "name": name, "color": row.get("color") or ""})
        out["bin_color"] = prof["color"]
        out["bin_lane"] = prof["lane"]
        out["bin_initials"] = prof["initials"]
        out["bin_image"] = prof["image"]
    return out


def get_view() -> dict[str, Any]:
    with LOCK:
        load_view()
        out = {"ok": True, "rev": int(_view["rev"])}
        out.update(focus_public())
        return out


def get_changes(since_raw: str) -> dict[str, Any]:
    try:
        since = int(since_raw or 0)
    except (TypeError, ValueError):
        since = 0
    if since < 0:
        since = 0
    with LOCK:
        load_view()
        rev = int(_view["rev"])
        log: list[dict[str, Any]] = list(_view["log"])
        focus = focus_public()
    bins: list[str] = []
    cards: list[str] = []
    steps: list[str] = []
    reload = False
    if since == 0 or since >= rev:
        pass
    else:
        mine = {int(ev["rev"]) for ev in log}
        # GTD_POCKET 20261201: a rev this copy did not make (the other copy wrote it) means reload.
        if any(r not in mine for r in range(since + 1, rev + 1)):
            reload = True
        else:
            for ev in log:
                if int(ev["rev"]) > since:
                    bins.extend(ev.get("bins") or [])
                    cards.extend(ev.get("cards") or [])
                    steps.extend(ev.get("steps") or [])
    return {
        "ok": True,
        "rev": rev,
        "focus": focus,
        "bins": _uniq(bins),
        "cards": _uniq(cards),
        "steps": _uniq(steps),
        "reload": reload,
    }


def _all_rows() -> list[dict[str, Any]]:
    rows, _ = CHIPS.load_all()
    for row in rows:
        place_all(row)
    return rows


def locate(bin_tok: Any = "", card_tok: Any = "") -> dict[str, Any]:
    """Resolve a bin and/or card by id, exact name, or loose name."""
    rows = _all_rows()
    bin_tok = one_line(bin_tok, 120)
    card_tok = one_line(card_tok, 120)
    row = None
    card = None
    if bin_tok:
        got = gtdlib.resolve_named(bin_tok, rows, "bin")
        if not got.get("ok"):
            return got
        row = got["bin"]
    if card_tok:
        got = gtdlib.resolve_named(card_tok, rows, "card", row["id"] if row else "")
        if not got.get("ok"):
            return got
        row = got["bin"]
        card = got["card"]
    if row is None and card is None:
        return {"ok": False, "error": "give a bin or a card"}
    out = {"ok": True, "bin": row, "card": card, "rows": rows}
    return out


def _truthy_flag(raw: Any) -> bool:
    if raw is None:
        return False
    if isinstance(raw, str):
        return raw.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(raw)


def set_view(body: dict[str, Any]) -> dict[str, Any]:
    bid_raw = body.get("bin")
    cid_raw = body.get("card")
    by = one_line(body.get("by"), 48)
    dash = _truthy_flag(body.get("dashboard"))
    with LOCK:
        if dash and (bid_raw not in (None, "") or cid_raw not in (None, "")):
            return {"ok": False, "error": "dashboard does not take a bin or a card"}
        if dash or (bid_raw in (None, "") and cid_raw in (None, "")):
            _view["bin"] = ""
            _view["card"] = ""
            _view["by"] = by
            touch(bins=None, cards=None)
            out = {"ok": True, "rev": int(_view["rev"]), "note": "View is set."}
            out.update(focus_public())
            return out
        found = locate(bid_raw or "", cid_raw or "")
        if not found.get("ok"):
            return found
        row, card = found.get("bin"), found.get("card")
        _view["bin"] = row["id"] if row else ""
        _view["card"] = card["id"] if card else ""
        _view["by"] = by
        touch(bins=[_view["bin"]] if _view["bin"] else None,
              cards=[_view["card"]] if _view["card"] else None)
        out = {"ok": True, "rev": int(_view["rev"]), "note": "View is set."}
        out.update(focus_public())
        return out



def place(card: dict[str, Any]) -> None:
    """The lane follows the next step. Done steps cannot stay next."""
    steps = [s for s in (card.get("steps") or []) if isinstance(s, dict)]
    card["steps"] = steps
    for step in steps:
        if step.get("done"):
            step["next"] = False
    nxt = [s for s in steps if s.get("next")]
    for extra in nxt[1:]:
        extra["next"] = False
    if card.get("finished"):
        card["lane"] = "done"
        return
    card["lane"] = "doing" if nxt else "going"


def place_all(row: dict[str, Any]) -> dict[str, Any]:
    for card in row.get("cards") or []:
        place(card)
    return row


def conflict(name: str) -> dict[str, Any]:
    return {"ok": False, "reload": True,
            "error": f"{name} changed on disk while saving. Reloaded, try again."}


def public_card(card: dict[str, Any]) -> dict[str, Any]:
    steps = []
    for step in card.get("steps") or []:
        done = bool(step.get("done"))
        item = {
            "id": step.get("id") or "",
            "text": step.get("text") or "",
            "done": done,
            "next": bool(step.get("next")) and not done,
        }
        if step.get("created"):
            item["created"] = int(step["created"])
        if step.get("updated"):
            item["updated"] = int(step["updated"])
        if step.get("done_at"):
            item["done_at"] = int(step["done_at"])
        if step.get("added_by"):
            item["added_by"] = step["added_by"]
        if step.get("added_for"):
            item["added_for"] = step["added_for"]
        if step.get("source"):
            item["source"] = step["source"]
        steps.append(item)
    out = {
        "id": card.get("id") or "",
        "title": card.get("title") or "",
        "outcome": card.get("outcome") or "",
        "capture": card.get("capture") or "",
        "lane": card.get("lane") or "going",
        "finished": bool(card.get("finished")),
        "created": int(card.get("created") or 0),
        "updated": int(card.get("updated") or 0),
        "steps": steps,
    }
    pri = gtdlib.norm_priority(card.get("priority"))
    if pri:
        out["priority"] = pri
    for key in ("due", "follow_up", "defer_until"):
        day = gtdlib.to_date(card.get(key))
        if day:
            out[key] = day
    if card.get("done_at"):
        out["done_at"] = int(card["done_at"])
    if card.get("added_by"):
        out["added_by"] = card["added_by"]
    if card.get("added_for"):
        out["added_for"] = card["added_for"]
    if card.get("source"):
        out["source"] = card["source"]
    tags = gtdlib.norm_tags(card.get("tags"))
    if tags:
        out["tags"] = tags
    return out


def public_bin(row: dict[str, Any]) -> dict[str, Any]:
    out = {
        "id": row.get("id") or "",
        "name": row.get("name") or "",
        "color": row.get("color") or "",
        "cards": [public_card(c) for c in row.get("cards") or []],
        "warnings": list(row.get("_warnings") or []),
        "closed": bool(row.get("closed")),
        "archived": bool(row.get("archived")),
    }
    if row.get("closed_at"):
        out["closed_at"] = int(row["closed_at"])
    return PROFILES.decorate(out)


def ok_card(row: dict[str, Any], card: dict[str, Any], note: str, step: str = "") -> dict[str, Any]:
    out = {"ok": True, "bin": public_bin(row), "card": public_card(card), "note": note}
    if step:
        out["step"] = step
    return out


def find_card(row: dict[str, Any], cid: str) -> dict[str, Any] | None:
    for card in row.get("cards") or []:
        if card.get("id") == cid:
            return card
    return None


def find_step(card: dict[str, Any], sid: str) -> dict[str, Any] | None:
    for step in card.get("steps") or []:
        if step.get("id") == sid:
            return step
    return None


def open_steps(card: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in card.get("steps") or [] if not s.get("done")]


def with_bin(bid: str, fn: Any) -> dict[str, Any]:
    if not ID_RE.fullmatch(bid or ""):
        return {"ok": False, "error": "no such bin"}
    with LOCK:
        row = CHIPS.find_bin(bid)
        if row is None:
            return {"ok": False, "error": "no such bin"}
        place_all(row)
        result = fn(None, row)
        if result.get("ok"):
            try:
                CHIPS.save_bin(row)
            except Conflict as e:
                return conflict(str(e))
            touch_result(result, row)
        return result


def with_card(bid: str, cid: str, fn: Any) -> dict[str, Any]:
    if not ID_RE.fullmatch(cid or ""):
        return {"ok": False, "error": "no such card"}
    if not bid:
        with LOCK:
            rows = _all_rows()
            hits = [(r, c) for r in rows for c in (r.get("cards") or []) if c.get("id") == cid]
        if len(hits) != 1:
            return {"ok": False, "error": "no such card"}
        bid = hits[0][0]["id"]

    def run(_doc: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        card = find_card(row, cid)
        if card is None:
            return {"ok": False, "error": "no such card"}
        return fn(row, card)

    return with_bin(bid, run)


def list_bins() -> dict[str, Any]:
    with LOCK:
        rows, warnings = CHIPS.load_all()
    return {"ok": True, "bins": [public_bin(place_all(b)) for b in rows], "warnings": warnings}


DUP_BIN = "A bin with that name already exists."  # GTD-I


def bin_name_taken(name: str, skip: str = "") -> bool:
    key = " ".join(name.split()).casefold()
    rows, _ = CHIPS.load_all()
    return any(b.get("id") != skip and " ".join(str(b.get("name") or "").split()).casefold() == key for b in rows)


def add_bin(name: str) -> dict[str, Any]:
    name = one_line(name, 48)
    if not name:
        return {"ok": False, "error": "give the bin a name"}
    with LOCK:
        rows, _ = CHIPS.load_all()
        if len(rows) >= MAX_BINS:
            return {"ok": False, "error": "that is enough bins"}
        if bin_name_taken(name):
            return {"ok": False, "error": DUP_BIN}
        taken = {b.get("id") for b in rows} | {f.name[-16:-8] for f in CHIPS.folders()}
        stamp = now()
        row = {"id": mint(taken), "name": name, "cards": [], "created": stamp, "updated": stamp}
        try:
            CHIPS.new_bin(row)
        except Conflict as e:
            return conflict(str(e))
        result = {"ok": True, "bin": public_bin(row), "note": gtdlib.note_bin_added(name)}
        touch_result(result, row)
    return result


def rename_bin(bid: str, name: str, color: Any = None) -> dict[str, Any]:
    name = one_line(name, 48)
    if not name:
        return {"ok": False, "error": "give the bin a name"}

    def run(_doc: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        if bin_name_taken(name, bid):
            return {"ok": False, "error": DUP_BIN}
        row["name"] = name
        if color is not None:
            row["color"] = to_color(color)
            PROFILES.update(bid, name, color=color)  # the overlay wins, so the picked color goes there too
        elif PROFILES.get(bid):
            PROFILES.update(bid, name)
        row["updated"] = now()
        return {"ok": True, "bin": public_bin(row), "note": gtdlib.note_renamed(name)}

    return with_bin(bid, run)


def remove_bin(bid: str) -> dict[str, Any]:
    if not ID_RE.fullmatch(bid or ""):
        return {"ok": False, "error": "no such bin"}
    with LOCK:
        row = CHIPS.find_bin(bid)
        if row is None:
            return {"ok": False, "error": "no such bin"}
        try:
            CHIPS.drop_bin(row)
        except Conflict as e:
            return conflict(str(e))
        result = {"ok": True, "removed": bid}
        touch_result(result, row)
    return result


def add_card(bid: str, title: str) -> dict[str, Any]:
    title = one_line(title, 120)
    if not title:
        return {"ok": False, "error": "that card needs a title"}

    def run(_doc: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        if len(row["cards"]) >= MAX_CARDS:
            return {"ok": False, "error": "that bin is full"}
        taken = {c.get("id") for c in row["cards"]}
        stamp = now()
        card = {
            "id": mint(taken),
            "title": title,
            "outcome": "",
            "capture": "",
            "lane": "going",
            "finished": False,
            "steps": [],
            "created": stamp,
            "updated": stamp,
        }
        row["cards"].append(card)
        return ok_card(row, card, "Captured into Going To Do.")

    return with_card_bin(bid, run)


def with_card_bin(bid: str, fn: Any) -> dict[str, Any]:
    """A bin mutation that does not start from an existing card."""
    return with_bin(bid, fn)


def update_card(bid: str, cid: str, body: dict[str, Any]) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        if "title" in body:
            title = one_line(body.get("title"), 120)
            if not title:
                return {"ok": False, "error": "that card needs a title"}
            card["title"] = title
        if "outcome" in body:
            card["outcome"] = one_line(body.get("outcome"), 240)
        if "capture" in body:
            card["capture"] = many_lines(body.get("capture"), 8000)
        for key in ("due", "follow_up", "defer_until"):
            if key not in body:
                continue
            raw = body.get(key)
            if raw is None or str(raw).strip() == "":
                card.pop(key, None)
                continue
            day = to_date(raw)
            if not day:
                label = {"due": "due date", "follow_up": "follow-up date", "defer_until": "defer date"}[key]
                return {"ok": False, "error": f"{label} must be YYYY-MM-DD"}
            card[key] = day
        card["updated"] = now()
        return ok_card(row, card, "")

    return with_card(bid, cid, run)


def rename_card(bid: str, cid: str, title: str) -> dict[str, Any]:
    title = one_line(title, 120)
    if not title:
        return {"ok": False, "error": "that card needs a title"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        old = card.get("title") or ""
        card["title"] = title
        card["updated"] = now()
        return ok_card(row, card, gtdlib.note_card_renamed(old, title))

    return with_card(bid, cid, run)


def remove_card(bid: str, cid: str) -> dict[str, Any]:
    def run(_doc: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        kept = [c for c in row["cards"] if c.get("id") != cid]
        if len(kept) == len(row["cards"]):
            return {"ok": False, "error": "no such card"}
        row["cards"] = kept
        return {"ok": True, "bin": public_bin(row), "gone": cid}

    return with_bin(bid, run)


def finish_card(bid: str, cid: str) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        stamp = now()
        for step in card["steps"]:
            if not step.get("done"):
                step["done_at"] = stamp
                step["updated"] = stamp
            step["done"] = True
            step["next"] = False
        card["finished"] = True
        card["done_at"] = stamp
        card["updated"] = stamp
        place(card)
        return ok_card(row, card, gtdlib.note_finished(card.get("title") or ""))

    return with_card(bid, cid, run)


def reopen_card(bid: str, cid: str) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        card["finished"] = False
        card.pop("done_at", None)
        card["updated"] = now()
        place(card)
        return ok_card(row, card, gtdlib.note_reopened(card.get("title") or ""))

    return with_card(bid, cid, run)


def add_step(bid: str, cid: str, text: str, as_next: bool = False) -> dict[str, Any]:
    text = one_line(text, 240)
    if not text:
        return {"ok": False, "error": "write the to-do"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        if len(card["steps"]) >= MAX_STEPS:
            return {"ok": False, "error": "that card has enough to-dos"}
        taken = {s.get("id") for s in card["steps"]}
        sid = mint(taken)
        stamp = now()
        step = {"id": sid, "text": text, "done": False, "next": False, "created": stamp, "updated": stamp}
        apply_attribution(step)
        if as_next:
            for other in card["steps"]:
                other["next"] = False
            step["next"] = True
        card["steps"].append(step)
        card["finished"] = False
        card["updated"] = stamp
        place(card)
        if as_next:
            note = gtdlib.note_next(text, card.get("title") or "")
        else:
            note = gtdlib.note_step_added(text, card.get("title") or "")
        return ok_card(row, card, note, sid)

    return with_card(bid, cid, run)


def update_step(bid: str, cid: str, sid: str, text: str) -> dict[str, Any]:
    text = one_line(text, 240)
    if not text:
        return {"ok": False, "error": "write the to-do"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        step = find_step(card, sid)
        if step is None:
            return {"ok": False, "error": "no such to-do"}
        step["text"] = text
        card["updated"] = now()
        return ok_card(row, card, "", sid)

    return with_card(bid, cid, run)


def remove_step(bid: str, cid: str, sid: str) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        step = find_step(card, sid)
        if step is None:
            return {"ok": False, "error": "no such to-do"}
        was_next = bool(step.get("next")) and not step.get("done")
        card["steps"] = [s for s in card["steps"] if s.get("id") != sid]
        if not card["steps"]:
            card["finished"] = False
            note = gtdlib.note_step_removed(step.get("text") or "", card.get("title") or "")
        elif not open_steps(card):
            card["finished"] = True
            card["done_at"] = now()
            note = "Nothing left on it. Got it done."
        elif was_next:
            note = "That to-do is gone. Plan the next step."
        else:
            note = "Removed."
        card["updated"] = now()
        place(card)
        return ok_card(row, card, note, sid)

    return with_card(bid, cid, run)


def mark_next(bid: str, cid: str, sid: str) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        step = find_step(card, sid)
        if step is None:
            return {"ok": False, "error": "no such to-do"}
        if step.get("done"):
            return {"ok": False, "error": "that to-do is already done"}
        if step.get("next"):
            step["next"] = False
            note = "Next step cleared. It is back in Going To Do."
        else:
            for other in card["steps"]:
                other["next"] = False
            step["next"] = True
            card["finished"] = False
            note = gtdlib.note_next(step.get("text") or "", card.get("title") or "")
        card["updated"] = now()
        place(card)
        return ok_card(row, card, note, sid)

    return with_card(bid, cid, run)


def check_step(bid: str, cid: str, sid: str) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        step = find_step(card, sid)
        if step is None:
            return {"ok": False, "error": "no such to-do"}
        was_next = bool(step.get("next")) and not step.get("done")
        only_done = bool(getattr(_FOCUS, "only_done", False))
        stamp = now()
        if only_done and step.get("done"):
            return {"ok": False, "error": "that to-do is already done"}
        if only_done:
            step["done"] = True
        else:
            step["done"] = not step.get("done")
        step["updated"] = stamp
        if step["done"]:
            step["next"] = False
            step["done_at"] = stamp
            if card["steps"] and not open_steps(card):
                card["finished"] = True
                card["done_at"] = stamp
                note = gtdlib.note_checked(step.get("text") or "", card.get("title") or "", "done")
            elif was_next:
                note = gtdlib.note_checked(step.get("text") or "", card.get("title") or "", "going")
            else:
                note = gtdlib.note_checked(step.get("text") or "", card.get("title") or "", "")
        else:
            card["finished"] = False
            card.pop("done_at", None)
            step.pop("done_at", None)
            note = "Unchecked. It is in Going To Do until you mark a next step."
        card["updated"] = stamp
        place(card)
        return ok_card(row, card, note, sid)

    return with_card(bid, cid, run)


def move_step(bid: str, cid: str, sid: str, delta: int) -> dict[str, Any]:
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        steps = card["steps"]
        ids = [s.get("id") for s in steps]
        if sid not in ids:
            return {"ok": False, "error": "no such to-do"}
        i = ids.index(sid)
        j = i + delta
        if j < 0 or j >= len(steps):
            return ok_card(row, card, "", sid)
        steps[i], steps[j] = steps[j], steps[i]
        card["updated"] = now()
        place(card)
        return ok_card(row, card, "", sid)

    return with_card(bid, cid, run)



def reorder_steps(bid: str, cid: str, order: Any) -> dict[str, Any]:
    """to-do order 20261210: put the card's open to-dos in the given order (drag on the card detail).
    Done to-dos keep their places in steps; the open ones are re-dealt into the open slots in the new order."""
    if not isinstance(order, list) or not all(isinstance(x, str) for x in order):
        return {"ok": False, "error": "give the to-do order"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        steps = card["steps"]
        slots = [i for i, s in enumerate(steps) if not s.get("done")]
        open_ids = [steps[i].get("id") for i in slots]
        if len(order) != len(open_ids) or sorted(order) != sorted(open_ids):
            return {"ok": False, "error": "the to-do order does not match this card"}
        by_id = {s.get("id"): s for s in steps}
        for slot, sid in zip(slots, order):
            steps[slot] = by_id[sid]
        if order != open_ids:
            card["updated"] = now()
            place(card)
        return ok_card(row, card, "")

    return with_card(bid, cid, run)


def api_show_card(bin_tok: str = "", card_tok: str = "") -> dict[str, Any]:
    if not card_tok:
        return {"ok": False, "error": "give a card"}
    with LOCK:
        found = locate(bin_tok, card_tok)
        if not found.get("ok"):
            return found
        row, card = found.get("bin"), found.get("card")
        if not card or not row:
            return {"ok": False, "error": "no such card"}
        place(card)
        return {"ok": True, "bin": public_bin(row), "card": public_card(card)}


def set_priority(bid: str, cid: str, level: Any, clear: bool = False) -> dict[str, Any]:
    if clear:
        pri = ""
    else:
        raw = one_line(level, 16).casefold()
        if raw in ("clear", "none", "default"):
            pri = ""
        elif raw in ("high", "low", "normal"):
            pri = "" if raw == "normal" else raw
        else:
            return {"ok": False, "error": "priority is high, normal, or low"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        if pri:
            card["priority"] = pri
        else:
            card.pop("priority", None)
        card["updated"] = now()
        return ok_card(row, card, gtdlib.note_priority(card.get("title") or "", pri))

    return with_card(bid, cid, run)


def want_focus(body: dict[str, Any] | None, q: dict[str, str] | None) -> bool:
    raw = None
    if body and "focus" in body:
        raw = body.get("focus")
    elif q and "focus" in q:
        raw = q.get("focus")
    if raw is None:
        return True
    if isinstance(raw, str):
        return raw.strip().lower() not in ("0", "false", "off", "no", "")
    return bool(raw)


def set_focus_flags(body: dict[str, Any] | None, q: dict[str, str] | None) -> None:
    _FOCUS.on = want_focus(body, q)
    src = (body or {}).get("by") or (q or {}).get("by") or ""
    _FOCUS.by = one_line(src, 48)
    source = (body or {}).get("source") or (q or {}).get("source") or ""
    _FOCUS.source = one_line(source, 48)
    behalf = ((body or {}).get("for") or (body or {}).get("added_for")
              or (q or {}).get("for") or (q or {}).get("added_for") or "")
    _FOCUS.added_for = one_line(behalf, 48)
    _FOCUS.only_done = False


def attribution(extra: dict[str, Any] | None = None) -> dict[str, str]:
    out: dict[str, str] = {}
    by = one_line((extra or {}).get("added_by") or getattr(_FOCUS, "by", ""), 48)
    added_for = one_line((extra or {}).get("added_for") or getattr(_FOCUS, "added_for", ""), 48)
    source = one_line((extra or {}).get("source") or getattr(_FOCUS, "source", ""), 48)
    if by:
        out["added_by"] = by
    if added_for:
        out["added_for"] = added_for
    if source:
        out["source"] = source
    return out


def apply_attribution(obj: dict[str, Any], extra: dict[str, Any] | None = None) -> dict[str, Any]:
    obj.update(attribution(extra))
    return obj


def api_find(query: str, bin_tok: str = "") -> dict[str, Any]:
    query = one_line(query, 120)
    if not query:
        return {"ok": False, "error": "give something to find"}
    with LOCK:
        rows = _all_rows()
        bid = ""
        if bin_tok:
            got = gtdlib.resolve_named(bin_tok, rows, "bin")
            if not got.get("ok"):
                return got
            bid = got["bin"]["id"]
        out = gtdlib.find_hits(query, rows, bid)
        return out


def api_next(bin_tok: str = "") -> dict[str, Any]:
    with LOCK:
        rows = _all_rows()
        bid = ""
        if bin_tok:
            got = gtdlib.resolve_named(bin_tok, rows, "bin")
            if not got.get("ok"):
                return got
            bid = got["bin"]["id"]
        items = gtdlib.next_actions(rows, bid)
        return {"ok": True, "items": items, "today": gtdlib.today()}


def api_dashboard(bin_tok: str = "") -> dict[str, Any]:
    with LOCK:
        rows = _all_rows()
        if bin_tok:
            got = gtdlib.resolve_named(bin_tok, rows, "bin")
            if not got.get("ok"):
                return got
            rows = [got["bin"]]
        out = gtdlib.dashboard(rows)
        for b in out.get("bins") or []:
            PROFILES.decorate(b)
        return out


def set_schedule(bid: str, cid: str, body: dict[str, Any]) -> dict[str, Any]:
    """Set or clear due, follow_up, and defer_until. Absent keys stay as they are."""
    wanted = {}
    notes = []
    labels = (
        ("due", "due date", gtdlib.note_due),
        ("follow_up", "follow-up date", gtdlib.note_follow_up),
        ("defer_until", "defer date", gtdlib.note_defer),
    )
    for key, label, note_fn in labels:
        clear_key = "clear_" + key
        if clear_key in body and body.get(clear_key):
            wanted[key] = ""
            continue
        if key not in body:
            continue
        raw = body.get(key)
        if raw is None or str(raw).strip() == "" or str(raw).strip().lower() in ("clear", "none"):
            wanted[key] = ""
            continue
        day = to_date(raw)
        if not day:
            return {"ok": False, "error": f"{label} must be YYYY-MM-DD"}
        wanted[key] = day

    if not wanted:
        return {"ok": False, "error": "give a due, follow-up, or defer date"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        for key, day in wanted.items():
            if day:
                card[key] = day
            else:
                card.pop(key, None)
            if key == "due":
                notes.append(gtdlib.note_due(card.get("title") or "", day))
            elif key == "follow_up":
                notes.append(gtdlib.note_follow_up(card.get("title") or "", day))
            else:
                notes.append(gtdlib.note_defer(card.get("title") or "", day))
        card["updated"] = now()
        return ok_card(row, card, " ".join(notes))

    return with_card(bid, cid, run)


def api_review() -> dict[str, Any]:
    with LOCK:
        rows = _all_rows()
        items = gtdlib.review_items(rows, now())
        return {"ok": True, "items": items, "stale_after": gtdlib.STALE_AFTER}


def capture(body: dict[str, Any], bin_tok: str = "") -> dict[str, Any]:
    title = one_line(body.get("title"), 120)
    if not title:
        return {"ok": False, "error": "that card needs a title"}
    outcome = one_line(body.get("outcome"), 240)
    capture_text = many_lines(body.get("capture"), 8000)
    tags = gtdlib.norm_tags(body.get("tags") or body.get("tag"))
    by = one_line(body.get("by") or getattr(_FOCUS, "by", ""), 48)
    source = one_line(body.get("source"), 48)
    raw_steps = body.get("steps") if isinstance(body.get("steps"), list) else []
    # also accept a single "step" or repeated later from CLI as list
    extra = body.get("step")
    if extra:
        if isinstance(extra, list):
            raw_steps = list(raw_steps) + extra
        else:
            raw_steps = list(raw_steps) + [extra]
    texts: list[str] = []
    for item in raw_steps:
        if isinstance(item, dict):
            t = one_line(item.get("text"), 240)
        else:
            t = one_line(item, 240)
        if t:
            texts.append(t)
    next_n = 0
    if body.get("next") not in (None, "", False):
        try:
            next_n = int(body.get("next"))
        except (TypeError, ValueError):
            return {"ok": False, "error": "--next wants a 1-based step number"}
    with LOCK:
        rows = _all_rows()
        bid = one_line(bin_tok or body.get("bin"), 120)
        if bid:
            got = gtdlib.resolve_named(bid, rows, "bin")
            if not got.get("ok"):
                return got
            bid = got["bin"]["id"]
        else:
            bid = _view.get("bin") or ""
            if not bid:
                return {"ok": False, "error": "give a bin, or focus one first"}
        row = CHIPS.find_bin(bid)
        if row is None:
            return {"ok": False, "error": "no such bin"}
        # GTD_POCKET 20261201: no place_all before the save, so tidying another card's lane can't rewrite its chip.
        if len(row["cards"]) >= MAX_CARDS:
            return {"ok": False, "error": "that bin is full"}
        if len(texts) > MAX_STEPS:
            return {"ok": False, "error": "that card has enough to-dos"}
        stamp = now()
        taken = {c.get("id") for c in row["cards"]}
        card: dict[str, Any] = {
            "id": mint(taken),
            "title": title,
            "outcome": outcome,
            "capture": capture_text,
            "finished": False,
            "steps": [],
            "created": stamp,
            "updated": stamp,
        }
        apply_attribution(card, {"added_by": by, "source": source, "added_for": one_line(body.get("for") or body.get("added_for") or getattr(_FOCUS, "added_for", ""), 48)})
        if tags:
            card["tags"] = tags
        taken_s: set[str] = set()
        for i, t in enumerate(texts, start=1):
            sid = mint(taken_s)
            taken_s.add(sid)
            step = {"id": sid, "text": t, "done": False, "next": False, "created": stamp, "updated": stamp}
            apply_attribution(step, {"added_by": by, "source": source, "added_for": one_line(body.get("for") or body.get("added_for") or getattr(_FOCUS, "added_for", ""), 48)})
            if next_n == i:
                step["next"] = True
            card["steps"].append(step)
        place(card)
        row["cards"].append(card)
        row["updated"] = stamp
        try:
            CHIPS.save_bin(row)
        except Conflict as e:
            return conflict(str(e))
        place_all(row)
        result = ok_card(row, card, gtdlib.note_captured(title, row.get("name") or ""))
        touch_result(result, row)
        return result


def move_card(cid: str, src_tok: str, dst_tok: str) -> dict[str, Any]:
    with LOCK:
        rows = _all_rows()
        src = None
        if src_tok:
            got = gtdlib.resolve_named(src_tok, rows, "bin")
            if not got.get("ok"):
                return got
            src = got["bin"]
        got = gtdlib.resolve_named(cid, rows, "card", src["id"] if src else "")
        if not got.get("ok"):
            return got
        src, card = got["bin"], got["card"]
        dest = gtdlib.resolve_named(dst_tok, rows, "bin")
        if not dest.get("ok"):
            return dest
        dst = dest["bin"]
        if src["id"] == dst["id"]:
            return ok_card(src, card, gtdlib.note_moved(card.get("title") or "", dst.get("name") or ""))
        if len(dst["cards"]) >= MAX_CARDS:
            return {"ok": False, "error": "that bin is full"}
        # reload folders we will write so sigs are current
        src = CHIPS.find_bin(src["id"])
        dst = CHIPS.find_bin(dst["id"])
        if src is None or dst is None:
            return {"ok": False, "error": "no such bin"}
        place_all(src)
        place_all(dst)
        try:
            card = CHIPS.move_card(src, dst, card["id"])
        except KeyError:
            return {"ok": False, "error": "no such card"}
        except Conflict as e:
            return conflict(str(e))
        result = ok_card(dst, card, gtdlib.note_moved(card.get("title") or "", dst.get("name") or ""))
        # bump both bins
        result.setdefault("bins", [])
        touch(bins=[src["id"], dst["id"]], cards=[card["id"]])
        if getattr(_FOCUS, "on", True):
            by = one_line(getattr(_FOCUS, "by", ""), 48)
            if by:
                _view["by"] = by
            _view["bin"] = dst["id"]
            _view["card"] = card["id"]
            try:
                persist_view()
            except OSError as e:
                sys.stderr.write(f"gtd: could not write view.yaml: {e}\n")
        return result


def change_tags(bid: str, cid: str, add: Any, remove: Any) -> dict[str, Any]:
    add_l = gtdlib.norm_tags(add)
    rem_l = gtdlib.norm_tags(remove)
    if not add_l and not rem_l:
        return {"ok": False, "error": "give a tag to add or remove"}

    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        tags = gtdlib.norm_tags(card.get("tags"))
        if rem_l:
            tags = [t for t in tags if t not in rem_l]
        for t in add_l:
            if t not in tags:
                tags.append(t)
        if tags:
            card["tags"] = tags
        else:
            card.pop("tags", None)
        card["updated"] = now()
        note = gtdlib.note_tagged(card.get("title") or "", rem_l or add_l, removed=bool(rem_l) and not add_l)
        return ok_card(row, card, note)

    return with_card(bid, cid, run)


def close_bin(bid: str, archive: bool = False) -> dict[str, Any]:
    def run(_doc: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        row["closed"] = True
        row["archived"] = bool(archive)
        row["closed_at"] = now()
        row["updated"] = now()
        note = gtdlib.note_archived(row["name"]) if archive else gtdlib.note_closed(row["name"])
        return {"ok": True, "bin": public_bin(row), "note": note}

    return with_bin(bid, run)


def reopen_bin(bid: str) -> dict[str, Any]:
    def run(_doc: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
        row["closed"] = False
        row["archived"] = False
        row["closed_at"] = 0
        row["updated"] = now()
        return {"ok": True, "bin": public_bin(row), "note": gtdlib.note_reopened_bin(row["name"])}

    return with_bin(bid, run)


def api_done(bin_tok: str = "", card_tok: str = "") -> dict[str, Any]:
    with LOCK:
        rows = _all_rows()
        row = None
        card = None
        if bin_tok or card_tok:
            found = locate(bin_tok, card_tok)
            if not found.get("ok"):
                return found
            row, card = found.get("bin"), found.get("card")
        else:
            bid = _view.get("bin") or ""
            cid = _view.get("card") or ""
            if not cid:
                return {"ok": False, "error": "no current card. Open one, or name a card."}
            row = next((r for r in rows if r.get("id") == bid), None)
            if row is None:
                return {"ok": False, "error": "no current card. Open one, or name a card."}
            card = find_card(row, cid)
        if card is None:
            # bin only: try the focused card in that bin, else fail
            if row and _view.get("card"):
                card = find_card(row, _view.get("card") or "")
            if card is None:
                return {"ok": False, "error": "no current card. Open one, or name a card."}
        title = card.get("title") or ""
        nxt = gtdlib.current_next_step(card)
        if not nxt:
            note = gtdlib.note_done_exception(title)
            return {"ok": False, "error": note, "note": note, "exception": True,
                    "bin": public_bin(row), "card": public_card(card)}
        bid, cid, sid = row["id"], card["id"], nxt["id"]
    _FOCUS.only_done = True
    try:
        return check_step(bid, cid, sid)
    finally:
        _FOCUS.only_done = False


def mark_step_next(bid: str, cid: str, sid: str, on: bool = True) -> dict[str, Any]:
    """Set or clear next without toggling if already in the wanted state."""
    def run(row: dict[str, Any], card: dict[str, Any]) -> dict[str, Any]:
        step = find_step(card, sid)
        if step is None:
            return {"ok": False, "error": "no such to-do"}
        if step.get("done"):
            return {"ok": False, "error": "that to-do is already done"}
        if on:
            for other in card["steps"]:
                other["next"] = False
            step["next"] = True
            card["finished"] = False
            note = gtdlib.note_next(step.get("text") or "", card.get("title") or "")
        else:
            step["next"] = False
            note = "Next step cleared. It is back in Going To Do."
        card["updated"] = now()
        place(card)
        return ok_card(row, card, note, sid)

    return with_card(bid, cid, run)


def add_step_more(bid: str, cid: str, text: str, as_next: bool = False) -> dict[str, Any]:
    result = add_step(bid, cid, text)
    if result.get("ok") and as_next and result.get("step"):
        sid = result["step"]
        sid = sid.get("id") if isinstance(sid, dict) else sid
        return mark_step_next(bid, cid, str(sid), True)
    return result


def set_profile(bid: str, body: dict[str, Any]) -> dict[str, Any]:
    """bin identity 20261208: lane, short description, or clear the picture. Only the overlay is written.
    bin caption 20261210: also the bin's caption (store/bin-profiles.yaml, caption:)."""
    if not ID_RE.fullmatch(bid or ""):
        return {"ok": False, "error": "no such bin"}
    with LOCK:
        row = CHIPS.find_bin(bid)
        if row is None:
            return {"ok": False, "error": "no such bin"}
        fields: dict[str, Any] = {}
        if "lane" in body:
            lane = str(body.get("lane") or "").strip().lower()
            if lane and lane not in binprofiles.LANES:
                return {"ok": False, "error": "lane is one of " + ", ".join(binprofiles.LANES)}
            fields["lane"] = lane
        if "about" in body:
            fields["about"] = str(body.get("about") or "")
        if "caption" in body:
            fields["caption"] = str(body.get("caption") or "")
        if "image" in body and not body.get("image"):
            fields["image"] = ""
        if not fields:
            return {"ok": False, "error": "nothing to change"}
        PROFILES.update(bid, row.get("name") or "", **fields)
        place_all(row)
        result = {"ok": True, "bin": public_bin(row)}
        touch(bins=[bid])
        return result


def set_bin_image(bid: str, data: bytes) -> dict[str, Any]:
    if not ID_RE.fullmatch(bid or ""):
        return {"ok": False, "error": "no such bin"}
    with LOCK:
        row = CHIPS.find_bin(bid)
        if row is None:
            return {"ok": False, "error": "no such bin"}
        try:
            PROFILES.save_image(bid, row.get("name") or "", data)
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        place_all(row)
        result = {"ok": True, "bin": public_bin(row)}
        touch(bins=[bid])
        return result


def qs(path: str) -> dict[str, str]:
    parsed = urlparse(path)
    got = parse_qs(parsed.query)
    return {k: v[0] for k, v in got.items() if v}


def read_passphrase(path: Path) -> str:
    """First real line of lan.local (a bare line, 'passphrase: ...', or a 'SURFACE_LAN_PASS=...' line),
    read the same way REPREQ and DATBOX read theirs. Never logged, never printed."""
    try:
        if not path.is_file():
            return ""
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return ""
    for line in lines:
        if line.strip().startswith("SURFACE_LAN_PASS="):
            return line.split("=", 1)[1].strip()
    for line in lines:
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        if t.lower().startswith("passphrase:"):
            t = t.split(":", 1)[1].strip().strip("'\"")
        return t
    return ""


def is_loopback_host(host: str) -> bool:
    return host in ("127.0.0.1", "localhost", "::1")


def bind_refusal(host: str, secret: str) -> str:
    """Why this server must not bind `host`, or "" when it may. Anything but loopback needs the passphrase."""
    if is_loopback_host(host) or secret:
        return ""
    return f"GTD: refusing to bind {host} without a LAN passphrase in {LAN_FILE.name}"


def pocket_name(path: str) -> str:
    """The pocket file a /pocket path asks for, or "" when it is not one of POCKET_FILES."""
    p = str(path or "").split("?", 1)[0]
    if p in ("/pocket", "/pocket/"):
        return "index.html"
    if not p.startswith("/pocket/"):
        return ""
    name = p[len("/pocket/"):]
    return name if name in POCKET_FILES else ""


def is_public_icon(path: str) -> bool:
    """True only for the static icon files: never the page, CSS, JS, manifest or any API."""
    return pocket_name(path) in PUBLIC_ICONS


def lan_may_open(path: str) -> bool:
    """What a LAN viewer (past the gate) may open: the pocket page and the API. The desk page,
    its .py files, fixtures and vendor stay on this PC."""
    p = str(path or "").split("?", 1)[0]
    return p == "/pocket" or p.startswith("/pocket/") or p.startswith("/api/") or p.startswith("/skins/")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._cache_set = False
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def send_header(self, keyword: str, value: str) -> None:
        if keyword.lower() == "cache-control":
            self._cache_set = True
        super().send_header(keyword, value)

    def end_headers(self) -> None:
        if not getattr(self, "_cache_set", False):
            self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._cache_set = False
        super().end_headers()

    # ---- GTD_POCKET 20261201: the LAN gate ----
    def _gate(self) -> str | None:
        """'host' (this PC), a LAN viewer's name, 'icon' for a public icon, or None when already answered."""
        path = urlparse(self.path).path
        if not lan_gate.is_local(self) and self.command in ("GET", "HEAD") and is_public_icon(path):
            return "icon"  # iOS fetches the home-screen icon without the cookie
        if not lan_gate.gate(self, SECRET, COOKIE, TITLE):
            return None
        who = lan_gate.viewer(self, SECRET, COOKIE)
        if who is None:
            return None
        if who != "host" and not lan_may_open(path):
            if self.command in ("GET", "HEAD"):
                lan_gate.send_redirect(self, "/pocket/")
            else:
                self._json(404, {"ok": False, "error": "no such route"})
            return None
        return who

    def _lan_write_ok(self, viewer: str, path: str) -> bool:
        """A LAN viewer may only capture this slice. Answers the refusal itself."""
        if viewer == "host" or path in LAN_WRITES:
            return True
        self._json(403, {"ok": False, "error": "the phone can't do that yet"})
        return False

    def _lan_flags(self, viewer: str, body: dict[str, Any]) -> None:
        """From the LAN: never move the desk's focus, and the change is by whoever the cookie says."""
        if viewer == "host":
            return
        body["focus"] = False
        body["by"] = viewer
        if not one_line(body.get("source"), 48):
            body["source"] = "phone"

    def _pocket(self, path: str) -> None:
        """/pocket, /pocket/ and the named files in pocket/, nothing else."""
        if path == "/pocket":
            return lan_gate.send_redirect(self, "/pocket/")
        name = pocket_name(path)
        target = POCKET_DIR / name if name else None
        if target is None or not target.is_file():
            body = b"not found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", POCKET_FILES[name])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=86400" if name in PUBLIC_ICONS else "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self) -> None:
        viewer = self._gate()
        if viewer is None:
            return
        path = urlparse(self.path).path
        if path.startswith("/skins/") and viewer != "icon":
            if _spell_serve is not None and _spell_serve.try_serve(self, path):
                return
            if _dsc_serve is not None and _dsc_serve.try_serve(self, path, start=_SK):
                return
            return self.send_error(404)
        if viewer == "icon" or path == "/pocket" or path.startswith("/pocket/"):
            return self._pocket(path)
        if path.startswith("/api/"):
            return self._json(405, {"ok": False, "error": "use GET"})
        super().do_HEAD()

    def _bin_picture(self, bid: str) -> None:
        img = PROFILES.image_file(bid)
        if img is None:
            return self._json(404, {"ok": False, "error": "no picture"})
        data = img.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", binprofiles.IMAGE_TYPES[img.suffix.lower()])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def _bin_image_upload(self, bid: str) -> None:
        """bin identity 20261208: the raw PNG/JPG body is the picture. Desk only (not a LAN write)."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > binprofiles.MAX_IMAGE:
            return self._json(400, {"ok": False, "error": "pick a PNG or JPG under 8 MB"})
        data = self.rfile.read(n)
        return self._send(set_bin_image(bid, data))

    def _json(self, code: int, obj: Any) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict[str, Any]:
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 200_000:
            return {}
        try:
            data = json.loads(self.rfile.read(n).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _bytes(self, code: int, ctype: str, data: bytes) -> None:
        """Raw bytes reply, used by the shared skin routes (dsc_serve looks for _bytes)."""
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _send(self, result: dict[str, Any], missing: int = 400) -> None:
        self._json(200 if result.get("ok") else missing, result)

    def do_GET(self) -> None:
        viewer = self._gate()
        if viewer is None:
            return
        path = urlparse(self.path).path
        if path.startswith("/skins/") and viewer != "icon":
            if _spell_serve is not None and _spell_serve.try_serve(self, path):
                return
            if _dsc_serve is not None and _dsc_serve.try_serve(self, path, start=_SK):
                return
            return self.send_error(404)
        if viewer == "icon" or path == "/pocket" or path.startswith("/pocket/"):
            return self._pocket(path)
        try:
            with LOCK:
                load_view()
            if path == "/api/health":
                return self._json(200, {"ok": True, "sku": SKU, "service": "gtd", "port": PORT,
                                        "lan": not is_loopback_host(HOST), "viewer": viewer})
            if path == "/api/bins":
                return self._json(200, list_bins())
            pic = BIN_PIC_RE.match(path)
            if pic:
                return self._bin_picture(pic.group(1))
            if path == "/api/view":
                return self._json(200, get_view())
            if path == "/api/changes":
                q = qs(self.path)
                return self._json(200, get_changes(q.get("since", "0")))
            if path == "/api/find":
                q = qs(self.path)
                return self._send(api_find(q.get("q") or q.get("query") or "", q.get("b") or q.get("bin") or ""))
            if path == "/api/next":
                q = qs(self.path)
                return self._json(200, api_next(q.get("b") or q.get("bin") or ""))
            if path == "/api/dashboard":
                q = qs(self.path)
                return self._send(api_dashboard(q.get("b") or q.get("bin") or ""))
            if path == "/api/review":
                return self._json(200, api_review())
            if path == "/api/card":
                q = qs(self.path)
                return self._send(api_show_card(q.get("b") or q.get("bin") or "", q.get("c") or q.get("card") or ""))
            found = CARD_RE.match(path)
            if found:
                q = qs(self.path)
                return self._send(api_show_card(q.get("b") or q.get("bin") or "", found.group(1)))
        except Exception as e:
            sys.stderr.write(f"gtd: {type(e).__name__}: {e}\n")
            return self._json(500, {"ok": False, "error": "server error"})
        super().do_GET()

    def do_POST(self) -> None:
        viewer = self._gate()
        if viewer is None:
            return
        path = urlparse(self.path).path
        if viewer == "icon" or not self._lan_write_ok(viewer, path):
            if viewer == "icon":
                self._json(404, {"ok": False, "error": "no such route"})
            return
        pic = BIN_IMAGE_RE.match(path)
        if pic:
            try:
                return self._bin_image_upload(pic.group(1))
            except Exception as e:
                sys.stderr.write(f"gtd: {type(e).__name__}: {e}\n")
                return self._json(500, {"ok": False, "error": "server error"})
        q = qs(self.path)
        body = self._body()
        self._lan_flags(viewer, body)
        if viewer != "host":
            q.pop("focus", None)
            q.pop("by", None)
            if not one_line(q.get("b") or body.get("bin"), 120):
                return self._json(400, {"ok": False, "error": "pick a bin"})
        with LOCK:
            load_view()
        bid = q.get("b") or body.get("bin") or ""
        cid = q.get("c") or body.get("card") or ""
        set_focus_flags(body, q)
        try:
            if bid or cid:
                found = None
                with LOCK:
                    if bid and not ID_RE.fullmatch(str(bid).strip().lower()) or (cid and not ID_RE.fullmatch(str(cid).strip().lower())):
                        found = locate(bid, cid)
                if found is not None:
                    if not found.get("ok"):
                        return self._send(found)
                    bid = found["bin"]["id"] if found.get("bin") else bid
                    cid = found["card"]["id"] if found.get("card") else cid
            if path == "/api/view":
                return self._send(set_view(body))
            if path == "/api/bins":
                return self._send(add_bin(str(body.get("name") or "")))
            if path == "/api/capture":
                return self._send(capture(body, str(bid)))
            if path == "/api/done":
                return self._send(api_done(str(bid), str(cid)))
            if path == "/api/cards":
                return self._send(capture(body, str(bid)))
            if path == "/api/steps":
                raw_next = body.get("next")
                as_next = bool(raw_next) and str(raw_next).strip().lower() not in ("0", "false", "off", "no")
                return self._send(add_step(str(bid), str(cid), str(body.get("text") or ""), as_next))
            if path == "/api/steps/order":
                return self._send(reorder_steps(str(bid), str(cid), body.get("order")))
            prof = BIN_PROFILE_RE.match(path)
            if prof:
                return self._send(set_profile(prof.group(1), body))
            act = BIN_ACT_RE.match(path)
            if act:
                kind = act.group(2)
                if kind == "close":
                    return self._send(close_bin(act.group(1), False))
                if kind == "archive":
                    return self._send(close_bin(act.group(1), True))
                return self._send(reopen_bin(act.group(1)))
            tags = CARD_TAGS_RE.match(path)
            if tags:
                return self._send(change_tags(str(bid), tags.group(1), body.get("add") or body.get("tag"), body.get("remove")))
            act = CARD_ACT_RE.match(path)
            if act:
                cid, kind = act.group(1), act.group(2)
                if kind == "move":
                    return self._send(move_card(cid, str(bid), str(body.get("to") or q.get("to") or "")))
                if kind == "priority":
                    clear = bool(body.get("clear")) or str(body.get("level") or "").strip().lower() in ("clear", "none")
                    return self._send(set_priority(str(bid), cid, body.get("level") or q.get("level") or "", clear))
                if kind == "schedule":
                    return self._send(set_schedule(str(bid), cid, body))
                if kind == "rename":
                    return self._send(rename_card(str(bid), cid, str(body.get("title") or "")))
                fn = finish_card if kind == "finish" else reopen_card
                return self._send(fn(str(bid), cid))
            act = STEP_ACT_RE.match(path)
            if act:
                sid, kind = act.group(1), act.group(2)
                if kind in ("up", "down"):
                    return self._send(move_step(str(bid), str(cid), sid, -1 if kind == "up" else 1))
                fn = mark_next if kind == "next" else check_step
                return self._send(fn(str(bid), str(cid), sid))
        except Exception as e:
            sys.stderr.write(f"gtd: {type(e).__name__}: {e}\n")
            return self._json(500, {"ok": False, "error": "server error"})
        self._json(404, {"ok": False, "error": "no such route"})

    def do_PUT(self) -> None:
        viewer = self._gate()
        if viewer is None:
            return
        path = urlparse(self.path).path
        if viewer == "icon" or not self._lan_write_ok(viewer, "PUT " + path):
            return
        q = qs(self.path)
        body = self._body()
        with LOCK:
            load_view()
        set_focus_flags(body, q)
        try:
            found = BIN_RE.match(path)
            if found:
                return self._send(rename_bin(found.group(1), str(body.get("name") or ""), body.get("color")))
            found = CARD_RE.match(path)
            if found:
                return self._send(update_card(q.get("b", ""), found.group(1), body))
            found = STEP_RE.match(path)
            if found:
                return self._send(update_step(q.get("b", ""), q.get("c", ""), found.group(1), str(body.get("text") or "")))
        except Exception as e:
            sys.stderr.write(f"gtd: {type(e).__name__}: {e}\n")
            return self._json(500, {"ok": False, "error": "server error"})
        self._json(404, {"ok": False, "error": "no such route"})

    def do_DELETE(self) -> None:
        viewer = self._gate()
        if viewer is None:
            return
        path = urlparse(self.path).path
        if viewer == "icon" or not self._lan_write_ok(viewer, "DELETE " + path):
            return
        q = qs(self.path)
        with LOCK:
            load_view()
        try:
            set_focus_flags({}, q)
            found = BIN_RE.match(path)
            if found:
                return self._send(remove_bin(found.group(1)), 404)
            found = CARD_RE.match(path)
            if found:
                return self._send(remove_card(q.get("b", ""), found.group(1)), 404)
            found = STEP_RE.match(path)
            if found:
                return self._send(remove_step(q.get("b", ""), q.get("c", ""), found.group(1)), 404)
        except Exception as e:
            sys.stderr.write(f"gtd: {type(e).__name__}: {e}\n")
            return self._json(500, {"ok": False, "error": "server error"})
        self._json(404, {"ok": False, "error": "no such route"})


def main() -> int:
    global SECRET
    SECRET = read_passphrase(LAN_FILE)
    why = bind_refusal(HOST, SECRET)
    if why:
        print(why, file=sys.stderr)
        return 2
    try:
        moved = CHIPS.migrate_if_needed()
    except Exception as e:  # a bad gtd.json is left alone and nothing is written
        moved = ""
        sys.stderr.write(f"gtd: migration skipped: {type(e).__name__}: {e}\n")
    if moved:
        print(f"GTD · {moved}")
    try:
        load_view()
    except Exception as e:
        sys.stderr.write(f"gtd: view load skipped: {type(e).__name__}: {e}\n")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"GTD · {SKU} · http://{HOST}:{PORT}/")
    print(f"  lan: {'gated (phone: /pocket/)' if not is_loopback_host(HOST) else 'off (this PC only)'}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0



try:
    load_view()
except Exception as e:
    sys.stderr.write(f"gtd: view.yaml skipped: {type(e).__name__}: {e}\n")

if __name__ == "__main__":
    raise SystemExit(main())
