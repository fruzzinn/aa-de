#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const dp = require("./deckpage");

const args = dp.parseArgs(process.argv.slice(2), {
  deck: "deck/index.html",
  out: "build/qa/measure.json",
  slides: "",
  timeout: "20000",
  viewports: "1440x900,1280x720,390x844",
});

function parseViewports(raw) {
  if (!raw || raw === "none") return [];
  const out = [];
  for (const part of String(raw).split(",")) {
    const m = /^\s*(\d+)x(\d+)\s*$/i.exec(part);
    if (m) out.push([Number(m[1]), Number(m[2])]);
  }
  return out;
}

function measureActiveSlide(expectedId) {
  const W = 1920;
  const H = 1080;
  const MIN_BODY_PX = 28;
  const sec = document.querySelector("section.is-active");
  if (!sec) {
    return {
      active: null,
      at: null,
      words: 0,
      small: [],
      outside: [],
      overFooter: [],
      clipped: [],
      svgOverflow: [],
      errors: [`missing section.is-active (expected ${expectedId})`],
    };
  }

  const sr = sec.getBoundingClientRect();
  const scaleX = sr.width > 0 ? sr.width / W : 1;
  const scaleY = sr.height > 0 ? sr.height / H : 1;
  const toStage = (r) => ({
    x: (r.left - sr.left) / scaleX,
    y: (r.top - sr.top) / scaleY,
    w: r.width / scaleX,
    h: r.height / scaleY,
  });
  const roundRect = (r) => ({
    x: Math.round(r.x),
    y: Math.round(r.y),
    w: Math.round(r.w),
    h: Math.round(r.h),
  });
  const tag = (el) => el.tagName.toLowerCase();
  const isSvg = (el) => el instanceof SVGElement;
  const SKIP = new Set([
    "script", "style", "template", "noscript", "source", "track",
    "defs", "clippath", "mask", "marker", "pattern", "symbol",
    "lineargradient", "radialgradient", "filter", "title", "desc", "metadata",
  ]);
  const META_SEL = "footer, .footer, .cin-bar, .refs, .foot-cite, [data-cite], [data-marker], .ed-kicker, .top-tag, .cover-eyebrow, .ed-tag, .ed-kbd, pre, code, table, svg";

  const isHidden = (el) => {
    for (let c = el; c && c !== sec; c = c.parentElement) {
      if (SKIP.has(tag(c))) return true;
      if (tag(c) === "svg" && c.classList.contains("defs")) return true;
      if (c.classList.contains("sr-only") || c.classList.contains("visually-hidden")) return true;
      const cs = getComputedStyle(c);
      if (cs.display === "none" || cs.visibility !== "visible" || parseFloat(cs.opacity) < 0.02) {
        return true;
      }
      if (
        (cs.clip === "rect(0px, 0px, 0px, 0px)" || cs.clipPath === "inset(50%)") &&
        cs.overflow === "hidden" &&
        c.getBoundingClientRect().width <= 2 &&
        c.getBoundingClientRect().height <= 2
      ) {
        return true;
      }
    }
    return false;
  };

  const desc = (el, snippet = "") => {
    let s = tag(el);
    if (el.id) s += `#${el.id}`;
    const rawCls = typeof el.className === "string" ? el.className : (el.className && el.className.baseVal) || "";
    const cls = rawCls.split(/\s+/).filter(Boolean).slice(0, 2);
    if (cls.length) s += "." + cls.join(".");
    const txt = (snippet || el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 48);
    return txt ? `${s} "${txt}"` : s;
  };

  const isContainingBlock = (el, cs) =>
    cs.position !== "static" ||
    cs.transform !== "none" ||
    cs.filter !== "none" ||
    cs.perspective !== "none" ||
    /paint|layout|strict|content/.test(cs.contain || "");

  const isStageContainer = (el) =>
    el === sec ||
    (el.parentElement === sec &&
      (el.classList.contains("figure") || el.classList.contains("stage-body")));

  const clipStageRect = (rect, el, includeSelf) => {
    let left = rect.x;
    let top = rect.y;
    let right = rect.x + rect.w;
    let bottom = rect.y + rect.h;

    const selfCs = getComputedStyle(el);
    let isFixed = false;
    let needPositioned = false;
    let c;

    if (includeSelf) {
      c = el;
    } else {
      isFixed = selfCs.position === "fixed";
      needPositioned = selfCs.position === "absolute";
      c = el.parentElement;
    }

    while (c && !isStageContainer(c)) {
      const cs = getComputedStyle(c);
      const inChain =
        (includeSelf && c === el) ||
        (!needPositioned && !isFixed) ||
        (isFixed
          ? cs.transform !== "none" ||
            cs.filter !== "none" ||
            cs.perspective !== "none" ||
            /paint|layout|strict|content/.test(cs.contain || "")
          : isContainingBlock(c, cs));

      if (inChain) {
        const clipsX = cs.display !== "inline" && (cs.overflowX === "hidden" || cs.overflowX === "clip" || cs.overflowX === "scroll" || cs.overflowX === "auto");
        const clipsY = cs.display !== "inline" && (cs.overflowY === "hidden" || cs.overflowY === "clip" || cs.overflowY === "scroll" || cs.overflowY === "auto");
        if (clipsX || clipsY) {
          const box = toStage(c.getBoundingClientRect());
          const hasOffsetBox = c.offsetWidth > 0 && c.offsetHeight > 0;
          const sx = hasOffsetBox ? box.w / c.offsetWidth : 1;
          const sy = hasOffsetBox ? box.h / c.offsetHeight : 1;
          const cl = hasOffsetBox ? box.x + (c.clientLeft || 0) * sx : box.x;
          const ct = hasOffsetBox ? box.y + (c.clientTop || 0) * sy : box.y;
          const cr = hasOffsetBox ? box.x + ((c.clientLeft || 0) + c.clientWidth) * sx : box.x + box.w;
          const cb = hasOffsetBox ? box.y + ((c.clientTop || 0) + c.clientHeight) * sy : box.y + box.h;
          if (clipsX) {
            left = Math.max(left, cl);
            right = Math.min(right, cr);
          }
          if (clipsY) {
            top = Math.max(top, ct);
            bottom = Math.min(bottom, cb);
          }
          if (right <= left + 0.5 || bottom <= top + 0.5) return null;
        }
        isFixed = cs.position === "fixed";
        needPositioned = cs.position === "absolute";
      }
      c = c.parentElement;
    }

    return { x: left, y: top, w: right - left, h: bottom - top };
  };

  const kind = sec.dataset.kind || "";
  const foot = sec.querySelector("footer, .footer, [data-footer]");
  const footRect = foot && !isHidden(foot) ? toStage(foot.getBoundingClientRect()) : null;

  const small = [];
  const clipped = [];
  const svgOverflow = [];
  const smallSeen = new Set();
  const textHosts = new Set();
  const textNodes = [];
  let words = 0;

  const walker = document.createTreeWalker(sec, NodeFilter.SHOW_TEXT);
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const raw = (n.data || "").trim();
    if (!raw) continue;
    const el = n.parentElement;
    if (!el || isHidden(el)) continue;
    const inChrome = Boolean(el.closest("footer, .footer, .cin-bar, svg.defs"));
    if (!isSvg(el) && !inChrome) {
      textHosts.add(el);
      textNodes.push({ node: n, el, snippet: raw.slice(0, 48) });
    }
    if (!el.closest("footer, .footer, .cin-bar, .refs, svg.defs")) {
      const m = raw.match(/[A-Za-z0-9$%][\w'’.,$%-]*/g);
      if (m) words += m.length;
    }
    if (el.closest(META_SEL)) continue;
    const cs = getComputedStyle(el);
    const px = parseFloat(cs.fontSize);
    if (Number.isFinite(px) && px < MIN_BODY_PX - 0.1 && !smallSeen.has(el)) {
      smallSeen.add(el);
      small.push({
        desc: desc(el),
        px: Math.round(px * 10) / 10,
        text: raw.slice(0, 48),
      });
    }
  }

  const outsideByEl = new Map();
  const overFooterByEl = new Map();

  const mergeRect = (a, b) => {
    const x0 = Math.min(a.x, b.x);
    const y0 = Math.min(a.y, b.y);
    const x1 = Math.max(a.x + a.w, b.x + b.w);
    const y1 = Math.max(a.y + a.h, b.y + b.h);
    return { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
  };

  const recordBounds = (el, r, snippet = "") => {
    const dl = r.x < -4 ? Math.round(-r.x) : 0;
    const dt = r.y < -4 ? Math.round(-r.y) : 0;
    const dr = r.x + r.w > W + 4 ? Math.round(r.x + r.w - W) : 0;
    const db = r.y + r.h > H + 4 ? Math.round(r.y + r.h - H) : 0;
    if (dl || dt || dr || db) {
      const prev = outsideByEl.get(el);
      if (prev) {
        prev.rect = mergeRect(prev.rect, r);
        prev.dl = Math.max(prev.dl, dl);
        prev.dt = Math.max(prev.dt, dt);
        prev.dr = Math.max(prev.dr, dr);
        prev.db = Math.max(prev.db, db);
        if (snippet && !prev.snippet) prev.snippet = snippet;
      } else {
        outsideByEl.set(el, { el, rect: r, dl, dt, dr, db, snippet });
      }
    }
    if (footRect && kind !== "cover" && kind !== "thanks" && kind !== "closing" && r.y + r.h > footRect.y + 2) {
      const depth = Math.round(r.y + r.h - footRect.y);
      const prev = overFooterByEl.get(el);
      if (prev) {
        prev.rect = mergeRect(prev.rect, r);
        prev.depth = Math.max(prev.depth, depth);
        if (snippet && !prev.snippet) prev.snippet = snippet;
      } else {
        overFooterByEl.set(el, { el, rect: r, depth, snippet });
      }
    }
  };

  const paintSel = "h1, h2, h3, h4, p, ul, ol, li, table, pre, img, video, canvas, svg, .ed-panel, .ed-verdict, .card, [data-in], [data-only]";
  const paintEls = new Set(sec.querySelectorAll(paintSel));
  for (const el of textHosts) paintEls.add(el);
  for (const el of paintEls) {
    if (el.closest("footer, .footer, .cin-bar, svg.defs") || (tag(el) === "svg" && el.classList.contains("defs"))) {
      continue;
    }
    if (isHidden(el)) continue;
    const rawR = el.getBoundingClientRect();
    if (rawR.width === 0 && rawR.height === 0) continue;
    const r = clipStageRect(toStage(rawR), el, false);
    if (r) recordBounds(el, r);
    if (!isSvg(el)) {
      const cs = getComputedStyle(el);
      const ox = (cs.overflowX === "hidden" || cs.overflowX === "clip") && cs.textOverflow !== "ellipsis";
      const oy = cs.overflowY === "hidden" || cs.overflowY === "clip";
      if ((ox && el.scrollWidth > el.clientWidth + 4) || (oy && el.scrollHeight > el.clientHeight + 4)) {
        clipped.push({
          desc: desc(el),
          scroll: [el.scrollWidth, el.scrollHeight],
          client: [el.clientWidth, el.clientHeight],
        });
      }
    }
  }

  for (const { node, el, snippet } of textNodes) {
    const data = node.data || "";
    const start = data.search(/\S/);
    const end = data.trimEnd().length;
    if (start < 0 || end <= start) continue;
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, end);
    for (const rawTr of range.getClientRects()) {
      if (rawTr.width <= 0.5 || rawTr.height <= 0.5) continue;
      const tr = clipStageRect(toStage(rawTr), el, true);
      if (!tr) continue;
      recordBounds(el, tr, snippet);
    }
  }

  const outside = [...outsideByEl.values()].map((o) => {
    const by = [];
    if (o.dl) by.push(`left +${o.dl}px`);
    if (o.dt) by.push(`top +${o.dt}px`);
    if (o.dr) by.push(`right +${o.dr}px`);
    if (o.db) by.push(`bottom +${o.db}px`);
    return {
      desc: desc(o.el, o.snippet),
      rect: roundRect(o.rect),
      by: by.join(", "),
    };
  });

  const overFooter = [...overFooterByEl.values()].map((o) => ({
    desc: desc(o.el, o.snippet),
    rect: roundRect(o.rect),
    depth: o.depth,
  }));

  for (const svg of sec.querySelectorAll("svg")) {
    if (svg.classList.contains("defs") || svg.closest("footer, .cin-bar") || isHidden(svg)) continue;
    const svgr = svg.getBoundingClientRect();
    if (svgr.width === 0 || svgr.height === 0) continue;
    for (const t of svg.querySelectorAll("text")) {
      if (isHidden(t)) continue;
      const tr = t.getBoundingClientRect();
      if (tr.width === 0 && tr.height === 0) continue;
      const label = (t.textContent || "").trim().slice(0, 32);
      if (tr.left < svgr.left - 4 || tr.right > svgr.right + 4 || tr.top < svgr.top - 4 || tr.bottom > svgr.bottom + 4) {
        svgOverflow.push(`SVG text overflows diagram bounds: "${label}"`);
        continue;
      }
      const parentG = t.parentElement;
      if (parentG && tag(parentG) === "g") {
        const rects = [...parentG.children]
          .filter((ch) => tag(ch) === "rect")
          .map((ch) => ch.getBoundingClientRect())
          .filter((rr) => rr.width >= 40 && rr.height >= 20);
        if (rects.length === 1) {
          const br = rects[0];
          const tcx = (tr.left + tr.right) / 2;
          const tcy = (tr.top + tr.bottom) / 2;
          if (tcx >= br.left && tcx <= br.right && tcy >= br.top && tcy <= br.bottom) {
            if (tr.left < br.left - 4 || tr.right > br.right + 4 || tr.top < br.top - 4 || tr.bottom > br.bottom + 4) {
              svgOverflow.push(`SVG text overflows enclosing node rect: "${label}"`);
            }
          }
        }
      }
    }
  }

  return {
    active: sec.id,
    at: sec.dataset.at || null,
    words,
    small: small.slice(0, 12),
    outside: outside.slice(0, 8),
    overFooter: overFooter.slice(0, 8),
    clipped: clipped.slice(0, 8),
    svgOverflow: svgOverflow.slice(0, 8),
    errors: [],
  };
}

(async () => {
  const timeout = Number(args.timeout) || 20000;
  const filter = args.slides ? new Set(String(args.slides).split(",").filter(Boolean)) : null;
  const viewports = parseViewports(args.viewports);
  const { browser, context } = await dp.launch();
  const out = { errors: [], static_slides: [], deck_slides: [], slides: [], viewports: [] };

  try {
    const firstPage = await context.newPage();
    await firstPage.goto(dp.fileUrl(args.deck) + "?export=1", { waitUntil: "load", timeout });
    await firstPage.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
    const stat = await dp.staticSlides(firstPage);
    const dyn = await dp.deckSlides(firstPage);
    out.static_slides = stat;
    out.deck_slides = dyn;
    if (stat.length !== dyn.length) {
      out.errors.push(`slide count mismatch: static=${stat.length}, deck=${dyn.length}`);
    }
    await firstPage.close();

    for (const sl of stat) {
      if (filter && !filter.has(sl.id)) continue;
      const { page, log } = await dp.openSlide(context, args.deck, sl.id, timeout);
      const slideRec = { id: sl.id, kind: sl.kind, steps: [], errors: [] };
      try {
        for (let k = 1; k <= sl.steps; k++) {
          await dp.gotoStep(page, sl.id, k, timeout);
          const m = await page.evaluate(measureActiveSlide, sl.id);
          slideRec.steps.push({ step: k, ...m });
          if (m.active !== sl.id) {
            slideRec.errors.push(`step ${k}: active slide '${m.active}' != '${sl.id}'`);
          }
          if (Number(m.at) !== k) {
            slideRec.errors.push(`step ${k}: dataset.at '${m.at}' != '${k}'`);
          }
          for (const e of m.errors || []) slideRec.errors.push(`step ${k}: ${e}`);
        }
      } finally {
        await page.close();
      }
      slideRec.errors.push(...log.errors, ...log.warnings, ...log.failed.map((f) => `missing file: ${f.url} (${f.error})`));
      out.slides.push(slideRec);
    }

    for (const [vw, vh] of viewports) {
      const vpCtx = await browser.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: 1 });
      const vpRec = { width: vw, height: vh, errors: [] };
      try {
        const page = await vpCtx.newPage();
        page.on("pageerror", (e) => vpRec.errors.push("page error: " + String((e && e.message) || e)));
        page.on("console", (m) => { if (m.type() === "error") vpRec.errors.push("console: " + m.text()); });
        await page.goto(dp.fileUrl(args.deck), { waitUntil: "load", timeout });
        await page.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
        await page.evaluate(() => document.fonts.ready);
        await new Promise((r) => setTimeout(r, 80));
        const fit = await page.evaluate(() => {
          const deck = document.getElementById("deck");
          if (!deck) return { ok: false, reason: "missing #deck" };
          const r = deck.getBoundingClientRect();
          const iw = window.innerWidth;
          const ih = window.innerHeight;
          const ok = r.width > 0 && r.height > 0 && r.left >= -2 && r.top >= -2 && r.right <= iw + 2 && r.bottom <= ih + 2 && document.documentElement.scrollWidth <= iw + 2;
          return { ok, rect: { l: Math.round(r.left), t: Math.round(r.top), r: Math.round(r.right), b: Math.round(r.bottom) }, vw: iw, vh: ih, sw: document.documentElement.scrollWidth };
        });
        if (!fit.ok) {
          vpRec.errors.push(`viewport ${vw}x${vh} fit failed: ${JSON.stringify(fit)}`);
        }
        await page.close();
      } finally {
        await vpCtx.close();
      }
      out.viewports.push(vpRec);
      for (const e of vpRec.errors) out.errors.push(`viewport ${vw}x${vh}: ${e}`);
    }
  } finally {
    await browser.close();
  }

  fs.mkdirSync(path.dirname(path.resolve(args.out)), { recursive: true });
  fs.writeFileSync(args.out, JSON.stringify(out, null, 2));
})().catch((e) => {
  console.error(String((e && e.stack) || e));
  process.exit(1);
});
