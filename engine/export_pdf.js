// One PDF page per step, 1920 x 1080, from screenshots of the deck in a headless browser.
//
//   node deck/export_pdf.js <deck html> <out.pdf>
//
// Each slide gets a fresh page load (?export=1: no transitions); every step waits for
// window.deck.go() to resolve (fonts ready, images loaded, the step's clip on its last frame).
// Screenshots are RGB PNGs; their compressed image data goes into the PDF as-is
// (FlateDecode with the PNG predictor), so pages are lossless and nothing is re-encoded.
// Needs the playwright package on NODE_PATH; launches Chromium with --no-sandbox.
"use strict";
const fs = require("fs");
const os = require("os");
const path = require("path");
const { pathToFileURL } = require("url");
const zlib = require("zlib");

function loadPlaywright() {
  const envPaths = (process.env.NODE_PATH || "").split(path.delimiter).map((s) => s.trim()).filter(Boolean);
  const searchPaths = [
    ...envPaths,
    path.resolve(__dirname, "..", "node_modules"),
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
  throw new Error(
    "Cannot locate playwright or playwright-core. Install with `npm install -D playwright && npx playwright install chromium` or set NODE_PATH.",
  );
}

function findPlaywrightChromium() {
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
      for (const rel of [
        "chrome-linux64/chrome",
        "chrome-linux/chrome",
        "chrome-headless-shell-linux64/chrome-headless-shell",
        "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
        "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
      ]) {
        const candidate = path.join(root, d, rel);
        if (fs.existsSync(candidate)) return candidate;
      }
    }
  }
  return undefined;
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
  return findPlaywrightChromium();
}

function pngParts(buf) {
  const sig = buf.subarray(0, 8).toString("hex");
  if (sig !== "89504e470d0a1a0a") throw new Error("not a PNG");
  let off = 8, w = 0, h = 0, depth = 0, ctype = 0, inter = 0;
  const idat = [];
  while (off < buf.length) {
    const len = buf.readUInt32BE(off);
    const type = buf.subarray(off + 4, off + 8).toString("latin1");
    const data = buf.subarray(off + 8, off + 8 + len);
    if (type === "IHDR") { w = data.readUInt32BE(0); h = data.readUInt32BE(4); depth = data[8]; ctype = data[9]; inter = data[12]; }
    else if (type === "IDAT") idat.push(data);
    else if (type === "IEND") break;
    off += 12 + len;
  }
  return { w, h, depth, ctype, inter, data: Buffer.concat(idat) };
}

// 8-bit RGB, non-interlaced PNG data passes straight through (FlateDecode + PNG predictor).
// Anything else (Chromium sometimes returns RGBA) is unfiltered here, flattened to RGB on white
// and deflated again.
function rgbStream(p) {
  if (p.depth === 8 && p.ctype === 2 && p.inter === 0) return { data: p.data, predictor: true };
  if (p.depth !== 8 || p.inter !== 0 || (p.ctype !== 6 && p.ctype !== 2)) {
    throw new Error(`unsupported PNG (depth ${p.depth}, colour type ${p.ctype}, interlace ${p.inter})`);
  }
  const bpp = p.ctype === 6 ? 4 : 3;
  const raw = zlib.inflateSync(p.data);
  const stride = p.w * bpp;
  const cur = Buffer.alloc(stride), prev = Buffer.alloc(stride);
  const rgb = Buffer.alloc(p.w * p.h * 3);
  for (let y = 0; y < p.h; y++) {
    const f = raw[y * (stride + 1)];
    const line = raw.subarray(y * (stride + 1) + 1, (y + 1) * (stride + 1));
    for (let x = 0; x < stride; x++) {
      const a = x >= bpp ? cur[x - bpp] : 0, b = prev[x], c = x >= bpp ? prev[x - bpp] : 0;
      let v = line[x];
      if (f === 1) v += a;
      else if (f === 2) v += b;
      else if (f === 3) v += (a + b) >> 1;
      else if (f === 4) { const pp = a + b - c, pa = Math.abs(pp - a), pb = Math.abs(pp - b), pc = Math.abs(pp - c); v += pa <= pb && pa <= pc ? a : pb <= pc ? b : c; }
      cur[x] = v & 255;
    }
    for (let x = 0, o = y * p.w * 3; x < p.w; x++, o += 3) {
      const i = x * bpp, al = bpp === 4 ? cur[i + 3] / 255 : 1;
      rgb[o] = Math.round(cur[i] * al + 255 * (1 - al));
      rgb[o + 1] = Math.round(cur[i + 1] * al + 255 * (1 - al));
      rgb[o + 2] = Math.round(cur[i + 2] * al + 255 * (1 - al));
    }
    cur.copy(prev);
  }
  return { data: zlib.deflateSync(rgb, { level: 6 }), predictor: false };
}

function writePdf(pages, out, title) {
  // pages: [{w, h, data, predictor}] ; page size in points: px * 0.75 (96 dpi)
  const chunks = [];
  const offsets = [];
  let pos = 0;
  const push = (b) => { const buf = Buffer.isBuffer(b) ? b : Buffer.from(b, "latin1"); chunks.push(buf); pos += buf.length; };
  const obj = (n, body, stream) => {
    offsets[n] = pos;
    push(`${n} 0 obj\n${body}\n`);
    if (stream) { push("stream\n"); push(stream); push("\nendstream\n"); }
    push("endobj\n");
  };
  push("%PDF-1.5\n%\xe2\xe3\xcf\xd3\n");
  const n = pages.length;
  const kids = pages.map((_, i) => `${4 + 3 * i} 0 R`).join(" ");
  obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
  obj(2, `<< /Type /Pages /Kids [${kids}] /Count ${n} >>`);
  const esc = (s) => s.replace(/[\\()]/g, (c) => "\\" + c);
  obj(3, `<< /Title (${esc(title)}) /Producer (deck/export_pdf.js) >>`);
  pages.forEach((p, i) => {
    const pg = 4 + 3 * i, im = pg + 1, ct = pg + 2;
    const W = p.w * 0.75, H = p.h * 0.75;
    obj(pg, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${W} ${H}] /Resources << /XObject << /Im0 ${im} 0 R >> >> /Contents ${ct} 0 R >>`);
    const parms = p.predictor ? ` /DecodeParms << /Predictor 15 /Colors 3 /BitsPerComponent 8 /Columns ${p.w} >>` : "";
    obj(im, `<< /Type /XObject /Subtype /Image /Width ${p.w} /Height ${p.h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode${parms} /Length ${p.data.length} >>`, p.data);
    const content = `q ${W} 0 0 ${H} 0 0 cm /Im0 Do Q`;
    obj(ct, `<< /Length ${content.length} >>`, content);
  });
  const xref = pos;
  const count = 4 + 3 * n;
  let x = `xref\n0 ${count}\n0000000000 65535 f \n`;
  for (let i = 1; i < count; i++) x += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  push(x);
  push(`trailer\n<< /Size ${count} /Root 1 0 R /Info 3 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
  const tmp = path.join(path.dirname(path.resolve(out)), `.${path.basename(out)}.${process.pid}.tmp`);
  fs.writeFileSync(tmp, Buffer.concat(chunks));
  fs.renameSync(tmp, out);  // atomic: readers never see a half-written PDF
}

(async () => {
  const rawArgs = process.argv.slice(2);
  const finalOnly = rawArgs.includes("--final-only");
  const pos = rawArgs.filter((a) => !a.startsWith("--"));
  const [src, out] = pos;
  if (!src || !out) { console.error("usage: node export_pdf.js [--final-only] <deck html> <out.pdf>"); process.exit(2); }
  const url = pathToFileURL(path.resolve(src)).href + "?export=1";
  const t0 = Date.now();
  const { chromium } = loadPlaywright();
  const executablePath = resolveChromiumExecutable();
  const browser = await chromium.launch({
    headless: true,
    ...(executablePath ? { executablePath } : {}),
    args: ["--no-sandbox", "--disable-gpu", "--use-gl=angle", "--use-angle=swiftshader", "--autoplay-policy=no-user-gesture-required"],
  });
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("requestfailed", (r) => errors.push("request failed: " + r.url().slice(0, 120)));
  await page.goto(url);
  const info = await page.evaluate(() => ({ title: document.title, slides: window.deck.slides }));
  const pages = [];
  for (let i = 0; i < info.slides.length; i++) {
    const sl = info.slides[i];
    await page.goto(`${url}#${i + 1}.1`);
    await page.evaluate(() => document.fonts.ready);
    const startStep = finalOnly ? sl.steps : 1;
    for (let s = startStep; s <= sl.steps; s++) {
      await page.evaluate(([n, k]) => window.deck.go(n, k), [i + 1, s]);
      const png = await page.screenshot({ type: "png" });
      const p = pngParts(png);
      pages.push({ w: p.w, h: p.h, ...rgbStream(p) });
    }
  }
  await browser.close();
  fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true });
  writePdf(pages, out, info.title);
  const kb = Math.round(fs.statSync(out).size / 1024);
  console.log(`${out}: ${pages.length} pages, ${kb} KB, ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  if (errors.length) { console.error("page errors:\n  " + [...new Set(errors)].join("\n  ")); process.exit(1); }
})().catch((e) => { console.error(e); process.exit(1); });
