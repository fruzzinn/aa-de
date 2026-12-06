#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const SCRIPT_PATH = fs.realpathSync(fileURLToPath(import.meta.url));
const SCRIPT_DIR = path.dirname(SCRIPT_PATH);
const require = createRequire(SCRIPT_PATH);

function loadPackage(name) {
  const envPaths = (process.env.NODE_PATH || "")
    .split(path.delimiter)
    .map((s) => s.trim())
    .filter(Boolean);
  const searchPaths = [
    ...envPaths,
    SCRIPT_DIR,
    path.resolve(SCRIPT_DIR, "..", "..", "node_modules"),
    path.resolve(SCRIPT_DIR, "..", "..", "..", "..", "node_modules"),
    path.join(process.cwd(), "node_modules"),
  ];
  for (const base of searchPaths) {
    try {
      return require(require.resolve(name, { paths: [base] }));
    } catch {}
  }
  try {
    return require(name);
  } catch {}
  return null;
}

const target = process.argv[2];
if (!target) {
  console.error("Usage: node decode_qr.mjs <image.png>");
  process.exit(1);
}

const jsQR = loadPackage("jsqr");
const pngMod = loadPackage("pngjs");
if (!jsQR || !pngMod || !pngMod.PNG) {
  console.log(JSON.stringify({ ok: false, error: "missing-packages" }));
  process.exit(2);
}

try {
  const png = pngMod.PNG.sync.read(fs.readFileSync(target));
  const rgba = new Uint8ClampedArray(png.width * png.height * 4);
  for (let i = 0; i < png.data.length; i += 4) {
    const a = png.data[i + 3];
    if (a === 255) {
      rgba[i] = png.data[i];
      rgba[i + 1] = png.data[i + 1];
      rgba[i + 2] = png.data[i + 2];
      rgba[i + 3] = 255;
    } else {
      const inv = 255 - a;
      rgba[i] = Math.round((png.data[i] * a + 255 * inv) / 255);
      rgba[i + 1] = Math.round((png.data[i + 1] * a + 255 * inv) / 255);
      rgba[i + 2] = Math.round((png.data[i + 2] * a + 255 * inv) / 255);
      rgba[i + 3] = 255;
    }
  }
  const result = jsQR(rgba, png.width, png.height);
  const text = result && typeof result.data === "string" ? result.data.trim() : "";
  console.log(JSON.stringify({ ok: true, payloads: text ? [text] : [] }));
} catch (err) {
  console.log(JSON.stringify({ ok: true, payloads: [], error: String((err && err.message) || err) }));
}
