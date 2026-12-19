"""Shared GTD verb helpers: fuzzy find, resolve, tags, spoken notes."""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

STOP = frozenset({
    "and", "the", "a", "an", "of", "to", "for", "in", "on", "or",
    "at", "by", "with", "from", "into", "as", "is", "it",
})
TAG_RE = re.compile(r"^[@a-z0-9][a-z0-9:._/-]{0,47}$")
WORD_RE = re.compile(r"[^a-z0-9]+")
STALE_AFTER = 14 * 86400
PRIORITY_RANK = {"high": 0, "low": 2}


def norm_priority(value: Any) -> str:
    text = " ".join(str(value or "").strip().casefold().split())
    if text in ("high", "low"):
        return text
    return ""


def priority_rank(item: Any) -> int:
    if isinstance(item, dict):
        return PRIORITY_RANK.get(norm_priority(item.get("priority")), 1)
    return PRIORITY_RANK.get(norm_priority(item), 1)


def note_priority(title: str, level: str) -> str:
    name = title or "that card"
    if not level:
        return f"Cleared the priority on {name}."
    return f"Set {name} to {level} priority."


def today() -> str:
    return dt.date.today().isoformat()


def to_date(value: Any) -> str:
    if isinstance(value, dt.datetime):
        if value.tzinfo is not None:
            value = value.astimezone()
        value = value.date()
    if isinstance(value, dt.date):
        return value.isoformat()
    text = " ".join(str(value or "").strip().split())
    if not text:
        return ""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", text)
    if not m:
        return ""
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    except ValueError:
        return ""


def week_end(day: str) -> str:
    """Sunday of the calendar week that contains YYYY-MM-DD (Monday start)."""
    d = dt.date.fromisoformat(day)
    return (d + dt.timedelta(days=(6 - d.weekday()))).isoformat()


def is_deferred(card: dict[str, Any] | None, today_s: str = "") -> bool:
    if not card:
        return False
    until = to_date(card.get("defer_until"))
    if not until:
        return False
    return until > (today_s or today())


def date_bucket(day: str, today_s: str) -> str:
    """overdue, today, week, later, or empty."""
    day = to_date(day)
    if not day:
        return ""
    if day < today_s:
        return "overdue"
    if day == today_s:
        return "today"
    if day <= week_end(today_s):
        return "week"
    return "later"


def note_due(title: str, day: str) -> str:
    name = title or "that card"
    if not day:
        return f"Cleared the due date on {name}."
    return f"Set {name} due {day}."


def note_follow_up(title: str, day: str) -> str:
    name = title or "that card"
    if not day:
        return f"Cleared the follow-up date on {name}."
    return f"Set {name} to follow up {day}."


def note_defer(title: str, day: str) -> str:
    name = title or "that card"
    if not day:
        return f"Cleared the defer date on {name}. It's back in Next if it has a next step."
    return f"Deferred {name} until {day}. It stays hidden from Next until then."



def tokens(text: Any) -> list[str]:
    s = " ".join(str(text or "").casefold().split())
    s = WORD_RE.sub(" ", s)
    return [t for t in s.split() if t and t not in STOP]


def token_fit(query: str, word: str) -> float:
    if not query or not word:
        return 0.0
    if query == word:
        return 1.0
    if word.startswith(query) or query.startswith(word):
        shorter = min(len(query), len(word))
        longer = max(len(query), len(word))
        return 0.82 * (shorter / longer)
    return 0.0


def score_text(query: str, text: Any) -> float:
    qt = tokens(query)
    tt = tokens(text)
    if not qt:
        return 0.0
    if qt == tt:
        return 100.0
    # contiguous query run inside the title tokens
    if len(qt) > 1:
        joined_q = " ".join(qt)
        joined_t = " ".join(tt)
        if joined_q == joined_t:
            return 100.0
        if joined_q in joined_t:
            return 90.0 + 5.0 * len(qt) / max(len(tt), 1)
    used: set[int] = set()
    total = 0.0
    hits = 0
    for q in qt:
        best = 0.0
        best_i = -1
        for i, w in enumerate(tt):
            if i in used:
                continue
            s = token_fit(q, w)
            if s > best:
                best, best_i = s, i
        if best_i >= 0 and best > 0:
            used.add(best_i)
            hits += 1
        total += best
    if hits == 0:
        return 0.0
    coverage = total / len(qt)
    density = total / max(len(tt), 1)
    score = coverage * 70.0 + density * 20.0 + hits
    if hits == len(qt):
        score += 8.0
    return score


def norm_tag(value: Any) -> str:
    text = " ".join(str(value or "").strip().casefold().split())
    text = text.replace(" ", "")
    if text.startswith("from:") or text.startswith("kind:") or text.startswith("energy:") or text.startswith("time:"):
        pass
    elif text.startswith("@"):
        text = "@" + re.sub(r"[^a-z0-9._-]", "", text[1:])
    else:
        text = text.strip()
    if not TAG_RE.fullmatch(text):
        return ""
    return text


def norm_tags(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = re.split(r"[,;\s]+", raw)
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        tag = norm_tag(item)
        if tag and tag not in out:
            out.append(tag)
    return out


def one_line(text: Any, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def who_label(added_by: Any) -> str:
    name = one_line(added_by, 48)
    if not name:
        return ""
    if name.lower() in {"dex", "gtd-bot", "me"}:
        return name[:1].upper() + name[1:]
    return name


def provenance_line(card: dict[str, Any]) -> str:
    who = who_label(card.get("added_by"))
    behalf = who_label(card.get("added_for"))
    source = one_line(card.get("source"), 48)
    parts: list[str] = []
    if who:
        parts.append(f"added by {who}")
    elif behalf or source:
        parts.append("added")
    if behalf:
        parts.append(f"for {behalf}")
    if source:
        parts.append(f"via {source}")
    return " ".join(parts)


def note_captured(title: str, bin_name: str) -> str:
    return f"Captured '{title}' into {bin_name}."


def note_checked(step_text: str, title: str, lane: str) -> str:
    if lane == "done":
        return f"Checked off '{step_text}' on {title}. Finished {title}. It's in Got It Done."
    if lane == "going":
        return f"Checked off '{step_text}' on {title}. It's back in Going To Do."
    return f"Checked off '{step_text}' on {title}."


def note_next(step_text: str, title: str) -> str:
    return f"That's the next step on {title}. It's in Get Things Done."


def note_finished(title: str) -> str:
    return f"Finished {title}. It's in Got It Done."


def note_reopened(title: str) -> str:
    return f"Reopened {title}. It's in Going To Do."


def note_moved(title: str, bin_name: str) -> str:
    return f"Moved '{title}' to {bin_name}."


def note_closed(bin_name: str) -> str:
    return f"Closed the {bin_name} bin."


def note_reopened_bin(bin_name: str) -> str:
    return f"Reopened the {bin_name} bin."


def note_archived(bin_name: str) -> str:
    return f"Archived the {bin_name} bin."


def note_renamed(bin_name: str) -> str:
    return f"Renamed the bin to {bin_name}."


def note_card_renamed(old: str, new: str) -> str:
    was = old or "that card"
    now = new or "that card"
    return f"Renamed '{was}' to '{now}'."


def note_bin_added(bin_name: str) -> str:
    return f"Added a bin called {bin_name}."


def note_tagged(title: str, tags: list[str], removed: bool = False) -> str:
    joined = ", ".join(tags)
    if removed:
        return f"Removed {joined} from {title}."
    return f"Tagged {title} {joined}."


def note_step_added(text: str, title: str) -> str:
    return f"Extracted '{text}' on {title}."


def note_step_removed(text: str, title: str) -> str:
    return f"Removed '{text}' from {title}."


def note_done_exception(title: str) -> str:
    name = title or "that card"
    return f"Nothing is marked next on {name}. Want me to finish the card, or pick a next step?"


def ranked_hits(query: str, rows: list[dict[str, Any]], bin_id: str = "") -> list[dict[str, Any]]:
    """Score bin names and card titles. Returns the best first."""
    hits: list[dict[str, Any]] = []
    for row in rows:
        if bin_id and row.get("id") != bin_id:
            continue
        bname = row.get("name") or ""
        bid = row.get("id") or ""
        bs = score_text(query, bname)
        if bs > 0:
            hits.append({
                "kind": "bin",
                "bin": bid,
                "bin_name": bname,
                "card": "",
                "title": bname,
                "score": round(bs, 3),
                "closed": bool(row.get("closed") or row.get("archived")),
            })
        for card in row.get("cards") or []:
            title = card.get("title") or ""
            cs = score_text(query, title)
            if cs > 0:
                hits.append({
                    "kind": "card",
                    "bin": bid,
                    "bin_name": bname,
                    "card": card.get("id") or "",
                    "title": title,
                    "score": round(cs, 3),
                    "closed": bool(row.get("closed") or row.get("archived")),
                })
    hits.sort(key=lambda h: (-h["score"], h["kind"] != "card", h["title"]))
    return hits


def find_hits(query: str, rows: list[dict[str, Any]], bin_id: str = "", limit: int = 8) -> dict[str, Any]:
    hits = ranked_hits(query, rows, bin_id)
    best = hits[0] if hits else None
    runners = hits[1:limit]
    return {"ok": True, "query": query, "match": best, "runners": runners}


def resolve_named(token: str, rows: list[dict[str, Any]], kind: str,
                  bin_id: str = "") -> dict[str, Any]:
    """kind is 'bin' or 'card'. Returns {ok, bin, card?, error?, runners?}."""
    raw = one_line(token, 120)
    if not raw:
        return {"ok": False, "error": f"give a {kind}"}
    # id
    ident = raw.strip().lower()
    if re.fullmatch(r"[0-9a-f]{8}", ident):
        if kind == "bin":
            row = next((r for r in rows if r.get("id") == ident), None)
            if row:
                return {"ok": True, "bin": row}
            return {"ok": False, "error": "no such bin"}
        for row in rows:
            if bin_id and row.get("id") != bin_id:
                continue
            card = next((c for c in (row.get("cards") or []) if c.get("id") == ident), None)
            if card:
                return {"ok": True, "bin": row, "card": card}
        return {"ok": False, "error": "no such card"}
    # exact name / title
    if kind == "bin":
        exact = [r for r in rows if (r.get("name") or "").casefold() == raw.casefold()]
        if len(exact) == 1:
            return {"ok": True, "bin": exact[0]}
        if len(exact) > 1:
            return {"ok": False, "error": "that bin name is used more than once",
                    "runners": [{"kind": "bin", "bin": r["id"], "title": r["name"], "bin_name": r["name"]} for r in exact]}
    else:
        exact = []
        for row in rows:
            if bin_id and row.get("id") != bin_id:
                continue
            for card in row.get("cards") or []:
                if (card.get("title") or "").casefold() == raw.casefold():
                    exact.append((row, card))
        if len(exact) == 1:
            return {"ok": True, "bin": exact[0][0], "card": exact[0][1]}
        if len(exact) > 1:
            return {"ok": False, "error": "that card title is used more than once",
                    "runners": [{"kind": "card", "bin": r["id"], "bin_name": r["name"],
                                 "card": c["id"], "title": c["title"]} for r, c in exact]}
    # loose
    hits = [h for h in ranked_hits(raw, rows, bin_id) if h["kind"] == kind]
    if not hits:
        return {"ok": False, "error": f"no such {kind}"}
    best = hits[0]
    second = hits[1]["score"] if len(hits) > 1 else 0.0
    if best["score"] < 20 or (second > 0 and best["score"] - second < 6 and second >= 20):
        return {"ok": False, "error": f"not sure which {kind} you mean", "runners": hits[:5]}
    if kind == "bin":
        row = next((r for r in rows if r.get("id") == best["bin"]), None)
        if not row:
            return {"ok": False, "error": "no such bin"}
        return {"ok": True, "bin": row, "runners": hits[1:5]}
    row = next((r for r in rows if r.get("id") == best["bin"]), None)
    card = None
    if row:
        card = next((c for c in (row.get("cards") or []) if c.get("id") == best["card"]), None)
    if not row or not card:
        return {"ok": False, "error": "no such card"}
    return {"ok": True, "bin": row, "card": card, "runners": hits[1:5]}


def next_actions(rows: list[dict[str, Any]], bin_id: str = "", today_s: str = "") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    today_s = to_date(today_s) or today()
    for row in rows:
        if bin_id and row.get("id") != bin_id:
            continue
        for card in row.get("cards") or []:
            if card.get("finished"):
                continue
            if is_deferred(card, today_s):
                continue
            nxt = next((s for s in (card.get("steps") or []) if s.get("next") and not s.get("done")), None)
            if not nxt:
                continue
            item = _action_item(row, card, nxt)
            out.append(item)
    out.sort(key=lambda it: (priority_rank(it), it.get("bin_name") or "", it.get("title") or ""))
    return out


def _action_item(row: dict[str, Any], card: dict[str, Any], nxt: dict[str, Any] | None = None) -> dict[str, Any]:
    item = {
        "bin": row.get("id") or "",
        "bin_name": row.get("name") or "",
        "card": card.get("id") or "",
        "title": card.get("title") or "",
        "closed": bool(row.get("closed") or row.get("archived")),
    }
    if nxt:
        item["step"] = nxt.get("id") or ""
        item["text"] = nxt.get("text") or ""
    pri = norm_priority(card.get("priority"))
    if pri:
        item["priority"] = pri
    for key in ("due", "follow_up", "defer_until"):
        day = to_date(card.get(key))
        if day:
            item[key] = day
    return item


def review_items(rows: list[dict[str, Any]], now: int, stale_after: int = STALE_AFTER) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        for card in row.get("cards") or []:
            if card.get("finished"):
                continue
            reasons: list[str] = []
            nxt = next((s for s in (card.get("steps") or []) if s.get("next") and not s.get("done")), None)
            if not nxt:
                reasons.append("no-next")
            updated = int(card.get("updated") or 0)
            if updated and now - updated >= stale_after:
                reasons.append("stale")
            if not reasons:
                continue
            item = {
                "bin": row.get("id") or "",
                "bin_name": row.get("name") or "",
                "card": card.get("id") or "",
                "title": card.get("title") or "",
                "reasons": reasons,
                "updated": updated,
                "closed": bool(row.get("closed") or row.get("archived")),
            }
            pri = norm_priority(card.get("priority"))
            if pri:
                item["priority"] = pri
            out.append(item)
    out.sort(key=lambda it: (priority_rank(it), it.get("bin_name") or "", it.get("title") or ""))
    return out


def current_next_step(card: dict[str, Any] | None) -> dict[str, Any] | None:
    if not card:
        return None
    return next((s for s in (card.get("steps") or []) if s.get("next") and not s.get("done")), None)


def dashboard(rows: list[dict[str, Any]], today_s: str = "") -> dict[str, Any]:
    """Bins with their next items, plus due and follow-up sections."""
    today_s = to_date(today_s) or today()
    overdue: list[dict[str, Any]] = []
    due_today: list[dict[str, Any]] = []
    this_week: list[dict[str, Any]] = []
    follow_ups: list[dict[str, Any]] = []
    bins_out: list[dict[str, Any]] = []

    def sort_key(it: dict[str, Any]) -> tuple:
        return (priority_rank(it), it.get("bin_name") or "", it.get("title") or "")

    for row in rows:
        closed = bool(row.get("closed") or row.get("archived"))
        nxt_items = next_actions([row], today_s=today_s)
        going = doing = done = 0
        for card in row.get("cards") or []:
            if card.get("finished") or card.get("lane") == "done":
                done += 1
            else:
                step = current_next_step(card)
                if step and not is_deferred(card, today_s):
                    doing += 1
                else:
                    going += 1
            if card.get("finished"):
                continue
            item = _action_item(row, card, current_next_step(card))
            bucket = date_bucket(item.get("due") or "", today_s)
            if not closed:
                if bucket == "overdue":
                    overdue.append(item)
                elif bucket == "today":
                    due_today.append(item)
                elif bucket == "week":
                    this_week.append(item)
            follow = to_date(item.get("follow_up"))
            if follow and follow <= today_s and not closed:
                follow_ups.append(item)
        bins_out.append({
            "id": row.get("id") or "",
            "name": row.get("name") or "",
            "color": row.get("color") or "",
            "closed": closed,
            "archived": bool(row.get("archived")),
            "counts": {"going": going, "doing": doing, "done": done, "next": len(nxt_items)},
            "next": nxt_items,
        })
    overdue.sort(key=lambda it: (it.get("due") or "",) + sort_key(it))
    due_today.sort(key=sort_key)
    this_week.sort(key=lambda it: (it.get("due") or "",) + sort_key(it))
    follow_ups.sort(key=lambda it: (it.get("follow_up") or "",) + sort_key(it))
    return {
        "ok": True,
        "today": today_s,
        "week_end": week_end(today_s),
        "overdue": overdue,
        "due_today": due_today,
        "this_week": this_week,
        "follow_ups": follow_ups,
        "bins": bins_out,
    }

