#!/usr/bin/env python3
"""GTD standalone launcher: starts the server and opens it in the browser.

    python run-standalone.py            # start and open http://127.0.0.1:43183/
    python run-standalone.py --no-open  # start without opening a browser

Set GTD_PORT to use a different port. Press Ctrl+C, or send SIGTERM, to stop.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SERVER = ROOT / "prod" / "gtd_sys" / "server.py"
PORT = os.environ.get("GTD_PORT", "43183")
URL = f"http://127.0.0.1:{PORT}/"
HEALTH = f"http://127.0.0.1:{PORT}/api/health"

# Set by the signal handler only. The handler never waits on the child; the
# main loop notices the flag, stops the child, and reaps it.
STOP = threading.Event()


def healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH, timeout=1.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def stop(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def main() -> int:
    if not SERVER.is_file():
        print(f"server missing: {SERVER}", file=sys.stderr)
        return 1
    open_browser = "--no-open" not in sys.argv[1:]
    if healthy():
        print(f"GTD is already running at {URL}")
        if open_browser:
            webbrowser.open(URL)
        return 0
    proc = subprocess.Popen([sys.executable, str(SERVER)], cwd=str(SERVER.parent))

    def on_term(signum, frame) -> None:  # noqa: ARG001
        STOP.set()

    signal.signal(signal.SIGTERM, on_term)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, on_term)

    print(f"GTD on {URL} (loopback only). Press Ctrl+C to stop.", flush=True)
    if open_browser:
        def opener() -> None:
            for _ in range(100):
                if healthy():
                    webbrowser.open(URL)
                    return
                if proc.poll() is not None or STOP.is_set():
                    return
                time.sleep(0.2)
        threading.Thread(target=opener, daemon=True).start()
    try:
        while True:
            code = proc.poll()
            if code is not None:
                return 0 if STOP.is_set() else code
            if STOP.is_set():
                stop(proc)
                print("bye", flush=True)
                return 0
            time.sleep(0.1)
    except KeyboardInterrupt:
        stop(proc)
        print("\nbye", flush=True)
        return 0
    finally:
        stop(proc)


if __name__ == "__main__":
    raise SystemExit(main())
