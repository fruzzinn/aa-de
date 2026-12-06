import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const SCRIPT_PATH = fs.realpathSync(fileURLToPath(import.meta.url));
const require = createRequire(SCRIPT_PATH);
const __dirname = path.dirname(SCRIPT_PATH);

export function resolveNodePackage(pkgName) {
  const envPaths = (process.env.NODE_PATH || "")
    .split(path.delimiter)
    .map((p) => p.trim())
    .filter(Boolean);
  const searchPaths = [
    ...envPaths,
    __dirname,
    path.resolve(__dirname, "..", "node_modules"),
    "/opt/deck-node/node_modules",
    path.join(os.homedir(), ".local/lib/node_modules/@playwright/mcp/node_modules"),
  ];
  for (const base of searchPaths) {
    try {
      const resolved = require.resolve(pkgName, { paths: [base] });
      return require(resolved);
    } catch {
    }
  }
  try {
    return require(require.resolve(pkgName));
  } catch (err) {
    throw new Error(
      `Cannot resolve Node package "${pkgName}" from NODE_PATH/local paths (${searchPaths.join(", ")}): ${err.message}`,
    );
  }
}

export function resolveChromiumExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    process.env.CHROMIUM_PATH,
    "/usr/local/bin/chromium",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/usr/bin/google-chrome",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  const cacheRoots = [
    process.env.PLAYWRIGHT_BROWSERS_PATH,
    path.join(os.homedir(), ".cache", "ms-playwright"),
    path.join(os.homedir(), "Library", "Caches", "ms-playwright"),
  ].filter(Boolean);
  for (const root of cacheRoots) {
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
        const cand = path.join(root, d, rel);
        if (fs.existsSync(cand)) return cand;
      }
    }
  }
  return undefined;
}

export async function launchChromium(extra = {}) {
  let pw;
  try {
    pw = resolveNodePackage("playwright-core");
  } catch {
    pw = resolveNodePackage("playwright");
  }
  const executablePath = resolveChromiumExecutable();
  const baseArgs = [
    "--no-sandbox",
    "--disable-gpu",
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--font-render-hinting=none",
  ];
  return pw.chromium.launch({
    headless: true,
    ...(executablePath ? { executablePath } : {}),
    ...extra,
    args: [...baseArgs, ...(extra.args || [])],
  });
}
