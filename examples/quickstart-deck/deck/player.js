/* Deck player: fixed 1920x1080 stage, 1-based steps, per-step reveals and clips, notes window,
   overview, deep links (#slide.step) and a stepping hook for screenshots (?export=1, window.deck).
   Plain script, no dependencies, works from file://. */
(() => {
  "use strict";

  const root = document.documentElement;
  const params = new URLSearchParams(location.search);
  const EXPORT = params.has("export");
  if (EXPORT) root.classList.add("is-export");

  const DATA = JSON.parse(document.getElementById("deck-data").textContent);
  const slides = Array.from(document.querySelectorAll("#deck > .slide"));
  const steps = slides.map((s) => Math.max(1, parseInt(s.dataset.steps, 10) || 1));
  const info = slides.map((s, i) => DATA.slides[i] || { id: s.id, title: s.id, steps: steps[i], notes: [] });
  const W = 1920, H = 1080;

  let cur = { i: -1, s: 1 };
  let nav = 0;               // navigation token; stale clip callbacks check it
  let settle = Promise.resolve();

  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

  /* ---------- stage scale ---------- */
  function fit() {
    const k = Math.min(window.innerWidth / W, window.innerHeight / H);
    root.style.setProperty("--scale", String(k));
  }
  window.addEventListener("resize", fit);
  fit();

  /* ---------- reveal helpers ---------- */
  const listAt = (v) => String(v).split(/[\s,]+/).filter(Boolean).map(Number);

  function applyStep(sec, s) {
    sec.dataset.at = String(s);
    const past = [];
    for (let k = 1; k <= s; k++) past.push(k);
    sec.dataset.past = past.join(" ");
    sec.toggleAttribute("data-final", s >= (parseInt(sec.dataset.steps, 10) || 1));
    sec.querySelectorAll("[data-in]").forEach((el) => el.classList.toggle("is-in", s >= +el.dataset.in));
    sec.querySelectorAll("[data-out]").forEach((el) => el.classList.toggle("is-out", s >= +el.dataset.out));
    sec.querySelectorAll("[data-only]").forEach((el) => el.classList.toggle("is-now", listAt(el.dataset.only).includes(s)));
    const focusEls = Array.from(sec.querySelectorAll("[data-focus]"));
    if (focusEls.length) {
      const visible = focusEls.filter((el) => shownIn(el, sec));
      const matched = new Set(visible.filter((el) => listAt(el.dataset.focus).includes(s)));
      const hasFocus = matched.size > 0;
      const visibleSet = new Set(visible);
      focusEls.forEach((el) => {
        const isVis = visibleSet.has(el);
        el.classList.toggle("is-focused", isVis && hasFocus && matched.has(el));
        el.classList.toggle("is-dimmed", isVis && hasFocus && !matched.has(el));
      });
    }
    // footer citations use their own attribute so figure CSS can never reach them
    sec.querySelectorAll(".foot-cite [data-cite-steps]").forEach((el) => el.classList.toggle("is-current", listAt(el.dataset.citeSteps).includes(s)));
  }

  /* ---------- arrow draw-on ----------
     Arrow strokes (.sketch-path, .link, [data-draw]) draw along their path when a forward step reveals
     them. Multi-subpath arrows without markers split into one element per subpath so shafts draw first
     and heads follow. Back, jump, overview and export arrivals show arrows complete and still. */
  const DRAW_SEL = "svg .sketch-path, svg .link, svg [data-draw], svg [data-pop]";
  const DRAW_BASE = 180, DRAW_HEAD = 110;
  const isHead = (el) => {
    const n = ((el.getAttribute("d") || el.getAttribute("points") || "").match(/-?\d*\.?\d+/g) || []).length / 2;
    return n <= 3 && el.getTotalLength() < 70;
  };
  function prepDraw() {
    document.querySelectorAll(DRAW_SEL).forEach((el) => {
      if (el.closest("[data-no-draw]") || el.dataset.drawSplit || el.hasAttribute("data-pop")) return;
      if (!el.getClientRects().length) return;   // display:none fallbacks never animate, so never tag them
      const cs = getComputedStyle(el);
      if (cs.strokeDasharray !== "none" || cs.stroke === "none") return;
      const d = el.tagName === "path" ? el.getAttribute("d") : null;
      const subs = d ? d.match(/[Mm][^Mm]*/g) || [] : [];
      const marked = (cs.markerEnd && cs.markerEnd !== "none") || (cs.markerStart && cs.markerStart !== "none");
      if (subs.length > 1 && !marked && !/m/.test(d)) {
        subs.forEach((sp) => {
          const c = el.cloneNode(false);
          c.setAttribute("d", sp.trim());
          c.dataset.drawSplit = "1";
          el.parentNode.insertBefore(c, el);
        });
        el.remove();
      }
    });
    document.querySelectorAll("#deck > .slide svg").forEach((svg) => {
      const items = Array.from(svg.querySelectorAll(DRAW_SEL)).filter((el) => {
        if (el.closest("[data-no-draw]") || !el.getClientRects().length) return false;
        if (el.hasAttribute("data-pop")) return true;
        const cs = getComputedStyle(el);
        return cs.strokeDasharray === "none" && cs.stroke !== "none";
      });
      if (!items.length) return;
      const k = Math.hypot(svg.getScreenCTM()?.a || 1, svg.getScreenCTM()?.b || 0) / (parseFloat(root.style.getPropertyValue("--scale")) || 1);
      let lastStart = null, lastDur = 0, lastEnd = DRAW_BASE;
      items.forEach((el) => {
        const len = el.getTotalLength() * k;
        let delay, dur;
        const pop = el.hasAttribute("data-pop");
        if ((pop || isHead(el)) && lastStart !== null) {
          delay = lastEnd; dur = pop ? 180 : DRAW_HEAD;
          el.classList.add(pop ? "draw-pop" : "draw-head");
        }
        else {
          dur = Math.round(clamp(260 + 0.75 * len, 300, 760));
          delay = lastStart === null ? DRAW_BASE : Math.round(lastStart + 0.55 * lastDur);
          lastStart = delay; lastDur = dur;
        }
        lastEnd = Math.max(lastEnd, delay + dur);
        el.setAttribute("pathLength", "1");
        el.classList.add("draw");
        el.style.setProperty("--draw-delay", delay + "ms");
        el.style.setProperty("--draw-dur", dur + "ms");
      });
    });
  }
  function shownIn(el, sec) {
    for (let e = el; e && e !== sec; e = e.parentElement) {
      if (e.hasAttribute("data-in") && !e.classList.contains("is-in")) return false;
      if (e.hasAttribute("data-out") && e.classList.contains("is-out")) return false;
      if (e.hasAttribute("data-only") && !e.classList.contains("is-now")) return false;
    }
    return true;
  }
  function syncDraw(sec, animate) {
    sec.querySelectorAll(".draw").forEach((el) => {
      if (!shownIn(el, sec)) { el.classList.remove("is-drawn", "is-drawing"); return; }
      if (el.classList.contains("is-drawn") || el.classList.contains("is-drawing")) return;
      if (!animate) { el.classList.add("is-drawn"); return; }
      el.classList.add("is-drawing");
      el.addEventListener("animationend", () => {
        el.classList.remove("is-drawing");
        el.classList.add("is-drawn");
      }, { once: true });
    });
  }
  function resetDraw(sec) { sec.querySelectorAll(".draw").forEach((el) => el.classList.remove("is-drawn", "is-drawing")); }

  /* ---------- clips ---------- */
  const clipsOf = (sec) => Array.from(sec.querySelectorAll("video.clip[data-clip]"));

  function clipFor(sec, s) {
    let best = null;
    for (const v of clipsOf(sec)) {
      const k = +v.dataset.clip;
      if (k <= s && (!best || k > +best.dataset.clip)) best = v;
    }
    return best;
  }

  function whenMeta(v) {
    if (v.readyState >= 1) return Promise.resolve(true);
    return new Promise((res) => {
      const done = (ok) => { v.removeEventListener("loadedmetadata", onOk); v.removeEventListener("error", onErr, true); res(ok); };
      const onOk = () => done(true), onErr = () => done(false);
      v.addEventListener("loadedmetadata", onOk);
      v.addEventListener("error", onErr, true);
      if (v.preload === "none") v.preload = "auto";
      setTimeout(() => done(v.readyState >= 1), 6000);
    });
  }

  const FRAME = 1 / 60;
  const posterFor = (sec, v) => (v ? sec.querySelector(`img.clip-poster[data-poster-for="${v.dataset.clip}"]`) : null);
  const atEnd = (v) => isFinite(v.duration) && v.readyState >= 2 && !v.seeking && v.currentTime >= v.duration - FRAME - 0.01;

  // Seek to the last frame (duration - 0.5/60). Resolves true once the video really shows it; false if
  // the media cannot seek (e.g. a server without Range requests), in which case the poster stays.
  function seekEnd(v) {
    v.pause();
    return whenMeta(v).then((ok) => new Promise((res) => {
      if (!ok || !isFinite(v.duration)) return res(false);
      if (atEnd(v)) return res(true);
      const t = Math.max(0, v.duration - FRAME / 2);  // the middle of the last frame, not its edge
      let timer = null;
      const done = () => { clearTimeout(timer); v.removeEventListener("seeked", done); res(atEnd(v)); };
      timer = setTimeout(done, 3000);
      v.addEventListener("seeked", done);
      try { v.currentTime = t; } catch (e) { done(); }
    }));
  }

  // Show one clip layer: the video itself, or its last-frame poster image.
  function showOnly(sec, v, usePoster) {
    const p = usePoster ? posterFor(sec, v) : null;
    const on = p || v;
    sec.querySelectorAll("video.clip[data-clip], img.clip-poster").forEach((c) => c.classList.toggle("is-shown", c === on));
  }

  function syncClips(sec, s, forward, token) {
    const clips = clipsOf(sec);
    if (!clips.length) return Promise.resolve();
    const v = clipFor(sec, s);
    clips.forEach((c) => { if (c !== v) c.pause(); });
    if (!v) { showOnly(sec, null); return Promise.resolve(); }
    if (forward && +v.dataset.clip === s && !EXPORT) {
      // Play from the start. Keep whatever is showing until the first frame is up, so the
      // last-frame poster never flashes.
      let shown = false;
      const show = () => { if (!shown && token === nav) { shown = true; showOnly(sec, v); } };
      v.pause();
      try { v.currentTime = 0; } catch (e) { /* metadata not loaded yet */ }
      v.addEventListener("playing", show, { once: true });
      setTimeout(show, 450);
      const p = v.play();
      if (p && p.catch) p.catch(() => { show(); seekEnd(v); delete sec.dataset.playing; });
      return new Promise((res) => {
        const end = () => { if (token === nav) delete sec.dataset.playing; res(); };
        v.addEventListener("ended", end, { once: true });
        setTimeout(end, 12000);
      });
    }
    // Any other arrival (back, jump, deep link, overview, export): the last frame, never frame 0.
    if (atEnd(v)) { showOnly(sec, v); return Promise.resolve(); }
    showOnly(sec, v, true);                       // the poster holds the last frame meanwhile
    return seekEnd(v).then((landed) => { if (landed && token === nav) showOnly(sec, v); });
  }

  function pauseAll(sec) { clipsOf(sec).forEach((c) => c.pause()); }

  /* ---------- navigation ---------- */
  function go(i, s, how) {
    i = clamp(i | 0, 0, slides.length - 1);
    s = clamp(s | 0, 1, steps[i]);
    const token = ++nav;
    const sec = slides[i];
    if (cur.i !== i) {
      if (cur.i >= 0) {
        const old = slides[cur.i];
        old.classList.remove("is-active");
        old.setAttribute("aria-hidden", "true");
        pauseAll(old);
        resetDraw(old);
      }
      sec.classList.add("is-active");
      sec.removeAttribute("aria-hidden");
    }
    slides.forEach((x) => { if (x !== sec) delete x.dataset.playing; });
    const v = clipFor(sec, s);
    if (how === "next" && !EXPORT && v && +v.dataset.clip === s) sec.dataset.playing = String(s);
    else delete sec.dataset.playing;
    applyStep(sec, s);
    syncDraw(sec, how === "next" && !EXPORT);
    cur = { i, s };
    settle = syncClips(sec, s, how === "next", token);
    syncHash();
    renderNotes();
    return settle;
  }

  function next() {
    if (cur.s < steps[cur.i]) go(cur.i, cur.s + 1, "next");
    else if (cur.i < slides.length - 1) go(cur.i + 1, 1, "next");
  }

  function prev() {
    if (cur.s > 1) go(cur.i, cur.s - 1, "back");
    else if (cur.i > 0) go(cur.i - 1, steps[cur.i - 1], "back");
  }

  /* ---------- hash: #<slide>.<step>, 1-based; #<id>.<step> also accepted ---------- */
  function parseHash() {
    const h = decodeURIComponent(location.hash.slice(1));
    if (!h) return null;
    const m = h.match(/^(.+?)(?:\.(\d+))?$/);
    if (!m) return null;
    let i = /^\d+$/.test(m[1]) ? +m[1] - 1 : slides.findIndex((s) => s.id === m[1]);
    if (i < 0 || isNaN(i)) return null;
    return { i, s: m[2] ? +m[2] : 1 };
  }

  function syncHash() {
    const h = `#${cur.i + 1}.${cur.s}`;
    if (location.hash !== h) history.replaceState(null, "", h);
  }

  window.addEventListener("hashchange", () => {
    const t = parseHash();
    if (t && (t.i !== cur.i || t.s !== cur.s)) go(t.i, t.s, "jump");
  });

  /* ---------- overview (Esc) ---------- */
  let overview = false, ovSel = 0;

  function layoutOverview() {
    const n = slides.length;
    const cols = Math.ceil(Math.sqrt((n * W) / H * 0.9));
    const rows = Math.ceil(n / cols);
    const gap = 20, pad = 64;
    const tw = Math.min((W - 2 * pad - (cols - 1) * gap) / cols, ((H - 2 * pad - (rows - 1) * gap) / rows) * (W / H));
    const th = tw * (H / W);
    const x0 = (W - (cols * tw + (cols - 1) * gap)) / 2;
    const y0 = (H - (rows * th + (rows - 1) * gap)) / 2;
    root.style.setProperty("--ov-k", String(tw / W));
    slides.forEach((sec, i) => {
      sec.style.setProperty("--x", `${x0 + (i % cols) * (tw + gap)}px`);
      sec.style.setProperty("--y", `${y0 + Math.floor(i / cols) * (th + gap)}px`);
    });
  }

  function openOverview() {
    overview = true;
    root.classList.add("is-overview");
    layoutOverview();
    slides.forEach((sec, i) => {
      applyStep(sec, steps[i]);
      pauseAll(sec);
      showOnly(sec, clipFor(sec, steps[i]), true);
      sec.setAttribute("aria-hidden", "false");
    });
    pickOverview(cur.i);
  }

  // Leave the grid and land on slide i, step s (default: where we were).
  function closeOverview(i, s) {
    const target = i === undefined ? cur : { i, s: s || 1 };
    overview = false;
    root.classList.remove("is-overview");
    slides.forEach((sec) => {
      sec.classList.remove("is-picked", "is-active");
      sec.style.removeProperty("--x");
      sec.style.removeProperty("--y");
      sec.setAttribute("aria-hidden", "true");
    });
    cur = { i: -1, s: 1 };
    go(target.i, target.s, "jump");
  }

  function pickOverview(i) {
    ovSel = clamp(i, 0, slides.length - 1);
    slides.forEach((sec, k) => sec.classList.toggle("is-picked", k === ovSel));
  }

  slides.forEach((sec, i) => {
    sec.addEventListener("click", () => { if (overview) closeOverview(i, 1); });
  });

  /* ---------- notes window (S / N) ---------- */
  let notesWin = null, t0 = null, tick = null;

  // the deck's own IBM Plex Sans @font-face rules (relative URLs in the folder form, data URIs in the single file)
  function fontFaces() {
    const out = [];
    for (const sheet of Array.from(document.styleSheets)) {
      let rules = [];
      try { rules = Array.from(sheet.cssRules); } catch (e) { continue; }
      rules.forEach((r) => { if (r.type === CSSRule.FONT_FACE_RULE && /IBM Plex Sans/.test(r.cssText) && !/italic/.test(r.cssText)) out.push(r.cssText); });
    }
    return out.join("\n");
  }

  const NOTES_CSS = `
  :root { color-scheme: dark; --bg:#050019; --panel:#0E0A26; --ink:#F2F4F8; --dim:#A9A6BE; --blue:#1684FF; --line:#26213F; }
  * { box-sizing: border-box; }
  html, body { margin:0; height:100%; background:var(--bg); color:var(--ink);
    font-family: 'IBM Plex Sans', system-ui, sans-serif; }
  body { display:grid; grid-template-rows:auto 1fr auto; height:100vh; }
  header { display:flex; align-items:baseline; gap:24px; padding:18px 28px; border-bottom:1px solid var(--line); }
  .pos { font-weight:600; font-size:22px; font-variant-numeric:tabular-nums; }
  .ttl { font-size:22px; color:var(--dim); flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
  .time { font-size:34px; font-weight:600; font-variant-numeric:tabular-nums; cursor:pointer; }
  .time small { font-size:16px; color:var(--dim); font-weight:500; margin-left:8px; }
  .dots { display:flex; gap:8px; margin-top:16px; }
  .dots i { width:28px; height:6px; border-radius:3px; background:var(--line); }
  .dots i.on { background:var(--blue); }
  main { overflow:auto; padding:8px 28px 24px; }
  .now { font-size:30px; line-height:1.4; max-width:62ch; margin:16px 0 0; padding:0 0 0 1.1em; }
  .now li { margin:0 0 .55em; }
  .now li.cue, .next li.cue { list-style:none; margin-left:-1.1em; color:var(--blue); font-weight:600; }
  .now li.cue { margin-bottom:.8em; }
  footer { border-top:1px solid var(--line); padding:16px 28px 22px; background:var(--panel); }
  .next-h { font-size:15px; letter-spacing:.12em; text-transform:uppercase; color:var(--dim); margin:0 0 8px; }
  .next { font-size:20px; line-height:1.45; color:var(--dim); margin:0; padding:0 0 0 1.1em; max-height:5.8em; overflow:hidden; }
  .next li.cue { color:var(--dim); }
  .keys { font-size:14px; color:var(--dim); margin-top:10px; }
  ::selection { background:var(--blue); color:#fff; }`;

  function fmt(ms) {
    const t = Math.max(0, Math.floor(ms / 1000));
    const m = Math.floor(t / 60), s = t % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function openNotes() {
    if (notesWin && !notesWin.closed) { notesWin.focus(); return; }
    notesWin = window.open("", "deck-notes", "width=1100,height=760");
    if (!notesWin) return;
    const d = notesWin.document;
    d.open();
    d.write(`<!doctype html><html lang="en"><head><meta charset="utf-8"><base href="${location.href.replace(/[#?].*$/, "")}">
<title>Notes · ${esc(DATA.title || "")}</title><style>${fontFaces()}${NOTES_CSS}</style></head><body>
<header><span class="pos" id="pos"></span><span class="ttl" id="ttl"></span>
<span class="time" id="time" title="Click to reset">00:00<small id="clock"></small></span></header>
<main><div class="dots" id="dots"></div><ul class="now" id="now"></ul></main>
<footer><p class="next-h" id="next-h">Next</p><ul class="next" id="next"></ul>
<div class="keys">Right / Space next · Left back · Esc overview · F fullscreen (deck window)</div></footer></body></html>`);
    d.close();
    d.addEventListener("keydown", onKey);
    d.getElementById("time").addEventListener("click", () => { t0 = Date.now(); renderTime(); });
    t0 = Date.now();
    clearInterval(tick);
    tick = setInterval(renderTime, 500);
    renderNotes();
  }

  function esc(s) {
    return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  function renderTime() {
    if (!notesWin || notesWin.closed) { clearInterval(tick); return; }
    const d = notesWin.document;
    const el = d.getElementById("time");
    if (!el) return;
    const now = new Date();
    el.firstChild.nodeValue = fmt(Date.now() - t0);
    d.getElementById("clock").textContent = now.toTimeString().slice(0, 5);
  }

  function noteAt(i, s) {
    const n = info[i] && info[i].notes;
    return (n && n[s - 1]) || "";
  }

  // a step's note is a list of bullets; the first, prefixed "▸ ", is the cue (what the screen just did)
  function renderBullets(el, note) {
    const items = Array.isArray(note) ? note : (note ? [note] : []);
    el.textContent = "";
    items.forEach((b) => {
      const li = el.ownerDocument.createElement("li");
      const cue = /^▸\s/.test(b);
      if (cue) li.className = "cue";
      li.textContent = b;
      el.appendChild(li);
    });
  }

  function renderNotes() {
    if (!notesWin || notesWin.closed || cur.i < 0) return;
    const d = notesWin.document;
    if (!d.getElementById("now")) return;
    const { i, s } = cur;
    d.getElementById("pos").textContent = `${i + 1} / ${slides.length} · step ${s} / ${steps[i]}`;
    d.getElementById("ttl").textContent = info[i].title || "";
    renderBullets(d.getElementById("now"), noteAt(i, s));
    d.getElementById("dots").innerHTML = Array.from({ length: steps[i] }, (_, k) => `<i class="${k < s ? "on" : ""}"></i>`).join("");
    let ni = i, ns = s + 1;
    if (ns > steps[i]) { ni = i + 1; ns = 1; }
    if (ni < slides.length) {
      d.getElementById("next-h").textContent = ni === i ? `Next · step ${ns}` : `Next · ${info[ni].title || ""}`;
      renderBullets(d.getElementById("next"), noteAt(ni, ns));
    } else {
      d.getElementById("next-h").textContent = "End of deck";
      renderBullets(d.getElementById("next"), []);
    }
    renderTime();
  }

  /* ---------- keys ---------- */
  function fullscreen() {
    if (document.fullscreenElement) document.exitFullscreen();
    else if (root.requestFullscreen) root.requestFullscreen().catch(() => {});
  }

  function onKey(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const k = e.key;
    if (overview) {
      const n = slides.length;
      const cols = Math.ceil(Math.sqrt((n * W) / H * 0.9));
      const moves = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: cols, ArrowUp: -cols };
      if (k in moves) { pickOverview(ovSel + moves[k]); e.preventDefault(); return; }
      if (k === "Enter" || k === " ") { closeOverview(ovSel, 1); e.preventDefault(); return; }
      if (k === "Escape" || k === "o" || k === "O") { closeOverview(); e.preventDefault(); return; }
      if (k === "Home") { pickOverview(0); e.preventDefault(); return; }
      return;
    }
    switch (k) {
      case "ArrowRight": case "ArrowDown": case " ": case "PageDown": case "Enter":
        next(); break;
      case "ArrowLeft": case "ArrowUp": case "PageUp": case "Backspace":
        prev(); break;
      case "Home": go(0, 1, "jump"); break;
      case "End": go(slides.length - 1, steps[slides.length - 1], "jump"); break;
      case "s": case "S": case "n": case "N": openNotes(); break;
      case "f": case "F": fullscreen(); break;
      case "o": case "O": case "Escape": openOverview(); break;
      default: return;
    }
    e.preventDefault();
  }
  document.addEventListener("keydown", onKey);
  window.addEventListener("beforeunload", () => { if (notesWin && !notesWin.closed) notesWin.close(); });

  /* ---------- references: even columns by measured height ----------
     The builder spreads the entries over the refs-* slides; here, once fonts are in, the entries are
     re-split into 2 columns per slide as evenly as possible across all slides (contiguous, whole
     entries, order kept). Heights are layout px (offsetHeight), unaffected by the stage scale. */
  function layoutRefs() {
    const lists = Array.from(document.querySelectorAll(".ref-list"));
    if (!lists.length || lists.some((l) => l.classList.contains("ref-list--flow"))) return;
    const items = lists.flatMap((l) => Array.from(l.children));
    const k = lists.length * 2, m = items.length;
    if (m < k) return;
    const h = items.map((li) => li.offsetHeight + (parseFloat(getComputedStyle(li).marginBottom) || 0));
    const pre = [0];
    h.forEach((x) => pre.push(pre[pre.length - 1] + x));
    const sum = (i, j) => pre[j] - pre[i];
    // best[c][j]: smallest possible tallest column when the first j entries fill c columns
    const best = [], cut = [];
    for (let c = 0; c <= k; c++) { best.push(new Array(m + 1).fill(Infinity)); cut.push(new Array(m + 1).fill(0)); }
    best[0][0] = 0;
    for (let c = 1; c <= k; c++) {
      for (let j = c; j <= m; j++) {
        for (let i = c - 1; i < j; i++) {
          const v = Math.max(best[c - 1][i], sum(i, j));
          if (v < best[c][j]) { best[c][j] = v; cut[c][j] = i; }
        }
      }
    }
    const cap = lists[0].clientHeight;
    const top = best[k][m];
    if (top > cap) return;                        // keep the built layout rather than overflow
    // the most even split overall (least squares of column heights), every column within capacity
    const sq = [], cut2 = [];
    for (let c = 0; c <= k; c++) { sq.push(new Array(m + 1).fill(Infinity)); cut2.push(new Array(m + 1).fill(0)); }
    sq[0][0] = 0;
    for (let c = 1; c <= k; c++) {
      for (let j = c; j <= m; j++) {
        for (let i = c - 1; i < j; i++) {
          const w = sum(i, j);
          if (w > cap || sq[c - 1][i] === Infinity) continue;
          const v = sq[c - 1][i] + w * w;
          if (v < sq[c][j]) { sq[c][j] = v; cut2[c][j] = i; }
        }
      }
    }
    const starts = [];
    for (let c = k, j = m; c > 0; c--) { const i = cut2[c][j]; starts.unshift(i); j = i; }
    lists.forEach((l, p) => {
      l.replaceChildren(...items.slice(starts[2 * p], p + 1 < lists.length ? starts[2 * p + 2] : m));
      l.classList.add("is-measured");
    });
    items.forEach((li, idx) => li.classList.toggle("ref--col-start", starts.includes(idx) && starts.indexOf(idx) % 2 === 1));
  }
  const refsLaid = document.fonts.ready.then(layoutRefs).catch(() => {});

  /* ---------- stepping hook for screenshots ---------- */
  function ready() {
    const sec = slides[cur.i];
    const imgs = Array.from(sec.querySelectorAll("img")).map((im) =>
      im.complete ? null : new Promise((r) => { im.addEventListener("load", r, { once: true }); im.addEventListener("error", r, { once: true }); }));
    return Promise.all([document.fonts.ready, refsLaid, settle, ...imgs.filter(Boolean)])
      .then(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  }

  // slide: a 1-based index or a slide id
  const indexOf = (slide) => (typeof slide === "string" && !/^\d+$/.test(slide) ? slides.findIndex((x) => x.id === slide) : (slide | 0) - 1);

  window.deck = {
    slides: slides.map((x, i) => ({ id: x.id, steps: steps[i], kind: x.dataset.kind })),
    steps: steps.slice(),
    ids: slides.map((x) => x.id),
    notes: info.map((x) => x.notes.slice()),
    get current() { return { slide: cur.i + 1, id: slides[cur.i].id, step: cur.s }; },
    go(slide, step) {
      const i = indexOf(slide);
      if (i < 0 || i >= slides.length) return Promise.reject(new Error(`no slide ${slide}`));
      go(i, step || 1, "jump");
      return ready();
    },
    next() { next(); return ready(); },
    prev() { prev(); return ready(); },
    ready,
  };

  /* ---------- hide the pointer after 2 s without movement ---------- */
  let idle = null;
  document.addEventListener("mousemove", () => {
    root.classList.remove("is-idle");
    clearTimeout(idle);
    idle = setTimeout(() => root.classList.add("is-idle"), 2000);
  });

  /* ---------- start ---------- */
  slides.forEach((sec) => sec.setAttribute("aria-hidden", "true"));
  const start = parseHash() || { i: 0, s: 1 };
  if (!EXPORT) prepDraw();
  go(start.i, start.s, "jump");
  root.classList.add("is-ready");
})();
