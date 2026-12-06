#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const dp = require("./deckpage");

const args = dp.parseArgs(process.argv.slice(2), {
  deck: "deck/index.html",
  out: "build/qa",
  timeout: "20000",
  slides: "",
});
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[c]));

(async () => {
  const timeout = Number(args.timeout) || 20000;
  const filter = args.slides ? new Set(String(args.slides).split(",").filter(Boolean)) : null;
  const { browser, context } = await dp.launch();
  const shots = [];
  const errors = [];

  try {
    const p0 = await context.newPage();
    await p0.goto(dp.fileUrl(args.deck) + "?export=1", { waitUntil: "load", timeout });
    await p0.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
    const slides = await dp.staticSlides(p0);
    await p0.close();

    fs.mkdirSync(path.resolve(args.out), { recursive: true });
    for (const sl of slides) {
      if (filter && !filter.has(sl.id)) continue;
      const { page, log } = await dp.openSlide(context, args.deck, sl.id, timeout);
      try {
        for (let k = 1; k <= sl.steps; k++) {
          await dp.gotoStep(page, sl.id, k, timeout);
          const pngName = `${sl.id}-${k}.png`;
          await page.screenshot({ path: path.join(args.out, pngName) });
          shots.push({ id: sl.id, step: k, file: pngName });
        }
      } finally {
        await page.close();
      }
      errors.push(...log.errors, ...log.failed.map((f) => `${sl.id}: missing ${f.url}`));
    }
  } finally {
    await browser.close();
  }

  const rows = shots.map((s) => `<figure><figcaption>${esc(s.id)} step ${s.step}</figcaption><img src="${esc(s.file)}" width="960"></figure>`).join("\n");
  fs.writeFileSync(
    path.join(args.out, "index.html"),
    `<!doctype html><html><body style="font-family:sans-serif;background:#fff;color:#071B33">${rows}</body></html>\n`,
  );
  console.log(JSON.stringify({ ok: errors.length === 0, shots: shots.length, errors }));
  if (errors.length > 0) process.exit(1);
})().catch((e) => { console.error(e); process.exit(1); });
