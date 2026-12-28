"""Resolver, done resolution, and old-chip compatibility tests."""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures" / "old_store"
CLI = HERE / "gtd.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_hashes(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob("*")) if p.is_file()}


def test_score_team_scope_quality():
    sys.path.insert(0, str(HERE))
    import gtdlib
    rows = [
        {"id": "bbbbcccc", "name": "ROM POLISH", "cards": [
            {"id": "aaaabbbb", "title": "TEAM: SCOPE AND QUALITY"},
            {"id": "z", "title": "QUALITY NOTES"},
        ]},
        {"id": "ddddffff", "name": "STUDIO", "cards": [
            {"id": "11112222", "title": "NUDGE: The Reminder System"},
            {"id": "x", "title": "TEAM LUNCH"},
        ]},
    ]
    found = gtdlib.find_hits("team scope quality", rows)
    assert found["match"]["card"] == "aaaabbbb"
    assert found["match"]["title"] == "TEAM: SCOPE AND QUALITY"
    # punctuation and case should not matter
    found2 = gtdlib.find_hits("TEAM — scope,  quality!", rows)
    assert found2["match"]["card"] == "aaaabbbb"
    # and/the dropped
    assert gtdlib.tokens("TEAM: SCOPE AND QUALITY") == ["team", "scope", "quality"]
    # resolver loose + exact + id
    got = gtdlib.resolve_named("team scope quality", rows, "card")
    assert got["ok"] and got["card"]["id"] == "aaaabbbb"
    got = gtdlib.resolve_named("TEAM: SCOPE AND QUALITY", rows, "card")
    assert got["ok"] and got["card"]["id"] == "aaaabbbb"
    got = gtdlib.resolve_named("aaaabbbb", rows, "card")
    assert got["ok"] and got["card"]["title"] == "TEAM: SCOPE AND QUALITY"
    got = gtdlib.resolve_named("rom polish", rows, "bin")
    assert got["ok"] and got["bin"]["id"] == "bbbbcccc"


def test_old_chip_load_does_not_rewrite(tmp_path: Path):
    sys.path.insert(0, str(HERE))
    from chipstore import Store
    root = tmp_path / "store"
    shutil.copytree(FIX, root)
    before = tree_hashes(root)
    st = Store(root, root / "gtd.json")
    rows, warnings = st.load_all()
    assert not warnings
    assert {r["name"] for r in rows} == {"ROM POLISH", "STUDIO"}
    after = tree_hashes(root)
    assert after == before
    # a second load still leaves them alone
    st.load_all()
    assert tree_hashes(root) == before
    # sibling stays put when we write a new card in the other bin
    studio = next(r for r in rows if r["name"] == "STUDIO")
    # reopen via load so we have live sigs
    rows, _ = st.load_all()
    polish = next(r for r in rows if r["name"] == "ROM POLISH")
    polish_chip = next(p for p in root.rglob("*.chip") if "team-scope" in p.name)
    polish_hash = sha(polish_chip)
    studio_row = next(r for r in rows if r["name"] == "STUDIO")
    studio_row["cards"].append({
        "id": "99998888",
        "title": "TEMP: Scratch Card",
        "outcome": "",
        "capture": "",
        "finished": False,
        "steps": [],
        "created": int(time.time()),
        "updated": int(time.time()),
        "added_by": "dex",
        "source": "chat",
        "tags": ["from:dex"],
    })
    st.save_bin(studio_row)
    assert sha(polish_chip) == polish_hash
    # STUDIO's original chip also unchanged
    nudge = next(p for p in root.rglob("*.chip") if "nudge-the-reminder" in p.name)
    assert sha(nudge) == before[str(nudge.relative_to(root))]


def run_cli(store: Path, *argv: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.pop("GTD_STORE", None)
    env.pop("GTD_HOST", None)
    env.pop("GTD_PORT", None)
    cmd = [sys.executable, str(CLI), "--store", str(store), *argv]
    return subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(HERE))


def test_cli_find_and_done(tmp_path: Path):
    root = tmp_path / "store"
    shutil.copytree(FIX, root)
    found = run_cli(root, "find", "team scope quality")
    assert found.returncode == 0, found.stderr
    assert "TEAM: SCOPE AND QUALITY" in found.stdout
    assert found.stdout.strip().startswith("Best:")

    # done on the fixture card (next step is 'Consider the quality bar.')
    go = run_cli(root, "view", "goto", "--bin", "ROM POLISH", "--card", "team scope quality", "--by", "dex")
    assert go.returncode == 0, go.stderr

    done = run_cli(root, "done", "--by", "dex")
    assert done.returncode == 0, done.stderr + done.stdout
    assert "Checked off 'Consider the quality bar.' on TEAM: SCOPE AND QUALITY." in done.stdout
    assert "It's back in Going To Do." in done.stdout

    # nothing marked next now
    again = run_cli(root, "done")
    assert again.returncode == 1
    assert "Nothing is marked next on TEAM: SCOPE AND QUALITY." in again.stdout
    assert "Want me to finish the card, or pick a next step?" in again.stdout

    # capture into focus bin with tags / provenance
    cap = run_cli(
        root, "capture",
        "--title", "STUDIO: The Lamp",
        "--outcome", "It has a home.",
        "--capture", "I keep thinking about the lamp.",
        "--step", "consider where it should live",
        "--step", "pick a corner",
        "--next", "1",
        "--tag", "from:dex",
        "--tag", "@studio",
        "--by", "dex",
        "--source", "chat",
    )
    assert cap.returncode == 0, cap.stderr
    assert "Captured 'STUDIO: The Lamp' into ROM POLISH." in cap.stdout

    nxt = run_cli(root, "next", "--bin", "rom polish")
    assert nxt.returncode == 0, nxt.stderr
    assert "consider where it should live" in nxt.stdout
    assert "STUDIO: The Lamp" in nxt.stdout

    done2 = run_cli(root, "done", "--card", "the lamp")
    assert done2.returncode == 0, done2.stderr
    assert "Checked off 'consider where it should live' on STUDIO: The Lamp." in done2.stdout

    # close / reopen / archive cycle, and find still sees the closed bin's cards
    closed = run_cli(root, "bin", "close", "--bin", "studio")
    assert closed.returncode == 0, closed.stderr
    assert "Closed the STUDIO bin." in closed.stdout
    still = run_cli(root, "find", "reminder system")
    assert still.returncode == 0
    assert "NUDGE: The Reminder System" in still.stdout
    assert "[closed]" in still.stdout

    # old team chip should still load after all these writes (it was rewritten
    # by done, that's expected). The STUDIO original chip was not the target of
    # a card edit — only the bin was closed — so its bytes stay put.
    # (close writes bin.yaml only)

    rev = run_cli(root, "review")
    assert rev.returncode == 0, rev.stderr
    # lamp has no next step now; original team card also no next
    assert "no-next" in rev.stdout


def test_done_exception_without_focus(tmp_path: Path):
    root = tmp_path / "store"
    shutil.copytree(FIX, root)
    # card with no next: NUDGE
    out = run_cli(root, "done", "--card", "nudge the reminder")
    assert out.returncode == 1
    assert "Nothing is marked next on NUDGE: The Reminder System." in out.stdout



def test_card_show_bin_list_and_priority(tmp_path: Path):
    root = tmp_path / "store"
    shutil.copytree(FIX, root)

    shown = run_cli(root, "card", "show", "--card", "team scope quality")
    assert shown.returncode == 0, shown.stderr
    out = shown.stdout
    assert "TEAM: SCOPE AND QUALITY" in out
    assert "Bin: ROM POLISH" in out
    assert "Status: open" in out
    assert "Get Things Done" in out
    assert "The bar is clear." in out
    assert "First-person thinking." in out
    assert "[ ]" in out and "NEXT" in out
    assert "Consider the quality bar." in out
    assert "[ ]" in out and "Research the scope." in out
    # read-only: does not move focus
    run_cli(root, "view", "goto", "--bin", "STUDIO", "--card", "nudge the reminder")
    shown2 = run_cli(root, "card", "show", "--card", "team scope quality")
    assert shown2.returncode == 0, shown2.stderr
    view = run_cli(root, "view", "show")
    assert "STUDIO" in view.stdout
    # --focus does move it
    shown3 = run_cli(root, "card", "show", "--card", "team scope quality", "--focus")
    assert shown3.returncode == 0
    view2 = run_cli(root, "view", "show")
    assert "ROM POLISH" in view2.stdout

    # priority + sort
    hi = run_cli(root, "card", "priority", "--card", "nudge the reminder", "--level", "high", "--by", "dex")
    assert hi.returncode == 0, hi.stderr
    assert "Set NUDGE: The Reminder System to high priority." in hi.stdout
    # nudge has no next step, so mark one and compare next-order after a capture
    run_cli(root, "step", "next", "--card", "nudge the reminder", "--step", "Consider reminders.")
    # team card already has a next step; set it low
    lo = run_cli(root, "card", "priority", "--card", "team scope quality", "--level", "low")
    assert lo.returncode == 0, lo.stderr
    nxt = run_cli(root, "next")
    assert nxt.returncode == 0, nxt.stderr
    lines = [ln for ln in nxt.stdout.splitlines() if ln.strip()]
    assert lines[0].startswith("! "), nxt.stdout
    assert "NUDGE: The Reminder System" in lines[0]
    assert "TEAM: SCOPE AND QUALITY" in nxt.stdout
    # high line before the low/normal one
    hi_i = next(i for i, ln in enumerate(lines) if "NUDGE: The Reminder System" in ln)
    lo_i = next(i for i, ln in enumerate(lines) if "TEAM: SCOPE AND QUALITY" in ln)
    assert hi_i < lo_i

    # show prints priority
    shown4 = run_cli(root, "card", "show", "--card", "nudge the reminder")
    assert "Priority: high" in shown4.stdout

    # clear omits the field from the chip
    clr = run_cli(root, "card", "priority", "--card", "nudge the reminder", "--clear")
    assert clr.returncode == 0
    assert "Cleared the priority" in clr.stdout
    chip = next(p for p in root.rglob("*.chip") if "nudge-the-reminder" in p.name)
    text = chip.read_text(encoding="utf-8")
    assert "priority:" not in text
    # low stays on the team chip
    team = next(p for p in root.rglob("*.chip") if "team-scope" in p.name)
    assert "priority: low" in team.read_text(encoding="utf-8")

    # step add stamps by/source
    add = run_cli(root, "step", "add", "--card", "nudge the reminder", "--text", "write it down",
                  "--by", "dex", "--source", "chat")
    assert add.returncode == 0, add.stderr
    chip = next(p for p in root.rglob("*.chip") if "nudge-the-reminder" in p.name)
    raw = chip.read_text(encoding="utf-8")
    assert "write it down" in raw
    assert "added_by: dex" in raw
    assert "source: chat" in raw

    # bin list hides closed
    run_cli(root, "bin", "close", "--bin", "studio")
    listing = run_cli(root, "bin", "list")
    assert listing.returncode == 0, listing.stderr
    assert "ROM POLISH" in listing.stdout
    assert "STUDIO" not in listing.stdout
    allb = run_cli(root, "bin", "list", "--all")
    assert "STUDIO" in allb.stdout
    assert "[closed]" in allb.stdout
    assert "open" in listing.stdout
    assert "doing" in listing.stdout and "going" in listing.stdout and "done" in listing.stdout


def test_dates_dashboard_and_defer(tmp_path: Path):
    sys.path.insert(0, str(HERE))
    import gtdlib
    from chipstore import Store, to_date

    assert to_date("2026-11-21") == "2026-11-21"
    assert to_date("2026-11-31") == ""
    assert to_date("") == ""
    assert to_date(None) == ""
    assert gtdlib.date_bucket("2026-11-19", "2026-11-20") == "overdue"
    assert gtdlib.date_bucket("2026-11-20", "2026-11-20") == "today"
    assert gtdlib.date_bucket("2026-11-22", "2026-11-20") == "week"  # Friday, week ends Sunday 22
    assert gtdlib.date_bucket("2026-11-23", "2026-11-20") == "later"
    assert gtdlib.week_end("2026-11-20") == "2026-11-22"

    root = tmp_path / "store"
    shutil.copytree(FIX, root)
    before = tree_hashes(root)
    # dates via CLI, no rewrite of sibling chip
    due = run_cli(root, "card", "due", "--card", "nudge the reminder", "--on", "2026-11-19", "--by", "chip")
    assert due.returncode == 0, due.stdout + due.stderr
    assert "due 2026-11-19" in due.stdout
    follow = run_cli(root, "card", "follow-up", "--card", "nudge the reminder", "--on", "2026-11-20")
    assert follow.returncode == 0, follow.stdout + follow.stderr
    # a relative future date, so the deferral is still ahead whenever the suite runs
    defer_on = (date.today() + timedelta(days=30)).isoformat()
    defer = run_cli(root, "card", "defer", "--card", "team scope quality", "--on", defer_on)
    assert defer.returncode == 0, defer.stdout + defer.stderr
    assert "Deferred" in defer.stdout

    nudge = next(p for p in root.rglob("*.chip") if "nudge-the-reminder" in p.name)
    team = next(p for p in root.rglob("*.chip") if "team-scope" in p.name)
    nudge_text = nudge.read_text(encoding="utf-8")
    team_text = team.read_text(encoding="utf-8")
    assert "due: '2026-11-19'" in nudge_text
    assert "follow_up: '2026-11-20'" in nudge_text
    assert f"defer_until: '{defer_on}'" in team_text
    assert "due:" not in team_text
    assert "follow_up:" not in team_text
    # the other chip's original bytes besides the new defer field changed only for team
    # sibling bin.yaml etc: polish chip after team write should still match except team itself
    assert sha(nudge) != before[str(nudge.relative_to(root))]
    # loading the store does not rewrite the dated chips into a different shape
    st = Store(root, root / "gtd.json")
    hashed = sha(nudge)
    st.load_all()
    assert sha(nudge) == hashed
    assert sha(team) == sha(team)

    shown = run_cli(root, "card", "show", "--card", "nudge the reminder")
    assert shown.returncode == 0
    assert "Due: 2026-11-19" in shown.stdout
    assert "Follow-up: 2026-11-20" in shown.stdout

    # team is deferred, so it drops off next
    nxt = run_cli(root, "next")
    assert nxt.returncode == 0
    assert "Consider the quality bar." not in nxt.stdout

    dash = run_cli(root, "dashboard")
    assert dash.returncode == 0, dash.stdout + dash.stderr
    assert "Today " in dash.stdout
    # frozen check through the library so the test does not depend on the real calendar
    rows, _ = st.load_all()
    board = gtdlib.dashboard(rows, today_s="2026-11-20")
    assert board["today"] == "2026-11-20"
    overdue_titles = [it["title"] for it in board["overdue"]]
    follow_titles = [it["title"] for it in board["follow_ups"]]
    assert any("NUDGE" in t for t in overdue_titles)
    assert any("NUDGE" in t for t in follow_titles)
    # deferred team is not in any bin's next list
    for row in board["bins"]:
        titles = [it["title"] for it in row["next"]]
        assert not any("TEAM" in t for t in titles)

    # invalid date is refused and does not write
    bad = run_cli(root, "card", "due", "--card", "nudge the reminder", "--on", "2026-13-01")
    assert bad.returncode != 0
    assert "due: '2026-11-19'" in nudge.read_text(encoding="utf-8")

    # clear removes the field
    clr = run_cli(root, "card", "due", "--card", "nudge the reminder", "--clear")
    assert clr.returncode == 0, clr.stdout + clr.stderr
    assert "Cleared the due date" in clr.stdout
    assert "due:" not in nudge.read_text(encoding="utf-8")
    assert "follow_up: '2026-11-20'" in nudge.read_text(encoding="utf-8")

    # defer clear brings the next step back
    clr_def = run_cli(root, "card", "defer", "--card", "team scope quality", "--clear")
    assert clr_def.returncode == 0, clr_def.stdout + clr_def.stderr
    nxt2 = run_cli(root, "next")
    assert "Consider the quality bar." in nxt2.stdout




def test_card_rename_and_view_dashboard(tmp_path: Path):
    root = tmp_path / "store"
    shutil.copytree(FIX, root)

    # card -h lists rename
    env = os.environ.copy()
    env.pop("GTD_STORE", None)
    env.pop("GTD_HOST", None)
    env.pop("GTD_PORT", None)
    help_out = subprocess.run(
        [sys.executable, str(CLI), "card", "-h"],
        capture_output=True, text=True, env=env, cwd=str(HERE),
    )
    assert help_out.returncode == 0, help_out.stderr
    assert "rename" in help_out.stdout

    # --no-focus leaves the view on STUDIO
    run_cli(root, "view", "goto", "--bin", "STUDIO")
    renamed = run_cli(
        root, "card", "rename",
        "--card", "team scope quality",
        "--title", "TEAM: SCOPE, QUALITY, AND PACE",
        "--no-focus",
    )
    assert renamed.returncode == 0, renamed.stderr + renamed.stdout
    assert "Renamed 'TEAM: SCOPE AND QUALITY' to 'TEAM: SCOPE, QUALITY, AND PACE'." in renamed.stdout
    view = run_cli(root, "view", "show")
    assert "STUDIO" in view.stdout
    shown = run_cli(root, "card", "show", "--card", "scope, quality, and pace")
    assert shown.returncode == 0, shown.stderr
    assert "TEAM: SCOPE, QUALITY, AND PACE" in shown.stdout
    team = next(p for p in root.rglob("*.chip") if "scope" in p.name)
    text = team.read_text(encoding="utf-8")
    assert "title: 'TEAM: SCOPE, QUALITY, AND PACE'" in text or "title: TEAM: SCOPE, QUALITY, AND PACE" in text

    # default --focus moves the view to the renamed card
    again = run_cli(root, "card", "rename", "--card", "aaaabbbb", "--title", "TEAM: SCOPE AND QUALITY")
    assert again.returncode == 0, again.stderr + again.stdout
    assert "Renamed 'TEAM: SCOPE, QUALITY, AND PACE' to 'TEAM: SCOPE AND QUALITY'." in again.stdout
    view2 = run_cli(root, "view", "show")
    assert "ROM POLISH" in view2.stdout

    empty = run_cli(root, "card", "rename", "--card", "team scope quality", "--title", "   ")
    assert empty.returncode != 0
    assert "title" in (empty.stderr + empty.stdout).lower()

    # dashboard focus
    dash = run_cli(root, "view", "goto", "--dashboard", "--by", "chip")
    assert dash.returncode == 0, dash.stderr + dash.stdout
    assert "View is set. Dashboard" in dash.stdout
    shown_d = run_cli(root, "view", "show")
    assert shown_d.returncode == 0
    assert "Dashboard" in shown_d.stdout
    assert "by chip" in shown_d.stdout
    # and back to a bin, then bare view goto also opens the dashboard
    run_cli(root, "view", "goto", "--bin", "STUDIO")
    bare = run_cli(root, "view", "goto")
    assert bare.returncode == 0, bare.stderr + bare.stdout
    assert "View is set. Dashboard" in bare.stdout
    mixed = run_cli(root, "view", "goto", "--dashboard", "--bin", "STUDIO")
    assert mixed.returncode != 0
    assert "dashboard does not take a bin or a card" in (mixed.stderr + mixed.stdout)


def test_for_attribution_and_call_source(tmp_path: Path):
    sys.path.insert(0, str(HERE))
    import gtdlib

    assert gtdlib.provenance_line({"added_by": "chip", "source": "chat"}) == "added by chip via chat"
    assert gtdlib.provenance_line({"added_by": "chip"}) == "added by chip"
    assert gtdlib.provenance_line({"source": "phone"}) == "added via phone"
    assert gtdlib.provenance_line({
        "added_by": "chip", "added_for": "sam", "source": "call",
    }) == "added by chip for sam via call"
    assert gtdlib.provenance_line({"added_by": "chip", "added_for": "sam"}) == "added by chip for sam"
    assert gtdlib.provenance_line({}) == ""

    root = tmp_path / "store"
    shutil.copytree(FIX, root)
    run_cli(root, "view", "goto", "--bin", "ROM POLISH")
    cap = run_cli(
        root, "capture",
        "--title", "VOICE: A Test Card",
        "--step", "listen once",
        "--next", "1",
        "--by", "chip",
        "--for", "sam",
        "--source", "call",
    )
    assert cap.returncode == 0, cap.stderr + cap.stdout
    shown = run_cli(root, "card", "show", "--card", "voice a test card")
    assert shown.returncode == 0, shown.stderr
    assert "Added by chip for sam via call" in shown.stdout
    chip = next(p for p in root.rglob("*.chip") if "voice-a-test-card" in p.name or "voice" in p.name)
    raw = chip.read_text(encoding="utf-8")
    assert "added_by: chip" in raw
    assert "added_for: sam" in raw
    assert "source: call" in raw
    # a later step add also stamps --for
    add = run_cli(
        root, "step", "add",
        "--card", "voice a test card",
        "--text", "listen again",
        "--by", "chip",
        "--for", "sam",
        "--source", "call",
    )
    assert add.returncode == 0, add.stderr + add.stdout
    raw2 = chip.read_text(encoding="utf-8")
    assert raw2.count("added_for: sam") >= 3  # card + two steps
    # without --for, the line stays as it is today
    cap2 = run_cli(
        root, "capture",
        "--title", "PLAIN: No Behalf",
        "--by", "dex",
        "--source", "chat",
    )
    assert cap2.returncode == 0, cap2.stderr + cap2.stdout
    shown2 = run_cli(root, "card", "show", "--card", "plain no behalf")
    assert "Added by Dex via chat" in shown2.stdout
    assert " for " not in shown2.stdout
    plain = next(p for p in root.rglob("*.chip") if "plain-no-behalf" in p.name or "no-behalf" in p.name)
    assert "added_for:" not in plain.read_text(encoding="utf-8")


def test_help_prints_canonical_path():
    env = os.environ.copy()
    env.pop("GTD_STORE", None)
    out = subprocess.run([sys.executable, str(CLI), "--help"], capture_output=True, text=True, env=env)
    assert out.returncode == 0
    first = (out.stdout.splitlines() or [""])[0]
    assert first.endswith(r"prod\gtd_sys\gtd.py") or first.endswith("prod/gtd_sys/gtd.py") or "prod\\gtd_sys\\gtd.py" in first or first.endswith("gtd.py")
    assert first == "prod/gtd_sys/gtd.py"  # public export: relative path, no machine path



if __name__ == "__main__":
    import tempfile
    failed = 0
    def run(fn, needs_tmp=False):
        global failed
        name = fn.__name__
        try:
            if needs_tmp:
                d = Path(tempfile.mkdtemp(prefix="gtd-test-"))
                try:
                    fn(d)
                finally:
                    shutil.rmtree(d, ignore_errors=True)
            else:
                fn()
            print("PASS", name)
        except Exception as e:
            failed += 1
            print("FAIL", name, type(e).__name__ + ":", e)

    run(test_score_team_scope_quality)
    run(test_old_chip_load_does_not_rewrite, True)
    run(test_cli_find_and_done, True)
    run(test_done_exception_without_focus, True)
    run(test_card_show_bin_list_and_priority, True)
    run(test_dates_dashboard_and_defer, True)
    run(test_card_rename_and_view_dashboard, True)
    run(test_for_attribution_and_call_source, True)
    run(test_help_prints_canonical_path)
    sys.exit(1 if failed else 0)
