#!/usr/bin/env python3
"""Shared spelling routes for rom servers: GET /skins/spell/...

The in-rom right-click menu (skins/spell/spell.js, loaded by dsc-load.js) asks here
for the word under the pointer. On Windows the answer comes from the Windows spell
checker (ISpellChecker), so words you added in Windows count and Add to dictionary
writes to the same Windows dictionary. Elsewhere, or if Windows says no, the page
falls back to the built-in word list (skins/spell/en_US.*, read by nspell in the page).

    GET /skins/spell/spell.js | nspell.js | en_US.aff | en_US.dic   the module and the fallback list
    GET /skins/spell/check?w=word&lang=en-US   {ok, known, suggestions, source}
    GET /skins/spell/add?w=word&lang=en-US     add to the user dictionary
    GET /skins/spell/words?lang=en-US          personal words (for the fallback list)

    import spell_serve
    if spell_serve.try_serve(handler, path):   # path without the query
        return
"""
from __future__ import annotations

import json
import os
import queue
import re
import sys
import threading
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
FILES = HERE / "spell"
STATIC = {
    "spell.js": "text/javascript; charset=utf-8",
    "nspell.js": "text/javascript; charset=utf-8",
    "en_US.aff": "text/plain; charset=utf-8",
    "en_US.dic": "text/plain; charset=utf-8",
}
LANG_RE = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}")
WORD_RE = re.compile(r"[^\W\d_](?:[^\W\d_]|['\u2019-])*", re.UNICODE)
MAX_SUGGEST = 6


# ---------- Windows spell checker (ISpellChecker over plain ctypes COM) ----------
class _Win:
    """One worker thread owns the COM objects; requests queue to it."""

    def __init__(self) -> None:
        self.q: "queue.Queue[tuple[Any, tuple, queue.Queue]]" = queue.Queue()
        self.ok = False
        self.err = ""
        self.checkers: dict[str, Any] = {}
        ready = threading.Event()
        t = threading.Thread(target=self._run, args=(ready,), name="spell-win", daemon=True)
        t.start()
        ready.wait(5)

    def _run(self, ready: threading.Event) -> None:
        try:
            import ctypes
            from ctypes import POINTER, byref, c_ulong, c_void_p, c_wchar_p

            self.ct = ctypes
            ole = ctypes.OleDLL("ole32")
            ole.CoInitializeEx(None, 0)  # COINIT_MULTITHREADED

            class GUID(ctypes.Structure):
                _fields_ = [("b", ctypes.c_ubyte * 16)]

            def guid(s: str) -> GUID:
                g = GUID()
                ctypes.memmove(byref(g), uuid.UUID(s).bytes_le, 16)
                return g

            self.GUID = GUID
            fac = c_void_p()
            ole.CoCreateInstance(byref(guid("7AB36653-1796-484B-BDFA-E74F1DB7C1DC")), None, 1 | 4,
                                 byref(guid("8E018A9D-2415-4677-BF08-794EA61F94BB")), byref(fac))
            self.fac = fac
            self.free = ole.CoTaskMemFree
            self.free.argtypes = [c_void_p]
            self.ok = True
        except Exception as e:  # noqa: BLE001  not Windows, or no spell service: the page uses its word list
            self.err = str(e)
        ready.set()
        while True:
            fn, args, back = self.q.get()
            try:
                back.put((True, fn(*args)))
            except Exception as e:  # noqa: BLE001
                back.put((False, str(e)))

    def _m(self, obj: Any, idx: int, *argtypes: Any) -> Any:
        ct = self.ct
        vtbl = ct.cast(obj, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
        fn = ct.WINFUNCTYPE(ct.HRESULT, ct.c_void_p, *argtypes)(vtbl[idx])
        return lambda *a: fn(obj, *a)

    def _release(self, obj: Any) -> None:
        if obj:
            ct = self.ct
            vtbl = ct.cast(obj, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
            ct.WINFUNCTYPE(ct.c_ulong, ct.c_void_p)(vtbl[2])(obj)

    def _checker(self, lang: str) -> Any:
        ct = self.ct
        if lang in self.checkers:
            return self.checkers[lang]
        sup = ct.c_int(0)
        self._m(self.fac, 4, ct.c_wchar_p, ct.POINTER(ct.c_int))(lang, ct.byref(sup))
        chk = None
        if sup.value:
            p = ct.c_void_p()
            self._m(self.fac, 5, ct.c_wchar_p, ct.POINTER(ct.c_void_p))(lang, ct.byref(p))
            chk = p
        self.checkers[lang] = chk
        return chk

    def _check(self, lang: str, word: str) -> dict[str, Any] | None:
        ct = self.ct
        chk = self._checker(lang)
        if chk is None:
            return None
        errs = ct.c_void_p()
        self._m(chk, 4, ct.c_wchar_p, ct.POINTER(ct.c_void_p))(word, ct.byref(errs))
        known, first = True, []
        try:
            while True:
                e = ct.c_void_p()
                hr = self._m(errs, 3, ct.POINTER(ct.c_void_p))(ct.byref(e))
                if hr != 0 or not e:
                    break
                known = False
                act = ct.c_int(0)
                self._m(e, 5, ct.POINTER(ct.c_int))(ct.byref(act))
                if act.value == 2:  # CORRECTIVE_ACTION_REPLACE: Windows is sure of one fix
                    rep = ct.c_void_p()
                    self._m(e, 6, ct.POINTER(ct.c_void_p))(ct.byref(rep))
                    if rep.value:
                        first.append(ct.wstring_at(rep.value))
                        self.free(rep)
                self._release(e)
        finally:
            self._release(errs)
        out: list[str] = []
        if not known:
            out = first[:]
            en = ct.c_void_p()
            self._m(chk, 5, ct.c_wchar_p, ct.POINTER(ct.c_void_p))(word, ct.byref(en))
            try:
                nxt = self._m(en, 3, ct.c_ulong, ct.POINTER(ct.c_void_p), ct.POINTER(ct.c_ulong))
                while len(out) < MAX_SUGGEST:
                    s = ct.c_void_p()
                    got = ct.c_ulong(0)
                    hr = nxt(1, ct.byref(s), ct.byref(got))
                    if hr != 0 or not got.value:
                        break
                    w = ct.wstring_at(s.value)
                    self.free(s)
                    if w and w not in out:
                        out.append(w)
            finally:
                self._release(en)
        return {"known": known, "suggestions": out[:MAX_SUGGEST]}

    def _add(self, lang: str, word: str) -> bool:
        chk = self._checker(lang)
        if chk is None:
            return False
        self._m(chk, 6, self.ct.c_wchar_p)(word)
        return True

    def call(self, name: str, *args: Any) -> Any:
        if not self.ok:
            return None
        back: queue.Queue = queue.Queue()
        self.q.put((getattr(self, name), args, back))
        try:
            ok, val = back.get(timeout=3)
        except queue.Empty:
            return None
        return val if ok else None


_WIN: _Win | None = None
_WIN_LOCK = threading.Lock()


def _win() -> _Win | None:
    global _WIN
    if sys.platform != "win32":
        return None
    with _WIN_LOCK:
        if _WIN is None:
            _WIN = _Win()
    return _WIN if _WIN.ok else None


# ---------- personal words (fallback list) ----------
def _own_words_file() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "DeckHost" / "spell-words.txt"


def _read_lines(p: Path) -> list[str]:
    try:
        raw = p.read_bytes()
    except OSError:
        return []
    for enc in ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            return [x.strip() for x in raw.decode(enc).splitlines() if x.strip()]
        except UnicodeDecodeError:
            continue
    return []


def personal_words(lang: str) -> list[str]:
    words: list[str] = []
    app = os.environ.get("APPDATA")
    if app:  # what Windows keeps for Add to dictionary (and its other apps)
        d = Path(app) / "Microsoft" / "Spelling"
        for sub in {lang, lang.split("-")[0], "neutral"}:
            words += _read_lines(d / sub / "default.dic")
    words += _read_lines(_own_words_file())
    seen: set[str] = set()
    return [w for w in words if WORD_RE.fullmatch(w) and not (w in seen or seen.add(w))][:20000]


def add_word(lang: str, word: str) -> str:
    w = _win()
    if w is not None and w.call("_add", lang, word):
        return "windows"
    f = _own_words_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    if word not in _read_lines(f):
        with f.open("a", encoding="utf-8") as fh:
            fh.write(word + "\n")
    return "list"


def check_word(lang: str, word: str) -> dict[str, Any]:
    w = _win()
    res = w.call("_check", lang, word) if w is not None else None
    if res is None:
        return {"ok": True, "source": "none", "known": None, "suggestions": []}
    return {"ok": True, "source": "windows", **res}


# ---------- HTTP ----------
def _send(handler: Any, code: int, ctype: str, data: bytes) -> None:
    handler.send_response(code)
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Access-Control-Allow-Origin", "*")  # roms on other ports (the launcher answers for them)
    handler.end_headers()
    handler.wfile.write(data)


def _json(handler: Any, code: int, obj: Any) -> None:
    _send(handler, code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))


def try_serve(handler: Any, path: str) -> bool:
    """Handle GET /skins/spell/...; True if claimed."""
    if not path.startswith("/skins/spell/"):
        return False
    name = path[len("/skins/spell/"):]
    if name in STATIC:
        f = FILES / name
        if not f.is_file():
            handler.send_error(404, "spell file")
            return True
        _send(handler, 200, STATIC[name], f.read_bytes())
        return True
    q = parse_qs(urlparse(getattr(handler, "path", "") or "").query)
    lang = (q.get("lang") or ["en-US"])[0]
    if not LANG_RE.fullmatch(lang):
        lang = "en-US"
    word = (q.get("w") or [""])[0].strip()[:64]
    if name == "words":
        _json(handler, 200, {"ok": True, "words": personal_words(lang)})
        return True
    if name in ("check", "add"):
        if not WORD_RE.fullmatch(word):
            _json(handler, 400, {"ok": False, "error": "one word, letters only"})
            return True
        if name == "check":
            _json(handler, 200, {"word": word, **check_word(lang, word)})
        else:
            _json(handler, 200, {"ok": True, "word": word, "source": add_word(lang, word)})
        return True
    handler.send_error(404, "spell")
    return True


if __name__ == "__main__":  # quick check: python spell_serve.py teh recieve hello
    for a in sys.argv[1:] or ["teh", "recieve", "hello"]:
        print(a, check_word("en-US", a))
