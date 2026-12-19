/* cc.spl · shared text right-click menu with spelling, for every rom.
 * Loaded by dsc-load.js from <skins>/spell/spell.js (the launcher, the desk relay, or the rom's own /skins/).
 *
 * Rule: a rom's own right-click menu never takes over a text field (input, textarea, contenteditable).
 * This script listens first (window, capture). On a text field it shows this menu instead of any rom menu:
 *   Spelling   suggestions for the word under the pointer, Add to dictionary   (only where spellcheck is on)
 *   Edit       Cut, Copy, Paste, Select all
 *   Rom extras window.__spellExtras = [fn(target, field) -> items]   (e.g. SHEET's Hide notes)
 * Shift + right-click keeps the browser's own menu.
 *
 * Words are checked at <skins>/spell/check (spell_serve.py: the Windows spell checker, so words added in
 * Windows count, and Add to dictionary writes there). If that cannot answer, the built-in list
 * (nspell + en_US, same folder) checks in the page, with the personal words from <skins>/spell/words.
 */
(function () {
  "use strict";
  if (window.__spell) return;
  var me = document.currentScript;
  var BASE;
  try { BASE = new URL(".", me && me.src ? me.src : location.href).href; } catch (e) { return; }
  var LANG = "en-US";
  var MAX = 6;
  var TEXT_TYPES = /^(text|search|url|email|tel|password)?$/;
  var WORD_RE = /[\p{L}\p{M}](?:[\p{L}\p{M}]|['\u2019](?=[\p{L}\p{M}]))*/gu;

  // ---------- which element is a text field ----------
  function fieldOf(t) {
    if (t && t.nodeType !== 1) t = t.parentElement;
    if (!t || !t.tagName) return null;
    if (t.tagName === "TEXTAREA") return t;
    if (t.tagName === "INPUT") return TEXT_TYPES.test(String(t.getAttribute("type") || "").toLowerCase()) ? t : null;
    if (t.isContentEditable) {
      var host = t;
      while (host.parentElement && host.parentElement.isContentEditable) host = host.parentElement;
      return host;
    }
    return null;
  }
  function isBox(f) { return f.tagName === "INPUT" || f.tagName === "TEXTAREA"; }
  function canEdit(f) { return isBox(f) ? !f.readOnly && !f.disabled : f.isContentEditable; }

  // ---------- the word under the pointer ----------
  function wordAt(text, at) {
    WORD_RE.lastIndex = 0;
    var m;
    while ((m = WORD_RE.exec(text))) {
      var s = m.index, e = s + m[0].length;
      if (s > at) break;
      if (at <= e) {
        // a token with digits, @, slashes or inner dots is a name, path or address: no spelling
        var a = s, b = e;
        while (a > 0 && !/\s/.test(text[a - 1])) a--;
        while (b < text.length && !/\s/.test(text[b])) b++;
        var tok = text.slice(a, b).replace(/^[("'\u201c\u2018\[{]+|[)"'\u201d\u2019\]}.,;:!?\u2026]+$/g, "");
        if (/[\d@\/\\_#]|\.\S|:\/\//.test(tok)) return null;
        return { s: s, e: e, w: m[0] };
      }
    }
    return null;
  }
  function pointOf(x, y) {
    if (document.caretPositionFromPoint) {
      var p = document.caretPositionFromPoint(x, y);
      if (p && p.offsetNode) return { node: p.offsetNode, off: p.offset };
    }
    if (document.caretRangeFromPoint) {
      var r = document.caretRangeFromPoint(x, y);
      if (r) return { node: r.startContainer, off: r.startOffset };
    }
    return null;
  }
  // what was right-clicked: the saved selection, and the word (if any) to check
  function spotOf(f, e) {
    var spot = { f: f, word: null };
    var byKey = !e.clientX && !e.clientY;
    if (isBox(f)) {
      var a = f.selectionStart, b = f.selectionEnd;
      spot.sel = [a, b];
      if (a == null) return spot;
      var at = a;
      if (a !== b) {
        var picked = wordAt(f.value, a);
        if (picked && picked.s === a && picked.e === b) spot.word = picked;
        return spot;
      }
      if (!byKey) {
        var p = pointOf(e.clientX, e.clientY);
        if (p && p.node === f) at = p.off;
      }
      spot.word = wordAt(f.value, at);
      return spot;
    }
    var sel = window.getSelection();
    var cur = sel && sel.rangeCount && f.contains(sel.anchorNode) ? sel.getRangeAt(0) : null;
    spot.range = cur ? cur.cloneRange() : null;
    var node, off;
    if (cur && !cur.collapsed) {
      if (cur.startContainer === cur.endContainer && cur.startContainer.nodeType === 3) {
        var w = wordAt(cur.startContainer.data, cur.startOffset);
        if (w && w.s === cur.startOffset && w.e === cur.endOffset) spot.word = { node: cur.startContainer, s: w.s, e: w.e, w: w.w };
      }
      return spot;
    }
    if (!byKey) {
      var q = pointOf(e.clientX, e.clientY);
      if (q && f.contains(q.node)) { node = q.node; off = q.off; }
    }
    if (!node && cur) { node = cur.startContainer; off = cur.startOffset; }
    if (node && node.nodeType === 3) {
      var hit = wordAt(node.data, off);
      if (hit) spot.word = { node: node, s: hit.s, e: hit.e, w: hit.w };
    }
    return spot;
  }

  // ---------- checking: Windows (server) first, the built-in list after ----------
  var cache = Object.create(null);
  var mode = ""; // "server" once the server answers, "list" once it cannot
  var listP = null;
  function getJson(url, ms) {
    var ctl = window.AbortController ? new AbortController() : null;
    var timer = setTimeout(function () { if (ctl) ctl.abort(); }, ms || 2500);
    return fetch(url, { cache: "no-store", signal: ctl ? ctl.signal : undefined })
      .then(function (r) { clearTimeout(timer); return r.ok ? r.json() : null; })
      .catch(function () { clearTimeout(timer); return null; });
  }
  function loadScript(src) {
    return new Promise(function (ok, no) {
      var s = document.createElement("script");
      s.src = src; s.async = true;
      s.onload = ok; s.onerror = no;
      (document.head || document.documentElement).appendChild(s);
    });
  }
  function loadList() {
    if (listP) return listP;
    listP = (window.NSpell ? Promise.resolve() : loadScript(BASE + "nspell.js")).then(function () {
      return Promise.all([
        fetch(BASE + "en_US.aff").then(function (r) { return r.text(); }),
        fetch(BASE + "en_US.dic").then(function (r) { return r.text(); }),
        getJson(BASE + "words?lang=" + LANG)
      ]);
    }).then(function (got) {
      var sp = window.NSpell(got[0], got[1]);
      ((got[2] && got[2].words) || []).forEach(function (w) { sp.add(w); });
      return sp;
    }).catch(function () { return null; });
    return listP;
  }
  function byList(w) {
    return loadList().then(function (sp) {
      if (!sp) return null;
      if (w.length > 1 && w === w.toUpperCase()) return { known: true, suggestions: [] }; // like Windows: ALL CAPS pass
      var ok = sp.correct(w);
      if (ok) return { known: true, suggestions: [] };
      // nspell leaves out some swapped-letter fixes ("teh" never offers "the"): try swapping each
      // pair of neighbouring letters first, keep the ones that are real words, then nspell's own list.
      var swaps = [];
      for (var i = 0; i + 1 < w.length; i++) {
        if (w[i] === w[i + 1]) continue;
        var c = w.slice(0, i) + w[i + 1] + w[i] + w.slice(i + 2);
        if (w[0] !== w[0].toLowerCase()) c = c.charAt(0).toUpperCase() + c.slice(1); // "Teh" -> "The"
        if (sp.correct(c) && swaps.indexOf(c) < 0 && c !== w) swaps.push(c);
      }
      var rest = sp.suggest(w).filter(function (x) { return swaps.indexOf(x) < 0; });
      return { known: false, suggestions: swaps.concat(rest).slice(0, MAX) };
    });
  }
  function check(w) {
    if (cache[w]) return Promise.resolve(cache[w]);
    var p = mode === "list" ? Promise.resolve(null)
      : getJson(BASE + "check?lang=" + LANG + "&w=" + encodeURIComponent(w)).then(function (j) {
        if (j && j.source === "windows") { mode = "server"; return { known: !!j.known, suggestions: j.suggestions || [] }; }
        mode = "list";
        return null;
      });
    return p.then(function (res) { return res || byList(w); }).then(function (res) {
      if (res) cache[w] = res;
      return res;
    });
  }
  function addWord(w) {
    cache[w] = { known: true, suggestions: [] };
    if (listP) listP.then(function (sp) { if (sp) sp.add(w); });
    return getJson(BASE + "add?lang=" + LANG + "&w=" + encodeURIComponent(w)).then(function (j) {
      if (!j || !j.ok) say("Could not add \u201c" + w + "\u201d to the dictionary");
    });
  }

  // ---------- editing ----------
  function restore(spot) {
    var f = spot.f;
    try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); }
    if (isBox(f)) { if (spot.sel && spot.sel[0] != null) f.setSelectionRange(spot.sel[0], spot.sel[1]); return; }
    if (spot.range) { var s = window.getSelection(); s.removeAllRanges(); s.addRange(spot.range); }
  }
  function insert(f, text) {
    if (document.execCommand("insertText", false, text)) return;
    if (isBox(f)) {
      f.setRangeText(text, f.selectionStart, f.selectionEnd, "end");
    } else {
      var s = window.getSelection();
      if (!s.rangeCount) return;
      var r = s.getRangeAt(0);
      r.deleteContents();
      var n = document.createTextNode(text);
      r.insertNode(n); r.setStartAfter(n); r.collapse(true);
      s.removeAllRanges(); s.addRange(r);
    }
    f.dispatchEvent(new Event("input", { bubbles: true }));
  }
  function replaceWord(spot, text) {
    var f = spot.f, w = spot.word;
    try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); }
    if (isBox(f)) f.setSelectionRange(w.s, w.e);
    else {
      var r = document.createRange();
      r.setStart(w.node, w.s); r.setEnd(w.node, w.e);
      var s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
    }
    insert(f, text);
  }
  function hasSel(spot) {
    if (isBox(spot.f)) return !!spot.sel && spot.sel[0] !== spot.sel[1];
    return !!spot.range && !spot.range.collapsed;
  }
  function paste(spot) {
    if (!navigator.clipboard || !navigator.clipboard.readText) { restore(spot); say("Press Ctrl+V to paste here"); return; }
    navigator.clipboard.readText().then(function (t) {
      restore(spot);
      if (t) insert(spot.f, t);
    }, function () { restore(spot); say("Press Ctrl+V to paste here"); });
  }
  function selectAll(spot) {
    var f = spot.f;
    try { f.focus({ preventScroll: true }); } catch (e) { f.focus(); }
    if (isBox(f)) { f.select(); return; }
    var r = document.createRange(); r.selectNodeContents(f);
    var s = window.getSelection(); s.removeAllRanges(); s.addRange(r);
  }

  // ---------- the menu ----------
  var menuEl = null, menuSpot = null, toastEl = null, toastTimer = 0;
  function css() {
    if (document.getElementById("dsc-spell-css")) return;
    var st = document.createElement("style");
    st.id = "dsc-spell-css";
    st.textContent =
      ".dsc-spell-menu{position:fixed;z-index:2147483003;min-width:190px;max-width:min(320px,calc(100vw - 12px));padding:4px 0;" +
      "background:var(--dex-panel,#12151e);color:var(--dex-ink,#e4e8f0);" +
      "border:1px solid var(--dex-menu-rule,var(--dex-cap-rule,rgba(120,140,200,.3)));" +
      "border-radius:var(--dex-radius,6px);box-shadow:var(--dex-menu-shadow,0 12px 32px rgba(0,0,0,.55));" +
      "font:13px/1.3 var(--dex-font,system-ui,sans-serif);text-align:left;user-select:none}" +
      ".dsc-spell-menu button{display:flex;align-items:center;justify-content:space-between;gap:24px;width:100%;" +
      "min-height:28px;padding:5px 14px;border:0;background:transparent;color:inherit;font:inherit;text-align:left;cursor:pointer}" +
      ".dsc-spell-menu button:hover:not(:disabled),.dsc-spell-menu button.is-on{background:var(--dex-hover,rgba(90,138,176,.15));outline:none}" +
      ".dsc-spell-menu button:disabled{opacity:.45;cursor:default}" +
      ".dsc-spell-menu .is-sug{font-weight:600}" +
      ".dsc-spell-menu .dsc-spell-kbd{opacity:.6;font-size:12px}" +
      ".dsc-spell-menu .dsc-spell-note{padding:5px 14px;opacity:.6;font-style:italic}" +
      ".dsc-spell-menu .dsc-spell-sep{height:1px;margin:4px 8px;background:var(--dex-menu-rule,var(--dex-cap-rule,rgba(120,140,200,.3)))}" +
      "@media (pointer:coarse){.dsc-spell-menu button{min-height:44px;padding:10px 16px;font-size:16px}}" +
      ".dsc-spell-toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);z-index:2147483003;padding:8px 14px;" +
      "background:var(--dex-panel,#12151e);color:var(--dex-ink,#e4e8f0);border:1px solid var(--dex-menu-rule,rgba(120,140,200,.3));" +
      "border-radius:var(--dex-radius,6px);font:13px/1.3 var(--dex-font,system-ui,sans-serif);box-shadow:0 8px 24px rgba(0,0,0,.35)}";
    (document.head || document.documentElement).appendChild(st);
  }
  function say(msg) {
    css();
    if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "dsc-spell-toast"; toastEl.setAttribute("role", "status"); }
    toastEl.textContent = msg;
    document.body.appendChild(toastEl);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { if (toastEl) toastEl.remove(); }, 2600);
  }
  function close(refocus) {
    if (!menuEl) return;
    menuEl.remove(); menuEl = null;
    var spot = menuSpot; menuSpot = null;
    if (refocus && spot && document.contains(spot.f)) restore(spot);
  }
  function row(it) {
    if (it === "-") { var s = document.createElement("div"); s.className = "dsc-spell-sep"; s.setAttribute("role", "separator"); return s; }
    if (it.note) { var n = document.createElement("div"); n.className = "dsc-spell-note"; n.textContent = it.note; return n; }
    var b = document.createElement("button");
    b.type = "button"; b.setAttribute("role", "menuitem"); b.tabIndex = -1;
    if (it.sug) b.className = "is-sug";
    var l = document.createElement("span"); l.textContent = it.label; b.appendChild(l);
    if (it.key) { var k = document.createElement("span"); k.className = "dsc-spell-kbd"; k.textContent = it.key; b.appendChild(k); }
    if (it.off) b.disabled = true;
    b.addEventListener("mousedown", function (e) { e.preventDefault(); });
    b.addEventListener("click", function () { close(false); it.run(); });
    return b;
  }
  function fill(menu, items) {
    var last = null;
    items.forEach(function (it) {
      if (it === "-" && (!last || last === "-")) return;
      menu.appendChild(row(it)); last = it;
    });
    if (last === "-") menu.removeChild(menu.lastChild);
  }
  function place(menu, x, y) {
    var pad = 6, box = menu.getBoundingClientRect();
    menu.style.left = Math.max(pad, Math.min(x, window.innerWidth - box.width - pad)) + "px";
    menu.style.top = Math.max(pad, Math.min(y, window.innerHeight - box.height - pad)) + "px";
  }
  function editItems(spot) {
    var f = spot.f, on = canEdit(f), sel = hasSel(spot), secret = f.tagName === "INPUT" && /password/i.test(f.type);
    return [
      { label: "Cut", key: "Ctrl+X", off: !on || !sel || secret, run: function () { restore(spot); document.execCommand("cut"); } },
      { label: "Copy", key: "Ctrl+C", off: !sel || secret, run: function () { restore(spot); document.execCommand("copy"); } },
      { label: "Paste", key: "Ctrl+V", off: !on, run: function () { paste(spot); } },
      { label: "Select all", key: "Ctrl+A", run: function () { selectAll(spot); } }
    ];
  }
  function spellItems(spot, res) {
    if (!res || res.known) return [];
    var w = spot.word.w, out = [];
    res.suggestions.forEach(function (s) { out.push({ label: s, sug: true, run: function () { replaceWord(spot, s); } }); });
    if (!out.length) out.push({ note: "No spelling suggestions" });
    out.push({ label: "Add to dictionary", run: function () { addWord(w); } });
    return out.concat(["-"]);
  }
  function extraItems(target, f) {
    var out = [];
    (window.__spellExtras || []).forEach(function (fn) {
      try { var got = fn(target, f); if (got && got.length) out = out.concat(["-"], got); } catch (e) {}
    });
    return out;
  }
  function wantsSpelling(spot) {
    var f = spot.f;
    return !!spot.word && canEdit(f) && f.spellcheck !== false && !(f.tagName === "INPUT" && /password|email|url/i.test(f.type));
  }
  function open(f, e) {
    css();
    close(false);
    var spot = spotOf(f, e);
    var x = e.clientX, y = e.clientY;
    if (!x && !y) { var rc = f.getBoundingClientRect(); x = rc.left + 12; y = Math.min(rc.bottom, rc.top + 24); }
    var target = e.target;
    var menu = document.createElement("div");
    menu.className = "dsc-spell-menu"; menu.setAttribute("role", "menu"); menu.setAttribute("aria-label", "Text");
    menuEl = menu; menuSpot = spot;
    var base = editItems(spot).concat(extraItems(target, f));
    var shown = false;
    function show(res) {
      if (menuEl !== menu) return;
      var wasShown = shown;
      if (shown) { if (!res || res.known) return; menu.textContent = ""; }
      fill(menu, spellItems(spot, res).concat(base));
      if (!wasShown) document.body.appendChild(menu);
      place(menu, x, y);
      shown = true;
      hilite(-1);
    }
    if (!wantsSpelling(spot)) { show(null); return; }
    var settled = false;
    check(spot.word.w).then(function (res) { settled = true; show(res); });
    setTimeout(function () { if (!settled) show(null); }, 300); // a slow answer adds the spelling rows when it lands
  }
  // the field keeps focus (a rom may close an edit on blur); arrows walk the menu from here
  function hilite(i) {
    if (!menuEl) return;
    var btns = Array.prototype.filter.call(menuEl.querySelectorAll("button"), function (b) { return !b.disabled; });
    btns.forEach(function (b, n) { b.classList.toggle("is-on", n === i); });
    menuEl.__at = i;
    return btns;
  }
  function keys(e) {
    if (!menuEl) return;
    var btns = hilite(menuEl.__at), at = menuEl.__at, to = -1;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); return; }
    if (e.key === "ArrowDown") to = at < 0 ? 0 : (at + 1) % btns.length;
    else if (e.key === "ArrowUp") to = at < 0 ? btns.length - 1 : (at - 1 + btns.length) % btns.length;
    else if (e.key === "Home") to = 0;
    else if (e.key === "End") to = btns.length - 1;
    else if ((e.key === "Enter" || e.key === " ") && btns[at]) { e.preventDefault(); e.stopPropagation(); btns[at].click(); return; }
    else { if (e.key !== "Shift" && e.key !== "Control" && e.key !== "Alt" && e.key !== "Meta" && e.key !== "ContextMenu") close(false); return; }
    e.preventDefault(); e.stopPropagation();
    if (btns.length) hilite(to);
  }

  window.addEventListener("contextmenu", function (e) {
    var t = e.target;
    if (menuEl && t && menuEl.contains(t)) { e.preventDefault(); e.stopImmediatePropagation(); return; }
    var f = fieldOf(t);
    if (!f) { close(false); return; }
    e.stopImmediatePropagation(); // no rom menu ever takes a text field
    if (e.shiftKey) { close(false); return; } // Shift + right-click: the browser's own menu
    e.preventDefault();
    open(f, e);
  }, true);
  window.addEventListener("keydown", keys, true);
  window.addEventListener("pointerdown", function (e) { if (menuEl && !menuEl.contains(e.target)) close(false); }, true);
  window.addEventListener("scroll", function (e) { if (menuEl && !(e.target && e.target.nodeType === 1 && menuEl.contains(e.target))) close(false); }, true);
  window.addEventListener("resize", function () { close(false); });
  window.addEventListener("blur", function () { close(false); });

  window.__spell = { fieldOf: fieldOf, check: check, add: addWord, close: close, base: BASE };
})();
