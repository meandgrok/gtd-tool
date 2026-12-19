/* dsc-load.js - DEX skin loader (skins-p1) + per-rom theme picker (themes-p1).
 * <script src="http://127.0.0.1:43170/skins/dsc-load.js" data-rom="cc.tfc"></script>
 * placed AFTER the rom's own app.css. Asks for the active skin, then adds
 * tokens.css and roms/<romcode>.css (when the skin has one) at the end of <head>.
 * Always attaches the skin's tokens.css, including the default cc.dex (DEX_DARK),
 * so a rom can be bake-less. A baked DEX_DARK :root in the rom's own CSS is the
 * fallback when the launcher is absent (fetch fails, nothing is applied).
 * A rom seated under /rom/<id>/ on the Surface desk loads /skins/ from the desk
 * origin (profile skin), not from the launcher's active.json.
 * Any failure is silent and leaves DEX_DARK.
 * Served by the ROM Deck launcher (43170): /skins/active, /skins/<code>/...
 *
 * themes-p2: data-pick still opts into the Theme menu. Add data-default="native"
 * so a newly wired rom keeps its own baked look until she picks a skin (or
 * Follow system). Existing roms omit data-default and still default to system.
 * The menu is: Rom's own look, Follow system, then every skin on the shelf.
 *   <script src="/skins/dsc-load.js?v=5" data-rom="kronos.abj" data-pick data-default="native"></script>
 *
 * themes-p1, opt-in: add data-pick to the tag to give the rom its own theme choice.
 *   <script src="/skins/dsc-load.js" data-rom="cc.rdm" data-pick></script>
 *   (or the launcher: http://127.0.0.1:43170/skins/dsc-load.js). BASE is this script's
 *   directory, so a rom that serves /skins/ itself works over the LAN.
 * - adds a "Theme" folder to the Deck Host menu (window.DECK_ROM_MENU_EXTRAS):
 *   Use system, every skin on the shelf (DEX_LIGHT and DEX_DARK first), Install a theme...
 * - Without Deck Host, a click on [data-deck-menu] (the rom chip) opens the same
 *   Theme list in a plain-browser menu. Install stays in the Deck Host menu only.
 * - Rom's own look: no tokens.css / roms/*.css / makers.css; the rom's baked CSS stays.
 * - Follow system: on the Surface desk it follows the desk's skin (profile skin, live);
 *   on its own (Deck Host window or a browser) it follows Windows light/dark
 *   (prefers-color-scheme): light = DEX_LIGHT (cc.dxl), dark = DEX_DARK (cc.dex).
 * - a picked skin overrides the system flavor. The choice is kept per rom in this
 *   window's localStorage ("dsc-pick:<romcode>"). "native" and "system" are valid
 *   stored codes. It never writes active.json or the desk profile skin. Install
 *   copies a .dsc into DeckHost\skins (the launcher's install).
 * Install with no native picker asks for a path through window.DSC_ASK(title, label) when the
 * rom provides one (a themed in-app modal returning a Promise), else window.prompt.
 * Without data-pick nothing changes: the rom follows the launcher / desk skin as before.
 *
 * skinunify (20261119): while a skin is painted the order in <head> is
 *   #dsc-base cc.dex/dex-base.css  (42 core tokens + 87 derived + --dex-role-* + shared dex-* classes, zero specificity)
 *   #dsc-shell cc.dex/dex-shell.css (v7: shared title bar / buttons / cabinet pieces, built from --dex-role-*)
 *   #dsc-makers cc.dex/makers.css  (maker accents; a skin opts out with --dex-makers: off in roms/_all.css)
 *   #dsc-tokens <skin>/tokens.css
 *   #dsc-all <skin>/roms/_all.css  (optional: skin-wide extras every rom wears, e.g. NOTEBOOK, DETECTIVE)
 *   #dsc-rom <skin>/roms/<romcode>.css
 *   style#dsc-draft-* (live edits from a skin editor: __dsc.draft(key, css), always last)
 * Every paint fires document "dsc:change" {detail:{code,name,scheme,native}}. Roms must not
 * build or drop DOM per skin; a rom that recomputes colors (canvas, charts) listens for it.
 * Guide: ROM_DECK\skins\docs\SKIN_COMPONENTS.md
 *
 * skinfollow (v7, 20261119): ONE current skin = the Surface desk's profile skin.
 *   Every rom, seated on the desk or in its own Deck Host window, resolves "Follow" to it.
 *   Sources, strongest first (a weaker answer that arrives later never overwrites a stronger one):
 *     3 desk  : __dsc.apply() from the desk (desk-embed postMessage, Surface Use)
 *     2 desk  : GET <launcher>/skins/current (the launcher asks the desk over loopback),
 *               or <desk>/skins/active when seated under /rom/<id>/ (LAN)
 *     1 shelf : /skins/list "active" (the launcher's active.json) only while nothing better came
 *   Off the desk the rom re-asks on focus / when it becomes visible / every 5 s while visible,
 *   so a switch on the Surface reaches every open window. Windows light/dark is the last
 *   fallback only when neither the desk nor the launcher answers. active.json is never written.
 *   A per-rom pick (Theme menu) still overrides, and the menu says so: "Follow Surface".
 *
 * tints (v8, phxskin 20261120; v9 mindset-tint 20261120): one skin, several colorways
 *   (PHOSPHOR TERMINAL: green, red, amber, blue).
 *   A skin lists them in its CSS:  :root { --dex-tints: green red amber blue; --dex-tint-label: "Phosphor"; }
 *   The first is the default. While that skin is painted <html> carries data-dsc-tint="<one>" and
 *   data-dsc-tints="<all>", and the skin answers :root[data-dsc-tint="red"] { ... }. A skin without
 *   --dex-tints never gets the attributes. Which one is worn, strongest first:
 *     this window's pick  localStorage "dsc-tint:<profile>:<skin>" when a Surface mindset is known,
 *                         else the legacy "dsc-tint:<skin>" (Theme menu, Skins dialog, __dsc.tint).
 *                         The first time a mindset is seen, the legacy key is copied into its own key
 *                         so today's color is kept, then later picks write only the mindset key.
 *     the desk's          the Surface sends skin.tint with its skin (desk-embed -> __dsc.apply),
 *                         which is that mindset's saved colorway (data/tints.json)
 *     the skin's first
 *   API: __dsc.tint() -> current, __dsc.tint("red") picks, __dsc.tint(null) drops this window's pick;
 *   __dsc.profile(id) tells the loader which mindset owns the pick; __dsc.tints() ->
 *   {code, list, label, own, desk, profile}. Fires document "dsc:tint" {detail:{code, tint, tints, label}}.
 *   Never written to active.json, the launcher, a skin file, or tokens.css. */
(function () {
  "use strict";
  if (window.__dsc) return;
  var me = document.currentScript;
  var ROM = (me && me.getAttribute("data-rom")) || "";
  var PICK = !!(me && me.hasAttribute("data-pick"));
  var DEFAULT_PICK = ((me && me.getAttribute("data-default")) || "system").toLowerCase();
  if (DEFAULT_PICK !== "native" && DEFAULT_PICK !== "own") DEFAULT_PICK = "system";
  if (DEFAULT_PICK === "own") DEFAULT_PICK = "native";
  var BASE;
  try { BASE = new URL(".", me && me.src ? me.src : location.href).href; } catch (e) { return; }
  // Seated on the Surface desk: the desk relays /skins/ and uses the profile skin.
  if (/^\/rom\/[^/]+/.test(location.pathname)) {
    try { BASE = new URL("/skins/", location.origin + "/").href; } catch (e) {}
  }
  var DEF = "cc.dex";
  // skinfollow: where the one current skin is read from (see header)
  var SEATED_LAN = /^\/rom\/[^/]+/.test(location.pathname);
  // The launcher is where this script came from when a rom loads it across origins
  // (<script src="http://<launcher>/skins/dsc-load.js">), so it follows the launcher's real port.
  // A rom that serves its own copy (same origin) keeps the launcher's usual address.
  function launcherBase() {
    try {
      var u = new URL(me && me.src ? me.src : "", location.href);
      if (me && me.src && u.origin !== location.origin) return u.origin + "/skins/";
    } catch (e) {}
    return "http://127.0.0.1:43170/skins/";
  }
  var LAUNCHER = (me && me.getAttribute("data-launcher")) || launcherBase();
  var launcherFailed = false;
  // cc.spl: the shared text right-click menu (spelling, Add to dictionary, Cut/Copy/Paste) for every rom.
  // skins/spell/spell.js, from this script's /skins/ first, then the launcher's (served by spell_serve.py).
  (function loadSpell() {
    if (window.__spell || document.querySelector("script[data-dsc-spell]")) return;
    var tries = [BASE + "spell/spell.js"];
    if (LAUNCHER + "spell/spell.js" !== tries[0]) tries.push(LAUNCHER + "spell/spell.js");
    function at(i) {
      if (i >= tries.length || window.__spell) return;
      var s = document.createElement("script");
      s.src = tries[i]; s.async = true; s.setAttribute("data-dsc-spell", "");
      s.onload = function () { if (!window.__spell) { s.remove(); at(i + 1); } };
      s.onerror = function () { s.remove(); at(i + 1); };
      (document.head || document.documentElement).appendChild(s);
    }
    at(0);
  })();
  var FRAMED = false;
  try { FRAMED = window.parent !== window; } catch (e) { FRAMED = true; }
  var sysSkin = null, sysRank = 0;
  var seenRev = null; // livesheet: the launcher's sheet-save counter (/skins/current "rev")
  function takeSys(s, rank) {
    // a weaker source never overwrites a stronger one; same strength = newer wins
    if (!s || !s.code || rank < sysRank) return false;
    var same = sysSkin && sysSkin.code === s.code && (sysSkin.v || 1) === (s.v || 1);
    sysSkin = s; sysRank = rank;
    return !same;
  }
  function currentUrls() {
    // seated under /rom/<id>/ or the desk page itself: the desk origin answers for this profile
    if (SEATED_LAN || ROM === "cc.srf") return [BASE + "active"];
    if (launcherFailed) return [BASE + "active"];
    return [LAUNCHER + "current", BASE + "active"];
  }
  function fetchCurrent() {
    var urls = currentUrls();
    function at(i) {
      if (i >= urls.length) return Promise.resolve(null);
      return fetch(urls[i], { cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || !d.skin || !d.skin.code) return at(i + 1);
          // /skins/current says where it came from; /skins/active on the desk origin is the profile
          var desk = d.from ? d.from === "desk" : (SEATED_LAN || ROM === "cc.srf" || !!d.profile);
          if (d.profile) setTintProfile(d.profile);
          noteDeskTint(d.skin);
          if (d.rev != null) { // a sheet editor saved a file: re-read the sheets in place
            var moved = seenRev !== null && seenRev !== d.rev;
            seenRev = d.rev;
            if (moved) reloadSheets();
          }
          return { skin: d.skin, rank: desk ? 2 : 1 };
        })
        .catch(function () {
          if (urls[i] && urls[i].indexOf(LAUNCHER) === 0) launcherFailed = true;
          return at(i + 1);
        });
    }
    return at(0);
  }
  var NATIVE = "native";
  var MAKER = ROM.indexOf(".") > 0 ? ROM.split(".")[0] : "";
  // maker accents ride on cc.dex/makers.css, linked only while a skin is painted
  if (MAKER) document.documentElement.setAttribute("data-maker", MAKER);

  function link(id, href) {
    var el = document.getElementById(id);
    if (!href) { if (el) el.parentNode.removeChild(el); return; }
    if (!el) {
      el = document.createElement("link");
      el.rel = "stylesheet";
      el.id = id;
      // every finished skin sheet re-reads the skin's tints (a re-paint can reuse a sheet still loading)
      el.addEventListener("load", function () { if (tintRecheck) tintRecheck(); });
    }
    if ((el.getAttribute("data-dsc-href") || el.getAttribute("href")) !== href) {
      el.setAttribute("data-dsc-wait", "1");
      var done = function () { el.removeAttribute("data-dsc-wait"); };
      el.addEventListener("load", done, { once: true });
      el.addEventListener("error", done, { once: true });
      el.setAttribute("href", href);
      el.setAttribute("data-dsc-href", href); // the sheet's own address; a reload twin adds ?r= to the real href
    }
    document.head.appendChild(el); // keep tokens then rom override last in <head>
  }

  // livesheet: re-read the painted sheets in place after a sheet file was saved. Each sheet gets a twin
  // <link> (cache-buster) right after it; the old one is dropped only when the twin has loaded, so the
  // window never shows unstyled. A twin that fails to load is dropped and the old sheet stays.
  var SHEET_IDS = ["dsc-base", "dsc-shell", "dsc-makers", "dsc-tokens", "dsc-all", "dsc-rom"];
  function reloadSheets() {
    var stamp = String(new Date().getTime()), pending = 0, swapped = false;
    function settled() {
      pending -= 1;
      if (pending > 0 || !swapped) return;
      var de = document.documentElement, code = de.getAttribute("data-dsc-skin");
      if (tintRecheck) tintRecheck();
      if (code) changed({ code: code, name: de.getAttribute("data-theme") || code, scheme: de.getAttribute("data-scheme") }, false);
    }
    SHEET_IDS.forEach(function (id) {
      var old = document.getElementById(id);
      if (!old || !old.parentNode || old.hasAttribute("data-dsc-swap")) return;
      var want = old.getAttribute("data-dsc-href") || old.getAttribute("href");
      if (!want) return;
      var twin = document.createElement("link");
      twin.rel = "stylesheet";
      old.setAttribute("data-dsc-swap", "1");
      pending += 1;
      function finish(ok) {
        old.removeAttribute("data-dsc-swap");
        var same = (old.getAttribute("data-dsc-href") || old.getAttribute("href")) === want;
        if (ok && old.parentNode && same) {
          old.parentNode.removeChild(old);
          twin.id = id;
          twin.setAttribute("data-dsc-href", want);
          swapped = true;
        } else if (twin.parentNode) {
          twin.parentNode.removeChild(twin);
        }
        settled();
      }
      twin.addEventListener("load", function () { finish(true); }, { once: true });
      twin.addEventListener("error", function () { finish(false); }, { once: true });
      twin.setAttribute("href", want + (want.indexOf("?") < 0 ? "?" : "&") + "r=" + stamp);
      old.parentNode.insertBefore(twin, old.nextSibling);
    });
  }

  function drafts() {
    // live skin-editor drafts stay last so they win over the files they shadow
    var d = document.head.querySelectorAll("style[id^='dsc-draft-']");
    for (var i = 0; i < d.length; i++) document.head.appendChild(d[i]);
  }
  function changed(s, native) {
    try {
      document.dispatchEvent(new CustomEvent("dsc:change", { detail: {
        code: native ? NATIVE : s.code, name: native ? NATIVE : (s.name || s.code),
        scheme: native ? "" : (s.scheme === "light" ? "light" : "dark"), native: !!native
      } }));
    } catch (e) {}
  }
  function nomakersKey(s) { return "dsc-nomakers:" + s.code + ":" + (s.v || 1); }
  function makersOff(s) { try { return sessionStorage.getItem(nomakersKey(s)) === "1"; } catch (e) { return false; } }
  function watchMakers(s) {
    // a skin opts out of maker accents with :root { --dex-makers: off; } in roms/_all.css
    var el = document.getElementById("dsc-all");
    if (!el) return;
    function check() {
      if (document.documentElement.getAttribute("data-dsc-skin") !== s.code) return;
      var off = getComputedStyle(document.documentElement).getPropertyValue("--dex-makers").trim() === "off";
      try { sessionStorage.setItem(nomakersKey(s), off ? "1" : "0"); } catch (e) {}
      if (off) link("dsc-makers", "");
    }
    if (el.sheet) check();
    else el.addEventListener("load", check, { once: true });
  }

  // ---------- tints (v8 / v9): a skin's colorways, see header ----------
  var TINT_RE = /^[a-z0-9-]{1,24}$/;
  var TINT_PROFILE_RE = /^[a-z0-9][a-z0-9-]{0,23}$/;
  var tintSkin = null, tintList = [], tintLabel = "", deskTint = {}, tintHook = null, tintRecheck = null;
  var tintProfile = "";
  function setTintProfile(pid) {
    var p = String(pid || "").trim().toLowerCase();
    if (!TINT_PROFILE_RE.test(p)) return false;
    if (p === tintProfile) return false;
    tintProfile = p;
    return true;
  }
  function legacyTintKey(code) { return "dsc-tint:" + code; }
  function tintKey(code) { return tintProfile ? "dsc-tint:" + tintProfile + ":" + code : legacyTintKey(code); }
  function ownTint(code) {
    try {
      var t = localStorage.getItem(tintKey(code)) || "";
      if (TINT_RE.test(t)) return t;
      // first load of this mindset: keep today's shared color as this mindset's own
      if (tintProfile) {
        var legacy = localStorage.getItem(legacyTintKey(code)) || "";
        if (TINT_RE.test(legacy)) {
          try { localStorage.setItem(tintKey(code), legacy); } catch (e2) {}
          return legacy;
        }
      }
      return "";
    } catch (e) { return ""; }
  }
  function noteDeskTint(s) {
    // only a skin that carries .tint speaks for the desk; /skins/active answers (no tint) never clear it
    if (s && s.code && Object.prototype.hasOwnProperty.call(s, "tint")) {
      var t = String(s.tint || "");
      t = TINT_RE.test(t) ? t : "";
      deskTint[s.code] = t;
      // on the desk, keep this mindset's stored pick in sync with the saved desk color
      if (t && tintProfile && ROM === "cc.srf") {
        try { localStorage.setItem(tintKey(s.code), t); } catch (e) {}
      }
      return true;
    }
    return false;
  }
  function currentTint() {
    if (!tintSkin || !tintList.length) return "";
    var code = tintSkin.code;
    var t;
    // ARS-7: on the desk, the mindset record (deskTint, from /skins/active) is the
    // source of truth. A stale localStorage pick on another origin (the iPad LAN
    // door vs 127.0.0.1) must not paint the default green over the saved color.
    if (ROM === "cc.srf" && Object.prototype.hasOwnProperty.call(deskTint, code)) {
      t = deskTint[code] || "";
    } else {
      t = ownTint(code) || deskTint[code] || "";
    }
    return tintList.indexOf(t) >= 0 ? t : tintList[0];
  }
  function paintTint(fire, picked) {
    var de = document.documentElement;
    var t = currentTint();
    if (t) {
      de.setAttribute("data-dsc-tint", t);
      de.setAttribute("data-dsc-tints", tintList.join(" "));
    } else {
      de.removeAttribute("data-dsc-tint");
      de.removeAttribute("data-dsc-tints");
    }
    if (tintHook) tintHook();
    if (fire === false) return;
    try {
      document.dispatchEvent(new CustomEvent("dsc:tint", { detail: {
        code: tintSkin ? tintSkin.code : "", tint: t, tints: tintList.slice(), label: tintLabel,
        picked: !!picked
      } }));
    } catch (e) {}
  }
  function tintsCacheKey(s) { return "dsc-tints:" + s.code + ":" + (s.v || 1); }
  function listFromSkin(s) {
    var out = [], raw = s && s.tints, i, x;
    if (raw && raw.length) {
      for (i = 0; i < raw.length; i++) {
        x = String(raw[i] || "").trim().toLowerCase();
        if (TINT_RE.test(x) && out.indexOf(x) < 0) out.push(x);
      }
    }
    return { list: out, label: String((s && (s.tintLabel || s["tint-label"])) || "").trim() };
  }
  function parseTintsCss(text) {
    var list = [], label = "", m, n, parts, i, x;
    if (!text) return { list: list, label: label };
    m = text.match(/--dex-tints\s*:\s*([^;}\n]+)/);
    if (m) {
      parts = m[1].trim().split(/[\s,]+/);
      for (i = 0; i < parts.length; i++) {
        x = parts[i].trim().toLowerCase();
        if (TINT_RE.test(x) && list.indexOf(x) < 0) list.push(x);
      }
    }
    n = text.match(/--dex-tint-label\s*:\s*("[^"]*"|'[^']*'|[^;}\n]+)/);
    if (n) label = n[1].trim().replace(/^["']|["']$/g, "");
    return { list: list, label: label };
  }
  function takeList(list, label) {
    if (!list || !list.length) return false;
    tintList = list.slice();
    if (label) tintLabel = label;
    return true;
  }
  function readComputedTints() {
    var cs = getComputedStyle(document.documentElement);
    var raw = cs.getPropertyValue("--dex-tints").trim();
    var list = raw ? raw.split(/[\s,]+/).filter(function (x) { return TINT_RE.test(x); }) : [];
    var label = cs.getPropertyValue("--dex-tint-label").trim().replace(/^["']|["']$/g, "");
    return { list: list, label: label };
  }
  function readSheetCss(el) {
    try {
      var sheet = el && el.sheet;
      if (!sheet) return "";
      var text = "", rules = sheet.cssRules || sheet.rules || [], i;
      for (i = 0; i < rules.length; i++) text += (rules[i].cssText || "") + "\n";
      return text;
    } catch (e) { return ""; }
  }
  function cacheTints(s) {
    // never cache an empty read: iOS Safari can miss --dex-tints on the first layout
    if (!tintList.length) return;
    try { sessionStorage.setItem(tintsCacheKey(s), JSON.stringify({ list: tintList, label: tintLabel })); } catch (e) {}
  }
  function watchTints(s) {
    tintSkin = s;
    // a skin version seen before in this session paints its tint at once (no flash)
    var c = null;
    try { c = JSON.parse(sessionStorage.getItem(tintsCacheKey(s)) || "null"); } catch (e) { c = null; }
    tintList = c && c.list && c.list.length ? c.list : [];
    tintLabel = c && c.label ? c.label : "";
    var declared = listFromSkin(s);
    if (!tintList.length && declared.list.length) takeList(declared.list, declared.label);
    paintTint(false);
    var seen = null, tries = 0;
    function applyParsed(p) {
      if (tintSkin !== s || document.documentElement.getAttribute("data-dsc-skin") !== s.code) return;
      if (p && p.list && p.list.length) takeList(p.list, p.label);
      cacheTints(s);
      var key = tintList.join(" ") + "|" + tintLabel + "|" + currentTint();
      paintTint(key !== seen);
      seen = key;
    }
    function check() {
      if (tintSkin !== s || document.documentElement.getAttribute("data-dsc-skin") !== s.code) return;
      applyParsed(readComputedTints());
      if (tintList.length) return;
      applyParsed(parseTintsCss(readSheetCss(document.getElementById("dsc-tokens"))));
      if (tintList.length) return;
      if (declared.list.length) { applyParsed(declared); return; }
      var el = document.getElementById("dsc-tokens");
      if (el && el.href && tries <= 6) {
        fetch(el.href).then(function (r) { return r.ok ? r.text() : ""; }).then(function (text) {
          applyParsed(parseTintsCss(text));
        }).catch(function () {});
      }
    }
    tintRecheck = check;
    function retry() {
      tries += 1;
      check();
      if (tintList.length || tries >= 6) return;
      setTimeout(retry, tries < 3 ? 50 : 200);
    }
    var els = [document.getElementById("dsc-tokens"), document.getElementById("dsc-all")];
    var left = 0;
    function one() { left -= 1; if (left <= 0) retry(); }
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      if (!el || !el.hasAttribute("data-dsc-wait")) continue;
      left += 1;
      el.addEventListener("load", one, { once: true });
      el.addEventListener("error", one, { once: true });
    }
    if (!left) retry();
    if (typeof requestAnimationFrame === "function") requestAnimationFrame(function () { check(); });
  }
  function dropTints() {
    var had = !!(tintSkin || tintList.length);
    tintSkin = null; tintList = []; tintLabel = ""; tintRecheck = null;
    paintTint(had);
  }
  window.addEventListener("storage", function (e) {
    if (!tintSkin || !e.key) return;
    if (e.key === tintKey(tintSkin.code) || e.key === legacyTintKey(tintSkin.code)) paintTint(true);
  });

  function paintNative() {
    link("dsc-base", "");
    link("dsc-shell", "");
    link("dsc-tokens", "");
    link("dsc-all", "");
    link("dsc-rom", "");
    link("dsc-makers", "");
    var de = document.documentElement;
    de.setAttribute("data-theme", "native");
    de.setAttribute("data-dsc-pick", "native");
    de.removeAttribute("data-scheme");
    de.removeAttribute("data-dsc-skin");
    dropTints();
    drafts();
    changed(null, true);
  }

  function paint(s) {
    var de = document.documentElement;
    if (!s || !s.code || s.code === NATIVE) {
      paintNative();
      return;
    }
    var root = BASE + encodeURIComponent(s.code) + "/";
    var v = "?v=" + encodeURIComponent(String(s.v || 1));
    var all = !!(s.roms && s.roms.indexOf("_all") >= 0);
    de.setAttribute("data-dsc-skin", s.code);
    link("dsc-base", BASE + "cc.dex/dex-base.css?v=5");
    link("dsc-shell", BASE + "cc.dex/dex-shell.css?v=1");
    link("dsc-makers", all && makersOff(s) ? "" : BASE + "cc.dex/makers.css?v=1");
    link("dsc-tokens", root + "tokens.css" + v);
    link("dsc-all", all ? root + "roms/_all.css" + v : "");
    var mine = ROM && s.roms && s.roms.indexOf(ROM) >= 0;
    link("dsc-rom", mine ? root + "roms/" + ROM + ".css" + v : "");
    de.setAttribute("data-theme", s.name || s.code);
    de.setAttribute("data-scheme", s.scheme === "light" ? "light" : "dark");
    if (all) watchMakers(s);
    watchTints(s);
    drafts();
    changed(s, false);
  }

  // skin editor hook: __dsc.draft("tokens", css) puts css last in <head>; draft(key, null) drops it.
  function draft(key, css) {
    var id = "dsc-draft-" + String(key || "x").replace(/[^A-Za-z0-9_-]/g, "_");
    var el = document.getElementById(id);
    if (css === null || css === undefined) { if (el) el.parentNode.removeChild(el); return; }
    if (!el) { el = document.createElement("style"); el.id = id; }
    el.textContent = String(css);
    document.head.appendChild(el);
  }
  function clearDrafts() {
    var d = document.head.querySelectorAll("style[id^='dsc-draft-']");
    for (var i = 0; i < d.length; i++) d[i].parentNode.removeChild(d[i]);
  }

  // skinfollow: off the desk, re-ask the one current skin when the window comes back and while visible
  function watchDesk(ask) {
    if (SEATED_LAN || FRAMED || ROM === "cc.srf") return; // the desk and its seats hear Use directly
    var busy = false;
    function again() {
      if (busy || document.visibilityState === "hidden") return;
      busy = true;
      Promise.resolve(ask()).then(function () { busy = false; }, function () { busy = false; });
    }
    window.addEventListener("focus", again);
    document.addEventListener("visibilitychange", again);
    setInterval(again, 5000);
  }
  function load() {
    return fetchCurrent().then(function (c) {
      if (c && takeSys(c.skin, c.rank)) paint(sysSkin);
    });
  }

  window.__dsc = {
    apply: function (s) {
      var told = noteDeskTint(s);
      if (takeSys(s, 3)) paint(sysSkin);
      else if (told && tintSkin) paintTint(true);
    },
    tint: function (t) {
      if (!arguments.length) return currentTint();
      if (!tintSkin) return "";
      try {
        if (t === null || t === "" || t === "follow") {
          localStorage.removeItem(tintKey(tintSkin.code));
          if (ROM === "cc.srf") deskTint[tintSkin.code] = "";
        } else if (tintList.indexOf(String(t)) >= 0) {
          localStorage.setItem(tintKey(tintSkin.code), String(t));
          // never write the legacy shared key once a mindset is known
          if (ROM === "cc.srf") deskTint[tintSkin.code] = String(t);
        } else return currentTint();
      } catch (e) {}
      paintTint(true, true);
      return currentTint();
    },
    profile: function (p) {
      if (!arguments.length) return tintProfile;
      if (setTintProfile(p) && tintSkin) paintTint(true);
      return tintProfile;
    },
    tints: function () {
      var code = tintSkin ? tintSkin.code : "";
      return { code: code, list: tintList.slice(), label: tintLabel,
        own: code ? ownTint(code) : "", desk: code ? (deskTint[code] || "") : "",
        profile: tintProfile };
    },
    reload: load, reloadSheets: reloadSheets, rom: ROM, draft: draft, clearDrafts: clearDrafts, version: 10
  };
  if (!PICK) { load(); watchDesk(load); return; }

  // ---------- themes-p1: per-rom pick ----------
  var KEY = "dsc-pick:" + (ROM || location.host);
  // cc.srf is the desk page itself (pathname is "/", not /rom/); Follow system = profile skin.
  var ON_DESK = !!window.__DESK_EMBED || /^\/rom\/[^/]+/.test(location.pathname) || ROM === "cc.srf";
  var FLAVOR = { light: "cc.dxl", dark: DEF };
  var STOCK = {
    "cc.dex": { code: "cc.dex", name: "DEX_DARK", scheme: "dark", builtin: true, roms: [], v: 1 },
    "cc.dxl": { code: "cc.dxl", name: "DEX_LIGHT", scheme: "light", builtin: true, roms: [], v: 1 }
  };
  var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  var shelf = [];      // /skins/list
  var shelfRead = false;

  function readPick() {
    try {
      var raw = localStorage.getItem(KEY);
      if (!raw) return null;
      var p = JSON.parse(raw);
      return p && p.code ? p : null;
    } catch (e) { return null; }
  }
  function writePick(s) {
    try {
      if (!s) localStorage.removeItem(KEY);
      else localStorage.setItem(KEY, JSON.stringify({
        code: s.code, name: s.name, scheme: s.scheme, roms: s.roms || [], v: s.v || 1
      }));
    } catch (e) {}
  }
  function onShelf(code) {
    for (var i = 0; i < shelf.length; i++) if (shelf[i].code === code) return shelf[i];
    return null;
  }
  function osFlavor() { return mq && !mq.matches ? "light" : "dark"; }
  function systemSkin() {
    // skinfollow: Follow = the Surface skin everywhere; Windows flavor only when nobody answered
    if (sysSkin) return (shelfRead && onShelf(sysSkin.code)) || sysSkin;
    if (ON_DESK || FRAMED) return null; // wait for the desk
    if (!followAsked) return null;      // first ask still in flight: paint nothing yet
    var code = FLAVOR[osFlavor()];
    return onShelf(code) || STOCK[code];
  }
  var followAsked = false;
  function isNativePick(p) { return !!(p && (p.code === NATIVE || p.code === "own")); }
  function isSystemPick(p) { return !!(p && p.code === "system"); }
  function resolve() {
    var p = readPick();
    var de = document.documentElement;
    if (isNativePick(p) || (!p && DEFAULT_PICK === NATIVE)) {
      de.setAttribute("data-dsc-pick", "native");
      paintNative();
      return;
    }
    if (p && !isSystemPick(p)) {
      var live = shelfRead ? onShelf(p.code) : p;
      if (live) {
        de.setAttribute("data-dsc-pick", live.code);
        paint(live);
        return;
      }
      writePick(null); // that skin left the shelf: back to default
    }
    de.setAttribute("data-dsc-pick", "system");
    var s = systemSkin();
    if (s) paint(s);
  }

  // the launcher / desk hand us their skin through apply (desk-embed, Surface Use)
  window.__dsc.apply = function (s) { noteDeskTint(s); takeSys(s, 3); resolve(); };
  window.__dsc.paint = paint;
  window.__dsc.pick = function (code) {
    if (!code || code === "system") {
      // persist "system" when the tag default is native, so Follow system sticks
      if (DEFAULT_PICK === NATIVE) writePick({ code: "system", name: "system" });
      else writePick(null);
    } else if (code === NATIVE || code === "own") {
      writePick({ code: NATIVE, name: "native" });
    } else {
      var s = onShelf(code);
      if (!s) return false;
      writePick(s);
    }
    resolve();
    return true;
  };
  window.__dsc.choice = function () {
    var p = readPick();
    if (isNativePick(p) || (!p && DEFAULT_PICK === NATIVE)) return NATIVE;
    if (!p || isSystemPick(p)) return "system";
    return p.code;
  };
  window.__dsc.list = function () { return shelf.slice(); };
  window.__dsc.refresh = refresh;
  window.__dsc.install = install;

  if (mq) {
    var onOs = function () { if (!ON_DESK && sysRank === 0 && window.__dsc.choice() === "system") resolve(); };
    if (mq.addEventListener) mq.addEventListener("change", onOs);
    else if (mq.addListener) mq.addListener(onOs);
  }

  // ---------- Deck Host menu: Theme folder ----------
  var folder = { label: "Theme", items: [] };
  function label(s) { return String(s.name || s.code).replace(/_/g, " "); }
  function tick(on, text) { return (on ? "\u2713  " : "\u2003 ") + text; }
  function rank(s) { return s.code === "cc.dxl" ? 0 : s.code === DEF ? 1 : 2; }
  function fillFolder() {
    var items = folder.items;
    items.length = 0;
    items.push({
      labelFn: function () { return tick(window.__dsc.choice() === NATIVE, "Rom's own look"); },
      run: function () { window.__dsc.pick(NATIVE); }
    });
    items.push({
      labelFn: function () {
        return tick(window.__dsc.choice() === "system", "Follow Surface");
      },
      run: function () { window.__dsc.pick("system"); }
    });
    items.push({ sep: true });
    var list = shelf.length ? shelf.slice() : [STOCK["cc.dxl"], STOCK[DEF]];
    list.sort(function (a, b) { return rank(a) - rank(b) || label(a).localeCompare(label(b)); });
    list.forEach(function (s) {
      items.push({
        labelFn: function () { return tick(window.__dsc.choice() === s.code, label(s)); },
        run: function () { window.__dsc.pick(s.code); }
      });
    });
    // tints (v8): the painted skin's colorways, when it has any
    if (tintSkin && tintList.length) {
      var tl = tintLabel || "Tint";
      items.push({ sep: true });
      tintList.forEach(function (t) {
        items.push({
          labelFn: function () { return tick(currentTint() === t, tl + ": " + t.charAt(0).toUpperCase() + t.slice(1)); },
          run: function () { window.__dsc.tint(t); }
        });
      });
      if (ON_DESK && tintSkin && Object.prototype.hasOwnProperty.call(deskTint, tintSkin.code)) {
        items.push({
          labelFn: function () { return tick(!ownTint(tintSkin ? tintSkin.code : ""), tl + ": follow Surface"); },
          run: function () { window.__dsc.tint(null); }
        });
      }
    }
    items.push({ sep: true });
    items.push({ label: "Install a theme\u2026", run: function () { install(); } });
  }
  function hookMenu() {
    var x = window.DECK_ROM_MENU_EXTRAS;
    if (!x || !x.push) x = window.DECK_ROM_MENU_EXTRAS = [];
    if (x.indexOf(folder) < 0) x.push(folder);
  }

  function refresh() {
    return fetch(BASE + "list", { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.skins) return;
        shelf = d.skins;
        shelfRead = true;
        if (d.profile) setTintProfile(d.profile);
        if (d.active) noteDeskTint(d.active);
        if (d.active && d.active.code) takeSys(d.active, (SEATED_LAN || ROM === "cc.srf" || d.profile) ? 2 : 1);
        fillFolder();
        resolve();
      })
      .catch(function () {});
  }

  function note(text) {
    var el = document.getElementById("dsc-note");
    if (!el) {
      el = document.createElement("div");
      el.id = "dsc-note";
      el.setAttribute("role", "status");
      el.style.cssText = "position:fixed;left:50%;bottom:28px;transform:translateX(-50%);z-index:2147483003;" +
        "max-width:min(460px,90vw);padding:8px 14px;border-radius:var(--dex-radius,8px);" +
        "background:var(--dex-panel,#12151e);color:var(--dex-ink,#e4e8f0);" +
        "border:1px solid var(--dex-menu-rule,rgba(120,140,200,.3));box-shadow:var(--dex-pop-shadow,0 8px 24px rgba(0,0,0,.35));" +
        "font:13px/1.35 var(--dex-font,system-ui,sans-serif)";
      document.body.appendChild(el);
    }
    el.textContent = text;
    el.hidden = false;
    clearTimeout(note.t);
    note.t = setTimeout(function () { el.hidden = true; }, 4200);
  }

  // In-page "type a path" dialog (themed from the --dex-* tokens) for a rom with no window.DSC_ASK.
  // Resolves the typed text, or "" on Cancel / Esc / a click outside. Never the browser's prompt().
  function askPath(title, label) {
    return new Promise(function (resolve) {
      var opener = document.activeElement;
      var back = document.createElement("div");
      back.id = "dsc-ask";
      back.style.cssText = "position:fixed;left:0;top:0;right:0;bottom:0;z-index:2147483004;display:flex;" +
        "align-items:center;justify-content:center;padding:12px;background:rgba(0,0,0,.5)";
      var box = document.createElement("form");
      box.setAttribute("role", "dialog");
      box.setAttribute("aria-modal", "true");
      box.setAttribute("aria-labelledby", "dsc-ask-title");
      box.style.cssText = "width:min(440px,100%);padding:14px;border-radius:var(--dex-radius,8px);" +
        "background:var(--dex-panel,#12151e);color:var(--dex-ink,#e4e8f0);" +
        "border:1px solid var(--dex-menu-rule,rgba(120,140,200,.3));box-shadow:var(--dex-pop-shadow,0 8px 24px rgba(0,0,0,.35));" +
        "font:13px/1.35 var(--dex-font,system-ui,sans-serif)";
      var h = document.createElement("div");
      h.id = "dsc-ask-title";
      h.textContent = title;
      h.style.cssText = "font-weight:600;margin-bottom:4px";
      var lab = document.createElement("label");
      lab.textContent = label;
      lab.style.cssText = "display:block;opacity:.8;margin-bottom:8px";
      var inp = document.createElement("input");
      inp.type = "text";
      inp.autocomplete = "off";
      inp.spellcheck = false;
      inp.setAttribute("aria-label", label);
      inp.style.cssText = "box-sizing:border-box;width:100%;padding:7px 8px;margin-bottom:12px;font:inherit;" +
        "color:inherit;background:transparent;border:1px solid var(--dex-menu-rule,rgba(120,140,200,.45));border-radius:4px";
      var row = document.createElement("div");
      row.style.cssText = "display:flex;gap:8px;justify-content:flex-end";
      function btn(text, type) {
        var b = document.createElement("button");
        b.type = type;
        b.textContent = text;
        b.style.cssText = "min-height:32px;padding:4px 14px;font:inherit;color:inherit;cursor:pointer;" +
          "background:transparent;border:1px solid var(--dex-menu-rule,rgba(120,140,200,.45));border-radius:4px";
        return b;
      }
      var no = btn("Cancel", "button");
      var yes = btn("Install", "submit");
      row.appendChild(no); row.appendChild(yes);
      box.appendChild(h); box.appendChild(lab); box.appendChild(inp); box.appendChild(row);
      back.appendChild(box);
      function done(v) {
        document.removeEventListener("keydown", onKey, true);
        if (back.parentNode) back.parentNode.removeChild(back);
        try { if (opener && opener.focus) opener.focus(); } catch (e) {}
        resolve(v);
      }
      function onKey(e) {
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); done(""); }
        else if (e.key === "Tab") {
          var els = [inp, no, yes], i = els.indexOf(document.activeElement);
          e.preventDefault();
          els[e.shiftKey ? (i <= 0 ? els.length - 1 : i - 1) : (i + 1) % els.length].focus();
        }
      }
      box.addEventListener("submit", function (e) { e.preventDefault(); done(inp.value); });
      no.addEventListener("click", function () { done(""); });
      back.addEventListener("pointerdown", function (e) { if (e.target === back) done(""); });
      document.addEventListener("keydown", onKey, true);
      (document.body || document.documentElement).appendChild(back);
      inp.focus();
    });
  }

  // Install: Deck Host's native .dsc picker when there is one, else ask for the path.
  function install(path) {
    var host = window.pywebview && window.pywebview.api;
    var got = path ? Promise.resolve(path)
      : host && host.pick_skin ? Promise.resolve(host.pick_skin()).catch(function () { return ""; })
      : Promise.resolve("");
    return got.then(function (p) {
      p = String(p || "").trim();
      if (p || path) return p;
      // a rom may ask in its own themed modal: window.DSC_ASK(title, label) -> Promise<string>
      if (typeof window.DSC_ASK === "function") {
        return Promise.resolve(window.DSC_ASK("Install a theme", "The full path to a .dsc file"))
          .then(function (v) { return String(v || "").trim(); });
      }
      return askPath("Install a theme", "The full path to a .dsc file");
    }).then(function (p) {
      p = String(p || "").replace(/^"(.*)"$/, "$1");
      if (!p) return null;
      note("Installing\u2026");
      return fetch(BASE + "install", {
        method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ path: p })
      }).then(function (r) { return r.json(); }).then(function (j) {
        if (!j || !j.ok) { note((j && j.error) || "Not installed."); return j; }
        return refresh().then(function () {
          window.__dsc.pick(j.code);
          note("Installed " + String(j.name || j.code).replace(/_/g, " ") + " and switched to it.");
          return j;
        });
      });
    }).catch(function () { note("Couldn't install that theme."); return null; });
  }

  fillFolder();
  tintHook = fillFolder;
  hookMenu();
  hookChip();
  resolve();   // a saved pick paints at once; Follow waits for the desk's answer
  function follow() {
    return fetchCurrent().then(function (c) {
      var first = !followAsked;
      followAsked = true;
      var moved = c ? takeSys(c.skin, c.rank) : false;
      if (moved || first) resolve();
    });
  }
  follow();
  refresh();   // the shelf: names for the menu, current versions and roms/ lists
  watchDesk(follow);
  // skinfollow: the launcher's list "active" (active.json) only counts while the desk has not
  // answered (rank 1); the desk's own word (rank 2/3) is never overwritten by it.

  // ---------- plain-browser Theme menu (the chip, when Deck Host is not there) ----------
  function inDeckHost() {
    var de = document.documentElement;
    return !!(de && de.classList.contains("deck-host-integrated")) ||
      !!(document.body && document.body.classList.contains("deck-host-integrated")) ||
      !!document.getElementById("deck-host-menu");
  }
  function ensurePickCss() {
    if (document.getElementById("dsc-pick-css")) return;
    var st = document.createElement("style");
    st.id = "dsc-pick-css";
    st.textContent =
      "#dsc-pick-menu{position:fixed;z-index:2147483002;min-width:180px;padding:4px 0;" +
      "background:var(--dex-panel,#12151e);color:var(--dex-ink,#e4e8f0);" +
      "border:1px solid var(--dex-menu-rule,var(--dex-cap-rule,rgba(120,140,200,.3)));" +
      "border-radius:var(--dex-radius,6px);box-shadow:var(--dex-menu-shadow,0 12px 32px rgba(0,0,0,.55));" +
      "font:13px/1.3 var(--dex-font,system-ui,sans-serif)}" +
      "#dsc-pick-menu[hidden]{display:none}" +
      "#dsc-pick-menu button{display:block;width:100%;min-height:44px;padding:10px 16px;border:0;background:transparent;" +
      "color:inherit;text-align:left;font:inherit;cursor:pointer}" +
      "#dsc-pick-menu button:hover,#dsc-pick-menu button:focus{background:var(--dex-hover,rgba(90,138,176,.15));outline:none}" +
      "#dsc-pick-menu .dsc-pick-sep{height:1px;margin:4px 8px;background:var(--dex-menu-rule,var(--dex-cap-rule,rgba(120,140,200,.3)))}" +
      "@media (max-width:640px){" +
      "#dsc-pick-menu{max-width:calc(100vw - 16px - env(safe-area-inset-left,0px) - env(safe-area-inset-right,0px));" +
      "max-height:calc(100dvh - 16px - env(safe-area-inset-top,0px) - env(safe-area-inset-bottom,0px));" +
      "overflow:auto;-webkit-overflow-scrolling:touch}" +
      "#dsc-pick-menu button{min-height:44px;padding:10px 16px;font-size:16px}" +
      "}";
    document.head.appendChild(st);
  }
  function closePick() {
    var el = document.getElementById("dsc-pick-menu");
    if (el) el.hidden = true;
    var chips = document.querySelectorAll("[data-deck-menu]");
    for (var i = 0; i < chips.length; i++) chips[i].setAttribute("aria-expanded", "false");
  }
  function standaloneItems() {
    fillFolder();
    var out = [];
    var items = folder.items;
    for (var i = 0; i < items.length; i++) {
      var it = items[i];
      var lab = it.label || "";
      if (it.labelFn) {
        try { lab = it.labelFn(); } catch (e) { lab = it.label || ""; }
      }
      if (/^Install a theme/.test(String(lab).replace(/^[\u2713\u2003\s]+/, ""))) continue;
      out.push(it);
    }
    while (out.length && out[out.length - 1].sep) out.pop();
    return out;
  }
  function openPick(chip) {
    ensurePickCss();
    var el = document.getElementById("dsc-pick-menu");
    if (!el) {
      el = document.createElement("div");
      el.id = "dsc-pick-menu";
      el.setAttribute("role", "menu");
      document.body.appendChild(el);
    }
    el.innerHTML = "";
    standaloneItems().forEach(function (it) {
      if (it.sep) {
        var sep = document.createElement("div");
        sep.className = "dsc-pick-sep";
        sep.setAttribute("role", "separator");
        el.appendChild(sep);
        return;
      }
      var btn = document.createElement("button");
      btn.type = "button";
      btn.setAttribute("role", "menuitem");
      btn.textContent = it.labelFn ? it.labelFn() : (it.label || "");
      btn.addEventListener("click", function (ev) {
        ev.preventDefault();
        ev.stopPropagation();
        closePick();
        if (it.run) it.run();
      });
      el.appendChild(btn);
    });
    el.hidden = false;
    var r = chip.getBoundingClientRect();
    var top = r.bottom + 6;
    var left = r.left;
    el.style.top = "0px";
    el.style.left = "0px";
    var mw = el.offsetWidth || 180;
    var mh = el.offsetHeight || 0;
    if (left + mw > window.innerWidth - 8) left = Math.max(8, window.innerWidth - mw - 8);
    if (top + mh > window.innerHeight - 8) top = Math.max(8, r.top - mh - 6);
    el.style.top = top + "px";
    el.style.left = left + "px";
    chip.setAttribute("aria-haspopup", "menu");
    chip.setAttribute("aria-expanded", "true");
  }
  function themeChipOf(el) {
    if (!el || !el.closest) return null;
    if (document.querySelector("[data-dsc-pick-chip]")) return el.closest("[data-dsc-pick-chip]");
    return el.closest("[data-deck-menu]");
  }
  function hookChip() {
    document.addEventListener("click", function (e) {
      if (inDeckHost()) return;
      var t = e.target;
      if (!t || !t.closest) return;
      var chip = themeChipOf(t);
      var menu = document.getElementById("dsc-pick-menu");
      if (chip) {
        e.preventDefault();
        e.stopPropagation();
        if (menu && !menu.hidden && chip.getAttribute("aria-expanded") === "true") closePick();
        else openPick(chip);
        return;
      }
      if (menu && !menu.hidden && !menu.contains(t)) closePick();
    });
    document.addEventListener("keydown", function (e) {
      if (inDeckHost()) return;
      if (e.key === "Escape") { closePick(); return; }
      var chip = themeChipOf(e.target);
      if (!chip) return;
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        var menu = document.getElementById("dsc-pick-menu");
        if (menu && !menu.hidden && chip.getAttribute("aria-expanded") === "true") closePick();
        else openPick(chip);
      }
    });
    function armChips() {
      if (inDeckHost()) return;
      var chips = document.querySelectorAll("[data-dsc-pick-chip]");
      if (!chips.length) chips = document.querySelectorAll("[data-deck-menu]");
      for (var i = 0; i < chips.length; i++) {
        var c = chips[i];
        if (!c.hasAttribute("tabindex")) c.setAttribute("tabindex", "0");
        c.setAttribute("aria-haspopup", "menu");
        if (!c.getAttribute("aria-expanded")) c.setAttribute("aria-expanded", "false");
        if (!c.getAttribute("role")) c.setAttribute("role", "button");
      }
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", armChips);
    else armChips();
  }
})();
