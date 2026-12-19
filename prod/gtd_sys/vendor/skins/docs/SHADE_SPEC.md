# Shade spec: which shade does which job (skinroles 20261119)

Every rom paints with **role tokens** (`--dex-role-*`), never with a shade picked on the spot.
A role says *what a surface is for* (app background, panel, card, field, title bar, button,
cabinet drawer, cabinet slip, stamp). Each skin answers every role **once**, so a new skin is one
file and every rom that reads the roles (DATBOX, ABUJO, THE FILE CABINET, ROSEDOC MED, and the
shared shell) follows it.

- Defaults: `DEX_DARK.dsc\dex-base.css`, section **2b. ROLES**. They map each role from the core
  tokens, which is the DEX DARK and DEX LIGHT answer.
- A skin's answers: in its own `:root`. For a new skin, put them in `tokens.css`. The older packs
  keep `tokens.css` untouched (it's protected), so their answers live in `roms\_all.css`.
- The shared shell, `DEX_DARK.dsc\dex-shell.css` (served as `/skins/cc.dex/dex-shell.css`), draws
  the title bar, window buttons, buttons, fields, tabs and cabinet pieces from roles only.
- The lint, `skins\tools\skin_lint.py <rom folder>`, lists every color, radius, font or shadow
  that a skin can't reach. Migrated roms are at 0.

## The table

`core` means the dex-base default, mapped from core tokens. WWW values are verbatim from her
Pocket Go `www.css`. ARCHIVIST (edde.arc, skinroles2 20261119) is EMS TECH BENCH's archivist desk: its
answers are in `skin-packs\ARCHIVIST\roms\_all.css`, its faces ship in `fonts\`.

### Surfaces

| Role | DEX DARK | DEX LIGHT | POCKET_WWW | DETECTIVE | NOTEBOOK | ARCHIVIST |
|---|---|---|---|---|---|---|
| app (`--dex-role-app`) | core `--dex-bg` | core `--dex-bg` | frame `#6e6e6e` | kraft `--dex-well` #9d8462 + fibres | desk #ece6dc | oak desk #c9ad80 + grain (EMS and the Surface: green baize #1a3a28) |
| panel (side columns, rails) | `--dex-surface` | `--dex-paper-deep` | light gray `#d4d0c8` | manila #e6d09c | `--dex-surface-2` | paper #dcc8a8 |
| card (the document) | `--dex-surface-2` | `--dex-surface-2` | white `#ffffff`, sunken bevel | aged stock #f3ead5, 1px 2px drop | paper #fcfaf5, page-edge shadow | paper #e8dcc4, lamp shine + faint ruling, 0 2px 6px drop |
| field / inset | `--dex-surface-sunk` | `--dex-surface-sunk` | `#d4d0c8` + bevel-in, focus navy | index stock #fbf6e9, red focus | #fffefb, ink edge | #fdf8ec, oak-edge 45%, oxblood focus |
| pop-up / menu | `--dex-surface-2` | `--dex-surface-2` | `#d4d0c8` | paper | `--dex-surface-2` | index card #fbf4e4, oak edge |
| hover | `--dex-hover` | `--dex-hover` | navy wash | ink 8% | `--dex-hover` | brass wash 18% |
| selection (row on) | accent wash | accent wash | navy `#0000cd`, ink `#fff` | today yellow #ead39a, red mark | today #f6e7b8 | dark oak #3a2414, paper ink, brass mark |

### Title bar (the shared shell)

| Role | DEX DARK / LIGHT | POCKET_WWW | DETECTIVE | NOTEBOOK | ARCHIVIST |
|---|---|---|---|---|---|
| bar | `--dex-chrome`, bottom rule | navy gradient `#0000cd → #1a3aff`, white | manila gradient #efdfb6 → #e6d09c, 1.25px ink outline, radius 3px, floating 6px 8px 4px | paper, 1.25px ink outline, radius 3px, floating | dark oak #241c14 → #14100c, brass ink #e8cf8a, flush (no float) |
| title type | display face 600 13px | JetBrains Mono 700 13px | Courier Prime 700 15px, tracking .32em, CAPS | script 21px | Special Elite 15px, tracking .22em, CAPS |
| spine | none | none | kraft 18px, red stitches | #efe6d6 18px, ink stitches | leather #4a2010 16px, two brass bands |
| tape | none | none | masking tape, torn clip, -3° | pink washi, -2.5° | a catalogue slip #fbf4e4 (red head rule, ruling), -2° |
| stamp after the title | none | none | red `CASE LOG` (per rom: `data-shell-stamp`) | none | oxblood `ON FILE`-style (per rom), brightened #d0604a on oak |
| window buttons | square, transparent; close red | 22px gray bevel buttons | 20px round, ink outline; close red | 20px round, ink outline; close pink | 22px oak blocks, parchment ink; close oxblood |

### Buttons and tabs

| Role | DEX DARK / LIGHT | POCKET_WWW | DETECTIVE | NOTEBOOK | ARCHIVIST |
|---|---|---|---|---|---|
| button | `--dex-btn-bg`, rule, hover | mid gray `#8a8a8a`, bevel out; hover `#9c9c9c`; pressed `#7a7a7a` bevel in; radius 3px | manila-hi, ink outline, typewriter CAPS .16em; hover manila | paper, ink outline, 600 CAPS .22em; hover yellow | card stock #f3e8d2, oak edge #8a7048, IBM Plex Mono 500; hover brass wash #ead9b0 |
| primary | accent | navy `#0000cd`, hover `#1a3aff` | case-file red #a1352a, paper ink | ink, paper type | oxblood #8a2818, paper ink |
| tab | transparent, mute | `#8a8a8a` resting, `#d4d0c8` picked, radius 5px 5px 0 0 | manila folder tabs, radius 7px 7px 0 0 | quiet; picked = paper with ink outline | index-card tabs #dcc8a8 / #fbf4e4 picked, radius 5px 5px 0 0 |

### Cabinet (DATBOX, TFC, MED)

| Role | DEX DARK | DEX LIGHT | POCKET_WWW (Pocket Go booth) | DETECTIVE | NOTEBOOK | ARCHIVIST |
|---|---|---|---|---|---|---|
| drawer (`cab`) | `--dex-surface-sunk` | paper-deep | `#6e6e6e` + 12px booth slats, bevel | manila, drop shadow | `--dex-surface-2` | light oak #c9ad80 with grain, drop shadow |
| drawer head | transparent | transparent | navy title gradient, white | kraft band, paper ink | transparent | dark oak band, brass Special Elite |
| cabinet tab | surface / surface-2 | surface | gray / `#d4d0c8` picked | folder tab #d9c18a / manila-hi | paper / yellow | paper #dcc8a8 / index card #fbf4e4 picked |
| slip (field, thread, note) | surface, 3px house strip | surface | white paper, 4px house strip, bevel-in | index card #fbf8f0, 1px 1px shadow, red keys | paper, page-edge | index card #fbf4e4, 1px 2px shadow, oxblood keys |
| pin | house wash, pill | house wash, pill | `#d4d0c8` + 3px house edge, radius 3px | stock + 3px house edge, radius 2px | house wash, round | index card + 3px house edge, radius 2px |
| stamp (TPS / time) | house ink, 3px double, -1.5° | same | navy `#0000cd` 3px double on white, -1.5° | red 1.25px solid, -3° | house ink, hand face, -2° | oxblood 1.5px solid, Special Elite, -2.5° (date-due stamp) |
| house colors | io #3d6b48, cu #c9892d, ab #c4202a, dx #55ffff, tps #9aa0ab | darkened: #335a3c, #7a4d0c, #962f25, #175560, #4c5363 | darkened (tps #4a4a4a) | darkened | darkened | darkened |

### The page (ROSEDOC MED, skinroles2)

The sheet you write on in a word processor. dex-base answers a rosedoc's own paper, so a skin
that says nothing keeps it. A document's own Decorate paper / ink still wins over all of these.

| Role | Default (dex-base) | POCKET_WWW | DETECTIVE | ARCHIVIST |
|---|---|---|---|---|
| `--dex-role-page` / `-page-ink` | `#f4efe4` / `#1c160f` | white / black | default | archive paper #f3e8d2 / #1a1410 |
| `-page-mute`, `-page-rule`, `-page-code` | `#8a7b68`, `#e0d3c0`, `#ebe3d4` | default | default | #5a4a3c, #c4b49a, #f0e4cc |
| `-page-link` | `#1a3f8a` | navy `#0000cd` | typed ink | oxblood #8a2818 |
| `-page-font` / `-page-font-mono` | Georgia serif / Courier New | her mono | default | Libre Baskerville / IBM Plex Mono |
| `-page-font-lock` (optional) | unset | her mono (keeps the page mono over Decorate) | unset | unset |

### The Surface: start menu, taskbar chips, desk (srfmenu 20261120)

The Surface (`rom-surface\rom\app.css`) reads `--srf-m-*` (start menu), `--srf-p-*` (taskbar chips),
`--srf-ds-*` (dock search), `--srf-pin-*` (view pins, Pin), `--srf-cab-*` (CAB dock and tab) and
`--srf-desk-*`. Its `:root` keeps its own look; `:root[data-dsc-skin]` maps them to roles:
menu = `menu` roles, search = `field`, rom cards = `card` (+ a 3px top flag in the rom's maker color),
footer and CAB bar = `bar`, chips and pins = `btn`, the front window's chip = `btn-primary` with the
`select-mark` underline, the CAB label and tab = `chip`. New roles (defaults in dex-base 2b):

| Role | Default (dex-base) | POCKET_WWW | DETECTIVE | NOTEBOOK | ARCHIVIST |
|---|---|---|---|---|---|
| `--dex-role-menu` (+ `-image`, `-ink`, `-edge`, `-radius`, `-shadow`) | the `pop` roles | pop #d4d0c8 (her `cc.srf.css` gray buttons on top) | manila folder, offset drop | pop (paper) | card-catalogue drawer: light oak + grain, oak edge |
| `--dex-role-data-mix` (how much of a rom's maker color shows) | 100% | 100% | 60% | 65% | 55% (inked onto card stock) |
| `--dex-role-data-ink` (letters on a maker color) | `--dex-role-chip-ink` | #111 | ink | ink | dark oak |
| `--dex-role-desk` | `--dex-paper` | gray frame #6e6e6e | kraft `--dex-role-app` | desk `--dex-role-app` | green baize #1a3a28 |
| `--dex-role-desk-image` (a texture over the desk; a `background` layer list, may carry `pos / size`) | none (the grid shows) | none | kraft fibres | dot grid 22px | baize weave + lamp pool |
| `--dex-role-desk-grid`, `-grid-major` | `--dex-grid`, `--dex-grid-major` | #00000028, #00000044 | none | none | faint shadow 14%, green |

ARCHIVIST flourishes (`roms\cc.srf.css`): the find slip's red margin rule, the rod hole punched in each
rom card, ALL ROMS as a standing index slip, and the front window's chip as a tilted oxblood librarian stamp.
**Settings > Plain grid** (`html[data-srf-grid="plain"]`, saved in that window's localStorage as
`cc.srf.plaingrid`) puts back the plain grid desk the skin had before (its `--srf-paper` + grid lines).
A desk style background from her mindset always wins over both.

### Lines, shape, type

| Role | DEX DARK / LIGHT | POCKET_WWW | DETECTIVE | NOTEBOOK | ARCHIVIST |
|---|---|---|---|---|---|
| edge / width | `--dex-border`, `--dex-border-w` | `#00000066`, 1px | ink 55%, 1.25px | ink #26221e, 1.25px | oak #8a7048 (soft #c4b49a), 1px |
| radius (panel, card, cabinet) | `--dex-radius` | 0 (square) | 2px | 3px | 2px |
| radius small (button, chip, field) | `--dex-radius-sm` | 3px | 2px | 2px | 3px |
| fonts | `--dex-font`, chip face for labels | JetBrains Mono everywhere | Courier Prime everywhere | Segoe UI labels, hand face body, script titles | IBM Plex Mono UI, Libre Baskerville body, Special Elite bar/labels/stamps (shipped as woff2) |

### PHOSPHOR TERMINAL (elle.phx, phxskin 20261120)

Glass Compost's terminal look as a skin, the way ARCHIVIST is EMS's desk. Its answers are in
`skin-packs\PHOSPHOR_TERMINAL\roms\_all.css`, built only from the `--phx-*` palette in `tokens.css`, so
its four colorways (tints) recolor every role at once. Faces ship in `fonts\`: IBM Plex Mono (UI, labels,
stamps), VT323 (title bar only).

| Role | PHOSPHOR TERMINAL |
|---|---|
| app / desk | `--phx-bg` / `--phx-desk` under the glass: a phosphor haze at the top, a dark rim, 3px scan rows |
| panel / card / field | `--phx-panel` / `--phx-panel2` / `--phx-well`, square corners, one `--phx-line` rule |
| ink / mute / faint | `--phx-text` / `--phx-dim` / `--phx-faint` (mute lifted to ~4.5:1 on red) |
| link, select mark, focus | `--phx-accent`; select = `--phx-select` with `--phx-hot` ink |
| title bar | chrome glass with the rows, VT323 20px caps in the accent, lit 1px rule, 5px accent spine, no tape, boxed stamp in `--phx-cut` |
| buttons | outlined square keys, accent ink, uppercase; primary = inverse video (accent ground, `--phx-bg` ink) |
| cabinet / slips / stamps | screen panels with rows, chrome head, dim rows, square `--phx-cut` stamps with a bloom |
| page (ROSEDOC MED) | the dark glass, Plex Mono, `--phx-hot` links |
| start menu | chrome glass, lit edge and glow, `data-mix` 30%, `data-ink` = `--phx-hot` |
| glow (new, `--dex-role-glow`) | `--phx-bloom` (transparent on blue); every other skin leaves the default `transparent` |

`--dex-role-glow` (dex-base 2b, default `transparent`) is the color a lit screen bleeds around its ink. Roms
put it in their own text or focus shadows (`0 0 6px var(--dex-role-glow)`); PHOSPHOR also sets
`body { text-shadow }` from it.

Tints (dsc-load v8, see SKIN_COMPONENTS.md 4c). The palettes come from Glass Compost's terminal houses:

| Tint | bg | panel | line | text | dim (mute) | accent | cut | bloom |
|---|---|---|---|---|---|---|---|---|
| green (default) | #020802 | #061206 | #1a4a1a | #33ff33 | #1fae1f | #44ff44 | #88ff44 | rgba(51,255,51,.38) |
| red | #0a0204 | #140608 | #5a1820 | #ff4a55 | #dc4452 (GC: #a02030) | #ff6a75 | #ffaa66 | rgba(255,60,70,.40) |
| amber | #0a0804 | #161208 | #5a4220 | #e8b86a | #a07840 | #f0c060 | #d4a84a | rgba(240,180,70,.36) |
| blue (GC's BIOS) | #00005a | #000070 | #4a4a9c | #d0d0e4 | #8888b4 | #55d4e8 | #e8e070 | none |

Per-rom flourishes: `roms\cc.srf.css` (chrome strip and dock, caps rom names lit on hover, a block
cursor after the window in front), `roms\elle.gls.css` (GC's own speaker, cut and branch colors and
its bar rule), `roms\edde.ems.css` (EMS's per-kind paper bars become one lit bar, the kind keeps its
own phosphor shade in the label).

## Making a new skin (one file)

1. Copy a pack folder, set a new `code`, `name` and `version: 1` in `dsc.manifest`.
2. In `tokens.css`, set the core tokens, then answer the roles that should differ from the
   defaults (`--dex-role-*`, see dex-base.css 2b for the full list with defaults). Nothing else.
3. Pack it, install it, open DATBOX, ABUJO, THE FILE CABINET and ROSEDOC MED: the bar, buttons,
   tabs, columns, card, cabinet, file lists and the page all follow. No per-rom file is needed. `roms\<rom>.css` stays for real flourishes only, like
   the DETECTIVE paperclip on ABUJO's page.

## Rom rules (for rom authors)

- Rules read `var(--<rom>-*)` tokens only. The rom's `:root` holds its own look; a
  `:root[data-dsc-skin]` block maps every token to a `--dex-role-*` (DATBOX: `--dbx-*`; ABUJO: `--abj-*`;
  THE FILE CABINET: `--tfc-*`, `--dxe-*`; ROSEDOC MED: `--med-*`, `--paper*`, `--plain-*`).
- Wear the shell: give the title bar `class="dex-shell"` with `.dex-shell-spine`, `.dex-shell-mark`
  (`data-shell-stamp="..."` optional), `.dex-shell-code`/`.dex-shell-chip`, `.dex-shell-drag`,
  `.dex-shell-tape`, and `[data-deck-window-controls]`. Scope the rom's own bar rules to
  `:where(:root:not([data-dsc-skin]))`. The `:where()` keeps their original specificity, so they
  never outrank the rom's later rules (a plain `:root:not(...) header button` beat TFC's
  `.mode button` segments).
- Per-row house color: set `--cab` on the row. Slips, pins and stamps read it. Optional roles
  `--dex-role-slip-key-ink`, `--dex-role-pin(-ink/-edge)` and `--dex-role-stamp-ink` let a skin
  put one ink on all of them.
- Docked in another rom (CAB in the Surface's side dock): that frame is not a desk window, so
  hide what does nothing there. CAB keys off `html[data-cab-dock]` (the Surface adds `?dock=1`).
- Hide the shell's spine and tape in the rom's own look:
  `:root:not([data-dsc-skin]) .dex-shell-spine, :root:not([data-dsc-skin]) .dex-shell-tape { display: none; }`
- Run `python skins\tools\skin_lint.py <rom folder>` until it says `TOTAL leftovers: 0`.
