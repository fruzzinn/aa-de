#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const dp = require("./deckpage");

const args = dp.parseArgs(process.argv.slice(2), {
  deck: "deck/index.html",
  out: "build/arrows",
  slides: "",
  timeout: "20000",
});

(async () => {
  const timeout = Number(args.timeout) || 20000;
  const filter = args.slides ? new Set(String(args.slides).split(",").filter(Boolean)) : null;
  const { browser, context } = await dp.launch();
  const findings = [];
  const violations = [];
  let checkedSteps = 0;

  try {
    const p0 = await context.newPage();
    await p0.goto(dp.fileUrl(args.deck) + "?export=1", { waitUntil: "load", timeout });
    await p0.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
    const slides = await dp.staticSlides(p0);
    await p0.close();

    for (const sl of slides) {
      if (filter && !filter.has(sl.id)) continue;
      const { page } = await dp.openSlide(context, args.deck, sl.id, timeout);
      try {
        for (let k = 1; k <= sl.steps; k++) {
          checkedSteps += 1;
          await dp.gotoStep(page, sl.id, k, timeout);
          const result = await page.evaluate(() => {
            const sec = document.querySelector(".slide.is-active");
            if (!sec) return { arrows: [], issues: [] };
            const secRect = sec.getBoundingClientRect();
            const isHidden = (el) => {
              for (let cur = el; cur && cur !== sec; cur = cur.parentElement) {
                if (cur.classList && cur.classList.contains("defs")) return true;
                const cs = getComputedStyle(cur);
                if (cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) === 0) return true;
              }
              return false;
            };
            const sel = "svg .sketch-path, svg .link, svg [marker-end], svg [marker-start], svg [data-flow], svg [data-from], svg [data-to]";
            const els = [...sec.querySelectorAll(sel)].filter((el) => !el.closest("svg.defs") && !isHidden(el));
            const arrows = [];
            const issues = [];
            const markerRefRe = /url\(\s*['"]?#([^)'"]+)['"]?\s*\)/i;
            for (const el of els) {
              const r = el.getBoundingClientRect();
              const w = Math.round(r.width);
              const h = Math.round(r.height);
              const tag = el.tagName;
              const len = typeof el.getTotalLength === "function" ? el.getTotalLength() : null;
              arrows.push({ tag, w, h, length: len === null ? null : Math.round(len) });
              if ((len !== null && len <= 0) || (w === 0 && h === 0)) {
                issues.push(`degenerate connector <${tag}> (w=${w}, h=${h}, len=${len})`);
              }
              if (r.left < secRect.left - 4 || r.right > secRect.right + 4 || r.top < secRect.top - 4 || r.bottom > secRect.bottom + 4) {
                issues.push(`connector <${tag}> overflows slide bounds`);
              }
              const cs = getComputedStyle(el);
              for (const [attrName, cssProp] of [["marker-end", "markerEnd"], ["marker-start", "markerStart"]]) {
                const raw = el.getAttribute(attrName) || (cs[cssProp] && cs[cssProp] !== "none" ? cs[cssProp] : "");
                const m = raw ? markerRefRe.exec(raw) : null;
                if (m) {
                  const target = document.getElementById(m[1]);
                  if (!target || target.tagName.toLowerCase() !== "marker") {
                    issues.push(`${attrName} references missing <marker id="${m[1]}">`);
                  }
                }
              }
              for (const anchorAttr of ["data-from", "data-to"]) {
                const aid = el.getAttribute(anchorAttr);
                if (aid) {
                  const target = document.getElementById(aid);
                  if (!target || !sec.contains(target)) {
                    issues.push(`${anchorAttr}="${aid}" anchor not found in slide`);
                  }
                }
              }
            }
            return { arrows, issues };
          });
          for (const issue of result.issues) {
            violations.push({ slide: sl.id, step: k, issue });
          }
          if (result.arrows.length > 0) {
            fs.mkdirSync(path.resolve(args.out), { recursive: true });
            await page.screenshot({ path: path.join(args.out, `${sl.id}-${k}.png`) });
            findings.push({ slide: sl.id, step: k, arrows: result.arrows });
          }
        }
      } finally {
        await page.close();
      }
    }
  } finally {
    await browser.close();
  }

  fs.mkdirSync(path.resolve(args.out), { recursive: true });
  const ok = violations.length === 0;
  const report = { ok, deck: args.deck, checked_steps: checkedSteps, arrow_steps: findings.length, findings, violations };
  fs.writeFileSync(path.join(args.out, "arrows.json"), JSON.stringify(report, null, 2));
  console.log(JSON.stringify({ ok, arrow_steps: findings.length, checked_steps: checkedSteps, violations: violations.length }));
  if (!ok) {
    for (const v of violations) {
      console.error(`FAIL [arrows] ${v.slide} step ${v.step}: ${v.issue}`);
    }
    process.exit(1);
  }
})().catch((e) => { console.error(e); process.exit(1); });
