/* GTD pocket (bb.gtd): the phone's portrait page. GTD_POCKET 20261201.
 * Routes: #/ (the dashboard: Overdue, Due today, This week, Follow-ups due, then each bin's Next)
 *         #/c/BIN/CARD (one card, read-only, the next step in its own block).
 * Uses the desk's own API. The only write is POST /api/capture, always into a named bin, by the signed-in name,
 * source phone, focus false, so the desk window stays where it is. No phone-side store: the last bin
 * and an unsent draft are the only things kept on this phone (localStorage).
 * Plain ES2017, no lookbehind regex (older iPad Safari). User text goes in with textContent only. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var main = $("main");
  var KEY = { bin: "gtdp.bin", draft: "gtdp.draft" };
  var state = { rev: 0, dash: null, busy: false };

  /* ---------- tiny helpers ---------- */
  function lsGet(k, dflt) {
    try { var raw = localStorage.getItem(k); return raw === null ? dflt : JSON.parse(raw); } catch (e) { return dflt; }
  }
  function lsSet(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode: fine */ } }
  function lsDel(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = String(text);
    return n;
  }
  function icon(id, cls) {
    var ns = "http://www.w3.org/2000/svg";
    var s = document.createElementNS(ns, "svg");
    s.setAttribute("aria-hidden", "true");
    if (cls) s.setAttribute("class", cls);
    var u = document.createElementNS(ns, "use");
    u.setAttribute("href", "#i-" + id);
    s.appendChild(u);
    return s;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function niceDay(day, today) {
    if (!day) return "";
    if (day === today) return "today";
    var p = day.split("-");
    var d = new Date(+p[0], +p[1] - 1, +p[2]);
    if (isNaN(d.getTime())) return day;
    return d.toLocaleDateString(undefined, { weekday: "short", month: "short", day: "numeric" });
  }

  function api(path, body) {
    var opt = { credentials: "same-origin", cache: "no-store" };
    if (body) {
      var b = { by: "", source: "phone", focus: false };
      for (var k in body) if (Object.prototype.hasOwnProperty.call(body, k)) b[k] = body[k];
      opt.method = "POST"; opt.headers = { "Content-Type": "application/json" }; opt.body = JSON.stringify(b);
    }
    return fetch(path, opt).then(function (res) {
      if (res.status === 401) { location.href = "/__lan/login?next=" + encodeURIComponent("/pocket/" + location.hash); throw new Error("Passphrase needed"); }
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (!res.ok || data.ok === false) {
          var err = new Error(data.error || ("GTD answered " + res.status));
          err.status = res.status; err.data = data; throw err;
        }
        return data;
      });
    });
  }

  /* ---------- bin identity 20261208: color, picture, lane ---------- */
  function inkOn(color) {
    var m = /^#([0-9a-f]{6})$/i.exec(String(color || ""));
    if (!m) return "";
    var lum = [0, 2, 4].map(function (i) {
      var c = parseInt(m[1].substr(i, 2), 16) / 255;
      return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
    });
    var L = 0.2126 * lum[0] + 0.7152 * lum[1] + 0.0722 * lum[2];
    return (L + 0.05) / 0.0556 >= 1.05 / (L + 0.05) ? "#111111" : "#ffffff"; // ink picked for a bin color
  }
  function binVars(node, b) {
    var c = b && b.color;
    if (!c) return node;
    node.style.setProperty("--bin", c);
    var ink = inkOn(c);
    if (ink) node.style.setProperty("--bin-ink", ink);
    return node;
  }
  function binPic(b, size) {
    var box = binVars(el("span", "pk-pic is-" + size), b);
    box.setAttribute("aria-hidden", "true");
    if (b && b.image) {
      var img = el("img"); img.src = b.image; img.alt = ""; box.appendChild(img);
    } else {
      box.appendChild(el("span", "pk-pic-initials", (b && b.initials) || "?"));
    }
    return box;
  }
  function laneTag(b) { return b && b.lane ? el("span", "pk-lane-tag", b.lane) : null; }

  /* the "Grok is in" banner: where the bot is, big, in that bin's color */
  function paintBanner(focus) {
    var bar = $("grok");
    if (!focus || (!focus.bin && !focus.dashboard)) { bar.hidden = true; return; }
    var look = { color: focus.bin_color || "", image: focus.bin_image || "", initials: focus.bin_initials || "", lane: focus.bin_lane || "" };
    var name = focus.bin ? (focus.bin_name || "another bin") : "Dashboard";
    var sig = [focus.bin || "", name, look.color, look.image, look.lane].join("|");
    if (!bar.hidden && bar.getAttribute("data-sig") === sig) return;
    clear(bar);
    bar.removeAttribute("style");
    bar.setAttribute("data-sig", sig);
    bar.className = "pk-grok" + (focus.bin ? "" : " is-dash");
    if (focus.bin) { binVars(bar, look); bar.appendChild(binPic(look, "md")); }
    var words = el("span", "pk-grok-words");
    words.appendChild(el("span", "pk-grok-kicker", focus.bin ? "Grok is in:" : "Grok is on:"));
    words.appendChild(el("span", "pk-grok-bin", name));
    bar.appendChild(words);
    var tag = focus.bin ? laneTag(look) : null;
    if (tag) bar.appendChild(tag);
    bar.hidden = false;
  }

  /* ---------- toast ---------- */
  var toastTimer = 0;
  function toast(msg) {
    $("toast-msg").textContent = msg;
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { $("toast").hidden = true; }, 2800);
  }

  /* ---------- pieces ---------- */
  function cardHref(binId, cardId) { return "#/c/" + encodeURIComponent(binId) + "/" + encodeURIComponent(cardId); }

  function tags(it, today, opts) {
    var meta = el("p", "pk-item-meta");
    if (opts && opts.showBin && it.bin_name) {
      var b = el("span", "pk-tag"); b.appendChild(el("i")); b.appendChild(document.createTextNode(it.bin_name)); meta.appendChild(b);
    }
    if (it.priority === "high") { var h = el("span", "pk-tag is-high"); h.appendChild(el("i")); h.appendChild(document.createTextNode("High")); meta.appendChild(h); }
    if (it.due) {
      var late = it.due < today;
      var d = el("span", "pk-tag " + (late ? "is-overdue" : "is-due")); d.appendChild(el("i"));
      d.appendChild(document.createTextNode((late ? "Was due " : "Due ") + niceDay(it.due, today))); meta.appendChild(d);
    }
    if (it.follow_up) {
      var f = el("span", "pk-tag is-follow"); f.appendChild(el("i"));
      f.appendChild(document.createTextNode("Follow up " + niceDay(it.follow_up, today))); meta.appendChild(f);
    }
    return meta.childNodes.length ? meta : null;
  }

  function nextBlock(text, kind) {
    var box = el("div", "pk-next" + (kind ? " is-" + kind : ""));
    box.appendChild(el("p", "pk-next-label", kind === "need" ? "Needs a next step" : kind === "done" ? "Done" : "Next"));
    box.appendChild(el("p", "pk-next-text", text));
    return box;
  }

  function item(it, today, opts) {
    var li = el("li");
    var a = el("a", "pk-item");
    a.href = cardHref(it.bin, it.card);
    var top = el("div", "pk-item-top");
    top.appendChild(el("h3", "pk-item-h", it.title || "(untitled card)"));
    top.appendChild(icon("chev", "pk-item-chev"));
    a.appendChild(top);
    var meta = tags(it, today, opts);
    if (meta) a.appendChild(meta);
    if (it.text) a.appendChild(nextBlock(it.text));
    else if (opts && opts.needHint) a.appendChild(nextBlock("Open it on the desk to mark one to-do as next.", "need"));
    li.appendChild(a);
    return li;
  }

  function section(cls, ic, title, items, today) {
    if (!items || !items.length) return null;
    var sec = el("section", "pk-sec is-" + cls);
    var h = el("h2", "pk-sec-h");
    h.appendChild(icon(ic));
    h.appendChild(document.createTextNode(title));
    h.appendChild(el("span", "n", String(items.length)));
    sec.appendChild(h);
    var ul = el("ul", "pk-list");
    items.forEach(function (it) { ul.appendChild(item(it, today, { showBin: true, needHint: true })); });
    sec.appendChild(ul);
    return sec;
  }

  /* ---------- home: the dashboard ---------- */
  function renderHome() {
    return api("/api/dashboard").then(function (d) {
      state.dash = d;
      var today = d.today || "";
      var frag = document.createDocumentFragment();
      var go = el("button", "pk-go pk-capture");
      go.type = "button";
      go.appendChild(icon("plus"));
      go.appendChild(document.createTextNode("Capture"));
      go.onclick = openCapture;
      frag.appendChild(go);

      [section("overdue", "late", "Overdue", d.overdue, today),
       section("today", "day", "Due today", d.due_today, today),
       section("week", "week", "This week", d.this_week, today),
       section("follow", "follow", "Follow-ups due", d.follow_ups, today)].forEach(function (s) { if (s) frag.appendChild(s); });

      var open = (d.bins || []).filter(function (b) { return !b.closed; });
      var nextSec = el("section", "pk-sec is-next");
      var nh = el("h2", "pk-sec-h");
      nh.appendChild(icon("next"));
      nh.appendChild(document.createTextNode("Next"));
      var total = 0;
      open.forEach(function (b) { total += (b.next || []).length; });
      nh.appendChild(el("span", "n", String(total)));
      nextSec.appendChild(nh);
      if (!open.length) nextSec.appendChild(el("p", "pk-empty", "No open bins yet. Make one on the desk."));
      open.forEach(function (b) {
        var box = binVars(el("div", "pk-bin"), b);
        var bh = el("div", "pk-bin-h");
        bh.appendChild(binPic(b, "sm"));
        var bw = el("div", "pk-bin-words");
        bw.appendChild(el("h3", "pk-bin-name", b.name || "Bin"));
        var c = b.counts || {};
        var bm = el("p", "pk-bin-meta");
        var lt = laneTag(b);
        if (lt) bm.appendChild(lt);
        bm.appendChild(el("span", "pk-bin-counts", (c.going || 0) + " going · " + (c.doing || 0) + " doing"));
        bw.appendChild(bm);
        bh.appendChild(bw);
        box.appendChild(bh);
        if (b.next && b.next.length) {
          var ul = el("ul", "pk-list");
          b.next.forEach(function (it) { ul.appendChild(item(it, today)); });
          box.appendChild(ul);
        } else {
          box.appendChild(el("p", "pk-bin-quiet", (c.going ? "Nothing marked next yet." : "Nothing waiting here.")));
        }
        nextSec.appendChild(box);
      });
      frag.appendChild(nextSec);
      clear(main);
      main.appendChild(frag);
    });
  }

  /* ---------- one card, read-only ---------- */
  function renderCard(binId, cardId) {
    return api("/api/card?b=" + encodeURIComponent(binId) + "&c=" + encodeURIComponent(cardId)).then(function (d) {
      var card = d.card || {}, bin = d.bin || {};
      var today = (state.dash && state.dash.today) || "";
      var wrap = binVars(el("article", "pk-card"), bin);
      var bar = el("div", "pk-tbar");
      var back = el("a", "pk-ic"); back.href = "#/"; back.setAttribute("aria-label", "Back"); back.appendChild(icon("back"));
      bar.appendChild(back);
      var band = el("div", "pk-tbar-bin");
      band.appendChild(binPic(bin, "sm"));
      band.appendChild(el("span", "pk-tbar-name", bin.name || ""));
      var lt = laneTag(bin);
      if (lt) band.appendChild(lt);
      bar.appendChild(band);
      wrap.appendChild(bar);
      wrap.appendChild(el("h1", "pk-card-h", card.title || "(untitled card)"));

      var meta = el("p", "pk-card-meta");
      var laneName = { going: "Going To Do", doing: "Get Things Done", done: "Got It Done" };
      var lane = el("span", "pk-lane is-" + (card.lane || "going")); lane.appendChild(el("i"));
      lane.appendChild(document.createTextNode(laneName[card.lane] || "Going To Do"));
      meta.appendChild(lane);
      if (card.priority === "high") meta.appendChild(el("span", "", "High priority"));
      if (card.due) meta.appendChild(el("span", "", (card.due < today ? "Was due " : "Due ") + niceDay(card.due, today)));
      if (card.follow_up) meta.appendChild(el("span", "", "Follow up " + niceDay(card.follow_up, today)));
      wrap.appendChild(meta);

      var steps = card.steps || [];
      var nxt = null, open = 0;
      steps.forEach(function (s) { if (!s.done) { open += 1; if (s.next && !nxt) nxt = s; } });
      if (card.lane === "done") wrap.appendChild(nextBlock("Got it done.", "done"));
      else if (nxt) wrap.appendChild(nextBlock(nxt.text));
      else wrap.appendChild(nextBlock(open ? "Mark one to-do as next." : "Extract the to-dos, then mark the next step.", "need"));

      if (card.outcome) {
        var ob = el("section", "pk-block");
        ob.appendChild(el("h2", "pk-block-h", "Done looks like"));
        ob.appendChild(el("p", "pk-outcome", card.outcome));
        wrap.appendChild(ob);
      }
      if (card.capture) {
        var cb = el("section", "pk-block");
        cb.appendChild(el("h2", "pk-block-h", "Capture"));
        cb.appendChild(el("p", "pk-block-text", card.capture));
        wrap.appendChild(cb);
      }
      if (steps.length) {
        var sb = el("section", "pk-block");
        sb.appendChild(el("h2", "pk-block-h", "Steps"));
        var ul = el("ul", "pk-steps");
        steps.forEach(function (s) {
          var li = el("li", "pk-step" + (s.done ? " is-done" : (s === nxt ? " is-next" : "")));
          li.appendChild(el("i"));
          li.appendChild(el("span", "", s.text));
          ul.appendChild(li);
        });
        sb.appendChild(ul);
        wrap.appendChild(sb);
      }
      clear(main);
      main.appendChild(wrap);
    });
  }

  /* ---------- capture ---------- */
  function openBins() {
    var bins = (state.dash && state.dash.bins) || [];
    return bins.filter(function (b) { return !b.closed; });
  }
  function fillBins() {
    var sel = $("cap-bin");
    clear(sel);
    var bins = openBins();
    var last = lsGet(KEY.bin, "");
    bins.forEach(function (b) {
      var o = el("option", "", b.name || b.id);
      o.value = b.id;
      if (b.id === last) o.selected = true;
      sel.appendChild(o);
    });
    if (!bins.length) { var none = el("option", "", "No open bins"); none.value = ""; sel.appendChild(none); }
    $("cap-go").disabled = !bins.length;
  }
  function draftNow() {
    return { title: $("cap-title").value, capture: $("cap-capture").value, outcome: $("cap-outcome").value, steps: $("cap-steps").value };
  }
  function saveDraft() {
    var d = draftNow();
    if (d.title || d.capture || d.outcome || d.steps) lsSet(KEY.draft, d); else lsDel(KEY.draft);
  }
  function openCapture() {
    var ready = state.dash ? Promise.resolve() : api("/api/dashboard").then(function (d) { state.dash = d; });
    ready.then(function () {
      fillBins();
      var d = lsGet(KEY.draft, null) || {};
      $("cap-title").value = d.title || "";
      $("cap-capture").value = d.capture || "";
      $("cap-outcome").value = d.outcome || "";
      $("cap-steps").value = d.steps || "";
      var more = !!(d.outcome || d.steps);
      $("cap-extra").hidden = !more;
      $("cap-more").setAttribute("aria-expanded", more ? "true" : "false");
      $("sheet").hidden = false;
      $("cap-title").focus();
    }, function (e) { toast(e.message || "GTD didn't answer"); });
  }
  function closeCapture() { $("sheet").hidden = true; }
  $("sheet-close").onclick = closeCapture;
  $("sheet").addEventListener("click", function (ev) { if (ev.target === $("sheet")) closeCapture(); });
  $("cap-more").onclick = function () {
    var open = $("cap-extra").hidden;
    $("cap-extra").hidden = !open;
    $("cap-more").setAttribute("aria-expanded", open ? "true" : "false");
  };
  ["cap-title", "cap-capture", "cap-outcome", "cap-steps"].forEach(function (id) { $(id).addEventListener("input", saveDraft); });
  $("cap-bin").addEventListener("change", function () { lsSet(KEY.bin, $("cap-bin").value); });

  $("cap-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    if (state.busy) return;
    var bin = $("cap-bin").value;
    var d = draftNow();
    var title = d.title.replace(/\s+/g, " ").trim();
    if (!bin) { toast("Pick a bin first."); return; }
    if (!title) { toast("That card needs a title."); $("cap-title").focus(); return; }
    var body = { bin: bin, title: title, capture: d.capture.trim() };
    if (d.outcome.trim()) body.outcome = d.outcome.trim();
    var steps = d.steps.split(/\r?\n/).map(function (s) { return s.trim(); }).filter(Boolean);
    if (steps.length) body.steps = steps;
    state.busy = true;
    $("cap-go").disabled = true;
    api("/api/capture", body).then(function (res) {
      state.busy = false;
      $("cap-go").disabled = false;
      lsSet(KEY.bin, bin);
      lsDel(KEY.draft);
      closeCapture();
      var binName = (res.bin && res.bin.name) || "the bin";
      toast("Captured into " + binName);
      if (location.hash && location.hash !== "#/") location.hash = "#/"; else render();
    }, function (e) {
      state.busy = false;
      $("cap-go").disabled = false;
      toast((e && e.message) || "That didn't save. Your words are kept here.");
    });
  });

  /* ---------- router ---------- */
  function route() {
    var m = /^#\/c\/([0-9a-f]{8})\/([0-9a-f]{8})$/.exec(location.hash);
    return m ? { bin: m[1], card: m[2] } : null;
  }
  function render() {
    var r = route();
    return (r ? renderCard(r.bin, r.card) : renderHome()).catch(function (e) {
      if (r && (e.status === 400 || e.status === 404)) { toast("That card isn't there any more."); location.hash = "#/"; return; }
      clear(main);
      main.appendChild(el("p", "pk-empty", (e && e.message) || "GTD didn't answer"));
    });
  }
  window.addEventListener("hashchange", function () { render().then(function () { window.scrollTo(0, 0); }); });
  $("b-refresh").onclick = function () { render().then(function () { toast("Up to date"); }); };

  /* quiet refresh: only when the page is visible and the capture sheet is closed. Stays inside this page. */
  setInterval(function () {
    if (document.hidden || state.busy || !$("sheet").hidden) return;
    api("/api/changes?since=" + state.rev).then(function (c) {
      paintBanner(c.focus);
      var moved = c.rev !== state.rev;
      state.rev = c.rev;
      if (moved) render();
    }, function () { /* offline for a moment */ });
  }, 8000);
  document.addEventListener("visibilitychange", function () { if (!document.hidden && $("sheet").hidden) render(); });

  api("/api/health").then(function (h) {
    if (h.viewer && h.viewer !== "host" && h.viewer !== "me") {
      var w = $("who");
      clear(w);
      w.appendChild(document.createTextNode("You're signed in as " + h.viewer + ", so what you capture is marked as theirs. "));
      var a = el("a", "", "Sign in as me");
      a.href = "/__lan/logout?next=/pocket/";
      w.appendChild(a);
      w.hidden = false;
    }
  }, function () { /* render shows the error */ });
  api("/api/changes?since=0").then(function (c) { state.rev = c.rev; paintBanner(c.focus); }, function () {});
  render();
})();
