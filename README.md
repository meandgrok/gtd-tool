<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/banner/planbin-banner-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/banner/planbin-banner-light.png">
  <img alt="planBIN: Index cards for what you mean to do, and the next step." src="docs/banner/planbin-banner-light.png" width="100%">
</picture>

# GTD · bb.gtd

![Drive it with Grok!](https://img.shields.io/badge/%E2%9C%A6-Drive%20it%20with%20Grok%21-6d28d9?style=for-the-badge&labelColor=b45309)

**Early-stage production — runs.**

Going To Do. Get Things Done. Got It Done.

A local Getting Things Done app by Dani and Grok · ALICE_BOX ([alicebox.io](https://alicebox.io), [dani@alicebox.io](mailto:dani@alicebox.io)), shared as part of [me & grok](https://github.com/meandgrok).

GTD keeps your to-dos as index cards in bins. A bin is its own space for
cards: work, the house, a creative project. A card lands in **Going To Do**.
You write what done looks like, pull the to-dos out of it, and mark one of
them as the next step. The card then sits in **Get Things Done**. Finish the
next step and the card comes back until you plan another. When nothing is
left, it is **Got It Done**. The lane is not a column you drag a card into;
it follows the work on the card.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/planbin-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/screenshots/planbin-light.png">
  <img alt="planBIN showing the Around the house bin, with household tasks and the next steps for baking an apple cake." src="docs/screenshots/planbin-light.png" width="100%">
</picture>

Port: **43183** (loopback only, `127.0.0.1`).

## Drive it with Grok!

The full bot manual is [DRIVE.md](DRIVE.md): read-first rules, ground truth, every command, worked examples, and guardrails. A bot driving planBIN reads it first.

GTD can be driven hands-free by an AI agent. Talk to your agent in chat
("add a card for the dentist to the House bin", "what's next on the studio
project?") and it can read and update your bins, cards, and steps through
GTD's command-line tools, `prod/gtd_sys/gtd.py` and `prod/gtd_sys/gtd_view.py`.

And you can watch it happen. The GTD page has a **Follow** button (on by
default). While Follow is on, each change the agent makes moves your open
GTD page to the bin and card it just touched, and a **"Grok is in"** marker
shows where it is, so you and the agent stay on the same card. If you are
typing or editing at that moment, the page waits and offers a small **Go**
button instead of jumping away from you. Click Follow to stop following.

Grok is the agent this was built with, but it isn't tied to Grok: any AI
agent that can run commands in a terminal on your computer can drive it
the same way, using GTD's command-line tools.

A few things an agent can do from a terminal, while GTD is running:

```
python prod/gtd_sys/gtd.py capture --title "Book the dentist" --bin House --step "Call the office"
python prod/gtd_sys/gtd.py step add --card "Book the dentist" --text "Check insurance" --next
python prod/gtd_sys/gtd.py done --card "Book the dentist"
python prod/gtd_sys/gtd.py next
python prod/gtd_sys/gtd.py view goto --bin House --card "Book the dentist"
```

Changes move your page to the touched card unless the agent adds
`--no-focus`. `view goto` moves the page without changing anything, and
`gtd_view.py goto --bin NAME --card TITLE` does the same. Reading commands
such as `find`, `next`, `dashboard`, and `review` leave your view alone.
`python prod/gtd_sys/gtd.py --help` lists every command.

## What it does

- **Bins:** add, rename, close, reopen, and archive bins. A bin can have a
  colour, a caption, a lane, and a square picture.
- **Cards:** capture a card with a title, an outcome ("what done looks
  like"), and the original capture text. Cards can carry steps, tags, a
  priority (high, normal, low), a due date, a follow-up date, and a
  defer-until date. Cards can be renamed, finished, reopened, and moved to
  another bin.
- **Steps:** add to-dos to a card, check them off, remove them, reorder
  them, and mark one as the next step.
- **Dashboard, next list, and review:** a dashboard across all bins, a list
  of next actions, and a review of cards with no next step plus stale cards.
  Due and follow-up dates are grouped as overdue, today, this week, and later.
- **Search:** find bins and cards by a loose phrase.
- **Follow:** a "Grok is in" marker shows which bin or card is in focus, so
  an assistant driving GTD and the person watching the page stay in step.
- **Command line:** `prod/gtd_sys/gtd.py` gives the same reads and writes
  from a terminal (`python prod/gtd_sys/gtd.py --help`).
- **Pocket GTD:** a phone-sized page at `/pocket/` shows what's next in every
  bin and allows a quick capture into a named bin. It is meant for a copy
  served on your local network behind a passphrase. This repository does not
  ship the network launcher; the desk server stays on `127.0.0.1`, and a
  server told to listen on any other address refuses to start without a
  passphrase file (`prod/lan.local`, a `SURFACE_LAN_PASS=` line).

## Quick start

Python 3.9 or newer. The server uses only the Python standard library plus
the vendored PyYAML in `prod/gtd_sys/vendor/yaml/`, so nothing needs to be
installed.

From the repository root:

```
python run-standalone.py
```

This starts the server and opens [http://127.0.0.1:43183/](http://127.0.0.1:43183/)
in your browser. Use `python run-standalone.py --no-open` to start it without
opening a browser, and press Ctrl+C to stop it. On Windows, `run.bat` does the
same thing.

You can also start the server directly:

```
python prod/gtd_sys/server.py
```

then open [http://127.0.0.1:43183/](http://127.0.0.1:43183/) yourself.

Set `GTD_PORT` to use a port other than 43183.

## Where data lives

A fresh copy starts with no bins. Your bins and cards are saved in the
repository's own `store/` folder, which is created when you add the first bin:

| Path | What it is |
|---|---|
| `store/gtd.yaml` | index of bins and their order |
| `store/<bin>.rosebin/` | one folder per bin, with a `bin.yaml` |
| `store/<bin>.rosebin/<card>.chip` | one card, as plain YAML |
| `store/bin-profiles.yaml`, `store/bin-images/` | bin captions, lanes, and pictures |
| `store/view.yaml` | which bin and card are in focus |

`GTD_STORE` can point the store somewhere else. `store/` is ignored by git,
so your cards stay on your own computer.

## Shared skins

GTD uses the shared DEX skin loader (`/skins/dsc-load.js`) that paints the
desk skin and adds the shared right-click spelling menu. The skins are looked
up in this order:

1. `DECK_BUILTIN_SKINS`, if set.
2. A parent `.mypi/skins` folder, as inside a Pocket ROM Surface. Dropped
   into a Surface, GTD connects to the shared skins automatically.
3. `Maker_CC/ROM_DECK/skins` above the app, in the Pocket ROM collection.
4. Otherwise, in a standalone checkout, the bundled copy in
   `prod/gtd_sys/vendor/skins/`.

GTD serves the skins on its own port, so the desk page and the phone page
both get them. Nothing writes a `.mypi/` folder.

## Tests

From `prod/gtd_sys/`:

```
python -m pytest -q .
```

The tests use scratch stores only. One test of the network launcher is
skipped in this export because that launcher is not included. One date test,
`test_dates_dashboard_and_defer`, defers a card until 2026-12-01 and expects
it to be hidden from the next list, so it fails once that date has passed.

## Running inside a ROM desk

Inside the Pocket ROM desk this app came from, GTD opens as a desk-sized
window (980×680) through the desk's window host. `prod/run-in-deck-host.py`
is kept for that setup; the desk host is not part of this repository. On its
own, use `run-standalone.py` as above.

## Layout

| Path | What it is |
|---|---|
| `run-standalone.py` | starts the server and opens it in the browser |
| `run.bat` | Windows launcher that calls `run-standalone.py` |
| `rom.manifest` | window and port description for the ROM desk host |
| `header.png` | README header banner |
| `prod/gtd_sys/server.py` | loopback HTTP server and API |
| `prod/gtd_sys/chipstore.py` | reads and writes the `.rosebin` / `.chip` store |
| `prod/gtd_sys/binprofiles.py` | bin captions, lanes, colours, and pictures |
| `prod/gtd_sys/gtdlib.py` | lanes, dates, search, and labels |
| `prod/gtd_sys/gtd.py`, `gtd_view.py` | command-line tools |
| `prod/gtd_sys/lan_gate.py` | passphrase gate for a network copy |
| `prod/gtd_sys/app.js`, `index.html`, `app.css` | the desk page |
| `prod/gtd_sys/pocket/` | Pocket GTD, the phone page |
| `prod/gtd_sys/vendor/yaml/` | vendored PyYAML |
| `prod/gtd_sys/vendor/skins/` | bundled DEX skins, skin server, and spelling menu |
| `prod/gtd_sys/fixtures/` | small sample store used by the tests |
| `prod/gtd_sys/test_gtd.py`, `test_pocket.py` | tests |
| `prod/run-in-deck-host.py` | launcher for the ROM desk window host (not included here) |
| `store/` | local data, created on first use (see above) |
