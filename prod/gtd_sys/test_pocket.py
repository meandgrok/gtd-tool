"""Pocket GTD (GTD_POCKET 20261201): LAN gate, bind refusal, LAN allowlist, shared view.yaml,
reads that never write, the phone's capture, and the dashboard shape the pocket page reads.

Scratch only. GTD_STORE is pointed at a fresh folder under GTD_SCRATCH (or the temp folder) BEFORE
server.py is imported, and the test refuses to run against a store/ folder beside this rom.
The passphrase is a FAKE one in a scratch lan.local. Nothing here binds a live port: each test
server takes a free loopback port.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
LIVE_STORE = (HERE.parent.parent / "store").resolve()
SCRATCH = Path(tempfile.mkdtemp(prefix="gtd-pocket-test-", dir=os.environ.get("GTD_SCRATCH") or None))
STORE_DIR = SCRATCH / "store"
LAN_FILE = SCRATCH / "lan.local"
FAKE_PASS = "FAKE-gtd-pocket-pass"

if STORE_DIR.resolve() == LIVE_STORE:
    raise SystemExit("refusing to test against the live GTD store")

os.environ["GTD_STORE"] = str(STORE_DIR)
os.environ["GTD_LAN_FILE"] = str(LAN_FILE)
os.environ.pop("GTD_HOST", None)
os.environ.pop("GTD_PORT", None)
sys.path.insert(0, str(HERE))

BIN_A, BIN_B = "aaaa1111", "bbbb2222"
CARD_NEXT, CARD_HAND, CARD_TWO = "c0c0c0c0", "", "d1d1d1d1"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree(root: Path) -> dict[str, tuple[str, int]]:
    return {str(p.relative_to(root)): (sha(p), p.stat().st_mtime_ns) for p in sorted(root.rglob("*")) if p.is_file()}


def chips(root: Path) -> dict[str, tuple[str, int]]:
    return {k: v for k, v in tree(root).items() if k.endswith(".chip") or k.endswith("bin.yaml") or k.endswith("gtd.yaml")}


def seed() -> None:
    """A FAKE store: BIN A has a card with a next step (due yesterday), a hand-made chip with no ids or
    dates, and a card that has two steps both marked next. BIN B is empty."""
    if STORE_DIR.exists():
        shutil.rmtree(STORE_DIR)
    a = STORE_DIR / f"fake-bin-a-{BIN_A}.rosebin"
    b = STORE_DIR / f"fake-bin-b-{BIN_B}.rosebin"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    (STORE_DIR / "gtd.yaml").write_bytes(f"schema: bb.gtd.v2\nsku: bb.gtd\nbins:\n- '{BIN_A}'\n- '{BIN_B}'\n".encode())
    (a / "bin.yaml").write_bytes(f"schema: bb.gtd.bin.v2\nid: '{BIN_A}'\nname: FAKE BIN A\ncards:\n- '{CARD_NEXT}'\n".encode())
    (b / "bin.yaml").write_bytes(f"schema: bb.gtd.bin.v2\nid: '{BIN_B}'\nname: FAKE BIN B\n".encode())
    yday = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
    (a / f"fake-next-card-{CARD_NEXT}.chip").write_bytes((
        "chip: bb.gtd.chip.v2\n"
        f"id: '{CARD_NEXT}'\n"
        "title: 'FAKE: Next Card'\n"
        "outcome: A fake outcome\n"
        "capture: |-\n  I am thinking about a fake thing.\n"
        "finished: false\n"
        "created: '2026-10-23T23:12:04-04:00'\n"
        "updated: '2026-10-23T23:12:04-04:00'\n"
        f"due: '{yday}'\n"
        "steps:\n"
        "- id: '11111111'\n  text: 'Consider the fake next step'\n  done: false\n  next: true\n"
    ).encode())
    # hand-made by an agent: no ids, no dates, CRLF
    (a / "hand-made.chip").write_bytes(
        b"chip: bb.gtd.chip.v2\r\ntitle: 'FAKE: Hand Made'\r\nsteps:\r\n- text: Consider one\r\n- text: Consider two\r\n")
    (a / f"fake-two-next-{CARD_TWO}.chip").write_bytes((
        "chip: bb.gtd.chip.v2\n"
        f"id: '{CARD_TWO}'\n"
        "title: 'FAKE: Two Next'\n"
        "finished: false\n"
        "created: '2026-10-23T23:12:04-04:00'\n"
        "updated: '2026-10-23T23:12:04-04:00'\n"
        "steps:\n"
        "- id: '22222222'\n  text: one\n  done: false\n  next: true\n"
        "- id: '33333333'\n  text: two\n  done: false\n  next: true\n"
    ).encode())
    (STORE_DIR / "view.yaml").write_bytes(f"rev: 5\nbin: '{BIN_B}'\ncard: ''\nby: desk\n".encode())
    LAN_FILE.write_text("# FAKE\nSURFACE_LAN_PASS=" + FAKE_PASS + "\n", encoding="utf-8")


seed()
import lan_gate  # noqa: E402
import server  # noqa: E402

assert Path(server.STORE).resolve() == STORE_DIR.resolve()


def free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Base(unittest.TestCase):
    lan = False

    def setUp(self) -> None:
        seed()
        server._view.update({"rev": 0, "bin": "", "card": "", "by": "", "log": []})
        server.load_view()
        server.SECRET = FAKE_PASS
        self._is_local = lan_gate.is_local
        if self.lan:
            lan_gate.is_local = lambda h: False
        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", free_port()), server.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self) -> None:
        lan_gate.is_local = self._is_local
        server.SECRET = ""
        self.httpd.shutdown()
        self.httpd.server_close()

    def raw(self, method: str, path: str, body: bytes | None = None, cookie: str = "",
            ctype: str = "application/json") -> tuple[int, dict, bytes]:
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Content-Type": ctype} if body is not None else {}
        if cookie:
            h["Cookie"] = cookie
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, {k.lower(): v for k, v in r.getheaders()}, data

    def js(self, method: str, path: str, obj: dict | None = None, cookie: str = "") -> tuple[int, dict]:
        code, _, raw = self.raw(method, path, None if obj is None else json.dumps(obj).encode(), cookie)
        try:
            return code, json.loads(raw.decode("utf-8"))
        except ValueError:
            return code, {"_raw": raw[:200]}

    def login(self, name: str = "tester", pw: str | None = None) -> tuple[int, dict, bytes]:
        form = urlencode({"name": name, "pass": FAKE_PASS if pw is None else pw, "next": "/pocket/"}).encode()
        return self.raw("POST", "/__lan/login", form, ctype="application/x-www-form-urlencoded")

    def cookie_for(self, name: str = "tester") -> str:
        code, h, _ = self.login(name)
        self.assertEqual(code, 303)
        return h["set-cookie"].split(";", 1)[0]


class BindAndPassphrase(unittest.TestCase):
    def test_bind_refusal(self):
        self.assertEqual(server.bind_refusal("127.0.0.1", ""), "")
        self.assertIn("refusing to bind", server.bind_refusal("0.0.0.0", ""))
        self.assertIn("refusing to bind", server.bind_refusal("10.0.0.5", ""))
        self.assertEqual(server.bind_refusal("0.0.0.0", "x"), "")

    def test_main_refuses_lan_without_passphrase(self):
        env = dict(os.environ, GTD_HOST="0.0.0.0", GTD_PORT=str(free_port()),
                   GTD_LAN_FILE=str(SCRATCH / "missing.local"), GTD_STORE=str(STORE_DIR))
        out = subprocess.run([sys.executable, str(HERE / "server.py")], capture_output=True, text=True,
                             env=env, cwd=str(HERE), timeout=30)
        self.assertEqual(out.returncode, 2)
        self.assertIn("refusing to bind 0.0.0.0", out.stderr)

    def test_read_passphrase_forms(self):
        p = SCRATCH / "forms.local"
        p.write_text("SURFACE_LAN_PASS=abc\n", encoding="utf-8")
        self.assertEqual(server.read_passphrase(p), "abc")
        p.write_text("# c\npassphrase: 'def'\n", encoding="utf-8")
        self.assertEqual(server.read_passphrase(p), "def")
        self.assertEqual(server.read_passphrase(SCRATCH / "nope.local"), "")

    def test_run_lan_bat(self):
        bat = HERE.parent.parent / "run-lan.bat"
        if not bat.is_file():
            self.skipTest("run-lan.bat is not part of the public export")
        text = bat.read_text(encoding="utf-8")
        self.assertIn("GTD_PORT=43195", text)
        self.assertIn("GTD_HOST=0.0.0.0", text)
        self.assertIn(r'findstr /R /C:":%GTD_PORT% .*LISTENING"', text)
        self.assertIn(r"prod\lan.local", text)
        self.assertIn(b"\r\n", bat.read_bytes())


class LanGate(Base):
    lan = True

    def test_nothing_opens_without_the_cookie(self):
        code, _, raw = self.raw("GET", "/pocket/")
        self.assertEqual(code, 200)
        self.assertIn(b'name="pass"', raw)
        self.assertIn(b'name="name"', raw)
        self.assertNotIn(b'value="tester"', raw)  # the name box starts empty
        self.assertNotIn(b"pocket/app.js", raw)
        for path in ("/pocket/app.js", "/pocket/app.css", "/pocket/manifest.webmanifest", "/", "/app.js",
                     "/server.py", "/fixtures/old_store/gtd.yaml"):
            code, h, raw = self.raw("GET", path)
            self.assertIn(b'name="pass"', raw, path)
            self.assertTrue(h["content-type"].startswith("text/html"), path)
        self.assertEqual(self.raw("GET", "/api/dashboard")[0], 401)
        self.assertEqual(self.raw("GET", "/api/bins")[0], 401)
        self.assertEqual(self.js("POST", "/api/capture", {"bin": BIN_A, "title": "FAKE"})[0], 401)
        self.assertEqual(self.raw("PUT", f"/api/cards/{CARD_NEXT}", b"{}")[0], 401)
        self.assertEqual(self.raw("DELETE", f"/api/cards/{CARD_NEXT}")[0], 401)
        self.assertNotIn(b"server.py", self.raw("HEAD", "/server.py")[2])

    def test_public_icons_only(self):
        for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png", "favicon.svg"):
            code, h, raw = self.raw("GET", "/pocket/" + name)
            self.assertEqual(code, 200, name)
            self.assertFalse(h["content-type"].startswith("text/html"), name)
            self.assertTrue(raw, name)
        self.assertEqual(self.raw("POST", "/pocket/apple-touch-icon.png", b"{}")[0], 401)
        self.assertIn(b'name="pass"', self.raw("GET", "/pocket/apple-touch-icon.png/../app.js")[2])

    def test_wrong_and_forged(self):
        code, _, raw = self.login(pw="FAKE-wrong")
        self.assertEqual(code, 401)
        self.assertIn(b"didn&#x27;t match", raw)
        self.assertIn(b'name="pass"', self.raw("GET", "/pocket/", cookie="gtd_lan=tester.0000")[2])
        self.assertIn(b'name="pass"', self.raw("GET", "/pocket/", cookie="gtd_lan=host.abc")[2])
        self.assertIn(b'name="pass"', self.raw("GET", "/pocket/", cookie=self.cookie_for().replace("gtd_lan", "rqp_lan"))[2])

    def test_lan_viewer_gets_only_pocket_and_api(self):
        ck = self.cookie_for()
        self.assertTrue(ck.startswith("gtd_lan=tester."))
        code, _, raw = self.raw("GET", "/pocket/", cookie=ck)
        self.assertEqual(code, 200)
        self.assertIn(b"/pocket/app.js", raw)
        self.assertIn(b"Pocket", raw)
        for path in ("/", "/index.html", "/app.js", "/server.py", "/chipstore.py", "/lan_gate.py",
                     "/fixtures/old_store/gtd.yaml", "/vendor/yaml/__init__.py", "/test_pocket.py"):
            code, h, raw = self.raw("GET", path, cookie=ck)
            self.assertEqual((code, h.get("location")), (303, "/pocket/"), path)
            self.assertNotIn(b"import", raw, path)
            code, h, raw = self.raw("HEAD", path, cookie=ck)
            self.assertEqual(code, 303, "HEAD " + path)
        self.assertEqual(self.raw("GET", "/pocket/nope.js", cookie=ck)[0], 404)
        code, _, raw = self.raw("GET", "/pocket/../server.py", cookie=ck)
        self.assertEqual(code, 404)
        self.assertNotIn(b"import", raw)
        code, d = self.js("GET", "/api/dashboard", cookie=ck)
        self.assertEqual(code, 200)
        self.assertTrue(d["ok"])
        self.assertEqual(self.js("GET", "/api/health", cookie=ck)[1]["viewer"], "tester")

    def test_lan_writes_are_capture_only(self):
        ck = self.cookie_for()
        before = chips(STORE_DIR)
        view_before = sha(STORE_DIR / "view.yaml")
        for method, path, body in (("POST", "/api/view", {"bin": BIN_A}),
                                   ("POST", "/api/done", {"bin": BIN_A, "card": CARD_NEXT}),
                                   ("POST", "/api/bins", {"name": "FAKE"}),
                                   ("POST", "/api/steps", {"bin": BIN_A, "card": CARD_NEXT, "text": "x"}),
                                   ("POST", f"/api/cards/{CARD_NEXT}/finish", {"bin": BIN_A}),
                                   ("POST", "/api/steps/11111111/check", {"bin": BIN_A, "card": CARD_NEXT}),
                                   ("PUT", f"/api/cards/{CARD_NEXT}?b={BIN_A}", {"title": "FAKE stale"}),
                                   ("DELETE", f"/api/cards/{CARD_NEXT}?b={BIN_A}", None)):
            code, d = self.js(method, path, body, cookie=ck)
            self.assertEqual(code, 403, method + " " + path)
        self.assertEqual(chips(STORE_DIR), before)
        self.assertEqual(sha(STORE_DIR / "view.yaml"), view_before)

    def test_capture_from_the_phone(self):
        ck = self.cookie_for()
        before = chips(STORE_DIR)
        code, d = self.js("POST", "/api/capture", {"title": "FAKE: No Bin"}, cookie=ck)
        self.assertEqual(code, 400)
        self.assertEqual(chips(STORE_DIR), before)
        rev0 = self.js("GET", "/api/changes?since=0", cookie=ck)[1]["rev"]
        code, d = self.js("POST", "/api/capture?focus=1", {
            "bin": BIN_A, "title": "FAKE: From The Phone", "capture": "I thought of this on the bus.",
            "outcome": "", "steps": ["Consider a", "Consider b"], "by": "someone-else", "source": "phone", "focus": True,
        }, cookie=ck)
        self.assertEqual(code, 200, d)
        card = d["card"]
        self.assertEqual(card["added_by"], "tester")  # the cookie's name, not the body's
        self.assertEqual(card["source"], "phone")
        self.assertEqual(card["lane"], "going")
        self.assertEqual([s["text"] for s in card["steps"]], ["Consider a", "Consider b"])
        after = chips(STORE_DIR)
        changed = sorted(k for k in after if before.get(k) != after[k])
        new_chip = [k for k in changed if k.endswith(".chip")]
        self.assertEqual(len(new_chip), 1, changed)
        self.assertIn("from-the-phone", new_chip[0])
        self.assertEqual(sorted(k for k in changed if not k.endswith(".chip")),
                         [str(Path(f"fake-bin-a-{BIN_A}.rosebin") / "bin.yaml")])
        # the hand-made chip and the two-next chip were not rewritten
        for k, v in before.items():
            if k.endswith(".chip"):
                self.assertEqual(after[k], v, k)
        # focus on the desk did not move; the rev did
        view = (STORE_DIR / "view.yaml").read_text(encoding="utf-8")
        self.assertIn(BIN_B, view)
        self.assertIn("by: desk", view)
        rev1 = self.js("GET", "/api/changes?since=0", cookie=ck)[1]["rev"]
        self.assertGreater(rev1, rev0)


class Loopback(Base):
    lan = False

    def test_loopback_always_passes(self):
        self.assertEqual(self.raw("GET", "/api/dashboard")[0], 200)
        code, _, raw = self.raw("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn(b"app.js", raw)  # the desk page still opens on this PC
        self.assertEqual(self.raw("GET", "/pocket/")[0], 200)
        self.assertEqual(self.raw("GET", "/pocket")[0], 303)

    def test_reads_never_write(self):
        before = tree(STORE_DIR)
        for path in ("/api/bins", "/api/dashboard", f"/api/dashboard?b={BIN_A}", "/api/next", "/api/review",
                     "/api/view", "/api/changes?since=0", "/api/find?q=fake", f"/api/card?b={BIN_A}&c={CARD_NEXT}",
                     f"/api/cards/{CARD_TWO}?b={BIN_A}", "/api/health", "/pocket/"):
            self.assertEqual(self.raw("GET", path)[0], 200, path)
        server.list_bins()
        server.api_dashboard()
        self.assertEqual(tree(STORE_DIR), before)

    def test_hand_made_ids_are_stable(self):
        a = server.list_bins()["bins"]
        b = server.list_bins()["bins"]
        ids = lambda bins: [(c["id"], [s["id"] for s in c["steps"]]) for x in bins for c in x["cards"]]
        self.assertEqual(ids(a), ids(b))
        hand = [c for x in a for c in x["cards"] if c["title"] == "FAKE: Hand Made"][0]
        self.assertRegex(hand["id"], r"^[0-9a-f]{8}$")
        self.assertEqual(len({s["id"] for s in hand["steps"]}), 2)
        # and it can be opened by that id without writing anything
        before = tree(STORE_DIR)
        code, d = self.js("GET", f"/api/card?b={BIN_A}&c={hand['id']}")
        self.assertEqual(code, 200)
        self.assertEqual(tree(STORE_DIR), before)

    def test_dashboard_shape_for_the_page(self):
        code, d = self.js("GET", "/api/dashboard")
        self.assertEqual(code, 200)
        for k in ("ok", "today", "overdue", "due_today", "this_week", "follow_ups", "bins"):
            self.assertIn(k, d)
        self.assertEqual([x["title"] for x in d["overdue"]], ["FAKE: Next Card"])
        names = [b["name"] for b in d["bins"]]
        self.assertEqual(names, ["FAKE BIN A", "FAKE BIN B"])
        a = d["bins"][0]
        for k in ("id", "name", "closed", "counts", "next"):
            self.assertIn(k, a)
        for k in ("going", "doing", "done", "next"):
            self.assertIn(k, a["counts"])
        it = [x for x in a["next"] if x["card"] == CARD_NEXT][0]
        for k in ("bin", "card", "title", "step", "text"):
            self.assertIn(k, it)
        self.assertEqual(it["text"], "Consider the fake next step")
        code, c = self.js("GET", f"/api/card?b={it['bin']}&c={it['card']}")
        self.assertEqual(code, 200)
        self.assertEqual([s for s in c["card"]["steps"] if s["next"]][0]["text"], "Consider the fake next step")


class SharedView(Base):
    """Two copies (desk and LAN) share view.yaml: neither clobbers the other's focus or rev."""
    lan = False

    def other_copy_capture(self, title: str) -> None:
        env = dict(os.environ, GTD_STORE=str(STORE_DIR))
        out = subprocess.run([sys.executable, str(HERE / "gtd.py"), "capture", "--title", title, "--bin", "FAKE BIN A",
                              "--by", "tester", "--source", "phone", "--no-focus"],
                             capture_output=True, text=True, env=env, cwd=str(HERE), timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr + out.stdout)

    def test_view_not_clobbered_and_changes_see_the_other_copy(self):
        code, v = self.js("POST", "/api/view", {"bin": BIN_A, "by": "desk"})
        self.assertEqual(code, 200)
        rev_desk = v["rev"]
        self.other_copy_capture("FAKE: Other Copy")
        disk = server.read_view_file()
        self.assertEqual((disk["bin"], disk["by"]), (BIN_A, "desk"))   # the phone did not move the desk
        self.assertGreater(disk["rev"], rev_desk)
        code, ch = self.js("GET", f"/api/changes?since={rev_desk}")
        self.assertEqual(ch["rev"], disk["rev"])
        self.assertTrue(ch["reload"])                  # this copy did not make that rev, so it reloads
        self.assertEqual(ch["focus"]["bin"], BIN_A)
        # the desk's next write bumps past the other copy's rev and keeps its own focus
        code, v2 = self.js("POST", "/api/view", {"bin": BIN_B, "by": "desk"})
        self.assertGreater(v2["rev"], disk["rev"])
        self.assertEqual(server.read_view_file()["bin"], BIN_B)
        # own changes still come back as deltas
        code, ch2 = self.js("GET", f"/api/changes?since={disk['rev']}")
        self.assertFalse(ch2["reload"])

    def test_desk_focus_write_does_not_lower_rev(self):
        (STORE_DIR / "view.yaml").write_bytes(f"rev: 90\nbin: '{BIN_B}'\ncard: ''\nby: lan\n".encode())
        server._view["rev"] = 3
        server.persist_view()
        self.assertEqual(server.read_view_file()["rev"], 90)


class PocketFiles(unittest.TestCase):
    def test_files_and_manifest(self):
        for name in server.POCKET_FILES:
            self.assertTrue((server.POCKET_DIR / name).is_file(), name)
        man = json.loads((server.POCKET_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual((man["name"], man["start_url"], man["scope"], man["display"], man["orientation"]),
                         ("Pocket GTD", "/pocket/", "/pocket/", "standalone", "portrait"))
        sizes = {i["sizes"] for i in man["icons"]}
        self.assertEqual(sizes, {"192x192", "512x512"})
        for name, size in (("icon-192.png", 192), ("icon-512.png", 512), ("apple-touch-icon.png", 180)):
            raw = (server.POCKET_DIR / name).read_bytes()
            self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual(int.from_bytes(raw[16:20], "big"), size, name)

    def test_page_rules(self):
        js = (server.POCKET_DIR / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("(?<", js)            # no lookbehind (older iOS)
        self.assertNotIn("innerHTML", js)       # user text only through textContent
        self.assertNotIn("location.reload", js)  # in-page refresh only
        self.assertIn('focus: false', js)
        self.assertIn('source: "phone"', js)
        self.assertIn("/api/capture", js)
        self.assertIn("gtdp.bin", js)
        html = (server.POCKET_DIR / "index.html").read_text(encoding="utf-8")
        self.assertIn("Pocket</span> <span class=\"pk-brand-name\">planBIN", html)
        self.assertIn("<symbol id=\"i-card\"", html)
        css = (server.POCKET_DIR / "app.css").read_text(encoding="utf-8")
        self.assertIn("var(--dex-role-app, #0e1016)", css)
        for bad in ("#e24b4b", "#e07a7a", "--dex-role-hover", "--dex-role-select", "--dex-accent"):
            self.assertNotIn(bad, css.lower())
        for name in ("index.html", "app.js", "app.css", "manifest.webmanifest", "favicon.svg"):
            raw = (server.POCKET_DIR / name).read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), name)
            self.assertTrue(raw.endswith(b"\n"), name)


def tearDownModule() -> None:
    shutil.rmtree(SCRATCH, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
