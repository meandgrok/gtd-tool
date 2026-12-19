"""GTD chip store: one .rosebin folder per bin, one .chip file per card.

  store/gtd.yaml                          index: schema, sku, bin order
  store/<slug>-<binid>.rosebin/
    bin.yaml                              bin id, name, dates, card order
    <slug>-<cardid>.chip                  one card (YAML)

Agents may edit these files directly. Every request re-reads from disk,
and a write refuses to land on a file that changed since it was read.
A file that does not parse is skipped with a warning and never rewritten.

GTD_POCKET 20261201: reading never writes. A hand-made chip with no ids or dates gets
stable ids (derived from its file name and text) in memory only; they are written in the
next time that card itself is changed, and never as a side effect of opening a bin.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent / "vendor"))
import yaml  # noqa: E402  (vendored PyYAML, pure python)

ID_RE = re.compile(r"^[0-9a-f]{8}$")
TAIL_RE = re.compile(r"-([0-9a-f]{8})$")
INDEX_SCHEMA = "bb.gtd.v2"
BIN_SCHEMA = "bb.gtd.bin.v2"
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def to_color(value: Any) -> str:
    text = str(value or "").strip()
    return text.lower() if COLOR_RE.match(text) else ""
CHIP_SCHEMA = "bb.gtd.chip.v2"
SKU = "bb.gtd"


def _log(msg: str) -> None:
    if sys.stderr is not None:  # pythonw has no stderr
        try:
            sys.stderr.write(msg)
        except (OSError, ValueError):
            pass


class Conflict(Exception):
    """A file changed on disk after it was read."""


# ---------- small helpers ----------

def mint(taken: set[str]) -> str:
    for _ in range(16):
        made = secrets.token_hex(4)
        if made not in taken:
            return made
    return secrets.token_hex(4)


def stable_id(seed: str, taken: set[str]) -> str:
    """An id derived from `seed` (same seed, same id on every read), skipping ids already taken."""
    for n in range(64):
        made = hashlib.sha1(f"{seed}#{n}".encode("utf-8")).hexdigest()[:8]
        if made not in taken:
            return made
    return mint(taken)


def slug(text: Any, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:40].strip("-")
    return s or fallback


def tail_id(path: Path) -> str:
    name = path.name
    for ext in (".rosebin", ".chip"):
        if name.endswith(ext):
            name = name[: -len(ext)]
    m = TAIL_RE.search(name)
    return m.group(1) if m else ""


def to_epoch(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, dt.datetime):
        if value.tzinfo is None:
            value = value.astimezone()
        return int(value.timestamp())
    if isinstance(value, dt.date):
        return int(dt.datetime(value.year, value.month, value.day).timestamp())
    text = str(value or "").strip()
    if not text:
        return 0
    if text.isdigit():
        return int(text)
    try:
        got = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return 0
    if got.tzinfo is None:
        got = got.astimezone()
    return int(got.timestamp())


def to_stamp(epoch: Any) -> str:
    n = to_epoch(epoch)
    if n <= 0:
        return ""
    return dt.datetime.fromtimestamp(n).astimezone().isoformat(timespec="seconds")


def to_bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "yes", "y", "on", "1", "x")
    return bool(value)


def to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def to_id(value: Any) -> str:
    text = to_text(value).strip().lower()
    return text if ID_RE.fullmatch(text) else ""


def to_priority(value: Any) -> str:
    text = " ".join(to_text(value).strip().casefold().split())
    return text if text in ("high", "low") else ""


DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def to_date(value: Any) -> str:
    """A calendar date as YYYY-MM-DD, or empty. Missing or invalid stays empty."""
    if isinstance(value, dt.datetime):
        if value.tzinfo is not None:
            value = value.astimezone()
        value = value.date()
    if isinstance(value, dt.date):
        return value.isoformat()
    text = str(value or "").strip()
    if not text:
        return ""
    m = DATE_RE.match(text)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return ""
    try:
        got = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if got.tzinfo is not None:
        got = got.astimezone()
    return got.date().isoformat()


# ---------- YAML out ----------

class _Q(str):
    """Always single-quoted (ids, so 12345678 never turns into a number)."""


class _Block(str):
    """Literal block scalar (multi-line capture)."""


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(_Q, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", str(v), style="'"))
_Dumper.add_representer(_Block, lambda d, v: d.represent_scalar("tag:yaml.org,2002:str", str(v), style="|"))


def _block(text: str) -> Any:
    if not text:
        return ""
    # Block style can't carry trailing spaces, so they are trimmed for the file.
    text = "\n".join(line.rstrip(" \t") for line in text.split("\n")).strip("\n")
    return _Block(text) if text else ""


def dump(data: dict[str, Any]) -> str:
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True,
                     default_flow_style=False, width=100)


# ---------- files ----------

def read_file(path: Path) -> tuple[str, tuple[int, int], str]:
    raw = path.read_bytes()
    stat = os.stat(path)
    text = raw.decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in text else "\n"
    return text.replace("\r\n", "\n"), (stat.st_mtime_ns, stat.st_size), eol


def sig_of(path: Path) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    return (st.st_mtime_ns, st.st_size)


def write_atomic(path: Path, text: str, eol: str = "\n") -> tuple[int, int]:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    data = text.replace("\r\n", "\n")
    if eol == "\r\n":
        data = data.replace("\n", "\r\n")
    with open(tmp, "wb") as fh:
        fh.write(data.encode("utf-8"))
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    return sig_of(path) or (0, 0)


def parse_yaml(text: str) -> dict[str, Any]:
    data = yaml.safe_load(text) if text.strip() else {}
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("top level is not a mapping")
    return data


# ---------- the store ----------

class Store:
    def __init__(self, root: Path, legacy_json: Path) -> None:
        self.root = root
        self.index = root / "gtd.yaml"
        self.legacy = legacy_json

    # ---- index ----
    def read_index(self) -> tuple[list[str], dict[str, Any]]:
        """Bin order from gtd.yaml; meta holds sig/eol/ok for a safe rewrite."""
        meta: dict[str, Any] = {"sig": None, "eol": "\n", "ok": True}
        if not self.index.is_file():
            return [], meta
        try:
            text, sig, eol = read_file(self.index)
            data = parse_yaml(text)
        except (OSError, ValueError, yaml.YAMLError) as e:
            meta["ok"] = False
            meta["warning"] = f"gtd.yaml did not parse ({type(e).__name__}); left as is"
            return [], meta
        meta.update(sig=sig, eol=eol)
        order = [to_id(x) for x in (data.get("bins") or []) if to_id(x)] if isinstance(data.get("bins"), list) else []
        return order, meta

    def write_index(self, order: list[str], meta: dict[str, Any]) -> None:
        if not meta.get("ok", True):
            return  # never overwrite an index we could not read
        if sig_of(self.index) != meta.get("sig"):
            raise Conflict("gtd.yaml")
        body = {"schema": INDEX_SCHEMA, "sku": SKU, "bins": [_Q(b) for b in order]}
        meta["sig"] = write_atomic(self.index, dump(body), meta.get("eol", "\n"))

    # ---- bins ----
    def folders(self) -> list[Path]:
        if not self.root.is_dir():
            return []
        return sorted(p for p in self.root.iterdir() if p.is_dir() and p.name.endswith(".rosebin"))

    def load_all(self) -> tuple[list[dict[str, Any]], list[str]]:
        warnings: list[str] = []
        order, meta = self.read_index()
        if meta.get("warning"):
            warnings.append(meta["warning"])
        rows: dict[str, dict[str, Any]] = {}
        for folder in self.folders():
            row = self.load_bin_folder(folder)
            warnings.extend(row["_warnings"])
            if row.get("_broken"):
                continue
            if row["id"] in rows:
                warnings.append(f"{folder.name}: same bin id as {rows[row['id']]['_dir'].name}; skipped")
                continue
            rows[row["id"]] = row
        ranked = [rows[b] for b in order if b in rows]
        rest = sorted((r for b, r in rows.items() if b not in order), key=lambda r: (r["created"], r["name"]))
        return ranked + rest, warnings

    def find_bin(self, bid: str) -> dict[str, Any] | None:
        for folder in self.folders():
            if tail_id(folder) == bid:
                row = self.load_bin_folder(folder)
                if not row.get("_broken") and row["id"] == bid:
                    return row
        rows, _ = self.load_all()
        return next((r for r in rows if r["id"] == bid), None)

    def load_bin_folder(self, folder: Path) -> dict[str, Any]:
        warnings: list[str] = []
        meta_path = folder / "bin.yaml"
        data: dict[str, Any] = {}
        meta_raw = None
        sig = None
        eol = "\n"
        if meta_path.is_file():
            try:
                text, sig, eol = read_file(meta_path)
                data = parse_yaml(text)
                meta_raw = text
            except (OSError, ValueError, yaml.YAMLError) as e:
                return {"_broken": True, "_dir": folder,
                        "_warnings": [f"{folder.name}/bin.yaml did not parse ({type(e).__name__}); bin hidden, nothing changed"]}
        bid = to_id(data.get("id")) or tail_id(folder)
        if not bid:
            bid = stable_id("bin:" + folder.name, set())
            warnings.append(f"{folder.name}: bin had no id; using {bid} (written on the next change)")
        name = " ".join(to_text(data.get("name")).split())[:48] or folder.name[: -len(".rosebin")]
        order = [to_id(x) for x in (data.get("cards") or []) if to_id(x)] if isinstance(data.get("cards"), list) else []
        row: dict[str, Any] = {
            "id": bid, "name": name, "color": to_color(data.get("color")), "cards": [],
            "created": to_epoch(data.get("created")), "updated": to_epoch(data.get("updated")),
            "closed": to_bool(data.get("closed")),
            "archived": to_bool(data.get("archived")),
            "closed_at": to_epoch(data.get("closed_at")),
            "_dir": folder, "_meta_sig": sig, "_meta_eol": eol, "_order": order, "_name_read": name,
            "_files": {}, "_sigs": {}, "_eols": {}, "_saved": {}, "_broken_ids": [], "_warnings": warnings,
        }
        cards: dict[str, dict[str, Any]] = {}
        for chip in sorted(folder.glob("*.chip")):
            try:
                text, csig, ceol = read_file(chip)
                cdata = parse_yaml(text)
            except (OSError, ValueError, yaml.YAMLError) as e:
                warnings.append(f"{folder.name}/{chip.name} did not parse ({type(e).__name__}); skipped, file left as is")
                if tail_id(chip):
                    row["_broken_ids"].append(tail_id(chip))
                continue
            card = self.card_from(cdata)
            fixed = False
            if not card["id"] or card["id"] in cards:
                guess = tail_id(chip)
                card["id"] = guess if guess and guess not in cards else stable_id("card:" + chip.name, set(cards))
                fixed = True
            taken = set()
            for n, step in enumerate(card["steps"]):
                if not step["id"] or step["id"] in taken:
                    step["id"] = stable_id(f"step:{card['id']}:{n}:{step.get('text') or ''}", taken)
                    fixed = True
                taken.add(step["id"])
            if not card["created"]:
                card["created"] = int(csig[0] // 1_000_000_000) if csig else int(time.time())
                fixed = True
            if not card["updated"]:
                card["updated"] = card["created"]
            cid = card["id"]
            cards[cid] = card
            row["_files"][cid] = chip
            row["_sigs"][cid] = csig
            row["_eols"][cid] = ceol
            # GTD_POCKET 20261201: a fixed-up card counts as saved as-is, so it is only written when it changes.
            row["_saved"][cid] = self.chip_text(card)
            if fixed:
                warnings.append(f"{folder.name}/{chip.name}: missing ids/dates filled in memory (file left as is)")
        ranked = [cards[c] for c in order if c in cards]
        rest = sorted((c for k, c in cards.items() if k not in order), key=lambda c: (c["created"], c["title"]))
        row["cards"] = ranked + rest
        if not row["created"]:
            row["created"] = min([c["created"] for c in row["cards"]] or [int(time.time())])
        if not row["updated"]:
            row["updated"] = row["created"]
        row["_meta_saved"] = meta_raw
        for w in warnings:
            _log(f"gtd: {w}\n")
        # GTD_POCKET 20261201: no fix-up save here. Opening a bin, the dashboard or a list never writes.
        return row

    # ---- shapes ----
    @staticmethod
    def card_from(data: dict[str, Any]) -> dict[str, Any]:
        steps = []
        raw_steps = data.get("steps") if isinstance(data.get("steps"), list) else []
        for s in raw_steps:
            if isinstance(s, str):
                s = {"text": s}
            if not isinstance(s, dict):
                continue
            text = " ".join(to_text(s.get("text")).split())[:240]
            if not text:
                continue
            done = to_bool(s.get("done"))
            step = {"id": to_id(s.get("id")), "text": text,
                    "done": done, "next": to_bool(s.get("next")) and not done}
            created = to_epoch(s.get("created"))
            updated = to_epoch(s.get("updated"))
            done_at = to_epoch(s.get("done_at"))
            added_by = " ".join(to_text(s.get("added_by")).split())[:48]
            added_for = " ".join(to_text(s.get("added_for")).split())[:48]
            source = " ".join(to_text(s.get("source")).split())[:48]
            if created:
                step["created"] = created
            if updated:
                step["updated"] = updated
            if done_at:
                step["done_at"] = done_at
            if added_by:
                step["added_by"] = added_by
            if added_for:
                step["added_for"] = added_for
            if source:
                step["source"] = source
            steps.append(step)
        card = {
            "id": to_id(data.get("id")),
            "title": " ".join(to_text(data.get("title")).split())[:120] or "Untitled",
            "outcome": " ".join(to_text(data.get("outcome")).split())[:240],
            "capture": to_text(data.get("capture")).replace("\r\n", "\n").replace("\r", "\n")[:8000],
            "finished": to_bool(data.get("finished")),
            "steps": steps,
            "created": to_epoch(data.get("created")),
            "updated": to_epoch(data.get("updated")),
        }
        done_at = to_epoch(data.get("done_at"))
        added_by = " ".join(to_text(data.get("added_by")).split())[:48]
        added_for = " ".join(to_text(data.get("added_for")).split())[:48]
        source = " ".join(to_text(data.get("source")).split())[:48]
        tags: list[str] = []
        raw_tags = data.get("tags")
        if isinstance(raw_tags, str):
            raw_tags = [raw_tags]
        if isinstance(raw_tags, list):
            for item in raw_tags:
                tag = " ".join(to_text(item).strip().casefold().split())
                tag = tag.replace(" ", "")
                if tag and tag not in tags and len(tag) <= 48:
                    tags.append(tag)
        if done_at:
            card["done_at"] = done_at
        if added_by:
            card["added_by"] = added_by
        if added_for:
            card["added_for"] = added_for
        if source:
            card["source"] = source
        if tags:
            card["tags"] = tags
        pri = to_priority(data.get("priority"))
        if pri:
            card["priority"] = pri
        for key in ("due", "follow_up", "defer_until"):
            day = to_date(data.get(key))
            if day:
                card[key] = day
        return card

    @staticmethod
    def chip_text(card: dict[str, Any]) -> str:
        body: dict[str, Any] = {
            "chip": CHIP_SCHEMA,
            "id": _Q(card["id"]),
            "title": card.get("title") or "",
            "outcome": card.get("outcome") or "",
            "capture": _block(card.get("capture") or ""),
            "finished": bool(card.get("finished")),
            "created": to_stamp(card.get("created")),
            "updated": to_stamp(card.get("updated")),
        }
        if card.get("done_at"):
            body["done_at"] = to_stamp(card["done_at"])
        if card.get("added_by"):
            body["added_by"] = " ".join(to_text(card.get("added_by")).split())[:48]
        if card.get("added_for"):
            body["added_for"] = " ".join(to_text(card.get("added_for")).split())[:48]
        if card.get("source"):
            body["source"] = " ".join(to_text(card.get("source")).split())[:48]
        tags = card.get("tags") if isinstance(card.get("tags"), list) else []
        clean = []
        for item in tags:
            tag = " ".join(to_text(item).strip().casefold().split()).replace(" ", "")
            if tag and tag not in clean:
                clean.append(tag)
        if clean:
            body["tags"] = clean
        pri = to_priority(card.get("priority"))
        if pri:
            body["priority"] = pri
        for key in ("due", "follow_up", "defer_until"):
            day = to_date(card.get(key))
            if day:
                body[key] = _Q(day)
        steps = []
        for s in card.get("steps") or []:
            sd: dict[str, Any] = {
                "id": _Q(s["id"]),
                "text": s.get("text") or "",
                "done": bool(s.get("done")),
                "next": bool(s.get("next")) and not bool(s.get("done")),
            }
            if s.get("created"):
                sd["created"] = to_stamp(s["created"])
            if s.get("updated"):
                sd["updated"] = to_stamp(s["updated"])
            if s.get("done_at"):
                sd["done_at"] = to_stamp(s["done_at"])
            if s.get("added_by"):
                sd["added_by"] = " ".join(to_text(s.get("added_by")).split())[:48]
            if s.get("added_for"):
                sd["added_for"] = " ".join(to_text(s.get("added_for")).split())[:48]
            if s.get("source"):
                sd["source"] = " ".join(to_text(s.get("source")).split())[:48]
            steps.append(sd)
        body["steps"] = steps
        return dump(body)

    @staticmethod
    def meta_text(row: dict[str, Any]) -> str:
        order = [c["id"] for c in row["cards"]]
        order += [b for b in row.get("_broken_ids", []) if b not in order]
        body: dict[str, Any] = {
            "schema": BIN_SCHEMA,
            "id": _Q(row["id"]),
            "name": row["name"],
            **({"color": row["color"]} if to_color(row.get("color")) else {}),
            "created": to_stamp(row.get("created")),
            "updated": to_stamp(row.get("updated")),
            "cards": [_Q(c) for c in order],
        }
        if row.get("closed"):
            body["closed"] = True
        if row.get("archived"):
            body["archived"] = True
        if row.get("closed_at") and (row.get("closed") or row.get("archived")):
            body["closed_at"] = to_stamp(row["closed_at"])
        return dump(body)

    # ---- writing ----
    def bin_dir_for(self, row: dict[str, Any]) -> Path:
        return self.root / f"{slug(row['name'], 'bin')}-{row['id']}.rosebin"

    def save_bin(self, row: dict[str, Any], rename: bool = True) -> None:
        """Write only what changed. Refuse if anything we read moved under us."""
        folder: Path = row.get("_dir") or self.bin_dir_for(row)
        # 1. check every file we are about to touch is still what we read
        live_ids = {c["id"] for c in row["cards"]}
        for cid, path in row["_files"].items():
            if sig_of(path) != row["_sigs"].get(cid):
                raise Conflict(path.name)
        meta_path = folder / "bin.yaml"
        if row.get("_dir") is not None and sig_of(meta_path) != row.get("_meta_sig"):
            raise Conflict("bin.yaml")
        # 2. folder rename to match the name (GTD_POCKET 20261201: only when the name itself changed)
        if rename and row.get("_dir") is not None and row.get("name") != row.get("_name_read", row.get("name")):
            want = self.bin_dir_for(row)
            if want != folder and not want.exists():
                os.replace(folder, want)
                row["_files"] = {k: want / p.name for k, p in row["_files"].items()}
                folder = want
        row["_dir"] = folder
        meta_path = folder / "bin.yaml"
        folder.mkdir(parents=True, exist_ok=True)
        # 3. removed cards
        for cid in [k for k in row["_files"] if k not in live_ids]:
            try:
                row["_files"][cid].unlink()
            except FileNotFoundError:
                pass
            for key in ("_files", "_sigs", "_eols", "_saved"):
                row[key].pop(cid, None)
        # 4. changed / new cards
        for card in row["cards"]:
            cid = card["id"]
            text = self.chip_text(card)
            old = row["_files"].get(cid)
            want = folder / f"{slug(card['title'], 'card')}-{cid}.chip"
            changed = text != row["_saved"].get(cid) or old is None
            # GTD_POCKET 20261201: only a card that is being written anyway may be renamed to match its title.
            if old is not None and rename and changed and old != want and not want.exists():
                os.replace(old, want)
                old = want
            path = old or want
            if old is None and path.exists():
                raise Conflict(path.name)
            if changed:
                row["_sigs"][cid] = write_atomic(path, text, row["_eols"].get(cid, "\n"))
                row["_saved"][cid] = text
            else:
                row["_sigs"][cid] = sig_of(path)
            row["_files"][cid] = path
        # 5. bin.yaml
        meta = self.meta_text(row)
        if meta != row.get("_meta_saved"):
            row["_meta_sig"] = write_atomic(meta_path, meta, row.get("_meta_eol", "\n"))
            row["_meta_saved"] = meta
        else:
            row["_meta_sig"] = sig_of(meta_path)


    def move_card(self, src: dict[str, Any], dst: dict[str, Any], cid: str) -> dict[str, Any]:
        """Move a card from src to dst. Saves both bins. Caller holds any store lock."""
        if src["id"] == dst["id"]:
            card = next((c for c in src["cards"] if c["id"] == cid), None)
            if card is None:
                raise KeyError(cid)
            return card
        card = next((c for c in src["cards"] if c["id"] == cid), None)
        if card is None:
            raise KeyError(cid)
        if any(c["id"] == cid for c in dst["cards"]):
            raise Conflict("card already in that bin")
        src["cards"] = [c for c in src["cards"] if c["id"] != cid]
        stamp = int(time.time())
        src["updated"] = stamp
        dst["cards"].append(card)
        dst["updated"] = stamp
        self.save_bin(dst)
        self.save_bin(src)
        return card

    def new_bin(self, row: dict[str, Any]) -> None:
        row.update({"_dir": None, "_meta_sig": None, "_meta_eol": "\n", "_order": [], "_files": {},
                    "_sigs": {}, "_eols": {}, "_saved": {}, "_broken_ids": [], "_warnings": [], "_meta_saved": None})
        folder = self.bin_dir_for(row)
        if folder.exists():
            raise Conflict(folder.name)
        row["_dir"] = folder
        self.save_bin(row)
        order, meta = self.read_index()
        if row["id"] not in order:
            rows, _ = self.load_all()
            order = [r["id"] for r in rows]
            self.write_index(order, meta)

    def drop_bin(self, row: dict[str, Any]) -> None:
        folder: Path = row["_dir"]
        for cid, path in row["_files"].items():
            if sig_of(path) != row["_sigs"].get(cid):
                raise Conflict(path.name)
        for path in row["_files"].values():
            path.unlink(missing_ok=True)
        (folder / "bin.yaml").unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            _log(f"gtd: left {folder.name} in place, it still holds other files\n")
        order, meta = self.read_index()
        if row["id"] in order:
            self.write_index([b for b in order if b != row["id"]], meta)

    # ---- one-time migration ----
    def migrate_if_needed(self) -> str:
        # Once any v2 data exists, never import gtd.json again.
        if self.index.exists() or self.folders() or not self.legacy.is_file():
            return ""
        data = json.loads(self.legacy.read_text(encoding="utf-8"))  # a bad file stops here; nothing written
        bins = data.get("bins") if isinstance(data, dict) else None
        if not isinstance(bins, list):
            raise ValueError("gtd.json has no bins list")
        staging = self.root / "_migrating"
        if staging.exists():
            raise RuntimeError(f"{staging} exists; remove it to retry the migration")
        real_root = self.root
        self.root = staging
        self.index = staging / "gtd.yaml"
        order: list[str] = []
        try:
            for b in bins:
                if not isinstance(b, dict) or not to_id(b.get("id")):
                    continue
                cards = []
                for c in b.get("cards") or []:
                    if not isinstance(c, dict) or not to_id(c.get("id")):
                        continue
                    card = self.card_from(c)
                    card["created"] = to_epoch(c.get("created")) or int(time.time())
                    card["updated"] = to_epoch(c.get("updated")) or card["created"]
                    card["steps"] = [s for s in card["steps"] if s["id"]]
                    cards.append(card)
                row = {"id": to_id(b["id"]), "name": " ".join(to_text(b.get("name")).split())[:48] or "Bin",
                       "cards": cards,
                       "created": min([c["created"] for c in cards] or [int(time.time())]),
                       "updated": max([c["updated"] for c in cards] or [int(time.time())])}
                row.update({"_dir": None, "_meta_sig": None, "_meta_eol": "\n", "_order": [], "_files": {},
                            "_sigs": {}, "_eols": {}, "_saved": {}, "_broken_ids": [], "_warnings": [],
                            "_meta_saved": None})
                row["_dir"] = self.bin_dir_for(row)
                self.save_bin(row)
                order.append(row["id"])
            self.write_index(order, {"ok": True, "sig": None, "eol": "\n"})
        finally:
            self.root = real_root
            self.index = real_root / "gtd.yaml"
        for item in sorted(staging.iterdir(), key=lambda p: p.name == "gtd.yaml"):  # index last
            os.replace(item, real_root / item.name)
        staging.rmdir()
        return f"copied {len(order)} bin(s) from gtd.json into {real_root.name}\\ (gtd.json left as is)"
