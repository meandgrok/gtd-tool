# Rom themes (themes-p1)

A theme is a DEX skin: a `.dsc` (zip) with `dsc.manifest`, `tokens.css` and,
for rom-specific dressing, `roms/<romcode>.css`. Built-in skins sit here in
`ROM_DECK\skins\<NAME>.dsc\`; installed ones go to `%LOCALAPPDATA%\DeckHost\skins`.
The launcher (43170) serves both under `/skins/`.

`dsc-load.js` loads the skin. With `data-pick` on its tag a rom also gets its own
theme choice in the Deck Host menu (chip menu -> Theme):

- **Use system** (default)
  - seated on the Surface desk: follows the desk's skin (the profile skin), live
  - on its own (Deck Host window or a browser): follows Windows light/dark through
    `prefers-color-scheme`. Light = DEX_LIGHT (`cc.dxl`), dark = DEX_DARK (`cc.dex`)
- **a named skin** (DEX LIGHT, DEX DARK, then any other skin on the shelf) overrides
  the system flavor for this rom only
- **Install a theme...** picks a `.dsc` (native picker in Deck Host, a path prompt
  elsewhere), installs it into `DeckHost\skins` and switches this rom to it

The choice is kept per rom in that window's localStorage (`dsc-pick:<romcode>`).
It never writes the launcher's `active.json` or a desk profile skin.

## Adopting it in another rom

1. Add `data-pick` to the rom's loader tag, after its own CSS:

       <script src="http://127.0.0.1:43170/skins/dsc-load.js" data-rom="cc.tfc" data-pick></script>

2. Make sure the rom's chrome reads `var(--dex-*)` tokens and keeps a baked DEX_DARK
   `:root` as the fallback when the launcher is not running.
3. If the rom has its own local tokens or chrome dressing, add `roms/<romcode>.css`
   to each skin that should dress it (for example `DEX_LIGHT.dsc\roms\`,
   `skin-packs\DETECTIVE\roms\`).
4. Optional: set `window.DSC_ASK = function (title, label) { return Promise<string> }`
   so "Install a theme..." asks for a path in the rom's own themed modal instead of
   the browser's prompt (only used when there is no native .dsc picker).
5. If the rom builds its own `window.DECK_ROM_MENU_EXTRAS` array after load, push
   the folder back in: the loader adds one `Theme` folder object to that array.

The Theme folder is added automatically. A rom that owns its whole menu
(`window.DECK_ROM_MENU`) has to place it itself; ask `window.__dsc` for the
API: `pick(code|"system")`, `choice()`, `list()`, `refresh()`, `install(path?)`.

## Skin packs

`ROM_DECK\skin-packs\<NAME>\` holds the source of an installable skin set.
`python skin-packs\pack_dsc.py DETECTIVE` writes `skin-packs\DETECTIVE.dsc`.
DETECTIVE (`kronos.det`) is the ABUJO detective log book set; ROSEDOC MED
(`roms/cc.rdm.css`) is its first rom.
PHOSPHOR_TERMINAL (`elle.phx`) is Glass Compost's terminal look as a skin, with four
colorways (green, red, amber, blue) picked per window from the Theme menu, the Surface's
Skins dialog or GC's own house buttons (`--dex-tints`, see docs\SKIN_COMPONENTS.md 4c).
