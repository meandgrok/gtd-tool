# Skin components: the house rules

The one place that says which classes and tokens a rom uses, so every rom paints the same way under every skin. When you build a new rom or bring an old one into the skin system, start here.

- Shared base: `Maker_CC\ROM_DECK\skins\DEX_DARK.dsc\dex-base.css` (served at `/skins/cc.dex/dex-base.css`)
- Loader: `Maker_CC\ROM_DECK\skins\dsc-load.js` (v6)
- Skin sources: `Maker_CC\ROM_DECK\skin-packs\<NAME>\` (edit these, then repack with `pack_dsc.py <NAME>`)
- Pilot rom: ABUJO (`Maker_KRONOS\ABUJO\rom\app.css`) is the worked example of everything below.

## 1. How a page gets painted

When a skin is painted, `dsc-load.js` puts these on `<html>`: `data-dsc-skin`, `data-theme="<NAME>"`, `data-scheme`, `data-dsc-pick`. Then it links, in this order:

| order | link id | file | what it is for |
|---|---|---|---|
| 1 | `dsc-base` | `cc.dex/dex-base.css` | every token with a default, plus the shared components |
| 2 | `dsc-makers` | `cc.dex/makers.css` | maker accents (left out when the skin opts out, see 5) |
| 3 | `dsc-tokens` | `<skin>/tokens.css` | the skin's palette |
| 4 | `dsc-all` | `<skin>/roms/_all.css` | optional: skin-wide extras every rom wears |
| 5 | `dsc-rom` | `<skin>/roms/<rom>.css` | optional: flourishes for one rom |

Under **Rom's own look** (`data-theme="native"`) none of these are linked and `data-dsc-skin` is absent, so the rom's own CSS is the whole look.

Every paint fires a `dsc:change` event on `document` (`detail: { code, name, scheme, native }`). Use it if a rom has JS that depends on the skin. Don't build DOM differently per skin; build it the same and let CSS decide.

## 2. Tokens

All tokens are `--dex-*`. The base gives each one a default inside `:where(:root)`, so any skin file overrides it.

### Core (what new rom CSS should read)

| need | token |
|---|---|
| desk / app background | `--dex-bg` (+ optional texture `--dex-bg-image`) |
| main panel / page / paper | `--dex-surface` (+ `--dex-surface-image`), or `--dex-paper` for writing paper |
| raised panel, hover card | `--dex-surface-2` |
| inputs, wells, code areas | `--dex-surface-sunk` |
| title bars, strips, menus | `--dex-chrome`, text `--dex-chrome-ink` |
| text | `--dex-ink`, `--dex-ink-soft`, `--dex-mute`, `--dex-ink-faint` (disabled / placeholder) |
| lines | `--dex-border` (outlines), `--dex-border-soft` (quiet rules), `--dex-border-w` |
| accent | `--dex-accent`, `--dex-accent-2`, `--dex-accent-ink` (text on accent), `--dex-accent-wash` (soft highlight), `--dex-focus` |
| status | `--dex-good`, `--dex-warn`, `--dex-bad`, `--dex-info` |
| tag palette (tags with no saved color) | `--dex-tag-1` … `--dex-tag-8` |
| fonts | `--dex-font` (body), `--dex-font-display` (titles), `--dex-font-hand` (notes), `--dex-font-mono`, `--dex-font-chip` |
| shape | `--dex-radius`, `--dex-radius-sm` |
| shadows | `--dex-shadow-tint` for mixed shadows; `--dex-drop-shadow`, `--dex-pop-shadow`, `--dex-sheet-shadow` |
| dot / graph grid | `--dex-grid`, `--dex-grid-major` |
| cabinet houses | `--dex-house-io`, `-cu`, `-ab`, `-dx`, `-tps` |

### Derived (87)

The full DEX_DARK set: `--dex-cap-*` (Deck Host title bar), `--dex-menu-*`, `--dex-strip-*`, `--dex-panel*`, `--dex-ghost*`, `--dex-scroll-*`, `--dex-btn-*`, `--dex-field-*`, `--dex-chip-*`, the `--dex-accent-a07…a55` alphas, the window shadows. Every skin's `tokens.css` sets all 87. Core tokens fall back to these, so an older skin still fills the core.

### Rules for colors

1. **No literal colors in rom CSS or JS.** Give the rom its own prefixed tokens (ABUJO uses `--abj-*`), set their native values in `:root`, and map them to `--dex-*` in a `:root[data-dsc-skin] { … }` block. That one block is how every skin reaches the whole page.
2. For a see-through version of a token, use `color-mix(in srgb, var(--token) 20%, transparent)`, not `#rrggbb33`.
3. JS that needs a color should hand CSS a `var(--…)` string. If it needs a real hex (an `<input type=color>`), resolve it through `getComputedStyle` (see `hexOf` in ABUJO's app.js).
4. A user's saved colors (like Mr. Walker's `tag_colors` in ABUJO) are data. Use them exactly as stored and never remap them through tokens.

## 3. Class names

- Shared components are `dex-*` (this guide). States are `is-*` (`is-on`, `is-selected`, `is-done`, `is-raised`, `is-primary`, `is-quiet`, `is-danger`, `is-good` / `is-warn` / `is-bad` / `is-info`).
- A rom's own classes take its short code as a prefix: ABUJO is `abj-*`, the file cabinet `tfc-*`, and so on. Skin files then target `.<code>-thing` without colliding with another rom.
- Don't create `.dex-cap`; caption.js already uses it.

## 4. Components

Use these classes, or have your own classes read the same tokens. The rules live in `dex-base.css` section 3.

### Panels and backgrounds (one surface per layer)

| layer | class | tokens |
|---|---|---|
| page / app root | `.dex-app` | `--dex-bg`, `--dex-bg-image`, `--dex-ink`, `--dex-font` |
| panel | `.dex-panel` | `--dex-surface`, `--dex-border-soft`, `--dex-radius` |
| raised panel / card | `.dex-panel.is-raised`, `.dex-card` | `--dex-surface-2` |
| sunk well | `.dex-well` | `--dex-surface-sunk` |
| floating sheet / dialog | `.dex-sheet` | `--dex-surface`, `--dex-sheet-shadow` |
| modal backdrop | `.dex-scrim` | `--dex-backdrop` |

Why backgrounds jump between colors: a rom paints one layer with `--dex-panel`, the next with a literal, and a third with `--dex-well`. Pick the layer, use its token, and don't skip layers. Desk → panel → raised → sunk.

### Window chrome and title bars

- `.dex-titlebar` on the `header[data-deck-chrome]` element (Deck Host still reads the `data-deck-*` attributes), with `.dex-titlebar-title`, `.dex-titlebar-spacer` and `.dex-chip` for the rom code.
- `.dex-strip` for a toolbar under the title bar.
- Tokens: `--dex-chrome`, `--dex-chrome-ink`, `--dex-border`, `--dex-cap-h`, `--dex-chip-*`.

### Buttons

`.dex-btn`, with modifiers `.is-primary`, `.is-quiet`, `.is-danger`, and `.is-on` / `aria-pressed="true"` / `aria-current="true"` for toggles and tabs. Hover, focus ring and disabled are built in. Tokens: `--dex-btn-bg`, `-ink`, `-rule`, `-hover`, `-radius`, `-bevel`.

### Fields and inputs

`.dex-field` on `input`, `select` and `textarea`; `.dex-label` for the caption above one. Tokens: `--dex-field-bg` (optional, defaults to `--dex-surface-sunk`), `--dex-field-ink`, `-rule`, `-radius`, `-focus`; placeholder text is `--dex-ink-faint`.

### Lists

`.dex-list` (`ul`) with `li` rows, or `.dex-list-row` on any row element. States: `.is-selected` (accent wash plus a left bar) and `.is-done` (faint, struck through).

### Tags and status

- `.dex-tag` is a pill. Its color comes from `--dex-tag`, so set it inline from data: `style="--dex-tag: var(--dex-tag-3)"`, or a saved hex as-is.
- `.dex-status` is quiet status text; add `.is-good`, `.is-warn`, `.is-bad` or `.is-info` (these also work on `.dex-tag`).

### Cabinet data (fields, threads, notes, cu-tags)

Put `data-house="io|cu|ab|dx|tps"` on the card or row; that sets `--dex-house` for everything inside.

| piece | classes |
|---|---|
| key / value field | `.dex-cab-field` › `.dex-cab-key` + `.dex-cab-val` |
| thread (a › b › c) | `.dex-cab-thread`, with `.dex-cab-sep` between parts (colored by the house) |
| note card | `.dex-cab-note` › `.dex-cab-note-kicker`, `.dex-cab-note-title`, `.dex-cab-note-body` |
| CU tag | `.dex-cu-tag` (outlined in the house color) |

### Media and scrolling

- `.dex-media` (or any `img` inside it) never grows wider than its box. Every rom should also carry `img { max-width: 100%; height: auto; }`, which is what fixed ABUJO's Case-of-the-day photo blowing out.
- `.dex-scroll` gives a pane the skin's scrollbars.

## 4b. Roles and the shared shell (skinroles 20261119)

The full table is in `SHADE_SPEC.md`. In short:

- `dex-base.css` section 2b defines 142 `--dex-role-*` tokens: one per job (app, panel, card, field,
  pop-up, selection, title bar and its spine, tape and stamp, window buttons, buttons, tabs, cabinet drawer,
  head and tab, slips, pins, stamps, edges, radii, fonts). Each one is mapped from the core tokens.
- `dex-shell.css` (loaded by dsc-load.js v7 right after dex-base) draws the title bar, window buttons,
  `.dex-btn`, `.dex-field`, `.dex-tabs` and the `.dex-cab*`/`.dex-slip`/`.dex-pin`/`.dex-stamp` pieces from roles only.
  Every rule is scoped to `:root[data-dsc-skin]`, so "Rom's own look" never sees it.
- A skin answers the roles in its own `:root`. For a new skin, put them in `tokens.css`; the protected packs
  use `roms\_all.css`. That one place restyles every rom that reads roles.
- `tools\skin_lint.py <rom folder>` reports hard-coded colors, radii, fonts and shadows, rom tokens that no
  skin can reach (`unmapped`), and, with `--fallbacks`, literal `var()` fallbacks. Migrated roms: ABUJO, DATBOX, THE FILE CABINET and ROSEDOC MED (0).
- phxskin 20261120: `--dex-role-glow` (default `transparent`) is a lit screen's bloom color for a rom's own text or focus
  shadows; PHOSPHOR TERMINAL answers it. Glass Compost is migrated (0).
- srfmenu 20261120: menus and the desk have roles too (`--dex-role-menu*`, `--dex-role-data-mix` / `-data-ink`
  for a rom's maker color, `--dex-role-desk*`). The Surface's start menu, taskbar chips, dock search, view pins
  and CAB dock read them (see SHADE_SPEC.md "The Surface").

## 4c. Tints: one skin, several colorways (dsc-load v8, phxskin 20261120)

PHOSPHOR TERMINAL (elle.phx) carries Glass Compost's four terminal colorways. Any skin can do the same:

- List them in the skin's CSS, first = default: `:root { --dex-tints: green red amber blue; --dex-tint-label: "Phosphor"; }`.
- While that skin is painted, dsc-load puts `data-dsc-tint="<one>"` and `data-dsc-tints="<all>"` on `<html>`.
  The skin answers `:root[data-dsc-tint="red"] { ... }`, ideally by swapping only its own palette (`--phx-*`)
  that every role is built from. A skin without `--dex-tints` never gets the attributes.
- Which one is worn, strongest first: this window's pick (`localStorage "dsc-tint:<skin code>"`, so same-origin
  windows follow live, like the Surface's Plain grid), the desk's tint (the Surface sends `skin.tint` with every
  skin message), then the first. Never written to `active.json`, the launcher or a desk profile.
- Where she picks it: the Theme menu lists "Phosphor: Green / Red / ..." under the skins; the Surface's
  Settings > Skins dialog shows a Phosphor row under the skin in use (that one also re-tints every hosted rom);
  a rom can offer its own switch through `__dsc.tint(name)` (Glass Compost's BIOS/GRN/RED/AMB buttons do,
  BIOS = blue).
- API: `__dsc.tint()` current, `__dsc.tint("red")` picks, `__dsc.tint(null)` drops this window's pick,
  `__dsc.tints()` gives `{code, list, label, own, desk}`. Document event `dsc:tint` `{code, tint, tints, label}`.
- Off the desk (a Deck Host window that is not seated on the Surface) a rom can't hear the desk's tint; it uses
  its own pick or the skin's first.

## 5. Writing or forking a skin

1. Copy a source folder in `skin-packs\` (for example `NOTEBOOK`) to a new name. In `dsc.manifest`, give it a new `code` (`<maker>.<abc>`), `name` and `scheme`, and set `version: 1`.
2. `tokens.css`: set all 87 derived tokens in `:root`, then answer the `--dex-role-*` roles that should differ from the defaults (see `SHADE_SPEC.md`). That is enough for every rom that reads roles. Keep the accent block under `:root, html[data-maker]` if maker accents should never recolor it.
3. `roms\_all.css` (optional) sets the core tokens the derived set can't express (`--dex-ink-soft`, `--dex-border-soft`, `--dex-warn`, `--dex-good`, `--dex-tag-*`, fonts, `--dex-bg-image`) and any `--<code>-*` palette the skin's rom files use.
   - Add `--dex-makers: off;` to turn maker accents off for this skin; maker accents are a per-skin choice.
   - `@font-face` with `local()` or a bundled `.woff2` is fine.
4. `roms\<rom>.css` (optional): flourishes for one rom. Start every selector with `:root[data-dsc-skin]` and use the rom's prefixed classes and tokens only.
5. Pack it with `python pack_dsc.py <NAME>` to get `<NAME>.dsc` next to the folder, then install it from the desk's Theme menu, or copy the folder to `%LOCALAPPDATA%\DeckHost\skins\<NAME>.dsc\`.
6. Bump `version` whenever you change a skin. The loader adds it to every URL as `?v=`.
7. Live tweaking: run `__dsc.draft("key", "css text")` in a rom's console to try CSS on top of the skin. `__dsc.clearDrafts()` removes it.

## 6. Bringing a rom into the system (checklist)

1. Load `dsc-load.js` with `data-rom="<code>" data-pick`. Leave out `data-default="native"` so the rom follows the desk. "Rom's own look" stays available as an opt-out from the Theme menu.
2. Remove any separate look or theme switcher and its saved state. The Theme pick is the only saved look.
3. Prefix the rom's variables and classes with its code.
4. Move every literal color into prefixed tokens in `:root` (the native look), then add the `:root[data-dsc-skin]` block that maps them to `--dex-*`.
5. Use the components above for chrome, buttons, fields, panels, lists, tags and cabinet data, or point your own classes at the same tokens.
6. Build the same DOM under every skin. Any skin-specific dressing goes in `<skin>\roms\<rom>.css`.
7. Add `img { max-width: 100%; height: auto; }` and cap feature images with a token (ABUJO: `--abj-exhibit-w`).
8. Check it in DEX DARK, DEX LIGHT, one skin pack and Rom's own look. Then switch skins on the open page and back again; nothing should be left behind.

## 7. Who owns what

- `tokens.css` files are protected. Leave the existing ones alone and put new core values in `roms\_all.css`.
- DEX DARK and DEX LIGHT are fork-only: copy them to make a new skin rather than editing them.
- The desk style (DeckHost profile and layout) is a personal layer above skins and isn't covered here. mypi page styles are out of scope.
