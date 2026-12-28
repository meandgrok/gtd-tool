/* GTD · bb.gtd · bins of index cards */
(function () {
  "use strict";

  // lane labels 20261210: display only. The stored lane ids (going, doing, done) are unchanged.
  var LANES = [
    { id: "going", name: "Inactive Cards" },
    { id: "doing", name: "Active Cards" },
    { id: "done", name: "Closed Cards" }
  ];
  var PLACE_KEY = "bb.gtd.place";
  var RAIL_KEY = "bb.gtd.rail";
  var FOLLOW_KEY = "bb.gtd.follow";
  var FOLLOW_MS = 1500;
  var RECENT_KEY = "bb.gtd.recent";
  var RECENT_MAX = 5;
  var DASH_SORT_KEY = "bb.gtd.dash-sort";
  var DASH_SORT_MODES = ["custom", "name", "next", "due"];
  var dashFocus = "";
  var dashDrag = null;
  var LANE_TAGS = ["mypi", "fugue", "beta", "publishing", "life"]; // bin identity 20261208
  var SWATCHES = ["", "#e24b4b", "#e8893a", "#e3c24a", "#5bbf6a", "#3fb8c2", "#4f86e8", "#9a6be8", "#e06aa8", "#a0a8b8"]; // skin-lint: data (bin colors / ink picked for a bin color)

  function readRecent() {
    try {
      var d = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
      return Array.isArray(d) ? d.map(String) : [];
    } catch (err) { return []; }
  }

  function noteRecent(id) {
    var list = readRecent().filter(function (x) { return x !== id; });
    list.unshift(id);
    try { localStorage.setItem(RECENT_KEY, JSON.stringify(list.slice(0, RECENT_MAX))); } catch (err) { /* convenience only */ }
  }

  // Dark or light text on a bin color, whichever reads better (WCAG contrast).
  function inkOn(color) {
    var m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(color || ""));
    if (!m) return "";
    var h = m[1].length === 3 ? m[1].replace(/./g, "$&$&") : m[1];
    var lum = [0, 2, 4].map(function (i) {
      var c = parseInt(h.substr(i, 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    var L = 0.2126 * lum[0] + 0.7152 * lum[1] + 0.0722 * lum[2];
    return (L + 0.05) / 0.0556 >= 1.05 / (L + 0.05) ? "#111111" : "#ffffff"; // skin-lint: data (bin colors / ink picked for a bin color)
  }

  function setAccent(color) {
    var root = document.documentElement.style;
    if (color) {
      root.setProperty("--dex-accent", color);
      root.setProperty("--dex-accent-wash", "color-mix(in srgb, " + color + " 16%, var(--dex-panel))");
      root.setProperty("--dex-hover", "color-mix(in srgb, " + color + " 18%, transparent)");
      var ink = inkOn(color);
      if (ink) root.setProperty("--gtd-on-accent", ink);
      else root.removeProperty("--gtd-on-accent");
    } else {
      root.removeProperty("--dex-accent");
      root.removeProperty("--dex-accent-wash");
      root.removeProperty("--dex-hover");
      root.removeProperty("--gtd-on-accent");
    }
  }

  // bin identity 20261208: a bin's color, picture and lane (store/bin-profiles.yaml, read by the server).
  function binVars(node, b) {
    var c = b && b.color;
    if (!c) return node;
    node.style.setProperty("--bin", c);
    var ink = inkOn(c);
    if (ink) node.style.setProperty("--bin-ink", ink);
    return node;
  }

  function binPic(b, size) {
    var box = binVars(el("span", "bin-pic is-" + size + (b && b.image ? " has-img" : "")), b);
    box.setAttribute("aria-hidden", "true");
    if (b && b.image) {
      var img = el("img");
      img.src = b.image;
      img.alt = "";
      box.appendChild(img);
    } else {
      box.appendChild(el("span", "bin-pic-initials", (b && b.initials) || "?"));
    }
    return box;
  }

  function laneTag(b) {
    if (!b || !b.lane) return null;
    return el("span", "lane-tag", b.lane);
  }

  function closeJump() {
    var m = app.querySelector(".jump-menu");
    if (m) m.remove();
  }

  function goHome() {
    flush().then(function () {
      state.bin = "";
      state.card = "";
      state.editing = false;
      writePlace();
      render();
    });
  }

  function openJump(anchor) {
    if (app.querySelector(".jump-menu")) { closeJump(); return; }
    var menu = el("div", "jump-menu");
    menu.setAttribute("role", "menu");
    function item(label, fn, color, on) {
      var b = el("button", "jump-item" + (on ? " on" : ""));
      b.type = "button";
      b.setAttribute("role", "menuitem");
      var dot = el("span", "dot");
      if (color) dot.style.background = color;
      b.appendChild(dot);
      b.appendChild(document.createTextNode(label));
      b.addEventListener("click", function () { closeJump(); fn(); });
      menu.appendChild(b);
    }
    readRecent().forEach(function (id) {
      var b = findBin(id);
      if (!b || isClosed(b)) return;
      item(b.name, function () {
        if (b.id === state.bin) return;
        flush().then(function () { enter(b.id); });
      }, b.color, b.id === state.bin);
    });
    if (menu.children.length) menu.appendChild(el("hr", "jump-rule"));
    item("New bin", function () { openBin(); });
    item("All bins", goHome);
    var closed = state.bins.filter(isClosed);
    if (closed.length) {
      menu.appendChild(el("hr", "jump-rule"));
      closed.forEach(function (b) {
        item(b.name + " (closed)", function () {
          flush().then(function () { enter(b.id); });
        }, b.color, b.id === state.bin);
      });
    }
    anchor.parentNode.insertBefore(menu, anchor.nextSibling);
  }

  document.addEventListener("click", function (e) {
    if (!e.target.closest || (!e.target.closest(".jump-menu") && !e.target.closest(".jump-btn"))) closeJump();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape") return;
    closeJump();
    if (state.editing && !document.querySelector("dialog[open]")) {
      e.preventDefault();
      endEdit();
    }
  });
  var VIEWS = [
    { id: "todo", name: "To Do", lanes: ["going", "doing"] },
    { id: "done", name: "Closed Cards", lanes: ["done"] }
  ];

  function viewOf(lane) { return lane === "done" ? "done" : "todo"; }

  function readRail() {
    try {
      var d = JSON.parse(localStorage.getItem(RAIL_KEY) || "{}");
      return d && typeof d === "object" ? d : {};
    } catch (err) { return {}; }
  }

  function toggleRail(lane) {
    var d = readRail();
    d[lane] = !d[lane];
    try { localStorage.setItem(RAIL_KEY, JSON.stringify(d)); } catch (err) { /* convenience only */ }
  }

  var $ = function (s, r) { return (r || document).querySelector(s); };
  var app = $("#app");
  var statusEl = $("#status");
  var capTitle = $("#capTitle");
  var state = { bins: [], bin: "", lane: "going", card: "", focus: "", editing: false, pendingFollow: null, flash: null, botFocus: null, quickTodo: "" };
  var busy = false;
  var saveSeq = 0;
  var saveTimer = 0;
  var listTop = 0;
  var viewRev = 0;
  var lastFocusKey = "";
  var followTimer = 0;
  var followSeen = false;


  function followOn() {
    try {
      var v = localStorage.getItem(FOLLOW_KEY);
      if (v === null || v === "") return true;
      return v !== "off";
    } catch (err) { return true; }
  }

  function writeFollow(on) {
    try { localStorage.setItem(FOLLOW_KEY, on ? "on" : "off"); } catch (err) { /* convenience only */ }
  }

  function typingNow() {
    if (document.querySelector("dialog[open]")) return true;
    if (saveTimer) return true;
    var el = document.activeElement;
    if (!el || el === document.body) return false;
    var tag = (el.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return true;
    if (el.isContentEditable) return true;
    return false;
  }

  function followBlocked() {
    return !!state.editing || typingNow();
  }

  function focusKey(focus) {
    if (!focus) return "";
    return String(focus.bin || "") + ":" + String(focus.card || "");
  }

  function followButton() {
    var on = followOn();
    var b = el("button", "follow-btn rw-ghost-btn" + (on ? " on" : ""));
    b.type = "button";
    b.appendChild(rwIcon("follow"));
    b.setAttribute("aria-pressed", on ? "true" : "false");
    b.setAttribute("aria-label", on ? "Follow: on" : "Follow: off");
    b.title = on ? "Following the bot. Click to stop." : "Follow is off. Click to follow the bot.";
    b.addEventListener("click", function () {
      var next = !followOn();
      writeFollow(next);
      if (!next) {
        state.pendingFollow = null;
        stopFollow();
      } else {
        followSeen = false;
        startFollow();
        pollFollow();
      }
      render();
    });
    return b;
  }

  // bin identity 20261208: the old 13px "<who> is in <bin>" bar is now a big banner in the bin's color,
  // readable at a glance from the car screen. It shows where the bot is whenever Follow is on.
  function paintFollowChip() {
    var host = app;
    if (!host) return;
    var old = host.querySelector(".follow-chip");
    var pending = state.pendingFollow;
    var focus = pending || state.botFocus;
    if (!followOn() || !focus || !(focus.bin || focus.dashboard || (!focus.bin && !focus.card))) {
      if (old) old.remove();
      bandPendingGo(null);
      return;
    }
    // bin header 20261210: inside the bin the bot is in, the bin header's "Grok is in" chip says it; no second name
    if (state.bin && focus.bin === state.bin) {
      if (old) old.remove();
      // follow header 20261210: a pending Go (Follow held back while she types) for this same bin goes into the
      // bin header as a small Go beside the "Grok is in" chip, so the bin name is not shown twice
      bandPendingGo(pending && pending.bin === state.bin ? pending : null);
      return;
    }
    bandPendingGo(null);
    var bin = focus.bin ? findBin(focus.bin) : null;
    var look = {
      color: (bin && bin.color) || focus.bin_color || "",
      image: (bin && bin.image) || focus.bin_image || "",
      initials: (bin && bin.initials) || focus.bin_initials || "",
      lane: (bin && bin.lane) || focus.bin_lane || ""
    };
    var name = focus.bin ? ((bin && bin.name) || focus.bin_name || "another bin") : "Dashboard";
    var sig = [focus.bin || "", name, look.color, look.image, look.lane, pending ? "1" : "0"].join("|");
    if (old && old.getAttribute("data-sig") === sig) return;
    var bar = el("div", "follow-chip grok-banner" + (focus.bin ? "" : " is-dash"));
    bar.setAttribute("data-sig", sig);
    bar.setAttribute("role", "status");
    bar.title = (focus.by ? String(focus.by) : "bot") + (focus.bin ? " is in " + name : " is on the dashboard");
    if (focus.bin) {
      binVars(bar, look);
      bar.appendChild(binPic(look, "md"));
    }
    var words = el("span", "follow-msg");
    words.appendChild(el("span", "grok-banner-kicker", focus.bin ? "Grok is in:" : "Grok is on:"));
    words.appendChild(el("span", "grok-banner-bin", name));
    bar.appendChild(words);
    var tag = focus.bin ? laneTag(look) : null;
    if (tag) bar.appendChild(tag);
    if (pending) {
      var go = el("button", "follow-go", "Go");
      go.type = "button";
      go.title = "Open what the bot is working on";
      go.addEventListener("click", function () {
        var want = state.pendingFollow;
        state.pendingFollow = null;
        applyFollow(want);
      });
      bar.appendChild(go);
    }
    if (old) old.replaceWith(bar);
    else host.insertBefore(bar, host.firstChild);
  }

  // follow header 20261210: the pending-Go button, placed in the bin header instead of a second banner
  function bandPendingGo(pending) {
    var band = app.querySelector(".bin-band");
    if (!band) return;
    var go = band.querySelector(".follow-go");
    if (!pending) { if (go) go.remove(); return; }
    if (go) return;
    go = el("button", "follow-go", "Go");
    go.type = "button";
    go.title = "Open what the bot is working on";
    go.addEventListener("click", function () {
      var want = state.pendingFollow;
      state.pendingFollow = null;
      applyFollow(want);
    });
    var chip = band.querySelector(".grok-chip");
    if (chip) chip.after(go);
    else band.appendChild(go);
  }

  function applyFollow(focus) {
    if (!focus) return Promise.resolve();
    var dash = !focus.bin && !focus.card;
    if (!focus.bin && !dash) return Promise.resolve();
    return flush().then(function () {
      state.editing = false;
      state.pendingFollow = null;
      return refreshBins().then(function () {
        if (focus.bin && !findBin(focus.bin)) return;
        settleFollow(focus);
      });
    });
  }

  function settleFollow(focus) {
    state.bin = focus.bin || "";
    state.card = focus.card || "";
    state.editing = false;
    if (state.bin) noteRecent(state.bin);
    var bin = findBin(state.bin);
    var card = bin && state.card ? findCard(bin, state.card) : null;
    if (card) state.lane = card.lane;
    else if (!state.card) state.lane = "going";
    writePlace();
    lastFocusKey = focusKey(focus);
    render();
  }

  function refreshBins() {
    return api("/api/bins").then(function (j) {
      if (!j || !j.ok) return j;
      state.bins = j.bins || [];
      if (state.bin && !findBin(state.bin)) {
        state.bin = "";
        state.card = "";
        state.editing = false;
      } else if (state.card && !currentCard()) {
        state.card = "";
        state.editing = false;
      }
      return j;
    });
  }

  function flashIds(j) {
    var cards = (j && j.cards) || [];
    var steps = (j && j.steps) || [];
    var bins = (j && j.bins) || [];
    if (!cards.length && !steps.length && !bins.length) return;
    function mark(sel) {
      var nodes = app.querySelectorAll(sel);
      for (var i = 0; i < nodes.length; i++) {
        nodes[i].classList.remove("flash");
        void nodes[i].offsetWidth;
        nodes[i].classList.add("flash");
      }
    }
    cards.forEach(function (id) { mark('[data-card="' + id + '"]'); });
    steps.forEach(function (id) { mark('[data-id="' + id + '"]'); });
    bins.forEach(function (id) { mark('[data-bin="' + id + '"]'); });
    setTimeout(function () {
      var lit = app.querySelectorAll(".flash");
      for (var i = 0; i < lit.length; i++) lit[i].classList.remove("flash");
    }, 1400);
  }

  function pollFollow() {
    if (!followOn() || document.hidden) return;
    api("/api/changes?since=" + encodeURIComponent(String(viewRev))).then(function (j) {
      if (!j || !j.ok) return;
      var first = !followSeen;
      followSeen = true;
      var focus = j.focus || { bin: j.bin || "", card: j.card || "", by: j.by || "", bin_name: j.bin_name || "" };
      var moved = focusKey(focus) !== lastFocusKey;
      state.botFocus = focus;
      paintFollowChip();
      var data = !!(j.reload || (j.cards && j.cards.length) || (j.steps && j.steps.length) || (j.bins && j.bins.length));
      viewRev = j.rev || viewRev;
      if (first) {
        lastFocusKey = focusKey(focus);
        if (followOn() && focusKey(focus) !== focusKey({ bin: state.bin, card: state.card })) {
          if (followBlocked()) {
            state.pendingFollow = focus;
            paintFollowChip();
          } else {
            return refreshBins().then(function () { applyFollow(focus); });
          }
        }
        return;
      }
      function after() {
        var go = Promise.resolve();
        if (moved && followOn()) {
          if (followBlocked()) {
            state.pendingFollow = focus;
            paintFollowChip();
          } else {
            go = applyFollow(focus);
          }
        }
        return go.then(function () {
          if (data && !first && !followBlocked()) flashIds(j);
        });
      }
      if (data && !followBlocked()) {
        return refreshBins().then(function () {
          render();
          return after();
        });
      }
      return after();
    });
  }

  function startFollow() {
    if (followTimer) clearInterval(followTimer);
    followTimer = setInterval(pollFollow, FOLLOW_MS);
  }

  function stopFollow() {
    if (followTimer) { clearInterval(followTimer); followTimer = 0; }
  }

  document.addEventListener("visibilitychange", function () {
    if (document.hidden) return;
    if (followOn()) pollFollow();
  });

  var sayTimer = 0;
  function say(msg, bad) {
    statusEl.textContent = msg || "";
    statusEl.classList.toggle("bad", !!bad);
    if (sayTimer) clearTimeout(sayTimer);
    statusEl.classList.toggle("is-shown", !!msg);
    if (msg) {
      sayTimer = setTimeout(function () {
        statusEl.classList.remove("is-shown");
        statusEl.textContent = "";
      }, bad ? 5200 : 3600);
      rwHostToast(msg, bad ? "error" : "info");
    }
  }

  /* Rosewood OS toast bridge: when seated on the desk, every planBIN toast is forwarded to the
     host's unified top-center toast bus (and so to the Mira Terminal session log). */
  function rwHosted() {
    var h = document.documentElement;
    if (h.getAttribute("data-rosewood-hosted") === "true" || h.getAttribute("data-rw-framed") === "true") return true;
    try { return window.self !== window.top; } catch (err) { return true; }
  }
  function rwHostToast(message, kind) {
    if (!message || !rwHosted()) return;
    try {
      window.parent.postMessage({ type: "rosewood:toast", message: String(message), text: String(message), kind: kind || "info", rom: "bb.gtd", source: "planBIN" }, "*");
    } catch (err) { /* host bridge optional */ }
  }

  function api(path, opts) {
    return fetch(path, opts || {}).then(function (r) {
      return r.json().catch(function () { return { ok: false, error: "bad reply" }; });
    }).then(function (j) {
      if (j && j.reload) setTimeout(load, 0);
      return j;
    }).catch(function () { return { ok: false, error: "planBIN is not answering" }; });
  }

  function send(path, method, body) {
    return api(path, {
      method: method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {})
    });
  }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function enc(s) { return encodeURIComponent(s || ""); }

  function findBin(id) {
    for (var i = 0; i < state.bins.length; i++) {
      if (state.bins[i].id === id) return state.bins[i];
    }
    return null;
  }

  function findCard(bin, id) {
    if (!bin) return null;
    for (var i = 0; i < bin.cards.length; i++) {
      if (bin.cards[i].id === id) return bin.cards[i];
    }
    return null;
  }

  function currentBin() { return findBin(state.bin); }
  function currentCard() { return findCard(currentBin(), state.card); }

  function isClosed(b) { return !!(b && (b.closed || b.archived)); }

  function provenance(card) {
    var who = String((card && card.added_by) || "").trim();
    var behalf = String((card && card.added_for) || "").trim();
    var src = String((card && card.source) || "").trim();
    var parts = [];
    if (who) parts.push("added by " + who);
    else if (behalf || src) parts.push("added");
    if (behalf) parts.push("for " + behalf);
    if (src) parts.push("via " + src);
    return parts.join(" ");
  }

  function laneName(id) {
    for (var i = 0; i < LANES.length; i++) {
      if (LANES[i].id === id) return LANES[i].name;
    }
    return "Inactive Cards";
  }

  function q() {
    return "?b=" + enc(state.bin) + "&c=" + enc(state.card);
  }

  function readPlace() {
    try {
      var data = JSON.parse(localStorage.getItem(PLACE_KEY) || "");
      if (!data || typeof data !== "object") return { bin: "", lane: "going", card: "" };
      var lane = data.lane === "doing" || data.lane === "done" ? data.lane : "going";
      return { bin: String(data.bin || ""), lane: lane, card: String(data.card || "") };
    } catch (err) {
      return { bin: "", lane: "going", card: "" };
    }
  }

  function writePlace() {
    try {
      localStorage.setItem(PLACE_KEY, JSON.stringify({
        bin: state.bin || "",
        lane: state.lane || "going",
        card: state.card || ""
      }));
    } catch (err) { /* the place is only a convenience */ }
  }

  function replaceBin(bin) {
    for (var i = 0; i < state.bins.length; i++) {
      if (state.bins[i].id === bin.id) {
        state.bins[i] = bin;
        return;
      }
    }
    state.bins.push(bin);
  }

  function take(j) {
    if (!j || !j.ok) {
      say((j && j.error) || "could not save", true);
      return;
    }
    if (j.bins) state.bins = j.bins;
    if (j.bin) replaceBin(j.bin);
    if (j.removed) {
      state.bins = state.bins.filter(function (b) { return b.id !== j.removed; });
      if (state.bin === j.removed) {
        state.bin = "";
        state.card = "";
      }
    }
    if (j.gone) {
      state.card = "";
      state.editing = false;
    }
    if (j.removed && state.bin === "") state.editing = false;
    if (j.card) {
      state.card = j.card.id;
      if (j.card.lane) state.lane = j.card.lane;
    }
    if (j.note) say(j.note);
    writePlace();
    render();
  }

  function fieldsOf() {
    var title = $("#fTitle");
    if (!title) return null;
    return {
      title: title.value,
      outcome: $("#fOutcome").value,
      capture: $("#fCapture").value,
      due: $("#fDue") ? $("#fDue").value : "",
      follow_up: $("#fFollow") ? $("#fFollow").value : "",
      defer_until: $("#fDefer") ? $("#fDefer").value : ""
    };
  }

  function dirtySteps() {
    var card = currentCard();
    var out = [];
    if (!card) return out;
    var nodes = app.querySelectorAll(".step");
    for (var i = 0; i < nodes.length; i++) {
      var id = nodes[i].getAttribute("data-id");
      var input = nodes[i].querySelector(".step-text");
      if (!id || !input) continue;
      var step = null;
      for (var s = 0; s < card.steps.length; s++) {
        if (card.steps[s].id === id) step = card.steps[s];
      }
      if (step && input.value !== step.text) out.push({ id: id, text: input.value });
    }
    return out;
  }

  function flush() {
    clearTimeout(saveTimer);
    saveSeq++;
    var card = currentCard();
    var bin = state.bin;
    if (!card || !bin) return Promise.resolve({ ok: true });
    var fields = fieldsOf();
    var steps = dirtySteps();
    var chain = Promise.resolve({ ok: true });
    if (fields) {
      chain = chain.then(function (j) {
        if (!j.ok) return j;
        return send("/api/cards/" + enc(card.id) + "?b=" + enc(bin), "PUT", fields);
      });
    }
    steps.forEach(function (step) {
      chain = chain.then(function (j) {
        if (!j.ok) return j;
        return send("/api/steps/" + enc(step.id) + "?b=" + enc(bin) + "&c=" + enc(card.id), "PUT", { text: step.text });
      });
    });
    return chain.then(function (j) {
      if (j && j.ok && j.bin) replaceBin(j.bin);
      if (j && j.ok === false) say(j.error || "could not save", true);
      return j || { ok: true };
    });
  }

  function quietSave() {
    var seq = ++saveSeq;
    var card = currentCard();
    var fields = fieldsOf();
    if (!card || !fields || !state.bin) return;
    send("/api/cards/" + enc(card.id) + "?b=" + enc(state.bin), "PUT", fields).then(function (j) {
      if (seq !== saveSeq || !j.ok || !j.card) return;
      var live = currentCard();
      if (!live || live.id !== card.id) return;
      live.title = j.card.title;
      live.outcome = j.card.outcome;
      live.capture = j.card.capture;
      live.due = j.card.due || "";
      live.follow_up = j.card.follow_up || "";
      live.defer_until = j.card.defer_until || "";
      if (j.bin) replaceBin(j.bin);
    });
  }

  function scheduleSave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(quietSave, 280);
  }

  function act(path, method, body) {
    if (busy) return;
    busy = true;
    flush().then(function (saved) {
      if (saved && saved.ok === false) { busy = false; return; }
      return send(path, method, body || {}).then(function (j) {
        busy = false;
        take(j);
      });
    }).catch(function () {
      busy = false;
      say("planBIN is not answering", true);
    });
  }

  function counts(bin) {
    var n = { going: 0, doing: 0, done: 0 };
    (bin.cards || []).forEach(function (c) {
      if (n[c.lane] != null) n[c.lane] += 1;
    });
    return n;
  }

  function blurb(card) {
    var open = card.steps.filter(function (s) { return !s.done; });
    var nxt = open.filter(function (s) { return s.next; })[0];
    if (card.lane === "done") return { text: card.outcome || "done", cls: "" };
    if (nxt) return { text: nxt.text, cls: "" };
    if (open.length) return { text: "plan the next step", cls: "need" };
    if (card.steps.length) return { text: "add the next to-do", cls: "need" };
    return { text: "not extracted yet", cls: "need" };
  }

  function cardsIn(bin, lane) {
    return bin.cards.filter(function (c) { return c.lane === lane; }).sort(function (a, b) {
      return (b.updated || 0) - (a.updated || 0);
    });
  }

  function todayISO() {
    var d = new Date();
    var m = d.getMonth() + 1;
    var day = d.getDate();
    return d.getFullYear() + "-" + (m < 10 ? "0" : "") + m + "-" + (day < 10 ? "0" : "") + day;
  }

  function weekEndISO(today) {
    var p = String(today || todayISO()).split("-").map(Number);
    var d = new Date(p[0], p[1] - 1, p[2]);
    var iso = d.getDay() === 0 ? 6 : d.getDay() - 1;
    d.setDate(d.getDate() + (6 - iso));
    var m = d.getMonth() + 1;
    var day = d.getDate();
    return d.getFullYear() + "-" + (m < 10 ? "0" : "") + m + "-" + (day < 10 ? "0" : "") + day;
  }

  function dateBucket(day, today) {
    if (!day) return "";
    if (day < today) return "overdue";
    if (day === today) return "today";
    if (day <= weekEndISO(today)) return "week";
    return "later";
  }

  function priRank(card) {
    if (card && card.priority === "high") return 0;
    if (card && card.priority === "low") return 2;
    return 1;
  }

  function sortPri(a, b) {
    var d = priRank(a) - priRank(b);
    if (d) return d;
    return String((a.title || "")).localeCompare(String(b.title || ""));
  }

  function nextStepOf(card) {
    if (!card || !card.steps) return null;
    for (var i = 0; i < card.steps.length; i++) {
      if (card.steps[i].next && !card.steps[i].done) return card.steps[i];
    }
    return null;
  }

  function isDeferred(card, today) {
    var until = card && card.defer_until;
    return !!(until && until > (today || todayISO()));
  }

  function fmtDate(day) {
    if (!day) return "";
    var p = String(day).split("-").map(Number);
    if (p.length < 3 || !p[0]) return String(day);
    var months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    var mon = months[p[1] - 1] || String(p[1]);
    return mon + " " + p[2];
  }

  function dateChips(card, today) {
    var wrap = el("span", "date-chips");
    var any = false;
    function add(kind, day, label) {
      if (!day) return;
      var bucket = dateBucket(day, today);
      var cls = "chip-date";
      if (kind === "due") {
        if (bucket === "overdue") cls += " is-overdue";
        else if (bucket === "today") cls += " is-today";
        else if (bucket === "week") cls += " is-week";
      } else if (kind === "follow") {
        cls += " is-follow";
        if (day <= today) cls += " is-due";
      } else if (kind === "defer") {
        cls += " is-defer";
      }
      wrap.appendChild(el("span", cls, label + " " + fmtDate(day)));
      any = true;
    }
    add("due", card.due, "due");
    add("follow", card.follow_up, "follow-up");
    add("defer", card.defer_until, isDeferred(card, today) ? "deferred" : "defer");
    return any ? wrap : null;
  }

  function dashPill(text, kind) {
    return el("span", "dash-pill" + (kind ? " is-" + kind : ""), text);
  }

  function countPills(bin, n, nextLen, quiet) {
    var wrap = el("span", "dash-pills");
    if (!quiet) wrap.appendChild(dashPill(nextLen + " next", nextLen ? "next" : ""));
    wrap.appendChild(dashPill(n.going + " going"));
    wrap.appendChild(dashPill(n.doing + " doing"));
    wrap.appendChild(dashPill(n.done + " done"));
    if (bin && bin.archived) wrap.appendChild(dashPill("archived", "mute"));
    else if (bin && bin.closed) wrap.appendChild(dashPill("closed", "mute"));
    return wrap;
  }

  function dashHeadBand(title, count, tone) {
    var band = el("div", "dash-head-band" + (tone ? " is-" + tone : ""));
    band.appendChild(el("h2", "dash-head", title));
    if (count != null && count !== "") band.appendChild(dashPill(String(count), tone || ""));
    return band;
  }

  function nextCards(bin, today) {
    today = today || todayISO();
    return (bin.cards || []).filter(function (c) {
      return !c.finished && c.lane !== "done" && nextStepOf(c) && !isDeferred(c, today);
    }).sort(sortPri);
  }

  function scheduleLists(bins, today) {
    today = today || todayISO();
    var overdue = [];
    var dueToday = [];
    var thisWeek = [];
    var followUps = [];
    (bins || []).forEach(function (bin) {
      if (isClosed(bin)) return;
      (bin.cards || []).forEach(function (card) {
        if (card.finished || card.lane === "done") return;
        var item = { bin: bin, card: card };
        var bucket = dateBucket(card.due, today);
        if (bucket === "overdue") overdue.push(item);
        else if (bucket === "today") dueToday.push(item);
        else if (bucket === "week") thisWeek.push(item);
        if (card.follow_up && card.follow_up <= today) followUps.push(item);
      });
    });
    function byDue(a, b) {
      var d = String(a.card.due || "").localeCompare(String(b.card.due || ""));
      return d || sortPri(a.card, b.card);
    }
    function byFollow(a, b) {
      var d = String(a.card.follow_up || "").localeCompare(String(b.card.follow_up || ""));
      return d || sortPri(a.card, b.card);
    }
    overdue.sort(byDue);
    dueToday.sort(function (a, b) { return sortPri(a.card, b.card); });
    thisWeek.sort(byDue);
    followUps.sort(byFollow);
    return { overdue: overdue, dueToday: dueToday, thisWeek: thisWeek, followUps: followUps };
  }

  function mindsetId() {
    try {
      if (window.__DESK_EMBED && __DESK_EMBED.mindset) return String(__DESK_EMBED.mindset);
    } catch (err) { /* standalone */ }
    try {
      var q = new URLSearchParams(location.search || "").get("mindset");
      if (q) return String(q);
    } catch (err) { /* no URL */ }
    return "";
  }

  function dashSortKey() {
    var m = mindsetId();
    return m ? DASH_SORT_KEY + ":" + m : DASH_SORT_KEY;
  }

  function readDashSort() {
    try {
      var d = JSON.parse(localStorage.getItem(dashSortKey()) || "");
      if (!d || typeof d !== "object") return { mode: "custom", order: [] };
      var mode = DASH_SORT_MODES.indexOf(d.mode) >= 0 ? d.mode : "custom";
      var order = Array.isArray(d.order) ? d.order.map(String).filter(Boolean) : [];
      return { mode: mode, order: order };
    } catch (err) {
      return { mode: "custom", order: [] };
    }
  }

  function writeDashSort(prefs) {
    try {
      localStorage.setItem(dashSortKey(), JSON.stringify({
        mode: (prefs && DASH_SORT_MODES.indexOf(prefs.mode) >= 0) ? prefs.mode : "custom",
        order: (prefs && Array.isArray(prefs.order)) ? prefs.order.map(String).filter(Boolean) : []
      }));
    } catch (err) { /* convenience only */ }
  }

  // -- dash-sort-lib --
  function dashApplyOrder(bins, order) {
    var byId = {};
    bins.forEach(function (b) { byId[b.id] = b; });
    var seen = {};
    var out = [];
    (order || []).forEach(function (id) {
      if (byId[id] && !seen[id]) {
        out.push(byId[id]);
        seen[id] = true;
      }
    });
    bins.forEach(function (b) {
      if (!seen[b.id]) out.push(b);
    });
    return out;
  }

  function dashCompareName(a, b) {
    return String(a.name || "").localeCompare(String(b.name || ""), undefined, { sensitivity: "base" });
  }

  function dashDueInfo(bin, today) {
    var soonest = "";
    var overdueN = 0;
    (bin.cards || []).forEach(function (c) {
      if (!c || c.finished || c.lane === "done" || !c.due) return;
      if (c.due < today) overdueN += 1;
      if (!soonest || c.due < soonest) soonest = c.due;
    });
    return { soonest: soonest, overdueN: overdueN };
  }

  function dashSortOpen(bins, mode, order, today, nextCount) {
    var list = bins.slice();
    if (mode === "name") {
      return list.sort(dashCompareName);
    }
    if (mode === "next") {
      return list.sort(function (a, b) {
        var d = (nextCount(b) || 0) - (nextCount(a) || 0);
        return d || dashCompareName(a, b);
      });
    }
    if (mode === "due") {
      return list.sort(function (a, b) {
        var ia = dashDueInfo(a, today);
        var ib = dashDueInfo(b, today);
        var ba = ia.soonest ? (ia.soonest < today ? 0 : 1) : 2;
        var bb = ib.soonest ? (ib.soonest < today ? 0 : 1) : 2;
        if (ba !== bb) return ba - bb;
        if ((ia.soonest || "9999-99-99") !== (ib.soonest || "9999-99-99")) {
          return (ia.soonest || "9999-99-99").localeCompare(ib.soonest || "9999-99-99");
        }
        var n = (ib.overdueN || 0) - (ia.overdueN || 0);
        return n || dashCompareName(a, b);
      });
    }
    return dashApplyOrder(list, order);
  }
  // -- end dash-sort-lib --

  function sortedOpenBins(openBins) {
    var prefs = readDashSort();
    return dashSortOpen(openBins, prefs.mode, prefs.order, todayISO(), function (b) {
      return nextCards(b).length;
    });
  }

  function saveDashOpenOrder(openIds) {
    var prefs = readDashSort();
    var known = {};
    (state.bins || []).forEach(function (b) { known[b.id] = true; });
    var live = {};
    (openIds || []).forEach(function (id) { live[id] = true; });
    var rest = (prefs.order || []).filter(function (id) { return known[id] && !live[id]; });
    writeDashSort({ mode: "custom", order: (openIds || []).concat(rest) });
  }

  function moveDashBin(id, delta) {
    var open = state.bins.filter(function (b) { return !isClosed(b); });
    var ids = sortedOpenBins(open).map(function (b) { return b.id; });
    var i = ids.indexOf(id);
    var j = i + delta;
    if (i < 0 || j < 0 || j >= ids.length) return false;
    ids.splice(j, 0, ids.splice(i, 1)[0]);
    dashFocus = id;
    saveDashOpenOrder(ids);
    render();
    return true;
  }

  function openCardAt(binId, cardId) {
    flush().then(function () {
      state.bin = binId;
      state.card = cardId;
      noteRecent(binId);
      var bin = findBin(binId);
      var card = bin && findCard(bin, cardId);
      if (card) state.lane = card.lane;
      state.editing = false;
      writePlace();
      render();
    });
  }

  function showBinOverview() {
    flush().then(function () {
      state.card = "";
      state.editing = false;
      writePlace();
      render();
    });
  }

  function actionRow(bin, card, opts) {
    opts = opts || {};
    var today = todayISO();
    var row = el("button", "dash-item" + (card.priority === "high" ? " is-high" : ""));
    row.type = "button";
    var title = el("span", "dash-title");
    if (card.priority === "high" || card.priority === "low") {
      title.appendChild(el("span", "pri-mark is-" + card.priority, card.priority === "high" ? "!" : "·"));
    }
    title.appendChild(document.createTextNode(card.title || ""));
    row.appendChild(title);
    var nxt = nextStepOf(card);
    if (nxt) row.appendChild(el("span", "dash-next", nxt.text));
    var meta = el("span", "dash-meta");
    if (opts.showBin && bin && bin.name) meta.appendChild(el("span", "dash-bin-name", bin.name));
    var chips = dateChips(card, today);
    if (chips) meta.appendChild(chips);
    if (meta.childNodes.length) row.appendChild(meta);
    row.addEventListener("click", function () { openCardAt(bin.id, card.id); });
    return row;
  }

  function dashSection(title, items, emptyLine, showBin, tone) {
    var sec = el("section", "dash-section" + (tone ? " is-" + tone : ""));
    sec.appendChild(dashHeadBand(title, items.length, tone || ""));
    if (!items.length) {
      if (emptyLine) sec.appendChild(el("p", "hint", emptyLine));
      else return null;
      return sec;
    }
    var list = el("div", "dash-list");
    items.forEach(function (it) {
      list.appendChild(actionRow(it.bin, it.card, { showBin: showBin }));
    });
    sec.appendChild(list);
    return sec;
  }

  function render() {
    var filesEl = app.querySelector(".files");
    if (filesEl) listTop = filesEl.scrollTop;
    app.textContent = "";
    var cb = currentBin();
    setAccent(state.bin && cb ? cb.color : "");
    if (!state.bin) renderHome();
    else renderInside();
    var next = app.querySelector(".files");
    if (next) next.scrollTop = listTop;
    if (state.focus === "extract") {
      var box = $("#extract");
      if (box) box.focus();
      state.focus = "";
    } else if (state.focus === "edit") {
      var editBtn = app.querySelector(".card-edit");
      if (editBtn) editBtn.focus();
      state.focus = "";
    } else if (state.quickTodo) {
      var qt = app.querySelector(".quick-todo-edit");
      if (qt) qt.focus();
    } else if (state.focus === "title") {
      var title = $("#fTitle");
      if (title) title.focus();
      state.focus = "";
    }
    paintFollowChip();
  }

  function clearDashDrop(list) {
    var nodes = list.querySelectorAll(".dash-bin");
    for (var i = 0; i < nodes.length; i++) {
      nodes[i].classList.remove("drop-before", "drop-after");
    }
  }

  function dropIndexFromPoint(list, clientY, dragId, paint) {
    if (paint) clearDashDrop(list);
    var nodes = [].filter.call(list.querySelectorAll(".dash-bin"), function (n) {
      return n.getAttribute("data-bin") !== dragId && !n.classList.contains("is-closed");
    });
    if (!nodes.length) return 0;
    for (var i = 0; i < nodes.length; i++) {
      var r = nodes[i].getBoundingClientRect();
      if (clientY < r.top + r.height / 2) {
        if (paint) nodes[i].classList.add("drop-before");
        return i;
      }
    }
    if (paint) nodes[nodes.length - 1].classList.add("drop-after");
    return nodes.length;
  }

  function endDashDrag(e, cancelled) {
    if (!dashDrag) return;
    if (e && e.pointerId != null && dashDrag.pointerId != null && e.pointerId !== dashDrag.pointerId) return;
    var id = dashDrag.id;
    var list = dashDrag.list;
    var ids = dashDrag.ids || [];
    var y = e && e.clientY != null ? e.clientY : 0;
    var box = dashDrag.box;
    dashDrag = null;
    clearDashDrop(list);
    if (box) box.classList.remove("is-dragging");
    if (cancelled) return;
    var without = ids.filter(function (x) { return x !== id; });
    var to = dropIndexFromPoint(list, y, id, false);
    without.splice(to, 0, id);
    var same = without.length === ids.length && without.every(function (x, i) { return x === ids[i]; });
    if (same) return;
    dashFocus = id;
    saveDashOpenOrder(without);
    render();
  }

  document.addEventListener("pointermove", function (e) {
    if (!dashDrag) return;
    if (e.pointerId != null && e.pointerId !== dashDrag.pointerId) return;
    dropIndexFromPoint(dashDrag.list, e.clientY, dashDrag.id, true);
  });
  document.addEventListener("pointerup", function (e) { endDashDrag(e, false); });
  document.addEventListener("pointercancel", function (e) { endDashDrag(e, true); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && dashDrag) {
      e.preventDefault();
      endDashDrag(e, true);
    }
  });

  function bindDashDrag(list, openBins) {
    list.addEventListener("pointerdown", function (e) {
      if (e.button !== 0) return;
      var handle = e.target.closest && e.target.closest(".dash-handle");
      if (!handle || !list.contains(handle)) return;
      var box = handle.closest(".dash-bin");
      if (!box || box.classList.contains("is-closed")) return;
      e.preventDefault();
      var id = box.getAttribute("data-bin");
      var ids = openBins.map(function (b) { return b.id; });
      dashDrag = { id: id, box: box, list: list, pointerId: e.pointerId, ids: ids };
      try { handle.setPointerCapture(e.pointerId); } catch (err) { /* pointer capture optional */ }
      box.classList.add("is-dragging");
    });
  }

  function renderHome() {
    capTitle.textContent = "planBIN · Dashboard";
    document.title = "planBIN · Dashboard";
    var home = el("div", "home");
    var bar = el("div", "toolbar");
    var add = el("button", "rw-btn-primary rw-new-bin", "+ New Bin");
    add.type = "button";
    add.setAttribute("data-tip", "New bin (N)");
    add.addEventListener("click", function () { openBin(); });
    bar.appendChild(add);
    var openBins = state.bins.filter(function (b) { return !isClosed(b); });
    var closedBins = state.bins.filter(isClosed);
    var prefs = readDashSort();
    if (openBins.length) {
      var sortBox = el("label", "dash-sort");
      sortBox.appendChild(el("span", "", "Sort"));
      var sortSel = el("select");
      sortSel.setAttribute("aria-label", "Sort bins");
      [
        ["custom", "Custom"],
        ["name", "Name"],
        ["next", "Most next items"],
        ["due", "Most overdue / due soonest"]
      ].forEach(function (opt) {
        var o = el("option", "", opt[1]);
        o.value = opt[0];
        if (prefs.mode === opt[0]) o.selected = true;
        sortSel.appendChild(o);
      });
      sortSel.addEventListener("change", function () {
        var cur = readDashSort();
        cur.mode = sortSel.value;
        if (DASH_SORT_MODES.indexOf(cur.mode) < 0) cur.mode = "custom";
        writeDashSort(cur);
        render();
      });
      sortBox.appendChild(sortSel);
      bar.appendChild(sortBox);
    }
    bar.appendChild(el("span", "spacer"));
    bar.appendChild(followButton());
    home.appendChild(bar);
    home.appendChild(el("h1", "rw-canvas-title", "Dashboard"));
    home.appendChild(el("p", "legend", laneName("going") + ". " + laneName("doing") + ". " + laneName("done") + "."));
    openBins = sortedOpenBins(openBins);
    if (!state.bins.length) {
      home.appendChild(el("p", "empty", "No bins. Make one for Work, the house, or a creative project. Each bin keeps its own cards."));
    }
    var sched = scheduleLists(openBins);
    var top = el("div", "dash-agenda");
    var overdueSec = dashSection("Overdue", sched.overdue, "", true, "overdue");
    var todaySec = dashSection("Due today", sched.dueToday, "", true, "today");
    var weekSec = dashSection("This week", sched.thisWeek, "", true, "week");
    var followSec = dashSection("Follow-ups due", sched.followUps, "", true, "follow");
    if (overdueSec) top.appendChild(overdueSec);
    if (todaySec) top.appendChild(todaySec);
    if (weekSec) top.appendChild(weekSec);
    if (followSec) top.appendChild(followSec);
    if (top.childNodes.length) home.appendChild(top);
    function binBlock(b, quiet) {
      var n = counts(b);
      var box = el("section", "dash-bin" + (quiet ? " is-closed" : ""));
      box.setAttribute("data-bin", b.id);
      var row = el("div", "conn-row" + (quiet ? " is-closed" : ""));
      var open = el("button", "conn");
      open.type = "button";
      var meta = el("span", "meta");
      var nameLine = el("span", "name-line");
      nameLine.appendChild(el("span", "name", b.name));
      var tag = laneTag(b);
      if (tag) nameLine.appendChild(tag);
      meta.appendChild(nameLine);
      var nxt = quiet ? [] : nextCards(b);
      meta.appendChild(countPills(b, n, nxt.length, quiet));
      row.className += " dash-bin-head";
      binVars(box, b);
      open.appendChild(binPic(b, "sm"));
      open.appendChild(meta);
      open.addEventListener("click", function () { enter(b.id); });
      var rename = el("button", "", "Rename");
      rename.type = "button";
      rename.addEventListener("click", function () { openBin(b); });
      var rm = el("button", "", "Remove");
      rm.type = "button";
      rm.addEventListener("click", function () { removeBin(b); });
      if (!quiet) {
        var handle = el("button", "dash-handle", "\u2630");
        handle.type = "button";
        handle.title = "Drag to reorder. Alt+Up or Alt+Down to move.";
        handle.setAttribute("aria-label", "Reorder " + (b.name || "bin"));
        handle.tabIndex = 0;
        var up = el("button", "dash-shift");
        up.type = "button";
        up.title = "Move up";
        up.setAttribute("aria-label", "Move " + (b.name || "bin") + " up");
        up.disabled = openBins[0] && openBins[0].id === b.id;
        up.appendChild(rwIcon("up"));
        up.addEventListener("click", function () { moveDashBin(b.id, -1); });
        var down = el("button", "dash-shift");
        down.type = "button";
        down.title = "Move down";
        down.setAttribute("aria-label", "Move " + (b.name || "bin") + " down");
        down.disabled = openBins[openBins.length - 1] && openBins[openBins.length - 1].id === b.id;
        down.appendChild(rwIcon("down"));
        down.addEventListener("click", function () { moveDashBin(b.id, 1); });
        box.addEventListener("keydown", function (e) {
          if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
          if (typingNow()) return;
          e.preventDefault();
          moveDashBin(b.id, e.key === "ArrowUp" ? -1 : 1);
        });
        row.appendChild(handle);
      }
      row.appendChild(open);
      if (!quiet) {
        row.appendChild(up);
        row.appendChild(down);
      }
      row.appendChild(rename);
      row.appendChild(rm);
      box.appendChild(row);
      if (!quiet) {
        var body = el("div", "dash-bin-body");
        if (nxt.length) {
          nxt.forEach(function (card) {
            body.appendChild(actionRow(b, card, { showBin: false }));
          });
        } else {
          body.appendChild(el("p", "hint", "No next items in this bin."));
        }
        box.appendChild(body);
      }
      return box;
    }
    var binList = el("div", "dash-bin-list");
    openBins.forEach(function (b) { binList.appendChild(binBlock(b, false)); });
    if (openBins.length) bindDashDrag(binList, openBins);
    home.appendChild(binList);
    if (dashFocus) {
      var focusEl = binList.querySelector('.dash-bin[data-bin="' + dashFocus + '"] .dash-handle');
      dashFocus = "";
      if (focusEl) focusEl.focus();
    }
    if (closedBins.length) {
      home.appendChild(el("p", "closed-head", "Closed"));
      closedBins.forEach(function (b) { home.appendChild(binBlock(b, true)); });
    }
    app.appendChild(home);
  }

  function binOverview(bin) {
    var pane = el("div", "bin-overview");
    var n = counts(bin);
    var nxt = nextCards(bin);
    var top = el("div", "bin-overview-head");
    top.appendChild(countPills(bin, n, nxt.length, false));
    pane.appendChild(top);
    var nextSec = el("section", "dash-section is-next");
    nextSec.appendChild(dashHeadBand("Next", nxt.length, "next"));
    if (!nxt.length) nextSec.appendChild(el("p", "hint", "No next steps. Open a card and mark one to-do as next."));
    else {
      var nextList = el("div", "dash-list");
      nxt.forEach(function (card) { nextList.appendChild(actionRow(bin, card, { showBin: false })); });
      nextSec.appendChild(nextList);
    }
    pane.appendChild(nextSec);
    var sched = scheduleLists([bin]);
    var overdueSec = dashSection("Overdue", sched.overdue, "", false, "overdue");
    var todaySec = dashSection("Due today", sched.dueToday, "", false, "today");
    var weekSec = dashSection("This week", sched.thisWeek, "", false, "week");
    var followSec = dashSection("Follow-ups due", sched.followUps, "", false, "follow");
    if (overdueSec) pane.appendChild(overdueSec);
    if (todaySec) pane.appendChild(todaySec);
    if (weekSec) pane.appendChild(weekSec);
    if (followSec) pane.appendChild(followSec);
    var deferred = (bin.cards || []).filter(function (c) {
      return !c.finished && c.lane !== "done" && isDeferred(c);
    }).sort(sortPri);
    if (deferred.length) {
      var defSec = el("section", "dash-section is-defer");
      defSec.appendChild(dashHeadBand("Deferred", deferred.length, "defer"));
      var defList = el("div", "dash-list");
      deferred.forEach(function (card) { defList.appendChild(actionRow(bin, card, { showBin: false })); });
      defSec.appendChild(defList);
      pane.appendChild(defSec);
    }
    return pane;
  }

  function renderInside() {
    var bin = currentBin();
    if (!bin) { state.bin = ""; renderHome(); return; }
    capTitle.textContent = "planBIN · " + bin.name;
    document.title = "planBIN · " + bin.name;
    var n = counts(bin);

    var bar = el("div", "toolbar");
    /* HIG pass: Dashboard, Bins and + New Bin live in the bins rail, so the inside-bin toolbar
       keeps only the view tabs, the Color and Follow ghost icons, and Capture. */
    var paint = el("button", "rw-ghost-btn rw-color-btn");
    paint.type = "button";
    paint.appendChild(rwIcon("color"));
    paint.setAttribute("aria-label", "Bin name and color");
    paint.title = "Bin name and color";
    paint.addEventListener("click", function () { openBin(bin); });
    var lanes = el("span", "lanes");
    var view = viewOf(state.lane);
    VIEWS.forEach(function (v) {
      var b = el("button", view === v.id ? "on" : "");
      b.type = "button";
      b.appendChild(document.createTextNode(v.name));
      var total = 0;
      v.lanes.forEach(function (l) { total += n[l]; });
      b.appendChild(el("span", "n", String(total)));
      b.addEventListener("click", function () {
        if (view === v.id) return;
        flush().then(function () {
          state.lane = v.lanes[0];
          var card = currentCard();
          if (card && viewOf(card.lane) !== v.id) {
            state.card = "";
            state.editing = false;
          }
          writePlace();
          render();
        });
      });
      lanes.appendChild(b);
    });
    var make = el("button", "", "Capture");
    make.type = "button";
    make.className = "rw-btn-primary";
    make.title = "Capture a card into Going To Do";
    make.addEventListener("click", openCardDlg);
    var overBtn = el("button", state.card ? "" : "on", "Overview");
    overBtn.type = "button";
    overBtn.title = "This bin's next items and dates";
    overBtn.addEventListener("click", showBinOverview);
    bar.appendChild(overBtn);
    bar.appendChild(lanes);
    bar.appendChild(el("span", "spacer"));
    bar.appendChild(paint);
    bar.appendChild(make);
    bar.appendChild(followButton());
    app.appendChild(bar);
    app.appendChild(binBand(bin));
    if (isClosed(bin)) {
      var note = el("p", "bin-closed-note");
      note.textContent = bin.archived ? "This bin is archived." : "This bin is closed.";
      app.appendChild(note);
    }

    var open = findCard(bin, state.card);
    var work = binVars(el("div", "work has-profile" + (open ? " has-open-card" : "")), bin);
    work.appendChild(binProfile(bin, n));
    var files = el("div", "files");
    if (view === "done") {
      files.appendChild(el("p", "folder-name", laneName("done")));
      var list = cardsIn(bin, "done");
      if (!list.length) files.appendChild(el("p", "hint", emptyLane("done")));
      list.forEach(function (card) { files.appendChild(cardRow(card)); });
    } else {
      var shut = readRail();
      ["going", "doing"].forEach(function (lane) {
        var set = el("section", "rail-set" + (shut[lane] ? " shut" : ""));
        var head = el("button", "folder-name rail-head");
        head.type = "button";
        head.setAttribute("aria-expanded", shut[lane] ? "false" : "true");
        head.appendChild(el("span", "caret", shut[lane] ? "\u25b8" : "\u25be"));
        head.appendChild(document.createTextNode(laneName(lane)));
        head.appendChild(el("span", "n", String(n[lane])));
        head.addEventListener("click", function () {
          toggleRail(lane);
          render();
        });
        set.appendChild(head);
        if (!shut[lane]) {
          var items = cardsIn(bin, lane);
          if (!items.length) set.appendChild(el("p", "hint", emptyLane(lane)));
          items.forEach(function (card) { set.appendChild(cardRow(card)); });
        }
        files.appendChild(set);
      });
    }
    work.appendChild(files);

    var pane = el("div", "view");
    if (!open) {
      state.editing = false;
      pane.appendChild(binOverview(bin));
    } else if (state.editing) {
      pane.appendChild(cardFace(open));
    } else {
      pane.appendChild(cardRead(open));
    }
    work.appendChild(pane);
    app.appendChild(work);
  }

  // bin identity 20261208: the big title band in the bin's color.
  // bin header 20261210: one header, the bin name once. "Grok is in" is a chip beside the name:
  // lit while Follow is on, dim while it is off.
  function binBand(bin) {
    var band = binVars(el("div", "bin-band"), bin);
    var title = el("div", "bin-band-title");
    title.appendChild(el("h1", "bin-band-name", bin.name));
    title.appendChild(binCaption(bin));
    band.appendChild(title);
    var on = followOn();
    var chip = el("span", "grok-chip" + (on ? " on" : ""), "Grok is in");
    chip.title = on ? "Follow is on" : "Follow is off";
    band.appendChild(chip);
    var tag = laneTag(bin);
    if (tag) band.appendChild(tag);
    return band;
  }

  // bin caption 20261210: a one-line subtitle under the bin name. Click it to edit in place;
  // Enter or leaving the field saves, Esc cancels. Empty shows a faint "add a caption\u2026".
  // Kept in store/bin-profiles.yaml (caption:) through the bin's profile save.
  function binCaption(bin) {
    var cap = el("button", "bin-caption" + (bin.caption ? "" : " is-empty"), bin.caption || "add a caption\u2026");
    cap.type = "button";
    cap.title = "Bin caption. Click to edit.";
    cap.addEventListener("click", function () { editCaption(bin, cap); });
    return cap;
  }

  function editCaption(bin, cap) {
    var input = el("input", "bin-caption-edit");
    input.type = "text";
    input.maxLength = 160;
    input.value = bin.caption || "";
    input.placeholder = "add a caption\u2026";
    input.setAttribute("aria-label", "Caption for " + bin.name);
    input.autocomplete = "off";
    var closed = false;
    function done(save) {
      if (closed) return;
      closed = true;
      if (!save) { render(); return; }
      var text = input.value.replace(/\s+/g, " ").trim();
      if (text === (bin.caption || "")) { render(); return; }
      send("/api/bins/" + enc(bin.id) + "/profile", "POST", { caption: text, focus: false }).then(function (j) {
        take(j);
        render();
      });
    }
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); done(true); }
      else if (e.key === "Escape") { e.preventDefault(); done(false); }
    });
    input.addEventListener("blur", function () { done(true); });
    cap.replaceWith(input);
    input.focus();
    input.select();
  }

  // bin identity 20261208: the bin's profile sidebar (like a GitHub profile): picture, name, color,
  // lane, short description, and status. Status rows open that part of the bin.
  function binProfile(bin, n) {
    var side = el("aside", "bin-profile");
    side.setAttribute("aria-label", bin.name + " profile");
    side.appendChild(binPic(bin, "lg"));

    var facts = el("dl", "bin-profile-facts");
    facts.appendChild(el("dt", "", "Lane"));
    var laneDd = el("dd");
    var laneSel = el("select", "bin-lane-pick");
    laneSel.setAttribute("aria-label", "Lane for " + bin.name);
    [""].concat(LANE_TAGS).forEach(function (id) {
      var o = el("option", "", id || "none");
      o.value = id;
      if ((bin.lane || "") === id) o.selected = true;
      laneSel.appendChild(o);
    });
    laneSel.addEventListener("change", function () {
      send("/api/bins/" + enc(bin.id) + "/profile", "POST", { lane: laneSel.value, focus: false }).then(function (j) {
        take(j);
        if (j && j.ok) render();
      });
    });
    laneDd.appendChild(laneSel);
    facts.appendChild(laneDd);
    facts.appendChild(el("dt", "", "Color"));
    var colorDd = el("dd", "bin-profile-color");
    var colorBtn = el("button", "bin-color-btn");
    colorBtn.type = "button";
    colorBtn.title = "Bin name and color";
    colorBtn.appendChild(el("span", "bin-color-dot"));
    colorBtn.appendChild(document.createTextNode(bin.color || "none"));
    colorBtn.addEventListener("click", function () { openBin(bin); });
    colorDd.appendChild(colorBtn);
    facts.appendChild(colorDd);
    side.appendChild(facts);
    if (bin.about) side.appendChild(el("p", "bin-profile-about", bin.about));

    var stat = el("div", "bin-profile-status");
    stat.appendChild(el("p", "bin-profile-label", "Status"));
    var view = viewOf(state.lane);
    ["going", "doing", "done"].forEach(function (lane) {
      var pair = [lane, laneName(lane)];
      var on = !state.card && (lane === "done" ? view === "done" : (view === "todo" && state.lane === lane));
      var b = el("button", "bin-stat" + (on ? " on" : ""));
      b.type = "button";
      b.appendChild(el("span", "bin-stat-name", pair[1]));
      b.appendChild(el("span", "bin-stat-n", String(n[lane])));
      b.addEventListener("click", function () {
        flush().then(function () {
          state.lane = lane;
          state.card = "";
          state.editing = false;
          writePlace();
          render();
        });
      });
      stat.appendChild(b);
    });
    if (bin.archived) stat.appendChild(el("p", "bin-profile-note", "Archived"));
    else if (bin.closed) stat.appendChild(el("p", "bin-profile-note", "Closed"));
    side.appendChild(stat);

    var pic = el("div", "bin-profile-pic");
    var file = el("input");
    file.type = "file";
    file.accept = "image/png,image/jpeg";
    file.hidden = true;
    file.addEventListener("change", function () {
      var f = file.files && file.files[0];
      if (!f) return;
      if (!/^image\/(png|jpeg)$/.test(f.type)) { say("Pick a PNG or JPG picture.", true); return; }
      say("Saving the picture…");
      api("/api/bins/" + enc(bin.id) + "/image", { method: "POST", headers: { "Content-Type": f.type }, body: f }).then(function (j) {
        take(j);
        if (j && j.ok) { say("Picture saved."); render(); }
      });
    });
    var setBtn = el("button", "", bin.image ? "Change picture" : "Set picture");
    setBtn.type = "button";
    setBtn.title = "A square PNG or JPG. It is kept in store\\bin-images.";
    setBtn.addEventListener("click", function () { file.click(); });
    pic.appendChild(setBtn);
    pic.appendChild(file);
    if (bin.image) {
      var rmPic = el("button", "ghost", "Remove picture");
      rmPic.type = "button";
      rmPic.title = "Stop showing the picture. The file stays in store\\bin-images.";
      rmPic.addEventListener("click", function () {
        send("/api/bins/" + enc(bin.id) + "/profile", "POST", { image: "", focus: false }).then(function (j) {
          take(j);
          if (j && j.ok) render();
        });
      });
      pic.appendChild(rmPic);
    }
    side.appendChild(pic);
    return side;
  }

  function emptyLane(lane) {
    if (lane === "doing") return "No next steps. Open a card and mark one to-do as next.";
    if (lane === "done") return "Nothing finished in this bin.";
    return "Nothing captured. Capture what is on your mind.";
  }

  function cardRow(card) {
    var row = el("div", "row" + (card.id === state.card ? " on" : ""));
    row.setAttribute("data-card", card.id);
    var nxt = card.steps.filter(function (s) { return s.next && !s.done; })[0];
    if (card.lane === "doing" && nxt) {
      var tick = el("input", "tick");
      tick.type = "checkbox";
      tick.title = "The next step is done";
      tick.setAttribute("aria-label", "The next step is done");
      tick.addEventListener("click", function (e) {
        e.preventDefault();
        e.stopPropagation();
        act("/api/steps/" + enc(nxt.id) + "/check?b=" + enc(state.bin) + "&c=" + enc(card.id), "POST");
      });
      row.appendChild(tick);
    }
    var body = el("button", "body");
    body.type = "button";
    if (card.priority === "high" || card.priority === "low") {
      body.appendChild(el("span", "pri-mark is-" + card.priority, card.priority === "high" ? "!" : "·"));
    }
    var sub = blurb(card);
    body.appendChild(el("span", "nm", card.title));
    body.appendChild(el("span", "sub" + (sub.cls ? " " + sub.cls : ""), sub.text));
    var rowDates = dateChips(card, todayISO());
    if (rowDates) body.appendChild(rowDates);
    body.addEventListener("click", function () {
      if (state.card === card.id && !state.editing) return;
      flush().then(function () {
        state.card = card.id;
        state.editing = false;
        writePlace();
        render();
      });
    });
    row.appendChild(body);
    return row;
  }

  function startEdit() {
    state.editing = true;
    state.focus = "title";
    render();
  }

  function endEdit() {
    flush().then(function () {
      state.editing = false;
      state.focus = "edit";
      render();
    });
  }

  function cardRead(card) {
    var face = el("article", "card is-read");
    face.setAttribute("data-card", card.id);
    var bin = currentBin();
    var open = card.steps.filter(function (s) { return !s.done; });
    var nxt = open.filter(function (s) { return s.next; })[0];
    var rest = open.filter(function (s) { return s !== nxt; });
    var done = card.steps.filter(function (s) { return s.done; });

    // 1. Title (with the Edit button beside it)
    var head = el("div", "card-head");
    head.appendChild(el("h1", "card-title", card.title));
    var edit = el("button", "card-edit", "Edit");
    edit.type = "button";
    edit.title = "Edit this card";
    edit.addEventListener("click", startEdit);
    head.appendChild(edit);
    face.appendChild(head);

    // 2. The next step: its own block, the loudest thing after the title
    var slot = el("section", "next-block");
    var kick = el("p", "next-label");
    var nextText = el("p", "next-text");
    if (card.lane === "done") {
      slot.className = "next-block is-done";
      kick.textContent = "Done";
      nextText.textContent = "Got it done.";
    } else if (nxt) {
      kick.textContent = "Next";
      nextText.textContent = nxt.text;
    } else {
      slot.className = "next-block is-need";
      kick.appendChild(el("span", "chip-need", "needs a next step"));
      nextText.textContent = open.length
        ? "Mark one to-do as next."
        : "Extract the to-dos, then mark the next step.";
    }
    slot.appendChild(kick);
    slot.appendChild(nextText);
    face.appendChild(slot);

    // 3. Outcome, smaller
    if (card.outcome) {
      var out = el("div", "read-block read-done-like");
      out.appendChild(el("p", "block-label", "Done looks like"));
      out.appendChild(el("p", "read-outcome", card.outcome));
      face.appendChild(out);
    }

    // 4. Meta row: lane, priority, bin, tags
    var chips = el("div", "card-chips");
    var laneChip = el("span", "chip-status");
    laneChip.textContent = laneName(card.lane);
    chips.appendChild(laneChip);
    if (card.priority === "high" || card.priority === "low") {
      var pri = el("span", "chip-priority is-" + card.priority, card.priority + " priority");
      chips.appendChild(pri);
    }
    var readDates = dateChips(card, todayISO());
    if (readDates) {
      Array.prototype.forEach.call(readDates.children, function (chip) {
        chips.appendChild(chip);
      });
    }
    if (bin && bin.name) {
      var ctx = el("span", "chip-context");
      ctx.textContent = bin.name;
      ctx.title = "Context";
      chips.appendChild(ctx);
    }
    (card.tags || []).forEach(function (tag) {
      chips.appendChild(el("span", "chip-tag", String(tag)));
    });
    face.appendChild(chips);

    // 5. The open to-dos, in the card's steps order.
    // to-do next/order 20261210: the next to-do is in this list too, marked, so it can be picked and ordered
    // from here. Each row: a small grip to drag it into place, the text, and a Next button (the Edit view's
    // own next toggle, POST /api/steps/<id>/next: one next per card, click again to clear).
    if (open.length) {
      var canEdit = card.lane !== "done";
      var then = el("div", "read-block read-then");
      then.appendChild(el("p", "block-label", open.length === 1 ? "1 open to-do" : open.length + " open to-dos"));
      var list = el("ul", "read-steps" + (canEdit ? " can-order" : ""));
      open.forEach(function (step) {
        var li = el("li", "read-step" + (step.next ? " is-next" : ""));
        li.setAttribute("data-step", step.id);
        if (canEdit) {
          // to-do done 20261210: a tick at the start of each row marks the to-do done, the Edit view's own
          // checkbox and endpoint (POST /api/steps/<id>/check). Done to-dos drop into the "N done" fold below.
          var tick = el("input", "tick todo-tick");
          tick.type = "checkbox";
          tick.checked = false;
          tick.title = "Done";
          tick.setAttribute("aria-label", "Done: " + step.text);
          tick.addEventListener("click", function (e) {
            e.preventDefault();
            act("/api/steps/" + enc(step.id) + "/check" + q(), "POST");
          });
          li.appendChild(tick);
          var grip = el("span", "todo-grip", "\u283f");
          grip.title = "Drag to reorder";
          grip.setAttribute("aria-hidden", "true");
          li.appendChild(grip);
        }
        li.appendChild(el("span", "read-step-text", step.text));
        if (step.next) li.appendChild(el("span", "todo-next-tag", "Next up"));
        if (canEdit) {
          var nb = el("button", "todo-next" + (step.next ? " on" : ""), step.next ? "\u2605" : "\u2606");
          nb.title = "Mark as next";
          nb.setAttribute("aria-label", "Mark as next");
          nb.setAttribute("aria-pressed", step.next ? "true" : "false");
          nb.type = "button";
          nb.addEventListener("click", function () {
            act("/api/steps/" + enc(step.id) + "/next" + q(), "POST");
          });
          li.appendChild(nb);
        }
        list.appendChild(li);
      });
      if (canEdit && open.length > 1) wireTodoDrag(list, card);
      then.appendChild(list);
      face.appendChild(then);
    } else if (!card.steps.length && card.lane !== "done") {
      face.appendChild(quickTodoLine(card, true));
    }

    // quick to-do 20261210: a card that already has to-dos gets a faint "add a to-do…" line under them
    if (card.steps.length && card.lane !== "done") face.appendChild(quickTodoLine(card, false));

    // Done to-dos stay out of the way
    if (done.length) {
      var gone = el("details", "read-block read-gone");
      gone.appendChild(el("summary", "block-label", done.length === 1 ? "1 done" : done.length + " done"));
      var dl = el("ul", "read-steps");
      done.forEach(function (step) {
        var li = el("li", "read-step is-done");
        li.appendChild(el("span", "read-step-text", step.text));
        dl.appendChild(li);
      });
      gone.appendChild(dl);
      face.appendChild(gone);
    }

    if (card.capture) {
      var cap = el("div", "read-block read-mind");
      cap.appendChild(el("p", "block-label", "On your mind"));
      var body = el("p", "read-capture");
      body.textContent = card.capture;
      cap.appendChild(body);
      face.appendChild(cap);
    }

    var who = provenance(card);
    if (who) face.appendChild(el("p", "card-provenance", who));
    return face;
  }

  // to-do order 20261210: drag a row by its grip to reorder the open to-dos on the card detail. The new order
  // of the open to-dos is saved with POST /api/steps/order; done to-dos keep their places.
  function wireTodoDrag(list, card) {
    var drag = null;
    function rows() { return Array.prototype.slice.call(list.querySelectorAll(".read-step")); }
    function clearMarks() {
      rows().forEach(function (r) { r.classList.remove("drop-before", "drop-after"); });
    }
    function targetAt(y) {
      var rs = rows();
      for (var i = 0; i < rs.length; i++) {
        var box = rs[i].getBoundingClientRect();
        if (y < box.top + box.height / 2) return { row: rs[i], before: true };
      }
      return rs.length ? { row: rs[rs.length - 1], before: false } : null;
    }
    list.addEventListener("pointerdown", function (e) {
      var grip = e.target.closest ? e.target.closest(".todo-grip") : null;
      if (!grip || e.button !== 0) return;
      var li = grip.closest(".read-step");
      if (!li) return;
      e.preventDefault();
      drag = { li: li, target: null };
      li.classList.add("is-dragging");
      try { grip.setPointerCapture(e.pointerId); } catch (err) { /* optional */ }
    });
    list.addEventListener("pointermove", function (e) {
      if (!drag) return;
      clearMarks();
      var t = targetAt(e.clientY);
      drag.target = t;
      if (t && t.row !== drag.li) t.row.classList.add(t.before ? "drop-before" : "drop-after");
    });
    function finish(save) {
      if (!drag) return;
      var d = drag;
      drag = null;
      clearMarks();
      d.li.classList.remove("is-dragging");
      if (!save || !d.target || d.target.row === d.li) return;
      var before = rows().map(function (r) { return r.getAttribute("data-step"); });
      var order = before.filter(function (id) { return id !== d.li.getAttribute("data-step"); });
      var at = order.indexOf(d.target.row.getAttribute("data-step"));
      if (at < 0) return;
      order.splice(d.target.before ? at : at + 1, 0, d.li.getAttribute("data-step"));
      if (order.join(",") === before.join(",")) return;
      send("/api/steps/order" + q(), "POST", { order: order }).then(function (j) { take(j); });
    }
    list.addEventListener("pointerup", function () { finish(true); });
    list.addEventListener("pointercancel", function () { finish(false); });
  }

  // quick to-do 20261210: click "No to-dos yet." (or the faint "add a to-do…" line under the to-dos) to write
  // a to-do in place, like the bin caption. Enter saves just the text through the existing to-do add
  // (POST /api/steps) and keeps the input open for the next one. Esc, or leaving an empty field, closes it.
  function quickTodoLine(card, none) {
    var line;
    if (state.quickTodo === card.id) {
      line = el("input", "quick-todo-edit");
      line.type = "text";
      line.maxLength = 240;
      line.placeholder = "add a to-do\u2026";
      line.setAttribute("aria-label", "New to-do for " + card.title);
      line.autocomplete = "off";
      var closed = false;
      function close() {
        if (closed) return;
        closed = true;
        state.quickTodo = "";
        render();
      }
      function save(keepOpen) {
        if (closed) return;
        var text = line.value.replace(/\s+/g, " ").trim();
        if (!text) { if (!keepOpen) close(); else line.focus(); return; }
        closed = true;
        state.quickTodo = keepOpen ? card.id : "";
        send("/api/steps" + q(), "POST", { text: text }).then(function (j) {
          if (!j || !j.ok) { state.quickTodo = card.id; closed = false; }
          take(j);
        });
      }
      line.addEventListener("keydown", function (e) {
        if (e.key === "Enter") { e.preventDefault(); save(true); }
        else if (e.key === "Escape") { e.preventDefault(); close(); }
      });
      line.addEventListener("blur", function () { save(false); });
      return line;
    }
    line = el("button", "quick-todo" + (none ? " hint is-none" : " is-add"), none ? "No to-dos yet." : "add a to-do\u2026");
    line.type = "button";
    line.title = "Click to add a to-do";
    line.addEventListener("click", function () {
      state.quickTodo = card.id;
      render();
    });
    return line;
  }

  function cardFace(card) {
    var face = el("article", "card is-edit");
    face.setAttribute("data-card", card.id);
    var bar = el("div", "card-edit-bar");
    var done = el("button", "card-done", "Done");
    done.type = "button";
    done.title = "Save and return to the card";
    done.addEventListener("click", endEdit);
    var cancel = el("button", "card-cancel ghost", "Cancel");
    cancel.type = "button";
    cancel.title = "Return to the card";
    cancel.addEventListener("click", endEdit);
    bar.appendChild(cancel);
    bar.appendChild(done);
    face.appendChild(bar);
    face.appendChild(el("p", "stamp", laneName(card.lane)));

    var title = el("label", "field");
    title.appendChild(el("span", "", "Card"));
    var titleInput = el("input");
    titleInput.id = "fTitle";
    titleInput.type = "text";
    titleInput.maxLength = 120;
    titleInput.value = card.title;
    titleInput.addEventListener("input", function () {
      var nm = app.querySelector(".row.on .nm");
      if (nm) nm.textContent = titleInput.value.trim() || card.title;
      scheduleSave();
    });
    title.appendChild(titleInput);
    face.appendChild(title);

    var outcome = el("label", "field");
    outcome.appendChild(el("span", "", "Done looks like"));
    var outcomeInput = el("input");
    outcomeInput.id = "fOutcome";
    outcomeInput.type = "text";
    outcomeInput.maxLength = 240;
    outcomeInput.placeholder = "What does done look like?";
    outcomeInput.value = card.outcome;
    outcomeInput.addEventListener("input", scheduleSave);
    outcome.appendChild(outcomeInput);
    face.appendChild(outcome);

    var capture = el("label", "field");
    capture.appendChild(el("span", "", "On your mind"));
    var captureInput = el("textarea");
    captureInput.id = "fCapture";
    captureInput.placeholder = "Dump it here, then extract the to-dos.";
    captureInput.value = card.capture;
    captureInput.addEventListener("input", scheduleSave);
    capture.appendChild(captureInput);
    face.appendChild(capture);

    function dateField(id, label, value) {
      var box = el("label", "field field-date");
      box.appendChild(el("span", "", label));
      var row = el("span", "date-field-row");
      var input = el("input");
      input.id = id;
      input.type = "date";
      input.value = value || "";
      input.addEventListener("input", scheduleSave);
      input.addEventListener("change", scheduleSave);
      var clear = el("button", "ghost date-clear", "Clear");
      clear.type = "button";
      clear.addEventListener("click", function () {
        input.value = "";
        scheduleSave();
      });
      row.appendChild(input);
      row.appendChild(clear);
      box.appendChild(row);
      return box;
    }
    var dates = el("div", "date-fields");
    dates.appendChild(dateField("fDue", "Due", card.due));
    dates.appendChild(dateField("fFollow", "Follow-up", card.follow_up));
    dates.appendChild(dateField("fDefer", "Defer until", card.defer_until));
    var priField = el("label", "field field-date");
    priField.appendChild(el("span", "", "Priority"));
    var priSel = el("select");
    priSel.id = "fPriority";
    [["", "Normal"], ["high", "High"], ["low", "Low"]].forEach(function (opt) {
      var o = el("option", "", opt[1]);
      o.value = opt[0];
      if ((card.priority || "") === opt[0]) o.selected = true;
      priSel.appendChild(o);
    });
    priSel.addEventListener("change", function () {
      var level = priSel.value || "normal";
      act("/api/cards/" + enc(card.id) + "/priority?b=" + enc(state.bin), "POST", { level: level });
    });
    priField.appendChild(priSel);
    dates.appendChild(priField);
    face.appendChild(dates);

    face.appendChild(el("p", "block-label", "To-dos"));
    var open = card.steps.filter(function (s) { return !s.done; });
    var nxt = open.filter(function (s) { return s.next; })[0];
    var line = el("p", "next-line");
    if (card.lane === "done") line.textContent = "Got it done.";
    else if (nxt) line.textContent = "Next: " + nxt.text;
    else if (open.length) {
      line.className = "next-line need";
      line.textContent = "No next step yet. Mark one to-do as next.";
    } else {
      line.className = "next-line need";
      line.textContent = "Extract the to-dos, then mark the next step.";
    }
    face.appendChild(line);

    card.steps.forEach(function (step, idx) {
      var row = el("div", "step" + (step.next ? " is-next" : "") + (step.done ? " is-done" : ""));
      row.setAttribute("data-id", step.id);
      var box = el("input", "tick");
      box.type = "checkbox";
      box.checked = !!step.done;
      box.title = step.done ? "Not done yet" : "Done";
      box.setAttribute("aria-label", step.done ? "Not done yet" : "Done");
      box.addEventListener("click", function (e) {
        e.preventDefault();
        act("/api/steps/" + enc(step.id) + "/check" + q(), "POST");
      });
      var text = el("input", "step-text");
      text.type = "text";
      text.maxLength = 240;
      text.value = step.text;
      text.addEventListener("change", function () {
        var seq = ++saveSeq;
        send("/api/steps/" + enc(step.id) + q(), "PUT", { text: text.value }).then(function (j) {
          if (seq !== saveSeq || !j.ok || !j.card) {
            if (j && j.ok === false && seq === saveSeq) say(j.error || "could not save", true);
            return;
          }
          var live = currentCard();
          if (!live) return;
          for (var i = 0; i < live.steps.length; i++) {
            if (live.steps[i].id === step.id) live.steps[i].text = text.value.trim() || live.steps[i].text;
          }
        });
      });
      var next = el("button", "next" + (step.next ? " on" : ""), "Next");
      next.type = "button";
      next.disabled = !!step.done;
      next.title = step.next ? "Clear the next step" : "This is the next step";
      next.addEventListener("click", function () {
        act("/api/steps/" + enc(step.id) + "/next" + q(), "POST");
      });
      var rm = el("button", "x", "\u00d7");
      rm.type = "button";
      rm.title = "Remove to-do";
      rm.addEventListener("click", function () {
        act("/api/steps/" + enc(step.id) + q(), "DELETE");
      });
      var up = el("button", "mv", "\u2191");
      up.type = "button";
      up.title = "Move up";
      up.disabled = idx === 0;
      up.addEventListener("click", function () {
        act("/api/steps/" + enc(step.id) + "/up" + q(), "POST");
      });
      var down = el("button", "mv", "\u2193");
      down.type = "button";
      down.title = "Move down";
      down.disabled = idx === card.steps.length - 1;
      down.addEventListener("click", function () {
        act("/api/steps/" + enc(step.id) + "/down" + q(), "POST");
      });
      row.appendChild(box);
      row.appendChild(text);
      row.appendChild(up);
      row.appendChild(down);
      row.appendChild(next);
      row.appendChild(rm);
      face.appendChild(row);
    });

    var add = el("div", "add-step");
    var extract = el("input");
    extract.id = "extract";
    extract.type = "text";
    extract.maxLength = 240;
    extract.placeholder = "A to-do you can actually do";
    extract.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault();
        pull();
      }
    });
    var pullBtn = el("button", "", "Extract");
    pullBtn.type = "button";
    function pull() {
      var text = extract.value.trim();
      if (!text) { extract.focus(); return; }
      state.focus = "extract";
      act("/api/steps" + q(), "POST", { text: text });
    }
    pullBtn.addEventListener("click", pull);
    add.appendChild(extract);
    add.appendChild(pullBtn);
    face.appendChild(add);

    var actions = el("div", "card-actions");
    if (card.lane === "done") {
      var reopen = el("button", "", "Reopen");
      reopen.type = "button";
      reopen.addEventListener("click", function () {
        act("/api/cards/" + enc(card.id) + "/reopen?b=" + enc(state.bin), "POST");
      });
      actions.appendChild(reopen);
    } else {
      var finish = el("button", "", "Got it done");
      finish.type = "button";
      finish.title = "The whole card is finished";
      finish.addEventListener("click", function () {
        act("/api/cards/" + enc(card.id) + "/finish?b=" + enc(state.bin), "POST");
      });
      actions.appendChild(finish);
    }
    var remove = el("button", "", "Remove");
    remove.type = "button";
    remove.addEventListener("click", function () {
      rwAsk({ title: "Remove this card?", message: "The card and its to-dos are removed.", ok: "Remove" }).then(function (yes) {
        if (yes) act("/api/cards/" + enc(card.id) + "?b=" + enc(state.bin), "DELETE");
      });
    });
    actions.appendChild(remove);
    face.appendChild(actions);
    return face;
  }

  function enter(id) {
    var place = readPlace();
    state.bin = id;
    noteRecent(id);
    if (place.bin === id) {
      state.lane = place.lane;
      state.card = place.card;
    } else {
      state.lane = "going";
      state.card = "";
    }
    var bin = findBin(id);
    var card = bin && findCard(bin, state.card);
    if (card) state.lane = card.lane;
    else state.card = "";
    state.editing = false;
    writePlace();
    render();
  }

  function removeBin(bin) {
    rwAsk({ title: "Remove \"" + bin.name + "\"?", message: "Its cards go with it.", ok: "Remove" }).then(function (yes) {
      if (yes) removeBinNow(bin);
    });
  }

  function removeBinNow(bin) {
    send("/api/bins/" + enc(bin.id), "DELETE").then(function (j) {
      if (!j.ok) { say(j.error || "could not remove", true); return; }
      take(j);
    });
  }

  var binDlg = $("#binDlg");
  var binNote = $("#binNote");
  var binEditing = "";
  var binColor = "";

  function drawSwatches() {
    var box = $("#binSwatches");
    box.textContent = "";
    SWATCHES.forEach(function (c) {
      var s = el("button", "swatch" + (c === binColor ? " on" : "") + (c ? "" : " none"));
      s.type = "button";
      s.setAttribute("role", "radio");
      s.setAttribute("aria-checked", c === binColor ? "true" : "false");
      s.title = c || "Default red";
      if (c) s.style.background = c;
      s.addEventListener("click", function () { binColor = c; drawSwatches(); });
      box.appendChild(s);
    });
  }

  function openBin(bin) {
    binEditing = bin && bin.id ? bin.id : "";
    $("#binDlgTitle").textContent = binEditing ? "Rename bin" : "New bin";
    $("#binOk").textContent = binEditing ? "Save" : "Save";
    $("#binName").value = binEditing ? bin.name : "";
    binColor = binEditing ? (bin.color || "") : "";
    drawSwatches();
    binNote.textContent = "A bin is its own planBIN space.";
    binDlg.showModal();
    $("#binName").focus();
  }

  $("#binCancel").addEventListener("click", function () { binDlg.close("cancel"); });
  $("#binForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var name = $("#binName").value.trim();
    if (!name) { binNote.textContent = "Give the bin a name."; return; }
    var path = binEditing ? "/api/bins/" + enc(binEditing) : "/api/bins";
    var method = binEditing ? "PUT" : "POST";
    var color = binColor;
    send(path, method, { name: name, color: color }).then(function (j) {
      if (!j.ok) { binNote.textContent = j.error || "could not save"; return; }
      if (!binEditing && j.bin && color) {
        return send("/api/bins/" + enc(j.bin.id), "PUT", { name: j.bin.name, color: color });
      }
      return j;
    }).then(function (j) {
      if (!j || !j.ok) return;
      binDlg.close();
      if (!binEditing && j.bin) {
        replaceBin(j.bin);
        noteRecent(j.bin.id);
        state.bin = j.bin.id;
        state.lane = "going";
        state.card = "";
        state.editing = false;
        writePlace();
        render();
        return;
      }
      take(j);
    });
  });

  var cardDlg = $("#cardDlg");
  var cardNote = $("#cardNote");

  function openCardDlg() {
    $("#cardTitle").value = "";
    cardNote.textContent = "It lands in Going To Do. Extract the to-dos there, then mark the next step.";
    cardDlg.showModal();
    $("#cardTitle").focus();
  }

  $("#cardCancel").addEventListener("click", function () { cardDlg.close("cancel"); });
  $("#cardForm").addEventListener("submit", function (e) {
    e.preventDefault();
    var title = $("#cardTitle").value.trim();
    if (!title) { cardNote.textContent = "The card needs a title."; return; }
    if (!state.bin) return;
    flush().then(function () {
      return send("/api/cards?b=" + enc(state.bin), "POST", { title: title });
    }).then(function (j) {
      if (!j.ok) { cardNote.textContent = j.error || "could not capture"; return; }
      cardDlg.close();
      state.editing = true;
      state.focus = "extract";
      state.lane = "going";
      take(j);
    });
  });

  document.addEventListener("desk-mindset", function () {
    if (!state.bin) render();
  });

  function load() {
    api("/api/bins").then(function (j) {
      if (!j.ok) { say(j.error || "could not open planBIN", true); return; }
      state.bins = j.bins || [];
      var place = readPlace();
      if (place.bin && findBin(place.bin)) enter(place.bin);
      else render();
      if (j.warnings && j.warnings.length) say(j.warnings.join(" \u00b7 "), true);
      if (followOn()) {
        followSeen = false;
        startFollow();
        pollFollow();
      }
    });
  }

  load();

  /* =====================================================================
     planBIN · Rosewood OS HIG posh pass: rail of bins, + New Bin everywhere,
     custom tooltips, custom confirm modal, right-click menus with icons,
     keyboard shortcuts. Appended; uses the functions above.
     ===================================================================== */

  function rwAsk(opts) {
    var dlg = $("#askDlg");
    $("#askTitle").textContent = opts.title || "Are you sure?";
    $("#askMsg").textContent = opts.message || "";
    $("#askOk").textContent = opts.ok || "OK";
    return new Promise(function (resolve) {
      function done() {
        dlg.removeEventListener("close", done);
        resolve(dlg.returnValue === "ok");
      }
      dlg.returnValue = "";
      dlg.addEventListener("close", done);
      dlg.showModal();
      $("#askCancel").focus();
    });
  }
  $("#askCancel").addEventListener("click", function () { $("#askDlg").close("cancel"); });
  $("#askForm").addEventListener("submit", function () { $("#askDlg").returnValue = "ok"; });

  /* ---- title -> data-tip (zero browser-default tooltips) ---- */
  function rwRetip(root) {
    var nodes = (root || document).querySelectorAll("[title]");
    for (var i = 0; i < nodes.length; i++) {
      var n = nodes[i];
      var t = n.getAttribute("title");
      n.removeAttribute("title");
      if (t) n.setAttribute("data-tip", t);
    }
  }
  new MutationObserver(function () { rwRetip(document); }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["title"] });

  var rwTip = $("#rwTip");
  var rwTipFor = null;
  function rwShowTip(target) {
    var text = target.getAttribute("data-tip");
    if (!text) return;
    rwTip.textContent = text;
    rwTip.hidden = false;
    var r = target.getBoundingClientRect();
    var tr = rwTip.getBoundingClientRect();
    var left = Math.min(Math.max(8, r.left + r.width / 2 - tr.width / 2), window.innerWidth - tr.width - 8);
    var top = r.bottom + 7;
    if (top + tr.height > window.innerHeight - 6) top = r.top - tr.height - 7;
    rwTip.style.left = Math.round(left) + "px";
    rwTip.style.top = Math.round(top) + "px";
    rwTipFor = target;
  }
  function rwHideTip() { rwTip.hidden = true; rwTipFor = null; }
  document.addEventListener("pointerover", function (e) {
    var t = e.target.closest && e.target.closest("[data-tip]");
    if (t && t !== rwTipFor) { rwHideTip(); rwShowTip(t); }
    else if (!t) rwHideTip();
  });
  document.addEventListener("pointerout", function (e) {
    if (rwTipFor && !(e.relatedTarget && rwTipFor.contains(e.relatedTarget))) rwHideTip();
  });
  document.addEventListener("focusin", function (e) {
    var t = e.target.closest && e.target.closest("[data-tip]");
    if (t && e.target.matches && e.target.matches(":focus-visible")) rwShowTip(t);
  });
  document.addEventListener("focusout", rwHideTip);
  document.addEventListener("pointerdown", rwHideTip, true);
  window.addEventListener("scroll", rwHideTip, true);

  /* ---- icons (Rosewood line language, currentColor) ---- */
  var RW_ICONS = {
    plus: '<path d="M12 5v14M5 12h14"/>',
    dash: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M3.5 9.5h17"/><path d="M7 13h4M7 16h6"/>',
    bin: '<path d="M4 8.5 12 4l8 4.5v7L12 20l-8-4.5Z"/><path d="M4 8.5 12 13l8-4.5M12 13v7"/>',
    rename: '<rect x="3.5" y="6.5" width="17" height="11" rx="2"/><path d="M12 9v6M10 9h4M10 15h4M7 10.5v3"/>',
    trash: '<path d="M4.5 7h15"/><path d="M9.5 7V4.8h5V7"/><path d="M6.5 7l1 12.2h9L17.5 7"/><path d="M10 10.5v5.5M14 10.5v5.5"/>',
    up: '<path d="M12 19V5"/><path d="m6 11 6-6 6 6"/>',
    down: '<path d="M12 5v14"/><path d="m6 13 6 6 6-6"/>',
    capture: '<path d="M5 4.5h14v15H5z"/><path d="M12 8.5v7M8.5 12h7"/>',
    color: '<path d="M12 3.5a8.5 8.5 0 1 0 0 17c1.2 0 1.9-.8 1.9-1.8 0-.5-.2-.9-.5-1.2-.3-.3-.5-.7-.5-1.2 0-1 .8-1.8 1.8-1.8h1.6a4.2 4.2 0 0 0 4.2-4.2c0-3.8-3.8-6.8-8.5-6.8Z"/><circle cx="7.6" cy="10.4" r="1.1"/><circle cx="10.6" cy="7.2" r="1.1"/><circle cx="15" cy="7.6" r="1.1"/>',
    follow: '<circle cx="12" cy="12" r="3"/><circle cx="12" cy="12" r="7.5"/><path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2"/>',
    keys: '<rect x="3" y="6.5" width="18" height="11" rx="2"/><path d="M7 10h.01M10.5 10h.01M14 10h.01M17 10h.01M8 14h8"/>',
    edit: '<path d="M4.5 19.5h4l10-10a2 2 0 0 0-4-4l-10 10Z"/><path d="m13.5 6.5 4 4"/>',
    open: '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>'
  };
  function rwIcon(name) {
    var s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("class", "rw-ic");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("aria-hidden", "true");
    s.setAttribute("focusable", "false");
    s.innerHTML = RW_ICONS[name] || RW_ICONS.bin;
    return s;
  }

  /* ---- rail of bins ---- */
  var RW_RAIL_SHUT_KEY = "bb.gtd.rwRailShut";
  var rwRailQuery = "";
  function rwRailShut(shut) {
    var body = $("#rwBody");
    body.classList.toggle("is-rail-shut", shut);
    $("#rwRailOpen").hidden = true; /* the collapsed strip keeps the same toggle in place */
    $("#rwRailShut").setAttribute("aria-expanded", shut ? "false" : "true");
    try { localStorage.setItem(RW_RAIL_SHUT_KEY, shut ? "1" : "0"); } catch (err) { /* convenience */ }
  }
  /* Narrow windows (<= 960px): the rail rests as the slim 48px strip and opens as a slide-over
     on top of the workspace, so the canvas keeps its room. The toggle stays in the same spot. */
  var rwNarrowMq = window.matchMedia("(max-width: 960px)");
  function rwNarrow() { return rwNarrowMq.matches; }
  function rwRailPeek(open) {
    $("#rwBody").classList.toggle("is-rail-peek", !!open && rwNarrow());
    rwRailSyncToggle();
  }
  function rwRailShown() {
    var body = $("#rwBody");
    if (rwNarrow()) return body.classList.contains("is-rail-peek");
    return !body.classList.contains("is-rail-shut");
  }
  function rwRailSyncToggle() {
    var shown = rwRailShown();
    $("#rwRailShut").setAttribute("aria-expanded", shown ? "true" : "false");
    $("#rwRailShut").setAttribute("data-tip", shown ? "Hide the bins (Ctrl B)" : "Show the bins (Ctrl B)");
    $("#rwRailShut").setAttribute("aria-label", shown ? "Hide the bins" : "Show the bins");
  }
  function rwToggleRail() {
    if (rwNarrow()) { rwRailPeek(!$("#rwBody").classList.contains("is-rail-peek")); return; }
    rwRailShut(!$("#rwBody").classList.contains("is-rail-shut"));
    rwRailSyncToggle();
  }
  function rwRailReveal() {
    if (rwNarrow()) rwRailPeek(true);
    else if ($("#rwBody").classList.contains("is-rail-shut")) { rwRailShut(false); rwRailSyncToggle(); }
  }
  function rwRailDismissPeek() { if ($("#rwBody").classList.contains("is-rail-peek")) rwRailPeek(false); }
  if (rwNarrowMq.addEventListener) rwNarrowMq.addEventListener("change", function () { $("#rwBody").classList.remove("is-rail-peek"); rwRailSyncToggle(); });
  document.addEventListener("pointerdown", function (e) {
    if (!$("#rwBody").classList.contains("is-rail-peek")) return;
    if (e.target.closest && (e.target.closest("#rwRail") || e.target.closest("dialog"))) return;
    rwRailPeek(false);
  }, true);
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && $("#rwBody").classList.contains("is-rail-peek") && !document.querySelector("dialog[open]")) rwRailPeek(false);
  });
  $("#rwRailShut").addEventListener("click", rwToggleRail);
  $("#rwRailOpen").addEventListener("click", rwToggleRail);
  $("#rwPlaces").addEventListener("click", function (e) { if (e.target.closest && e.target.closest(".rw-place")) rwRailDismissPeek(); });
  $("#rwRailNew").addEventListener("click", function () { openBin(); });
  $("#rwRailSearch").addEventListener("input", function (e) { rwRailQuery = e.target.value.trim().toLowerCase(); paintRail(); });
  $("#rwRailSearch").addEventListener("keydown", function (e) {
    if (e.key === "Escape") { e.target.value = ""; rwRailQuery = ""; paintRail(); e.target.blur(); }
    if (e.key === "Enter") {
      var first = $("#rwPlaces .rw-place[data-bin]");
      if (first) first.click();
    }
  });
  try { if (localStorage.getItem(RW_RAIL_SHUT_KEY) === "1") rwRailShut(true); } catch (err) { /* convenience */ }
  rwRailSyncToggle();

  function rwPlace(label, icon, fn, opts) {
    opts = opts || {};
    var b = el("button", "rw-place" + (opts.on ? " on" : "") + (opts.closed ? " is-closed" : ""));
    b.type = "button";
    if (opts.bin) b.setAttribute("data-bin", opts.bin.id);
    if (opts.bin) {
      var dot = el("span", "rw-place-dot");
      if (opts.bin.color) dot.style.background = opts.bin.color;
      b.appendChild(dot);
    } else if (icon) {
      b.appendChild(rwIcon(icon));
    }
    b.appendChild(el("span", "rw-place-name", label));
    if (opts.count != null) b.appendChild(el("span", "rw-place-n", String(opts.count)));
    if (opts.on) b.setAttribute("aria-current", "page");
    b.addEventListener("click", fn);
    return b;
  }

  function paintRail() {
    var list = $("#rwPlaces");
    if (!list) return;
    list.textContent = "";
    var q = rwRailQuery;
    list.appendChild(rwPlace("Dashboard", "dash", function () { if (state.bin) goHome(); }, { on: !state.bin }));
    var open = state.bins.filter(function (b) { return !isClosed(b); });
    var closed = state.bins.filter(isClosed);
    if (q) {
      open = open.filter(function (b) { return String(b.name || "").toLowerCase().indexOf(q) >= 0; });
      closed = closed.filter(function (b) { return String(b.name || "").toLowerCase().indexOf(q) >= 0; });
    }
    list.appendChild(el("p", "rw-place-head", "Bins"));
    if (!open.length) list.appendChild(el("p", "rw-place-empty", q ? "No bins match." : "No bins yet."));
    open.forEach(function (b) {
      var n = counts(b);
      list.appendChild(rwPlace(b.name, "", function () {
        if (b.id === state.bin) return;
        flush().then(function () { enter(b.id); });
      }, { bin: b, on: b.id === state.bin, count: (n.going || 0) + (n.doing || 0) }));
    });
    if (closed.length) {
      list.appendChild(el("p", "rw-place-head", "Closed"));
      closed.forEach(function (b) {
        list.appendChild(rwPlace(b.name, "", function () {
          if (b.id === state.bin) return;
          flush().then(function () { enter(b.id); });
        }, { bin: b, on: b.id === state.bin, closed: true }));
      });
    }
  }

  var rwRenderBase = render;
  render = function () {
    rwRenderBase();
    paintRail();
    rwRetip(document);
  };

  /* ---- right-click menus ---- */
  var rwCtx = el("div", "rw-ctx-menu");
  rwCtx.id = "rwCtx";
  rwCtx.setAttribute("role", "menu");
  rwCtx.setAttribute("data-dsc-role", "menu");
  rwCtx.hidden = true;
  document.body.appendChild(rwCtx);
  function rwCloseCtx() { rwCtx.hidden = true; rwCtx.textContent = ""; }
  function rwCtxItem(label, icon, fn, opts) {
    opts = opts || {};
    var b = el("button", "rw-ctx-item" + (opts.danger ? " is-danger" : ""));
    b.type = "button";
    b.setAttribute("role", "menuitem");
    b.appendChild(rwIcon(icon));
    b.appendChild(document.createTextNode(label));
    if (opts.key) b.appendChild(el("span", "rw-ctx-key", opts.key));
    b.addEventListener("click", function () { rwCloseCtx(); fn(); });
    rwCtx.appendChild(b);
    return b;
  }
  function rwCtxSep() { rwCtx.appendChild(el("hr")); }
  function rwOpenCtx(x, y) {
    rwCtx.hidden = false;
    var r = rwCtx.getBoundingClientRect();
    rwCtx.style.left = Math.round(Math.min(x, window.innerWidth - r.width - 8)) + "px";
    rwCtx.style.top = Math.round(Math.min(y, window.innerHeight - r.height - 8)) + "px";
    var first = rwCtx.querySelector("button");
    if (first) first.focus();
  }
  document.addEventListener("contextmenu", function (e) {
    var t = e.target;
    rwCloseCtx();
    var field = t.closest && t.closest("input, textarea");
    var binBox = t.closest && t.closest(".dash-bin[data-bin], .rw-place[data-bin]");
    var cardRowEl = t.closest && t.closest(".row[data-card], .card[data-card]");
    if (field) return;
    if (binBox) {
      var bin = findBin(binBox.getAttribute("data-bin"));
      if (!bin) return;
      e.preventDefault();
      rwCtxItem("Open bin", "open", function () { if (bin.id !== state.bin) flush().then(function () { enter(bin.id); }); });
      rwCtxItem("Rename bin…", "rename", function () { openBin(bin); }, { key: "F2" });
      if (!isClosed(bin) && !state.bin) {
        var openBins = state.bins.filter(function (b) { return !isClosed(b); });
        var idx = openBins.indexOf(bin);
        if (idx > 0) rwCtxItem("Move up", "up", function () { moveDashBin(bin.id, -1); }, { key: "Alt ↑" });
        if (idx >= 0 && idx < openBins.length - 1) rwCtxItem("Move down", "down", function () { moveDashBin(bin.id, 1); }, { key: "Alt ↓" });
      }
      rwCtxSep();
      rwCtxItem("New bin…", "plus", function () { openBin(); }, { key: "N" });
      rwCtxItem("Remove bin…", "trash", function () { removeBin(bin); }, { danger: true });
      rwOpenCtx(e.clientX, e.clientY);
      return;
    }
    if (cardRowEl && state.bin) {
      var cid = cardRowEl.getAttribute("data-card");
      e.preventDefault();
      rwCtxItem("Open card", "open", function () {
        flush().then(function () { state.card = cid; state.editing = false; writePlace(); render(); });
      });
      rwCtxItem("Edit card", "edit", function () {
        flush().then(function () { state.card = cid; state.editing = true; state.focus = "title"; writePlace(); render(); });
      }, { key: "E" });
      rwOpenCtx(e.clientX, e.clientY);
      return;
    }
    if (t.closest && t.closest(".rw-canvas, .rw-rail")) {
      e.preventDefault();
      rwCtxItem("New bin…", "plus", function () { openBin(); }, { key: "N" });
      if (state.bin) {
        var cur = currentBin();
        rwCtxItem("Capture a card…", "capture", function () { openCardDlg(); }, { key: "C" });
        if (cur) rwCtxItem("Rename this bin…", "rename", function () { openBin(cur); }, { key: "F2" });
        rwCtxItem("Dashboard", "dash", function () { goHome(); }, { key: "D" });
      }
      rwCtxSep();
      rwCtxItem("Keyboard shortcuts", "keys", function () { rwShowKeys(); }, { key: "?" });
      rwOpenCtx(e.clientX, e.clientY);
    }
  });
  document.addEventListener("pointerdown", function (e) { if (!rwCtx.hidden && !rwCtx.contains(e.target)) rwCloseCtx(); }, true);
  rwCtx.addEventListener("keydown", function (e) {
    var items = [].slice.call(rwCtx.querySelectorAll("button"));
    var i = items.indexOf(document.activeElement);
    if (!items.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); items[(i - 1 + items.length) % items.length].focus(); }
  });

  /* ---- keyboard shortcuts ---- */
  function rwShowKeys() {
    var d = $("#keysDlg");
    if (d.open) { d.close(); return; }
    d.showModal();
  }
  $("#keysClose").addEventListener("click", function () { $("#keysDlg").close(); });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && !rwCtx.hidden) { rwCloseCtx(); return; }
    if ((e.ctrlKey || e.metaKey) && !e.altKey && (e.key === "b" || e.key === "B")) {
      e.preventDefault();
      rwToggleRail();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "F2" && !document.querySelector("dialog[open]") && state.bin && currentBin()) {
      var ae = document.activeElement;
      if (ae && /^(input|textarea|select)$/i.test(ae.tagName)) return;
      e.preventDefault(); openBin(currentBin()); return;
    }
    if (typingNow()) return;
    if (e.key === "n" || e.key === "N") { e.preventDefault(); openBin(); }
    else if ((e.key === "c" || e.key === "C") && state.bin) { e.preventDefault(); openCardDlg(); }
    else if ((e.key === "d" || e.key === "D") && state.bin) { e.preventDefault(); goHome(); }
    else if (e.key === "/") {
      e.preventDefault();
      rwRailReveal();
      $("#rwRailSearch").focus();
    } else if ((e.key === "e" || e.key === "E") && state.bin && state.card && !state.editing) { e.preventDefault(); startEdit(); }
    else if (e.key === "?") { e.preventDefault(); rwShowKeys(); }
  });

  /* jump menu icons */
  var rwJumpBase = openJump;
  openJump = function (anchor) {
    rwJumpBase(anchor);
    var menu = app.querySelector(".jump-menu");
    if (!menu) { anchor.setAttribute("aria-expanded", "false"); return; }
    anchor.setAttribute("aria-expanded", "true");
    menu.setAttribute("data-dsc-role", "menu");
    [].forEach.call(menu.querySelectorAll(".jump-item"), function (b) {
      var label = b.textContent.trim();
      var icon = label === "New bin" ? "plus" : label === "All bins" ? "dash" : "";
      if (label === "New bin") b.lastChild.textContent = "+ New Bin";
      if (icon) { var d0 = b.querySelector('.dot'); if (d0) d0.remove(); b.insertBefore(rwIcon(icon), b.firstChild); }
      else {
        var dot = b.querySelector(".dot");
        if (dot && !dot.style.background) dot.style.background = "var(--rw-brass)";
      }
    });
    rwRetip(document);
  };
  document.addEventListener("click", function () {
    var jb = app.querySelector(".jump-btn");
    if (jb) jb.setAttribute("aria-expanded", app.querySelector(".jump-menu") ? "true" : "false");
  });

  rwRetip(document);

})();
