"""Bin profiles (bb.gtd): each bin's color, lane and picture, kept in one overlay file.

store/bin-profiles.yaml sits beside the bins and never touches a bin.yaml, gtd.yaml or a chip.
The app reads the overlay first and falls back to bin.yaml (only color lives in both).
Pictures are plain PNG/JPG files in store/bin-images/. Set one from the bin's sidebar on the desk,
or drop a file there and write its name on the bin's `image:` line.

  schema: bb.gtd.bin-profiles.v1
  bins:
    '678aa57d':
      name: BETA BOX          # for reading only; the app uses the id
      color: '#4f86e8'
      lane: beta
      image: ''               # e.g. bin-images/678aa57d.png
      about: ''               # optional short description for the sidebar
      caption: ''             # bin caption 20261210: one-line subtitle under the bin name (only written once set)
"""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

from chipstore import _Q, dump, parse_yaml, read_file, to_color, write_atomic

SCHEMA = "bb.gtd.bin-profiles.v1"
LANES = ("mypi", "fugue", "beta", "publishing", "life")
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
UPLOAD_TYPES = {"image/png": ".png", "image/jpeg": ".jpg"}
MAX_IMAGE = 8 * 1024 * 1024
ID_RE = re.compile(r"^[0-9a-f]{8}$")
WORD_RE = re.compile(r"[A-Za-z0-9]+")


def initials(name: str) -> str:
    words = WORD_RE.findall(str(name or ""))
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def to_lane(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text in LANES else ""


def sniff_image(data: bytes) -> str:
    """The file type the bytes really are, or "" when they are not PNG or JPG."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    return ""


class Profiles:
    def __init__(self, store: Path) -> None:
        self.store = store
        self.path = store / "bin-profiles.yaml"
        self.images = store / "bin-images"
        self._lock = threading.RLock()
        self._sig: tuple[int, int] | None = None
        self._bins: dict[str, dict[str, Any]] = {}
        self._eol = "\n"

    # ---- read ----
    def _load(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            try:
                st = self.path.stat()
                sig = (st.st_mtime_ns, st.st_size)
            except OSError:
                self._sig, self._bins = None, {}
                return self._bins
            if sig == self._sig:
                return self._bins
            try:
                text, _sig, eol = read_file(self.path)
                data = parse_yaml(text)
            except Exception:
                data = {}
                eol = "\n"
            raw = data.get("bins") if isinstance(data, dict) else None
            out: dict[str, dict[str, Any]] = {}
            if isinstance(raw, dict):
                for key, val in raw.items():
                    bid = str(key or "").strip().lower()
                    if not ID_RE.fullmatch(bid) or not isinstance(val, dict):
                        continue
                    out[bid] = {
                        "name": str(val.get("name") or ""),
                        "color": to_color(val.get("color")),
                        "lane": to_lane(val.get("lane")),
                        "image": str(val.get("image") or "").strip(),
                        "about": str(val.get("about") or "").strip(),
                        "caption": str(val.get("caption") or "").strip(),
                    }
            self._sig, self._bins, self._eol = sig, out, eol or "\n"
            return out

    def get(self, bid: str) -> dict[str, Any]:
        return dict(self._load().get(str(bid or ""), {}))

    def image_file(self, bid: str) -> Path | None:
        """The bin's picture on disk, only ever inside store/bin-images/."""
        rel = self.get(bid).get("image") or ""
        if not rel:
            return None
        root = self.images.resolve()
        try:
            target = (self.store / rel).resolve()
            target.relative_to(root)
        except (OSError, ValueError):
            return None
        if target.suffix.lower() not in IMAGE_TYPES or not target.is_file():
            return None
        return target

    def decorate(self, out: dict[str, Any]) -> dict[str, Any]:
        """Add the profile to a bin the API hands out. The bin row itself is never changed."""
        bid = str(out.get("id") or "")
        prof = self.get(bid)
        own = to_color(out.get("color"))
        out["bin_color"] = own
        out["color"] = prof.get("color") or own
        out["lane"] = prof.get("lane") or ""
        out["about"] = prof.get("about") or ""
        out["caption"] = prof.get("caption") or ""
        out["initials"] = initials(out.get("name") or "")
        img = self.image_file(bid)
        if img is not None:
            try:
                v = int(img.stat().st_mtime)
            except OSError:
                v = 0
            out["image"] = f"/api/bin-image/{bid}?v={v}"
        else:
            out["image"] = ""
        return out

    # ---- write ----
    def _save(self, bins: dict[str, dict[str, Any]]) -> None:
        doc_bins: dict[str, Any] = {}
        for bid in sorted(bins):
            p = bins[bid]
            doc_bins[_Q(bid)] = {
                "name": p.get("name") or "",
                "color": _Q(p.get("color") or ""),
                "lane": p.get("lane") or "",
                "image": p.get("image") or "",
                "about": p.get("about") or "",
            }
            if p.get("caption"):
                doc_bins[_Q(bid)]["caption"] = p.get("caption")
        text = dump({"schema": SCHEMA, "bins": doc_bins})
        self.store.mkdir(parents=True, exist_ok=True)
        write_atomic(self.path, text, self._eol)
        self._sig = None

    def update(self, bid: str, name: str, **fields: Any) -> dict[str, Any]:
        with self._lock:
            bins = {k: dict(v) for k, v in self._load().items()}
            cur = bins.get(bid) or {"name": "", "color": "", "lane": "", "image": "", "about": "", "caption": ""}
            cur["name"] = str(name or cur.get("name") or "")
            if "color" in fields:
                cur["color"] = to_color(fields["color"])
            if "lane" in fields:
                cur["lane"] = to_lane(fields["lane"])
            if "image" in fields:
                cur["image"] = str(fields["image"] or "")
            if "about" in fields:
                cur["about"] = " ".join(str(fields["about"] or "").split())[:280]
            if "caption" in fields:
                cur["caption"] = " ".join(str(fields["caption"] or "").split())[:160]
            bins[bid] = cur
            self._save(bins)
            return dict(cur)

    def save_image(self, bid: str, name: str, data: bytes) -> str:
        """Write the picture as bin-images/<id>.png|.jpg and point the profile at it."""
        ext = sniff_image(data)
        if not ext:
            raise ValueError("pick a PNG or JPG picture")
        with self._lock:
            self.images.mkdir(parents=True, exist_ok=True)
            target = self.images / f"{bid}{ext}"
            tmp = target.with_name(target.name + ".part")
            tmp.write_bytes(data)
            tmp.replace(target)
            rel = f"bin-images/{target.name}"
            self.update(bid, name, image=rel)
            return rel
