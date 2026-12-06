"use strict";
const fs = require("node:fs");
const path = require("node:path");
const os = require("node:os");

function loadPlaywright() {
  const envPaths = (process.env.NODE_PATH || "").split(path.delimiter).map((s) => s.trim()).filter(Boolean);
  const searchPaths = [
    ...envPaths,
    path.resolve(__dirname, "..", "..", "node_modules"),
    "/opt/deck-node/node_modules",
    path.join(os.homedir(), ".local/lib/node_modules/@playwright/mcp/node_modules"),
  ];
  for (const pkg of ["playwright", "playwright-core"]) {
    for (const base of searchPaths) {
      try {
        return require(require.resolve(pkg, { paths: [base] }));
      } catch {}
    }
    try {
      return require(pkg);
    } catch {}
  }
  throw new Error(`Cannot locate playwright or playwright-core (${searchPaths.join(", ")})`);
}

function resolveChromiumExecutable() {
  const fixed = [
    process.env.CHROME_PATH,
    process.env.CHROMIUM_PATH,
    "/usr/local/bin/chromium",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
  ].filter(Boolean);
  for (const p of fixed) {
    if (fs.existsSync(p)) return p;
  }
  const roots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    path.join(os.homedir(), ".cache", "ms-playwright"),
    path.join(os.homedir(), "Library", "Caches", "ms-playwright"),
  ].filter(Boolean);
  for (const root of roots) {
    if (!fs.existsSync(root)) continue;
    let dirs = [];
    try { dirs = fs.readdirSync(root).filter((d) => d.startsWith("chromium")).sort().reverse(); } catch { continue; }
    for (const d of dirs) {
      for (const rel of ["chrome-linux64/chrome", "chrome-linux/chrome", "chrome-mac/Chromium.app/Contents/MacOS/Chromium"]) {
        const candidate = path.join(root, d, rel);
        if (fs.existsSync(candidate)) return candidate;
      }
    }
  }
  return undefined;
}

function parseArgs(argv, defaults) {
  const a = { ...defaults };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (!k.startsWith("--")) continue;
    const name = k.slice(2);
    const next = argv[i + 1];
    if (next === undefined || next.startsWith("--")) a[name] = true;
    else { a[name] = next; i++; }
  }
  return a;
}

function fileUrl(p) {
  return "file://" + path.resolve(p).split(path.sep).map(encodeURIComponent).join("/");
}

async function launch() {
  const { chromium } = loadPlaywright();
  const executablePath = resolveChromiumExecutable();
  const browser = await chromium.launch({
    headless: true,
    ...(executablePath ? { executablePath } : {}),
    args: [
      "--no-sandbox",
      "--disable-gpu",
      "--use-gl=angle",
      "--use-angle=swiftshader",
      "--font-render-hinting=none",
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
  const context = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  return { browser, context };
}

function withTimeout(promise, ms, what) {
  let t;
  return Promise.race([
    promise.finally(() => clearTimeout(t)),
    new Promise((_, rej) => { t = setTimeout(() => rej(new Error(`${what}: timed out after ${ms} ms`)), ms); }),
  ]);
}

async function openSlide(context, deckHtml, id, timeout) {
  const page = await context.newPage();
  const log = { errors: [], warnings: [], failed: [] };
  page.on("pageerror", (e) => log.errors.push("page error: " + String((e && e.message) || e)));
  page.on("console", (m) => {
    if (m.type() === "error" && !/ERR_REQUEST_RANGE_NOT_SATISFIABLE|ERR_ABORTED/.test(m.text())) {
      log.warnings.push("console: " + m.text());
    }
  });
  page.on("requestfailed", (r) => {
    const f = r.failure();
    const err = f ? f.errorText : "";
    const u = r.url();
    if (u.startsWith("file://")) {
      let p = null;
      try { p = decodeURIComponent(new URL(u).pathname); } catch {}
      if (p && fs.existsSync(p)) return;
    }
    log.failed.push({ url: u, error: err });
  });
  const url = fileUrl(deckHtml) + "?export=1#" + encodeURIComponent(id) + ".1";
  await page.goto(url, { waitUntil: "load", timeout });
  await page.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
  await page.evaluate(() => document.fonts.ready.then(() => true));
  return { page, log };
}

async function gotoStep(page, id, step, timeout) {
  const t0 = Date.now();
  await withTimeout(page.evaluate(async ([sid, st]) => {
    const index = [...document.querySelectorAll("section.slide")].findIndex((s) => s.id === sid) + 1;
    const r = window.deck.go(index || sid, st);
    if (r && typeof r.then === "function") await r;
    if (typeof window.deck.ready === "function") await window.deck.ready();
    await document.fonts.ready;
    await new Promise((res) => requestAnimationFrame(() => requestAnimationFrame(res)));
    return true;
  }, [id, step]), timeout, `go(${id}, ${step}) + ready()`);
  return Date.now() - t0;
}

async function deckSlides(page) {
  return page.evaluate(() => {
    const d = window.deck;
    let raw = typeof d.slides === "function" ? d.slides() : d.slides;
    if (typeof raw === "number") raw = (d.ids || []).map((id, i) => ({ id, steps: Array.isArray(d.steps) ? d.steps[i] : undefined }));
    const sec = (id) => document.getElementById(id) || { dataset: {} };
    return (raw || []).map((s, i) => (typeof s === "string"
      ? { id: s, steps: Array.isArray(d.steps) ? +d.steps[i] : +sec(s).dataset.steps || 1 }
      : { id: s.id, steps: +s.steps || +sec(s.id).dataset.steps || 1, kind: s.kind || sec(s.id).dataset.kind }));
  });
}

async function staticSlides(page) {
  return page.evaluate(() => [...document.querySelectorAll("section.slide")].map((s) => ({
    id: s.id, steps: +s.dataset.steps || 1, kind: s.dataset.kind || "",
  })));
}

module.exports = {
  loadPlaywright,
  resolveChromiumExecutable,
  parseArgs,
  fileUrl,
  launch,
  openSlide,
  gotoStep,
  deckSlides,
  staticSlides,
  withTimeout,
  fs,
  path,
};
