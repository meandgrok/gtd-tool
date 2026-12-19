#!/usr/bin/env python3
"""Read-only /skins/ routes for a rom server (MED-style).

Serves GET /skins/list, /skins/active, /skins/dsc-load.js, /skins/<code>/<file>
from ROM_DECK/skins (built-in) and %LOCALAPPDATA%/DeckHost/skins (installed).
Never writes active.json, never installs or copies a pack.

    from dsc_serve import try_serve
    if try_serve(self, path):
        return

The handler should implement send_response / send_header / end_headers / wfile,
and may also provide _json(code, obj) or _bytes(code, ctype, data) or _send(data, ctype).
"""
from __future__ import annotations

import inspect
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SKIN_DEFAULT = "cc.dex"
SKIN_CODE_RE = re.compile(r"[a-z0-9]+\.[a-z0-9]{3}")
SKIN_NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
SKIN_FILE_RE = re.compile(r"(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+")
SKIN_FILE_SUFFIXES = {".css", ".js", ".woff", ".woff2", ".ttf", ".otf", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
SKIN_TYPES = {
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}


def find_builtin_skins(start: Path | None = None) -> Path:
    env = os.environ.get("DECK_BUILTIN_SKINS", "").strip()
    if env:
        return Path(os.path.expandvars(os.path.expanduser(env)))
    start = start or Path(__file__).resolve().parent
    for p in [start, *start.resolve().parents]:
        cand = p / "Maker_CC" / "ROM_DECK" / "skins"
        if (cand / "dsc-load.js").is_file():
            return cand
        if p.name == "skins" and (p / "dsc-load.js").is_file():
            return p
    return Path()


def skins_root() -> Path:
    env = os.environ.get("DECK_HOST_SKINS", "").strip()
    if env:
        return Path(os.path.expandvars(os.path.expanduser(env)))
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("HOME") or ""
    if local:
        return Path(local) / "DeckHost" / "skins"
    return find_builtin_skins()


def _skin_manifest(folder: Path) -> dict[str, Any] | None:
    try:
        man = json.loads((folder / "dsc.manifest").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(man, dict):
        return None
    code = str(man.get("code") or "").strip()
    name = str(man.get("name") or "").strip()
    if not SKIN_CODE_RE.fullmatch(code) or not SKIN_NAME_RE.fullmatch(name):
        return None
    return man


def skin_list(start: Path | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    builtin = find_builtin_skins(start)
    for root, is_builtin in ((builtin, True), (skins_root(), False)):
        if not root.is_dir():
            continue
        for d in sorted(root.iterdir()):
            if not (d.is_dir() and d.name.lower().endswith(".dsc")):
                continue
            man = _skin_manifest(d)
            if man is None or man["code"] in seen:
                continue
            seen.add(man["code"])
            roms = sorted(p.stem for p in (d / "roms").glob("*.css")) if (d / "roms").is_dir() else []
            try:
                ver = int(man.get("version") or 1)
            except (TypeError, ValueError):
                ver = 1
            out.append({
                "code": man["code"],
                "name": man["name"],
                "scheme": str(man.get("scheme") or "dark"),
                "preview": [str(c) for c in (man.get("preview") or [])][:8],
                "builtin": is_builtin,
                "v": ver,
                "roms": roms,
                "_dir": d,
            })
    return out


def skin_find(code: str, start: Path | None = None) -> dict[str, Any] | None:
    for s in skin_list(start):
        if s["code"] == code:
            return s
    return None


def skin_public(s: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in s.items() if not k.startswith("_")}


def skin_active(start: Path | None = None) -> dict[str, Any]:
    try:
        code = str(json.loads((skins_root() / "active.json").read_text(encoding="utf-8")).get("code") or "")
    except (OSError, ValueError, AttributeError):
        code = ""
    s = (skin_find(code, start) if code else None) or skin_find(SKIN_DEFAULT, start)
    if s:
        return skin_public(s)
    return {"code": SKIN_DEFAULT, "name": "DEX_DARK", "builtin": True, "roms": [], "v": 1}


def _inside(base: Path, target: Path) -> bool:
    try:
        target.relative_to(base)
        return True
    except ValueError:
        return False


def skin_file(code: str, rel: str, start: Path | None = None) -> Path | None:
    if not SKIN_CODE_RE.fullmatch(code) or not SKIN_FILE_RE.fullmatch(rel):
        return None
    if ".." in rel.split("/") or "\\" in rel or rel.startswith("/"):
        return None
    sk = skin_find(code, start)
    if sk is None:
        return None
    base = sk["_dir"].resolve()
    target = (base / rel).resolve()
    if not _inside(base, target) or not target.is_file():
        return None
    if target.suffix.lower() not in SKIN_FILE_SUFFIXES:
        return None
    return target


def _send_json(handler: Any, code: int, obj: Any) -> None:
    if hasattr(handler, "_json"):
        handler._json(code, obj)
        return
    raw = json.dumps(obj).encode("utf-8")
    _send_bytes(handler, code, "application/json; charset=utf-8", raw)


def _bytes_wants_data_first(fn: Any) -> bool:
    try:
        names = [p for p in inspect.signature(fn).parameters][:3]
    except (TypeError, ValueError):
        return False
    return len(names) >= 3 and names[1].lower() in ("raw", "data", "body", "payload", "blob")


def _send_bytes(handler: Any, code: int, ctype: str, data: bytes) -> None:
    if hasattr(handler, "_bytes"):
        # Rom helpers disagree on order: _bytes(code, ctype, data) vs _bytes(code, raw, mime) (KD1).
        # Pass by position the way this handler expects, so a bytes body never lands in a header.
        if _bytes_wants_data_first(handler._bytes):
            handler._bytes(code, data, ctype)
        else:
            handler._bytes(code, ctype, data)
        return
    if code == 200 and hasattr(handler, "_send"):
        handler._send(data, ctype)
        return
    handler.send_response(code)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    handler.wfile.write(data)


def _spell_mod() -> Any:
    try:
        here = str(Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import spell_serve  # noqa: E402
        return spell_serve
    except Exception:  # noqa: BLE001
        return None


def try_serve(handler: Any, path: str, start: Path | None = None) -> bool:
    """Handle a GET /skins/... path. Returns True if the request was claimed."""
    if path.startswith("/skins/spell/"):  # cc.spl: the shared text menu's spelling (spell_serve.py, same folder)
        spell = _spell_mod()
        if spell is not None:
            return spell.try_serve(handler, path)
    if path == "/skins/list":
        _send_json(handler, 200, {
            "ok": True,
            "active": skin_active(start),
            "skins": [skin_public(x) for x in skin_list(start)],
        })
        return True
    if path == "/skins/active":
        _send_json(handler, 200, {"ok": True, "skin": skin_active(start)})
        return True
    if path == "/skins/dsc-load.js":
        f = find_builtin_skins(start) / "dsc-load.js"
        if not f.is_file():
            handler.send_error(404, "skin file")
            return True
        _send_bytes(handler, 200, SKIN_TYPES[".js"], f.read_bytes())
        return True
    if not path.startswith("/skins/"):
        return False
    rest = path[len("/skins/"):]
    parts = rest.split("/", 1)
    if len(parts) != 2:
        return False
    code, rel = parts
    f = skin_file(code, rel, start)
    if f is None:
        if SKIN_CODE_RE.fullmatch(code):
            handler.send_error(404, "skin file")
            return True
        return False
    kind = SKIN_TYPES.get(f.suffix.lower(), "application/octet-stream")
    _send_bytes(handler, 200, kind, f.read_bytes())
    return True
