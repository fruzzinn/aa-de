import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import zlib from "node:zlib";
import { execFileSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { publishArtifacts } from "../scripts/fast-edit.mjs";
import { extractPdfTextFallback, runScrubCheck } from "../scripts/scrub-check.mjs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const _require = createRequire(import.meta.url);

function sha256File(filePath) {
  return crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
}

function hasPlaywright() {
  const envPaths = (process.env.NODE_PATH || "").split(path.delimiter).map((s) => s.trim()).filter(Boolean);
  const searchPaths = [
    ...envPaths,
    path.join(REPO_ROOT, "node_modules"),
    "/opt/deck-node/node_modules",
    path.join(os.homedir(), ".local/lib/node_modules/@playwright/mcp/node_modules"),
  ];
  for (const pkg of ["playwright", "playwright-core"]) {
    for (const base of searchPaths) {
      try {
        _require.resolve(pkg, { paths: [base] });
        return true;
      } catch {}
    }
    try {
      _require.resolve(pkg);
      return true;
    } catch {}
  }
  return false;
}

const QR_SVG_FIXTURES = {
  "https://docs.python.org/3/":
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 33 33"><rect width="33" height="33" fill="#ffffff"/><path fill="#000000" d="M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM14 4h1v1h-1zM17 4h1v1h-1zM18 4h1v1h-1zM19 4h1v1h-1zM22 4h1v1h-1zM23 4h1v1h-1zM24 4h1v1h-1zM25 4h1v1h-1zM26 4h1v1h-1zM27 4h1v1h-1zM28 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM13 5h1v1h-1zM18 5h1v1h-1zM19 5h1v1h-1zM22 5h1v1h-1zM28 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM15 6h1v1h-1zM20 6h1v1h-1zM22 6h1v1h-1zM24 6h1v1h-1zM25 6h1v1h-1zM26 6h1v1h-1zM28 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM13 7h1v1h-1zM16 7h1v1h-1zM18 7h1v1h-1zM22 7h1v1h-1zM24 7h1v1h-1zM25 7h1v1h-1zM26 7h1v1h-1zM28 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM13 8h1v1h-1zM16 8h1v1h-1zM17 8h1v1h-1zM18 8h1v1h-1zM19 8h1v1h-1zM22 8h1v1h-1zM24 8h1v1h-1zM25 8h1v1h-1zM26 8h1v1h-1zM28 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM14 9h1v1h-1zM15 9h1v1h-1zM16 9h1v1h-1zM18 9h1v1h-1zM19 9h1v1h-1zM22 9h1v1h-1zM28 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM23 10h1v1h-1zM24 10h1v1h-1zM25 10h1v1h-1zM26 10h1v1h-1zM27 10h1v1h-1zM28 10h1v1h-1zM12 11h1v1h-1zM15 11h1v1h-1zM17 11h1v1h-1zM19 11h1v1h-1zM20 11h1v1h-1zM4 12h1v1h-1zM5 12h1v1h-1zM6 12h1v1h-1zM8 12h1v1h-1zM9 12h1v1h-1zM10 12h1v1h-1zM11 12h1v1h-1zM12 12h1v1h-1zM16 12h1v1h-1zM17 12h1v1h-1zM18 12h1v1h-1zM21 12h1v1h-1zM22 12h1v1h-1zM26 12h1v1h-1zM11 13h1v1h-1zM13 13h1v1h-1zM15 13h1v1h-1zM16 13h1v1h-1zM20 13h1v1h-1zM21 13h1v1h-1zM22 13h1v1h-1zM28 13h1v1h-1zM6 14h1v1h-1zM8 14h1v1h-1zM9 14h1v1h-1zM10 14h1v1h-1zM11 14h1v1h-1zM12 14h1v1h-1zM14 14h1v1h-1zM15 14h1v1h-1zM16 14h1v1h-1zM17 14h1v1h-1zM21 14h1v1h-1zM24 14h1v1h-1zM26 14h1v1h-1zM27 14h1v1h-1zM28 14h1v1h-1zM7 15h1v1h-1zM13 15h1v1h-1zM14 15h1v1h-1zM16 15h1v1h-1zM17 15h1v1h-1zM19 15h1v1h-1zM22 15h1v1h-1zM27 15h1v1h-1zM5 16h1v1h-1zM6 16h1v1h-1zM7 16h1v1h-1zM10 16h1v1h-1zM11 16h1v1h-1zM12 16h1v1h-1zM14 16h1v1h-1zM15 16h1v1h-1zM16 16h1v1h-1zM17 16h1v1h-1zM19 16h1v1h-1zM21 16h1v1h-1zM22 16h1v1h-1zM25 16h1v1h-1zM27 16h1v1h-1zM28 16h1v1h-1zM5 17h1v1h-1zM6 17h1v1h-1zM7 17h1v1h-1zM9 17h1v1h-1zM11 17h1v1h-1zM13 17h1v1h-1zM14 17h1v1h-1zM15 17h1v1h-1zM20 17h1v1h-1zM21 17h1v1h-1zM22 17h1v1h-1zM25 17h1v1h-1zM28 17h1v1h-1zM4 18h1v1h-1zM10 18h1v1h-1zM11 18h1v1h-1zM12 18h1v1h-1zM17 18h1v1h-1zM20 18h1v1h-1zM22 18h1v1h-1zM23 18h1v1h-1zM26 18h1v1h-1zM27 18h1v1h-1zM28 18h1v1h-1zM5 19h1v1h-1zM6 19h1v1h-1zM7 19h1v1h-1zM8 19h1v1h-1zM9 19h1v1h-1zM11 19h1v1h-1zM13 19h1v1h-1zM16 19h1v1h-1zM17 19h1v1h-1zM18 19h1v1h-1zM19 19h1v1h-1zM22 19h1v1h-1zM24 19h1v1h-1zM27 19h1v1h-1zM4 20h1v1h-1zM6 20h1v1h-1zM10 20h1v1h-1zM11 20h1v1h-1zM13 20h1v1h-1zM14 20h1v1h-1zM15 20h1v1h-1zM16 20h1v1h-1zM17 20h1v1h-1zM20 20h1v1h-1zM21 20h1v1h-1zM22 20h1v1h-1zM23 20h1v1h-1zM24 20h1v1h-1zM25 20h1v1h-1zM12 21h1v1h-1zM17 21h1v1h-1zM18 21h1v1h-1zM20 21h1v1h-1zM24 21h1v1h-1zM25 21h1v1h-1zM27 21h1v1h-1zM28 21h1v1h-1zM4 22h1v1h-1zM5 22h1v1h-1zM6 22h1v1h-1zM7 22h1v1h-1zM8 22h1v1h-1zM9 22h1v1h-1zM10 22h1v1h-1zM12 22h1v1h-1zM17 22h1v1h-1zM18 22h1v1h-1zM19 22h1v1h-1zM20 22h1v1h-1zM22 22h1v1h-1zM24 22h1v1h-1zM25 22h1v1h-1zM27 22h1v1h-1zM28 22h1v1h-1zM4 23h1v1h-1zM10 23h1v1h-1zM12 23h1v1h-1zM17 23h1v1h-1zM20 23h1v1h-1zM24 23h1v1h-1zM25 23h1v1h-1zM27 23h1v1h-1zM28 23h1v1h-1zM4 24h1v1h-1zM6 24h1v1h-1zM7 24h1v1h-1zM8 24h1v1h-1zM10 24h1v1h-1zM12 24h1v1h-1zM13 24h1v1h-1zM14 24h1v1h-1zM17 24h1v1h-1zM20 24h1v1h-1zM21 24h1v1h-1zM22 24h1v1h-1zM23 24h1v1h-1zM24 24h1v1h-1zM25 24h1v1h-1zM4 25h1v1h-1zM6 25h1v1h-1zM7 25h1v1h-1zM8 25h1v1h-1zM10 25h1v1h-1zM14 25h1v1h-1zM17 25h1v1h-1zM19 25h1v1h-1zM20 25h1v1h-1zM23 25h1v1h-1zM24 25h1v1h-1zM25 25h1v1h-1zM26 25h1v1h-1zM4 26h1v1h-1zM6 26h1v1h-1zM7 26h1v1h-1zM8 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM13 26h1v1h-1zM14 26h1v1h-1zM17 26h1v1h-1zM19 26h1v1h-1zM21 26h1v1h-1zM24 26h1v1h-1zM28 26h1v1h-1zM4 27h1v1h-1zM10 27h1v1h-1zM12 27h1v1h-1zM13 27h1v1h-1zM16 27h1v1h-1zM17 27h1v1h-1zM18 27h1v1h-1zM19 27h1v1h-1zM20 27h1v1h-1zM21 27h1v1h-1zM24 27h1v1h-1zM25 27h1v1h-1zM27 27h1v1h-1zM4 28h1v1h-1zM5 28h1v1h-1zM6 28h1v1h-1zM7 28h1v1h-1zM8 28h1v1h-1zM9 28h1v1h-1zM10 28h1v1h-1zM12 28h1v1h-1zM15 28h1v1h-1zM16 28h1v1h-1zM17 28h1v1h-1zM18 28h1v1h-1zM20 28h1v1h-1zM21 28h1v1h-1zM23 28h1v1h-1zM27 28h1v1h-1zM28 28h1v1h-1z"/></svg>\n',
  "http://localhost:8080/bad":
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 33 33"><rect width="33" height="33" fill="#ffffff"/><path fill="#000000" d="M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM14 4h1v1h-1zM17 4h1v1h-1zM19 4h1v1h-1zM20 4h1v1h-1zM22 4h1v1h-1zM23 4h1v1h-1zM24 4h1v1h-1zM25 4h1v1h-1zM26 4h1v1h-1zM27 4h1v1h-1zM28 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM13 5h1v1h-1zM17 5h1v1h-1zM19 5h1v1h-1zM22 5h1v1h-1zM28 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM15 6h1v1h-1zM18 6h1v1h-1zM19 6h1v1h-1zM20 6h1v1h-1zM22 6h1v1h-1zM24 6h1v1h-1zM25 6h1v1h-1zM26 6h1v1h-1zM28 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM13 7h1v1h-1zM16 7h1v1h-1zM20 7h1v1h-1zM22 7h1v1h-1zM24 7h1v1h-1zM25 7h1v1h-1zM26 7h1v1h-1zM28 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM13 8h1v1h-1zM16 8h1v1h-1zM19 8h1v1h-1zM20 8h1v1h-1zM22 8h1v1h-1zM24 8h1v1h-1zM25 8h1v1h-1zM26 8h1v1h-1zM28 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM14 9h1v1h-1zM15 9h1v1h-1zM16 9h1v1h-1zM17 9h1v1h-1zM19 9h1v1h-1zM22 9h1v1h-1zM28 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM23 10h1v1h-1zM24 10h1v1h-1zM25 10h1v1h-1zM26 10h1v1h-1zM27 10h1v1h-1zM28 10h1v1h-1zM12 11h1v1h-1zM15 11h1v1h-1zM17 11h1v1h-1zM19 11h1v1h-1zM20 11h1v1h-1zM4 12h1v1h-1zM5 12h1v1h-1zM6 12h1v1h-1zM8 12h1v1h-1zM9 12h1v1h-1zM10 12h1v1h-1zM11 12h1v1h-1zM12 12h1v1h-1zM16 12h1v1h-1zM17 12h1v1h-1zM18 12h1v1h-1zM21 12h1v1h-1zM22 12h1v1h-1zM26 12h1v1h-1zM4 13h1v1h-1zM5 13h1v1h-1zM7 13h1v1h-1zM9 13h1v1h-1zM11 13h1v1h-1zM13 13h1v1h-1zM15 13h1v1h-1zM16 13h1v1h-1zM18 13h1v1h-1zM20 13h1v1h-1zM21 13h1v1h-1zM22 13h1v1h-1zM28 13h1v1h-1zM4 14h1v1h-1zM6 14h1v1h-1zM7 14h1v1h-1zM8 14h1v1h-1zM10 14h1v1h-1zM11 14h1v1h-1zM14 14h1v1h-1zM15 14h1v1h-1zM16 14h1v1h-1zM18 14h1v1h-1zM22 14h1v1h-1zM23 14h1v1h-1zM26 14h1v1h-1zM27 14h1v1h-1zM28 14h1v1h-1zM5 15h1v1h-1zM6 15h1v1h-1zM9 15h1v1h-1zM11 15h1v1h-1zM12 15h1v1h-1zM13 15h1v1h-1zM14 15h1v1h-1zM16 15h1v1h-1zM17 15h1v1h-1zM22 15h1v1h-1zM24 15h1v1h-1zM27 15h1v1h-1zM6 16h1v1h-1zM7 16h1v1h-1zM8 16h1v1h-1zM9 16h1v1h-1zM10 16h1v1h-1zM14 16h1v1h-1zM15 16h1v1h-1zM17 16h1v1h-1zM18 16h1v1h-1zM21 16h1v1h-1zM22 16h1v1h-1zM25 16h1v1h-1zM27 16h1v1h-1zM28 16h1v1h-1zM5 17h1v1h-1zM11 17h1v1h-1zM14 17h1v1h-1zM15 17h1v1h-1zM17 17h1v1h-1zM18 17h1v1h-1zM20 17h1v1h-1zM21 17h1v1h-1zM22 17h1v1h-1zM25 17h1v1h-1zM28 17h1v1h-1zM4 18h1v1h-1zM6 18h1v1h-1zM10 18h1v1h-1zM11 18h1v1h-1zM12 18h1v1h-1zM18 18h1v1h-1zM22 18h1v1h-1zM24 18h1v1h-1zM26 18h1v1h-1zM27 18h1v1h-1zM28 18h1v1h-1zM5 19h1v1h-1zM11 19h1v1h-1zM12 19h1v1h-1zM13 19h1v1h-1zM15 19h1v1h-1zM17 19h1v1h-1zM20 19h1v1h-1zM24 19h1v1h-1zM25 19h1v1h-1zM27 19h1v1h-1zM4 20h1v1h-1zM10 20h1v1h-1zM11 20h1v1h-1zM12 20h1v1h-1zM16 20h1v1h-1zM17 20h1v1h-1zM18 20h1v1h-1zM19 20h1v1h-1zM20 20h1v1h-1zM21 20h1v1h-1zM22 20h1v1h-1zM23 20h1v1h-1zM24 20h1v1h-1zM25 20h1v1h-1zM12 21h1v1h-1zM14 21h1v1h-1zM15 21h1v1h-1zM19 21h1v1h-1zM20 21h1v1h-1zM24 21h1v1h-1zM25 21h1v1h-1zM26 21h1v1h-1zM27 21h1v1h-1zM28 21h1v1h-1zM4 22h1v1h-1zM5 22h1v1h-1zM6 22h1v1h-1zM7 22h1v1h-1zM8 22h1v1h-1zM9 22h1v1h-1zM10 22h1v1h-1zM12 22h1v1h-1zM16 22h1v1h-1zM17 22h1v1h-1zM19 22h1v1h-1zM20 22h1v1h-1zM22 22h1v1h-1zM24 22h1v1h-1zM27 22h1v1h-1zM28 22h1v1h-1zM4 23h1v1h-1zM10 23h1v1h-1zM12 23h1v1h-1zM13 23h1v1h-1zM14 23h1v1h-1zM15 23h1v1h-1zM16 23h1v1h-1zM17 23h1v1h-1zM18 23h1v1h-1zM20 23h1v1h-1zM24 23h1v1h-1zM25 23h1v1h-1zM4 24h1v1h-1zM6 24h1v1h-1zM7 24h1v1h-1zM8 24h1v1h-1zM10 24h1v1h-1zM12 24h1v1h-1zM14 24h1v1h-1zM16 24h1v1h-1zM17 24h1v1h-1zM20 24h1v1h-1zM21 24h1v1h-1zM22 24h1v1h-1zM23 24h1v1h-1zM24 24h1v1h-1zM4 25h1v1h-1zM6 25h1v1h-1zM7 25h1v1h-1zM8 25h1v1h-1zM10 25h1v1h-1zM13 25h1v1h-1zM16 25h1v1h-1zM17 25h1v1h-1zM19 25h1v1h-1zM23 25h1v1h-1zM24 25h1v1h-1zM26 25h1v1h-1zM4 26h1v1h-1zM6 26h1v1h-1zM7 26h1v1h-1zM8 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM13 26h1v1h-1zM17 26h1v1h-1zM18 26h1v1h-1zM23 26h1v1h-1zM24 26h1v1h-1zM25 26h1v1h-1zM28 26h1v1h-1zM4 27h1v1h-1zM10 27h1v1h-1zM12 27h1v1h-1zM15 27h1v1h-1zM17 27h1v1h-1zM19 27h1v1h-1zM20 27h1v1h-1zM22 27h1v1h-1zM24 27h1v1h-1zM25 27h1v1h-1zM27 27h1v1h-1zM4 28h1v1h-1zM5 28h1v1h-1zM6 28h1v1h-1zM7 28h1v1h-1zM8 28h1v1h-1zM9 28h1v1h-1zM10 28h1v1h-1zM12 28h1v1h-1zM13 28h1v1h-1zM14 28h1v1h-1zM16 28h1v1h-1zM17 28h1v1h-1zM19 28h1v1h-1zM20 28h1v1h-1zM22 28h1v1h-1zM23 28h1v1h-1zM27 28h1v1h-1zM28 28h1v1h-1z"/></svg>\n',
};

function qrSvgFixture(url, attrUrl = "") {
  const base = QR_SVG_FIXTURES[url];
  assert.ok(base, `missing static QR fixture for ${url}`);
  return attrUrl ? base.replace('viewBox="0 0 33 33">', `viewBox="0 0 33 33" data-qr-url="${attrUrl}">`) : base;
}

function makeTempDir(prefix) {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

function makeSyntheticPdf(title, streamBody) {
  const deflated = zlib.deflateSync(Buffer.from(streamBody, "utf8"));
  return Buffer.concat([
    Buffer.from(`%PDF-1.4\n1 0 obj\n<< /Title (${title}) >>\nendobj\n2 0 obj\n<< /Filter /FlateDecode /Length ${deflated.length} >>\nstream\n`, "latin1"),
    deflated,
    Buffer.from("\nendstream\nendobj\n%%EOF\n", "latin1"),
  ]);
}

test("scaffold-deck.py creates a full v2 deck that compiles and passes verify.py", () => {
  const tmp = makeTempDir("ode-v2-scaffold-");
  const target = path.join(tmp, "sample-talk");
  try {
    const out = execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "sample-talk",
        "--title",
        "Sample Talk",
        "--brand-mode",
        "editorial-slate",
        "--no-host-assets",
      ],
      { encoding: "utf8" },
    );
    const meta = JSON.parse(out.trim());
    assert.equal(meta.ok, true);
    assert.equal(meta.brand_mode, "editorial-slate");
    assert.ok(fs.existsSync(path.join(target, "deck", "build.py")));
    assert.ok(fs.existsSync(path.join(target, "deck", "deck-v2-base.css")));
    assert.ok(fs.existsSync(path.join(target, "deck", "photo-modes.css")));
    assert.ok(fs.existsSync(path.join(target, "deck", "player.js")));
    assert.ok(fs.existsSync(path.join(target, "deck", "player-v2-addons.js")));
    assert.ok(fs.existsSync(path.join(target, "tools", "verify.py")));
    assert.ok(fs.existsSync(path.join(target, "tools", "arrows.js")));

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync(
      "python3",
      [
        path.join(target, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(target, "dist"),
        "--strict",
      ],
      { stdio: "pipe" },
    );
    execFileSync(
      "python3",
      [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
      { stdio: "pipe" },
    );

    const html = fs.readFileSync(path.join(target, "dist", "deck.html"), "utf8");
    assert.match(html, /data-brand-mode="editorial-slate"/);
    assert.match(html, /Sample Talk/);
    assert.match(html, /window\.deck\s*=/);
    assert.doesNotMatch(html, /<link[^>]+href=["']https?:\/\//i);
    assert.doesNotMatch(html, /<script[^>]+src=["']https?:\/\//i);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("engine/brand-v2.py exposes generic presets and supports custom JSON overrides", () => {
  const tmp = makeTempDir("ode-brand-");
  const overridePath = path.join(tmp, "custom.json");
  try {
    fs.writeFileSync(overridePath, JSON.stringify({ focus: "#0055CC", ink: "#101828" }), "utf8");
    const pyCode = `
import importlib.util, json
spec = importlib.util.spec_from_file_location("brand_v2", ${JSON.stringify(path.join(REPO_ROOT, "engine", "brand-v2.py"))})
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
print(json.dumps({
  "presets": sorted(mod.BRAND_PRESETS.keys()),
  "default_focus": mod.load_brand_preset("editorial-light")["focus"],
  "custom": mod.load_brand_preset("editorial-slate", ${JSON.stringify(overridePath)}),
}))
`;
    const parsed = JSON.parse(execFileSync("python3", ["-c", pyCode], { encoding: "utf8" }));
    assert.deepEqual(parsed.presets, ["editorial-ink", "editorial-light", "editorial-slate"]);
    assert.equal(parsed.default_focus, "#210ECA");
    assert.equal(parsed.custom.focus, "#0055CC");
    assert.equal(parsed.custom.ink, "#101828");
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("all engine modules are present and byte-synced with quickstart-deck", () => {
  const syncedPairs = [
    ["engine/build-v2.py", "examples/quickstart-deck/deck/build.py"],
    ["engine/player.js", "examples/quickstart-deck/deck/player.js"],
    ["engine/export_pdf.js", "examples/quickstart-deck/deck/export_pdf.js"],
    ["engine/deck-v2-base.css", "examples/quickstart-deck/deck/deck-v2-base.css"],
    ["engine/photo-modes.css", "examples/quickstart-deck/deck/photo-modes.css"],
    ["engine/player-v2-addons.js", "examples/quickstart-deck/deck/player-v2-addons.js"],
    ["engine/brand-v2.py", "examples/quickstart-deck/scenes/brand_v2.py"],
    ["engine/encode-v2.py", "examples/quickstart-deck/scenes/encode_v2.py"],
    ["engine/tools/merge_notes.py", "examples/quickstart-deck/tools/merge_notes.py"],
    ["engine/tools/verify.py", "examples/quickstart-deck/tools/verify.py"],
    ["engine/tools/check_slide.py", "examples/quickstart-deck/tools/check_slide.py"],
    ["engine/tools/references.py", "examples/quickstart-deck/tools/references.py"],
    ["engine/tools/deckpage.js", "examples/quickstart-deck/tools/deckpage.js"],
    ["engine/tools/decode_qr.mjs", "examples/quickstart-deck/tools/decode_qr.mjs"],
    ["engine/tools/measure.js", "examples/quickstart-deck/tools/measure.js"],
    ["engine/tools/clipback.js", "examples/quickstart-deck/tools/clipback.js"],
    ["engine/tools/arrows.js", "examples/quickstart-deck/tools/arrows.js"],
    ["engine/tools/shoot.js", "examples/quickstart-deck/tools/shoot.js"],
  ];
  for (const [engRel, demoRel] of syncedPairs) {
    const engPath = path.join(REPO_ROOT, engRel);
    const demoPath = path.join(REPO_ROOT, demoRel);
    assert.ok(fs.existsSync(engPath), `missing ${engRel}`);
    assert.ok(fs.existsSync(demoPath), `missing ${demoRel}`);
    assert.deepEqual(
      fs.readFileSync(engPath),
      fs.readFileSync(demoPath),
      `${demoRel} drifted from ${engRel}`,
    );
  }
});

test("scrub-check catches generic hygiene violations and out-of-repo --blocklist terms", () => {
  const tmp = makeTempDir("ode-scrub-");
  const blocklistFile = path.join(os.tmpdir(), `ode-blocklist-${process.pid}.txt`);
  try {
    fs.writeFileSync(
      path.join(tmp, "clean.md"),
      "# Clean Notes\nDocs contact: docs@example.org\n",
      "utf8",
    );
    const cleanResult = runScrubCheck({ root: tmp, useGit: false });
    assert.equal(cleanResult.ok, true);
    assert.equal(cleanResult.findings.length, 0);

    const syntheticIp192 = [192, 168, 1, 42].join(".");
    const syntheticIp172 = [172, 20, 0, 5].join(".");
    const syntheticIpv6 = ["fc00", "", "1"].join(":");
    const syntheticIpv6UlaCompressed = ["fd00", "", ""].join(":");
    const syntheticIpv6LinkLocal = ["fe80", "", ""].join(":");
    const syntheticLocalPath = ["", "Users", "alice", "private"].join("/");
    const syntheticMail = ["user", "private-domain.test"].join("@");
    fs.writeFileSync(
      path.join(tmp, "leak.txt"),
      [
        syntheticIp192,
        syntheticIp172,
        syntheticIpv6,
        syntheticIpv6UlaCompressed,
        syntheticIpv6LinkLocal,
        `path=${syntheticLocalPath}`,
        syntheticMail,
        "SYNTHETIC_BLOCKED_TERM_XYZ",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(blocklistFile, "# test blocklist\nSYNTHETIC_BLOCKED_TERM_XYZ\n", "utf8");

    const leakResult = runScrubCheck({ root: tmp, useGit: false, blocklist: blocklistFile });
    assert.equal(leakResult.ok, false);
    const rules = new Set(leakResult.findings.map((f) => f.rule));
    assert.ok(rules.has("rfc1918-192"));
    assert.ok(rules.has("rfc1918-172"));
    assert.ok(rules.has("private-ipv6-ula"));
    assert.ok(rules.has("private-ipv6-linklocal"));
    assert.ok(rules.has("local-unix-path"));
    assert.ok(rules.has("email"));
    assert.ok(rules.has("blocklist#1"));
    assert.equal(
      leakResult.findings.filter((f) => f.rule === "private-ipv6-ula").length,
      2,
    );
    assert.equal(
      leakResult.findings.filter((f) => f.rule === "private-ipv6-linklocal").length,
      1,
    );

    const repoResult = runScrubCheck({ root: REPO_ROOT, useGit: true });
    assert.equal(repoResult.ok, true, JSON.stringify(repoResult.findings));
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
    fs.rmSync(blocklistFile, { force: true });
  }
});

test("scrub-check scans PDF metadata and FlateDecode streams without pdftotext", () => {
  const tmp = makeTempDir("ode-pdf-scrub-");
  try {
    const cleanPdf = makeSyntheticPdf("Public Deck", "BT (Open Deck Engine) Tj ET");
    const cleanText = extractPdfTextFallback(cleanPdf);
    assert.match(cleanText, /Public Deck/);
    assert.match(cleanText, /Open Deck Engine/);

    const leakyPdf = makeSyntheticPdf(
      "Draft Deck",
      "BT (Contains SYNTHETIC_PDF_LEAK_999 inside FlateDecode stream) Tj ET",
    );
    fs.writeFileSync(path.join(tmp, "sample.pdf"), leakyPdf);

    const res = runScrubCheck({
      root: tmp,
      useGit: false,
      forceNodePdf: true,
      extraTerms: "SYNTHETIC_PDF_LEAK_999",
    });
    assert.equal(res.ok, false);
    assert.ok(res.findings.some((f) => f.file === "sample.pdf" && f.rule === "blocklist#1"));
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("quickstart-deck uses real v2 engine with 7 slides, live SVG arrows, and built HTML/PDF", () => {
  const demoDir = path.join(REPO_ROOT, "examples", "quickstart-deck");
  const spec = fs.readFileSync(path.join(demoDir, "deck", "spec.yaml"), "utf8");
  const slideIds = spec.match(/^\s*-\s+id:\s+\S+/gm) || [];
  assert.equal(slideIds.length, 7);

  const archHtml = fs.readFileSync(path.join(demoDir, "deck", "slides", "architecture.html"), "utf8");
  assert.match(archHtml, /class="sketch-path"/);
  assert.match(archHtml, /data-flow/);
  assert.match(archHtml, /data-in="1"/);
  assert.match(archHtml, /data-in="3"/);
  assert.match(archHtml, /data-focus="1"/);
  assert.match(archHtml, /class="hl-focus/);

  const distHtmlPath = path.join(demoDir, "dist", "deck.html");
  assert.ok(fs.existsSync(distHtmlPath));
  const outHtml = fs.readFileSync(distHtmlPath, "utf8");
  assert.match(outHtml, /data-brand-mode="editorial-light"/);
  assert.match(outHtml, /cin-bar/);
  assert.match(outHtml, /window\.deck\s*=/);
  assert.doesNotMatch(outHtml, /<link[^>]+href=["']https?:\/\//i);
  assert.doesNotMatch(outHtml, /<script[^>]+src=["']https?:\/\//i);

  const distPdfPath = path.join(demoDir, "dist", "deck.pdf");
  assert.ok(fs.existsSync(distPdfPath));
  const pdfHead = fs.readFileSync(distPdfPath).subarray(0, 8).toString("latin1");
  assert.match(pdfHead, /^%PDF-1\./);
});

test("modality-plan-lint.py accepts neutral owner_role values and rejects unknown roles", () => {
  const tmp = makeTempDir("ode-modlint-");
  const validPath = path.join(tmp, "valid.json");
  const invalidPath = path.join(tmp, "invalid.json");
  const linter = path.join(REPO_ROOT, "scripts", "modality-plan-lint.py");
  try {
    fs.writeFileSync(
      validPath,
      JSON.stringify({
        duration_min: 10,
        slides: [
          { id: "s1", modality: "M6_sculpture", layoutArchetype: "cover_hero", target_white_pct: 90 },
          { id: "s2", modality: "M2a_vector_cast", layoutArchetype: "split_stage", target_white_pct: 84 },
        ],
        visual_requests: [
          { asset_id: "hero_svg", modality: "M2a_vector_cast", owner_role: "visuals", slot_px: [800, 600] },
          { asset_id: "step_anim", modality: "M4_manim_scene", owner_role: "slides", slot_px: [1200, 700] },
          { asset_id: "outline_ref", modality: "M6_sculpture", owner_role: "structure", slot_px: [1200, 700] },
        ],
      }),
      "utf8",
    );
    const okOut = JSON.parse(execFileSync("python3", [linter, validPath], { encoding: "utf8" }));
    assert.equal(okOut.ok, true);
    assert.deepEqual(okOut.violations, []);

    fs.writeFileSync(
      invalidPath,
      JSON.stringify({
        duration_min: 10,
        slides: [{ id: "s1", modality: "M6_sculpture", layoutArchetype: "cover_hero", target_white_pct: 90 }],
        visual_requests: [
          { asset_id: "bad_owner", modality: "M1_photo", owner_role: "unknown_role", slot_px: [800, 600] },
        ],
      }),
      "utf8",
    );
    assert.throws(
      () => execFileSync("python3", [linter, invalidPath], { encoding: "utf8", stdio: "pipe" }),
      (err) => {
        const parsed = JSON.parse(err.stdout);
        assert.equal(parsed.ok, false);
        assert.ok(parsed.violations.some((v) => v.includes("invalid owner_role")));
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("merge_notes.py rejects slide id path traversal", () => {
  const tmp = makeTempDir("ode-merge-traversal-");
  const target = path.join(tmp, "deck-proj");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "traversal-test",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );
    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      'meta:\n  title: "T"\n  subtitle: "S"\n  presenter: "P"\n  org: "O"\nslides:\n  - id: "../escape"\n    kind: concept\n    steps: 1\n',
      "utf8",
    );
    assert.throws(
      () => execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { encoding: "utf8", stdio: "pipe" }),
      (err) => /invalid slide id|unsafe path/i.test(err.stderr || err.message),
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("scaffold-deck.py rejects destination symlink escapes", () => {
  const tmp = makeTempDir("ode-symlink-guard-");
  const outside = path.join(tmp, "outside");
  const target = path.join(tmp, "target-deck");
  try {
    fs.mkdirSync(outside, { recursive: true });
    fs.mkdirSync(target, { recursive: true });
    fs.symlinkSync(outside, path.join(target, "deck"));
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [
            path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
            target,
            "--slug",
            "symlink-test",
            "--no-host-assets",
          ],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => /symlink|escapes/i.test(err.stdout || err.stderr || err.message),
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("verify.py enforces token completeness, step-reveal ordering, density, arrows, credits, CSS scoping, and humanizer rules", () => {
  const tmp = makeTempDir("ode-verify-rules-");
  const target = path.join(tmp, "lint-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "lint-deck",
        "--title",
        "Lint Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      [
        "meta:",
        '  title: "Lint Deck"',
        '  subtitle: "Tests"',
        '  presenter: "Test"',
        '  org: "Test"',
        '  brand_mode: "editorial-light"',
        "slides:",
        "  - id: cover",
        "    kind: cover",
        "    title: Lint Deck",
        "    steps: 1",
        "  - id: broken",
        "    kind: concept",
        '    title: "This Concept Slide Title Has Way Too Many Words For Any Header"',
        "    steps: 2",
      ].join("\n") + "\n",
      "utf8",
    );

    const longBody = Array.from({ length: 190 }, (_, i) => `word${i}`).join(" ");
    fs.writeFileSync(
      path.join(target, "deck", "slides", "broken.html"),
      [
        '<div style="color: red" data-in="3">bad step</div>',
        '<div data-in="2" data-out="2">impossible window</div>',
        '<svg viewBox="0 0 100 40"><path class="sketch-path" data-from="missing-node" marker-end="url(#missing-marker)" d="M 0 20 L 100 20"></path></svg>',
        `<p>${longBody}</p>`,
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "broken.css"),
      ".unscoped-rule { color: var(--c-nonexistent); }\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "broken.yaml"),
      [
        "notes:",
        '  - - "▸ Slide opens."',
        '    - "This layer serves as a crucial bridge for TODO items."',
        '  - - "▸ Step two."',
        '    - "Short line."',
      ].join("\n") + "\n",
      "utf8",
    );

    const tinyPng = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2Z0AAAAASUVORK5CYII=",
      "base64",
    );
    fs.writeFileSync(path.join(target, "deck", "assets", "photos", "sample.png"), tinyPng);
    fs.writeFileSync(
      path.join(target, "deck", "tokens.json"),
      JSON.stringify({
        brand_mode: "editorial-slate",
        font: { display: "Serif", text: "Sans", mono: "Mono", hand: "Hand" },
        stage: { w: 1920, h: 1080, margin_x: 102 },
        size: { l: 55, m: 30, s: 24 },
        color: { paper: "not-a-color" },
      }),
      "utf8",
    );

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[density\].*concept slide title has 12 words/);
        assert.match(out, /FAIL \[density\].*visible words exceeds 180/);
        assert.match(out, /FAIL \[steps\].*invalid data-in='3'/);
        assert.match(out, /FAIL \[steps\].*impossible reveal window/);
        assert.match(out, /FAIL \[arrows\].*missing <marker id='missing-marker'>/);
        assert.match(out, /FAIL \[arrows\].*data-from='missing-node'/);
        assert.match(out, /FAIL \[css\].*must be scoped under #broken/);
        assert.match(out, /FAIL \[css\].*inline style/);
        assert.match(out, /FAIL \[tokens\].*brand_mode mismatch/);
        assert.match(out, /FAIL \[tokens\].*undefined color token --c-nonexistent/);
        assert.match(out, /FAIL \[credits\].*missing entry in CREDITS\.md/);
        assert.match(out, /FAIL \[ai-slop\].*copula-avoidance/);
        assert.match(out, /FAIL \[ai-slop\].*ai-buzzword/);
        assert.match(out, /FAIL \[ai-slop\].*placeholder/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("verify.py catches monotone spoken rhythm and invalid manifest/deck.json schemas", () => {
  const tmp = makeTempDir("ode-verify-rhythm-");
  const target = path.join(tmp, "rhythm-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "rhythm-deck",
        "--title",
        "Rhythm Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      [
        "meta:",
        '  title: "Rhythm Deck"',
        '  subtitle: "Test"',
        '  presenter: "Test"',
        '  org: "Test"',
        '  brand_mode: "editorial-light"',
        "slides:",
        "  - id: cover",
        "    kind: cover",
        "    title: Rhythm Deck",
        "    steps: 4",
      ].join("\n") + "\n",
      "utf8",
    );
    const uniformBullet = "one two three four five six seven eight nine ten";
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "cover.yaml"),
      [
        "notes:",
        `  - - "▸ ${uniformBullet}"`,
        `    - "${uniformBullet}"`,
        `  - - "▸ ${uniformBullet}"`,
        `    - "${uniformBullet}"`,
        `  - - "▸ ${uniformBullet}"`,
        `    - "${uniformBullet}"`,
        `  - - "▸ ${uniformBullet}"`,
        `    - "${uniformBullet}"`,
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "assets", "manifest.json"),
      JSON.stringify({ assets: { bad_ref: { path: "deck/assets/does-not-exist.png" } } }),
      "utf8",
    );
    fs.writeFileSync(path.join(target, "deck.json"), JSON.stringify({ slides: "not-a-list" }), "utf8");

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[rhythm\].*monotone spoken notes/);
        assert.match(out, /FAIL \[schema\].*assets\/manifest\.json asset 'bad_ref' file missing/);
        assert.match(out, /FAIL \[schema\].*deck\.json must be an object with non-empty 'title'/);
        assert.match(out, /FAIL \[schema\].*deck\.json must contain a 'slides' list/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("verify.py catches Step-3 recurring failure modes (duplicate heading, hardcoded fonts, theme-scoped token leak, ledger thead, scripted filler)", () => {
  const tmp = makeTempDir("ode-verify-recurring-");
  const target = path.join(tmp, "rec-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "rec-deck",
        "--title",
        "Rec Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      [
        "meta:",
        '  title: "Rec Deck"',
        '  subtitle: "Test"',
        '  presenter: "Test"',
        '  org: "Test"',
        '  brand_mode: "editorial-light"',
        "slides:",
        "  - id: cover",
        "    kind: cover",
        "    title: Rec Deck",
        "    steps: 1",
        "  - id: closing",
        "    kind: concept",
        '    title: "Ready to Ship"',
        "    steps: 1",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "closing.html"),
      '<h1>Ready to Ship</h1><table class="ledger"><tbody><tr><td>A</td></tr></tbody></table>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "closing.css"),
      [
        '[data-brand-mode="custom-only"] { --c-theme-only: #123456; }',
        '#closing .box { font-family: "IBM Plex Mono", monospace; color: var(--c-theme-only); }',
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "closing.yaml"),
      [
        "notes:",
        '  - - "▸ Closing appears."',
        '    - "This choice makes or breaks the run."',
      ].join("\n") + "\n",
      "utf8",
    );

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[html\].*duplicate slide heading/);
        assert.match(out, /FAIL \[html\].*table\.ledger missing <thead> with <th>/);
        assert.match(out, /FAIL \[tokens\].*hard-coded deck font family/);
        assert.match(out, /FAIL \[tokens\].*theme-scoped color token --c-theme-only used globally/);
        assert.match(out, /FAIL \[ai-slop\].*scripted-filler/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("verify.py and check_slide.py enforce source freshness (>10y unless historical) and FK grade", () => {
  const tmp = makeTempDir("ode-freshness-");
  const target = path.join(tmp, "fresh-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "fresh-deck",
        "--title",
        "Fresh Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "references.bib"),
      [
        "@article{stale2002,",
        "  author = {Pat Doe},",
        "  title = {Old Benchmark},",
        "  journal = {Journal of Systems},",
        "  year = {2002}",
        "}",
        "@article{classic1998,",
        "  author = {Ada Roe},",
        "  title = {Foundational Paper},",
        "  journal = {Journal of Systems},",
        "  year = {1998},",
        "  keywords = {historical}",
        "}",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "cover.yaml"),
      [
        "cite: [stale2002, classic1998]",
        "notes:",
        '  - - "▸ Cover opens."',
        '    - "Comprehensive organizational architectural interoperability methodologies systematically operationalize multidimensional telecommunications infrastructure."',
        '    - "In simple terms for non-technical folks this is fast."',
      ].join("\n") + "\n",
      "utf8",
    );

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[freshness\].*stale2002.*2002/);
        assert.doesNotMatch(out, /FAIL \[freshness\].*classic1998/);
        assert.match(out, /FAIL \[grade\].*FK grade/);
        assert.match(out, /FAIL \[ai-slop\].*patronizing/);
        return true;
      },
    );

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "check_slide.py"), "cover", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[freshness\].*stale2002/);
        assert.match(out, /FAIL \[grade\].*FK grade/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("scripts/verify-qr.py, verify.py, and check_slide.py decode real QR SVGs and reject metadata-only SVGs", () => {
  const tmp = makeTempDir("ode-qr-");
  const target = path.join(tmp, "qr-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "qr-deck",
        "--title",
        "QR Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    const qrDir = path.join(target, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    fs.writeFileSync(
      path.join(qrDir, "join-qr.svg"),
      qrSvgFixture("https://docs.python.org/3/", "https://docs.python.org/3/"),
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="QR"></div>\n',
      "utf8",
    );

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    const okQr = JSON.parse(
      execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
        encoding: "utf8",
      }),
    );
    assert.equal(okQr.ok, true);
    assert.ok(okQr.checked_count >= 1);
    const imgFinding = okQr.findings.find((f) => f.file && f.file.endsWith("join-qr.svg"));
    assert.ok(imgFinding, "expected image decode finding for join-qr.svg");
    assert.equal(imgFinding.payload, "https://docs.python.org/3/");
    assert.notEqual(imgFinding.backend, "svg-attr");
    assert.notEqual(imgFinding.backend, "svg-desc");

    execFileSync(
      "python3",
      [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
      { stdio: "pipe" },
    );
    execFileSync(
      "python3",
      [path.join(target, "tools", "check_slide.py"), "cover", "--skip-browser"],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(qrDir, "join-qr.svg"),
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" data-qr-url="https://docs.python.org/3/"><rect width="100" height="100" fill="#ffffff"/></svg>\n',
      "utf8",
    );
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
          encoding: "utf8",
          stdio: "pipe",
        }),
      (err) => {
        const parsed = JSON.parse(err.stdout);
        assert.equal(parsed.ok, false);
        assert.ok(parsed.fails.some((f) => f.includes("failed to decode")));
        return true;
      },
    );
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[qr\].*failed to decode/);
        return true;
      },
    );
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "check_slide.py"), "cover", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[qr\].*failed to decode/);
        return true;
      },
    );

    fs.writeFileSync(
      path.join(qrDir, "join-qr.svg"),
      qrSvgFixture("http://localhost:8080/bad", "http://localhost:8080/bad"),
      "utf8",
    );
    assert.throws(
      () =>
        execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
          encoding: "utf8",
          stdio: "pipe",
        }),
      (err) => {
        const parsed = JSON.parse(err.stdout);
        assert.equal(parsed.ok, false);
        assert.ok(parsed.fails.some((f) => f.includes("placeholder or local-only")));
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("scripts/fast-edit.mjs stages outputs atomically and preserves dist/deck.{html,pdf} on failure", () => {
  const tmp = makeTempDir("ode-fast-edit-");
  const target = path.join(tmp, "fast-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "fast-deck",
        "--title",
        "Fast Edit Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    const outAll = execFileSync(
      "node",
      [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target, "--skip-browser"],
      { encoding: "utf8" },
    );
    assert.match(outAll, /fast-edit complete/);
    const htmlPath = path.join(target, "dist", "deck.html");
    const pdfPath = path.join(target, "dist", "deck.pdf");
    assert.ok(fs.existsSync(htmlPath));
    fs.writeFileSync(pdfPath, makeSyntheticPdf("Baseline PDF", "BT (Baseline) Tj ET"));

    const outOne = execFileSync(
      "node",
      [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target, "--slide", "cover", "--skip-browser"],
      { encoding: "utf8" },
    );
    assert.match(outOne, /fast-edit complete/);

    const baseHtmlHash = sha256File(htmlPath);
    const basePdfHash = sha256File(pdfPath);

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      ".unscoped-fast-edit-fail { color: inherit; }\n",
      "utf8",
    );
    assert.throws(
      () =>
        execFileSync(
          "node",
          [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target, "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
    );
    assert.equal(sha256File(htmlPath), baseHtmlHash, "dist/deck.html must remain untouched after failed fast-edit");
    assert.equal(sha256File(pdfPath), basePdfHash, "dist/deck.pdf must remain untouched after failed fast-edit");
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("scripts/fast-edit.mjs preserves dist/deck.html and dist/deck.pdf when Chromium font gate fails", (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-fast-edit-browser-");
  const target = path.join(tmp, "fast-browser-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "fast-browser-deck",
        "--title",
        "Fast Browser Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    execFileSync("node", [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target], {
      encoding: "utf8",
      stdio: "pipe",
    });
    const htmlPath = path.join(target, "dist", "deck.html");
    const pdfPath = path.join(target, "dist", "deck.pdf");
    assert.ok(fs.existsSync(htmlPath));
    assert.ok(fs.existsSync(pdfPath));
    const baseHtmlHash = sha256File(htmlPath);
    const basePdfHash = sha256File(pdfPath);

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>Fast Browser Deck</h1><p class="tiny-cap">Too small caption</p></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      "#cover .tiny-cap { font-size: 20px; }\n",
      "utf8",
    );
    assert.throws(
      () =>
        execFileSync("node", [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target], {
          encoding: "utf8",
          stdio: "pipe",
        }),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[font\].*20\.?0?px < 28px/);
        return true;
      },
    );
    assert.equal(sha256File(htmlPath), baseHtmlHash, "dist/deck.html SHA-256 changed after failed fast-edit");
    assert.equal(sha256File(pdfPath), basePdfHash, "dist/deck.pdf SHA-256 changed after failed fast-edit");
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("measure.js flags plain visible <div> positioned beyond slide right/bottom edges", (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-offstage-div-");
  const target = path.join(tmp, "offstage-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "offstage-deck",
        "--title",
        "Offstage Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>Offstage Deck</h1><div class="offstage-note">Offstage plain div caption</div></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      "#cover .offstage-note { position: absolute; left: 1850px; top: 1050px; font-size: 32px; white-space: nowrap; }\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "check_slide.py"), "cover", "--require-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[stage\].*off-stage.*right \+\d+px.*bottom \+\d+px/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("verify.py splits slide CSS selector lists at top-level commas only (:is() passes, unscoped list member fails)", () => {
  const tmp = makeTempDir("ode-css-scope-");
  const target = path.join(tmp, "scope-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "scope-deck",
        "--title",
        "Scope Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      "#cover :is(h1, p), #cover :where(div, span) { color: inherit; }\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });
    execFileSync(
      "python3",
      [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      "#cover :is(h1, p), .unscoped-leak { color: inherit; }\n",
      "utf8",
    );
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[css\].*'\.unscoped-leak' must be scoped under #cover/);
        assert.doesNotMatch(out, /p\)'.*must be scoped/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("publishArtifacts rolls back dist/deck.html byte-for-byte when second publish fails (EBUSY and directory collision)", () => {
  const tmp = makeTempDir("ode-atomic-pair-");
  try {
    const dist = path.join(tmp, "dist");
    const stage = path.join(dist, ".stage");
    fs.mkdirSync(stage, { recursive: true });

    const finalHtml = path.join(dist, "deck.html");
    const finalPdf = path.join(dist, "deck.pdf");
    const stagedHtml = path.join(stage, "deck.html");
    const stagedPdf = path.join(stage, "deck.pdf");

    fs.writeFileSync(finalHtml, "<html>baseline-v1</html>\n", "utf8");
    fs.writeFileSync(finalPdf, makeSyntheticPdf("Baseline v1", "BT (v1) Tj ET"));
    const baseHtmlHash = sha256File(finalHtml);
    const basePdfHash = sha256File(finalPdf);

    fs.writeFileSync(stagedHtml, "<html>staged-v2</html>\n", "utf8");
    fs.writeFileSync(stagedPdf, makeSyntheticPdf("Staged v2", "BT (v2) Tj ET"));

    let renameCalls = 0;
    const ebusyFs = {
      lstatSync: fs.lstatSync,
      mkdirSync: fs.mkdirSync,
      mkdtempSync: fs.mkdtempSync,
      copyFileSync: fs.copyFileSync,
      unlinkSync: fs.unlinkSync,
      rmSync: fs.rmSync,
      renameSync(src, dest) {
        renameCalls += 1;
        if (dest === finalPdf && src === stagedPdf) {
          const err = new Error(`EBUSY: resource busy or locked, rename '${src}' -> '${dest}'`);
          err.code = "EBUSY";
          throw err;
        }
        return fs.renameSync(src, dest);
      },
    };

    assert.throws(
      () =>
        publishArtifacts(
          [
            { src: stagedHtml, dest: finalHtml },
            { src: stagedPdf, dest: finalPdf },
          ],
          { backupDir: path.join(stage, "backup-ebusy"), fsOps: ebusyFs },
        ),
      (err) => err.code === "EBUSY" && /rolled back 1 file/i.test(err.message),
    );
    assert.ok(renameCalls >= 3, "expected first rename, failing second rename, and rollback rename");
    assert.equal(sha256File(finalHtml), baseHtmlHash, "dist/deck.html must be rolled back byte-for-byte after EBUSY");
    assert.equal(sha256File(finalPdf), basePdfHash, "dist/deck.pdf must remain byte-for-byte unchanged after EBUSY");

    fs.writeFileSync(stagedHtml, "<html>staged-v3</html>\n", "utf8");
    fs.writeFileSync(stagedPdf, makeSyntheticPdf("Staged v3", "BT (v3) Tj ET"));
    const toctouFs = {
      ...ebusyFs,
      renameSync(src, dest) {
        if (dest === finalPdf && src === stagedPdf) {
          fs.rmSync(finalPdf, { force: true });
          fs.mkdirSync(finalPdf);
        }
        return fs.renameSync(src, dest);
      },
    };
    assert.throws(
      () =>
        publishArtifacts(
          [
            { src: stagedHtml, dest: finalHtml },
            { src: stagedPdf, dest: finalPdf },
          ],
          { backupDir: path.join(stage, "backup-toctou"), fsOps: toctouFs },
        ),
      (err) => /EISDIR|rolled back 1 file/i.test(err.message),
    );
    assert.equal(sha256File(finalHtml), baseHtmlHash, "dist/deck.html must roll back on real OS EISDIR");
    assert.ok(fs.lstatSync(finalPdf).isDirectory());

    fs.writeFileSync(stagedHtml, "<html>staged-v4</html>\n", "utf8");
    fs.writeFileSync(stagedPdf, makeSyntheticPdf("Staged v4", "BT (v4) Tj ET"));
    assert.throws(
      () =>
        publishArtifacts(
          [
            { src: stagedHtml, dest: finalHtml },
            { src: stagedPdf, dest: finalPdf },
          ],
          { backupDir: path.join(stage, "backup-dir") },
        ),
      (err) => err.code === "EISDIR",
    );
    assert.equal(sha256File(finalHtml), baseHtmlHash, "preflight directory collision must not touch dist/deck.html");

    const freshDist = path.join(tmp, "fresh-dist");
    const freshStage = path.join(freshDist, ".stage");
    fs.mkdirSync(freshStage, { recursive: true });
    const newHtml = path.join(freshDist, "deck.html");
    const newPdf = path.join(freshDist, "deck.pdf");
    const newStagedHtml = path.join(freshStage, "deck.html");
    const newStagedPdf = path.join(freshStage, "deck.pdf");
    fs.writeFileSync(newStagedHtml, "<html>new</html>\n", "utf8");
    fs.writeFileSync(newStagedPdf, makeSyntheticPdf("New", "BT (new) Tj ET"));
    assert.throws(
      () =>
        publishArtifacts(
          [
            { src: newStagedHtml, dest: newHtml },
            { src: newStagedPdf, dest: newPdf },
          ],
          {
            backupDir: path.join(freshStage, "backup-new"),
            fsOps: {
              ...ebusyFs,
              renameSync(src, dest) {
                if (dest === newPdf && src === newStagedPdf) {
                  const err = new Error("EBUSY: busy");
                  err.code = "EBUSY";
                  throw err;
                }
                return fs.renameSync(src, dest);
              },
            },
          },
        ),
      (err) => err.code === "EBUSY",
    );
    assert.equal(fs.existsSync(newHtml), false, "newly created deck.html must be removed when deck.pdf fails");
    assert.equal(fs.existsSync(newPdf), false);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("scripts/fast-edit.mjs preserves dist/deck.html when dist/deck.pdf is a directory collision", (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-fast-edit-dir-");
  const target = path.join(tmp, "dir-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "dir-deck",
        "--title",
        "Dir Collision Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    execFileSync("node", [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target], {
      encoding: "utf8",
      stdio: "pipe",
    });
    const htmlPath = path.join(target, "dist", "deck.html");
    const pdfPath = path.join(target, "dist", "deck.pdf");
    const baseHtmlHash = sha256File(htmlPath);

    fs.rmSync(pdfPath, { force: true });
    fs.mkdirSync(pdfPath);
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>Updated Title Never Published</h1></div>\n',
      "utf8",
    );

    assert.throws(
      () =>
        execFileSync("node", [path.join(REPO_ROOT, "scripts", "fast-edit.mjs"), target], {
          encoding: "utf8",
          stdio: "pipe",
        }),
      (err) => /EISDIR|directory/i.test(String(err.stdout || "") + String(err.stderr || "")),
    );
    assert.equal(sha256File(htmlPath), baseHtmlHash, "dist/deck.html must remain byte-for-byte unchanged on PDF EISDIR");
    assert.ok(fs.lstatSync(pdfPath).isDirectory());
    const leftoverStage = fs.readdirSync(path.join(target, "dist")).filter((n) => n.startsWith(".fast-edit-"));
    assert.deepEqual(leftoverStage, []);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("QR verification rejects hidden/styled blank QR SVGs using real SVG renderer", () => {
  const tmp = makeTempDir("ode-qr-hidden-");
  const target = path.join(tmp, "qr-hidden-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "qr-hidden-deck",
        "--title",
        "QR Hidden Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    const qrDir = path.join(target, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    const qrFile = path.join(qrDir, "join-qr.svg");
    const validSvg = qrSvgFixture("https://docs.python.org/3/", "https://docs.python.org/3/");
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="QR"></div>\n',
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    const blankVariants = [
      ["display-none", validSvg.replace("<path ", '<path display="none" ')],
      ["visibility-hidden", validSvg.replace("<path ", '<path visibility="hidden" ')],
      ["opacity-zero", validSvg.replace("<path ", '<path opacity="0" ')],
      ["inline-style-display-none", validSvg.replace("<path ", '<path style="display:none" ')],
      ["css-stylesheet-hidden", validSvg.replace("<rect ", "<style>path{display:none}</style><rect ")],
    ];

    fs.writeFileSync(qrFile, validSvg, "utf8");
    const okRes = JSON.parse(
      execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
        encoding: "utf8",
      }),
    );
    assert.equal(okRes.ok, true, "valid QR SVG should pass");
    const finding = okRes.findings.find((f) => f.file && f.file.endsWith("join-qr.svg"));
    assert.ok(finding && /(?:rsvg-convert|resvg|cairosvg|chromium|magick|convert)/.test(finding.backend), `expected standard SVG renderer, got ${finding && finding.backend}`);

    for (const [label, svgBody] of blankVariants) {
      fs.writeFileSync(qrFile, svgBody, "utf8");
      assert.throws(
        () =>
          execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
            encoding: "utf8",
            stdio: "pipe",
          }),
        (err) => {
          const parsed = JSON.parse(err.stdout);
          assert.equal(parsed.ok, false, `${label} must fail verify-qr.py`);
          assert.ok(parsed.fails.length >= 1);
          return true;
        },
      );
      assert.throws(
        () =>
          execFileSync(
            "python3",
            [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
            { encoding: "utf8", stdio: "pipe" },
          ),
        (err) => {
          const out = String(err.stdout || "") + String(err.stderr || "");
          assert.match(out, /FAIL \[qr\]/, `${label} must fail verify.py`);
          return true;
        },
      );
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("QR verification fails closed with install hint when standard renderer/decoder is missing unless --skip-qr is passed", () => {
  const tmp = makeTempDir("ode-qr-fail-closed-");
  const target = path.join(tmp, "qr-missing-tools-deck");
  const pythonBin = execFileSync("which", ["python3"], { encoding: "utf8" }).trim();
  try {
    execFileSync(
      pythonBin,
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "qr-missing-tools-deck",
        "--title",
        "QR Missing Tools Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    const qrDir = path.join(target, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    fs.writeFileSync(
      path.join(qrDir, "join-qr.svg"),
      qrSvgFixture("https://docs.python.org/3/", "https://docs.python.org/3/"),
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="QR"></div>\n',
      "utf8",
    );
    execFileSync(pythonBin, [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync(pythonBin, [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    const maskedEnv = {
      ...process.env,
      PATH: path.join(tmp, "empty-bin"),
      CHROME_PATH: "",
      CHROMIUM_PATH: "",
      PLAYWRIGHT_BROWSERS_PATH: "",
      DECK_QR_DECODER_CMD: "",
    };

    assert.throws(
      () =>
        execFileSync(pythonBin, [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
          encoding: "utf8",
          stdio: "pipe",
          env: maskedEnv,
        }),
      (err) => {
        const parsed = JSON.parse(err.stdout);
        assert.equal(parsed.ok, false);
        assert.ok(parsed.fails.some((f) => /could not be decoded.*install/i.test(f)), JSON.stringify(parsed.fails));
        return true;
      },
    );

    assert.throws(
      () =>
        execFileSync(
          pythonBin,
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe", env: maskedEnv },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[qr\].*could not be decoded.*install/i);
        return true;
      },
    );

    const skippedOut = execFileSync(
      pythonBin,
      [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser", "--skip-qr"],
      { encoding: "utf8", stdio: "pipe", env: maskedEnv },
    );
    assert.match(skippedOut, /WARN \[qr\].*skipped QR verification/);

    const tinyPng = Buffer.from(
      "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+X2Z0AAAAASUVORK5CYII=",
      "base64",
    );
    fs.rmSync(path.join(qrDir, "join-qr.svg"), { force: true });
    fs.writeFileSync(path.join(qrDir, "join-qr.png"), tinyPng);
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><img class="qr-code" src="assets/qr/join-qr.png" data-qr-url="https://docs.python.org/3/" alt="QR"></div>\n',
      "utf8",
    );
    execFileSync(pythonBin, [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          pythonBin,
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe", env: maskedEnv },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[qr\].*could not be decoded.*install/i);
        return true;
      },
    );

    const skippedPngOut = execFileSync(
      pythonBin,
      [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser", "--skip-qr"],
      { encoding: "utf8", stdio: "pipe", env: maskedEnv },
    );
    assert.match(skippedPngOut, /WARN \[qr\].*skipped QR verification/);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("QR verification checks every reused occurrence URL while caching image decoding", () => {
  const tmp = makeTempDir("ode-qr-reuse-");
  const target = path.join(tmp, "qr-reuse-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "qr-reuse-deck",
        "--title",
        "QR Reuse Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    const qrDir = path.join(target, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    fs.writeFileSync(
      path.join(qrDir, "join-qr.svg"),
      qrSvgFixture("https://docs.python.org/3/"),
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        '  <img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="Python QR">',
        '  <img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://nodejs.org/en" alt="Node QR">',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );

    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
          encoding: "utf8",
          stdio: "pipe",
        }),
      (err) => {
        const parsed = JSON.parse(err.stdout);
        assert.equal(parsed.ok, false);
        assert.ok(
          parsed.fails.some((f) => f.includes("https://nodejs.org/en") && f.includes("https://docs.python.org/3/")),
          JSON.stringify(parsed.fails),
        );
        return true;
      },
    );
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[qr\].*https:\/\/nodejs\.org\/en/);
        return true;
      },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        '  <a href="https://docs.python.org/3/"><img src="assets/qr/join-qr.svg" alt="Python QR"></a>',
        '  <a href="https://nodejs.org/en"><img src="assets/qr/join-qr.svg" alt="Node QR"></a>',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });
    assert.throws(
      () =>
        execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
          encoding: "utf8",
          stdio: "pipe",
        }),
      (err) => {
        const parsed = JSON.parse(err.stdout);
        assert.equal(parsed.ok, false);
        assert.ok(parsed.fails.some((f) => f.includes("https://nodejs.org/en")));
        return true;
      },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        '  <img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="Python QR 1">',
        '  <img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="Python QR 2">',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "deck", "build.py")], { stdio: "pipe" });
    const okReuse = JSON.parse(
      execFileSync("python3", [path.join(REPO_ROOT, "scripts", "verify-qr.py"), target, "--json"], {
        encoding: "utf8",
      }),
    );
    assert.equal(okReuse.ok, true);
    assert.equal(okReuse.findings.length, 2);
    assert.equal(okReuse.findings[0].cached_decode, false);
    assert.equal(okReuse.findings[1].cached_decode, true);
    execFileSync(
      "python3",
      [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
      { stdio: "pipe" },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("measure.js flags unclipped text overflowing past 1920px while allowing clipped containers inside stage", (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-text-range-overflow-");
  const target = path.join(tmp, "text-range-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "text-range-deck",
        "--title",
        "Text Range Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.appendFileSync(
      path.join(target, "deck", "deck.css"),
      "\n.figure, .stage-body { position: absolute; inset: 0; overflow: hidden; }\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>Text Range Deck</h1><div class="narrow-note">This fixed-width non-wrapping note keeps its box inside 1902px while its rendered text glyphs overflow well past the 1920px stage edge</div></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      "#cover .narrow-note { position: absolute; left: 1662px; top: 320px; width: 240px; font-size: 32px; white-space: nowrap; }\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "check_slide.py"), "cover", "--require-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[stage\].*off-stage \(right \+\d+px\).*narrow-note/);
        return true;
      },
    );
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--require-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[stage\].*off-stage \(right \+\d+px\).*narrow-note/);
        return true;
      },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        "  <h1>Text Range Deck</h1>",
        '  <div class="clipped-badge">This ellipsized badge stays cleanly clipped inside 1902px even though its unwrapped string is much longer</div>',
        '  <div class="clip-mask"><span class="clip-inner">This inner span stays cleanly clipped by its overflow hidden wrapper inside 1902px</span></div>',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      [
        "#cover .clipped-badge { position: absolute; left: 1662px; top: 320px; width: 240px; font-size: 32px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }",
        "#cover .clip-mask { position: absolute; left: 1662px; top: 400px; width: 240px; overflow: hidden; }",
        "#cover .clip-inner { font-size: 32px; white-space: nowrap; }",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });
    execFileSync(
      "python3",
      [path.join(target, "tools", "check_slide.py"), "cover", "--require-browser"],
      { stdio: "pipe" },
    );
    execFileSync(
      "python3",
      [path.join(target, "tools", "verify.py"), "--no-build", "--require-browser"],
      { stdio: "pipe" },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("measure.js derives zoomed overflow clipping bounds in stage coordinates", (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-zoomed-clip-");
  const target = path.join(tmp, "zoomed-clip-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "zoomed-clip-deck",
        "--title",
        "Zoomed Clip Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        "  <h1>Zoomed Clip Deck</h1>",
        '  <div class="zoomed-clip"><span class="zoomed-label">This unwrapped label is clipped by its zoomed overflow container inside 1900px</span></div>',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      [
        "#cover .zoomed-clip { position: absolute; left: 2075px; top: 450px; width: 300px; overflow: hidden; zoom: 0.8; }",
        "#cover .zoomed-label { font-size: 40px; white-space: nowrap; }",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });

    const slideOut = execFileSync(
      "python3",
      [path.join(target, "tools", "check_slide.py"), "cover", "--require-browser"],
      { encoding: "utf8", stdio: "pipe" },
    );
    assert.match(slideOut, /0 warning\(s\)/);
    const verifyOut = execFileSync(
      "python3",
      [path.join(target, "tools", "verify.py"), "--no-build", "--require-browser"],
      { encoding: "utf8", stdio: "pipe" },
    );
    assert.match(verifyOut, /0 warning\(s\)/);

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      [
        "#cover .zoomed-clip { position: absolute; left: 2150px; top: 450px; width: 300px; overflow: hidden; zoom: 0.8; }",
        "#cover .zoomed-label { font-size: 40px; white-space: nowrap; }",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });

    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "check_slide.py"), "cover", "--require-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[stage\].*off-stage \(right \+\d+px\)/);
        return true;
      },
    );
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--require-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[stage\].*off-stage \(right \+\d+px\)/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("verify.py validates data-focus step ranges while accepting multi-step and dim-only targets", () => {
  const tmp = makeTempDir("ode-focus-verify-");
  const target = path.join(tmp, "focus-verify-deck");
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "focus-verify-deck",
        "--title",
        "Focus Verify Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );
    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      [
        "meta:",
        '  title: "Focus Verify Deck"',
        '  subtitle: "Test"',
        '  presenter: "Test"',
        '  org: "Test"',
        '  brand_mode: "editorial-light"',
        "slides:",
        "  - id: cover",
        "    kind: cover",
        "    title: Focus Verify Deck",
        "    steps: 3",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        "  <h1>Focus Verify Deck</h1>",
        '  <div data-focus="1, 2">One</div>',
        '  <div data-focus="">Background</div>',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "cover.yaml"),
      [
        "notes:",
        '  - - "▸ Step one enters."',
        '    - "Short line."',
        '  - - "▸ Step two enters."',
        '    - "Medium spoken sentence for step two."',
        '  - - "▸ Step three closes cleanly."',
        '    - "All items return to full contrast now."',
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });
    execFileSync("python3", [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"], { stdio: "pipe" });

    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>Focus Verify Deck</h1><div data-focus="9">Out of range</div></div>\n',
      "utf8",
    );
    execFileSync("python3", [path.join(target, "deck", "build.py"), "--strict"], { stdio: "pipe" });
    assert.throws(
      () =>
        execFileSync(
          "python3",
          [path.join(target, "tools", "verify.py"), "--no-build", "--skip-browser"],
          { encoding: "utf8", stdio: "pipe" },
        ),
      (err) => {
        const out = String(err.stdout || "") + String(err.stderr || "");
        assert.match(out, /FAIL \[steps\].*invalid data-focus='9' for steps=3/);
        return true;
      },
    );
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("runtime toggles data-focus classes, clears non-focus steps, prints legibly, and initializes path[data-flow] without duplicates", async (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-focus-runtime-");
  const target = path.join(tmp, "focus-runtime-deck");
  const dp = _require(path.join(REPO_ROOT, "engine", "tools", "deckpage.js"));
  let browser = null;
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "focus-runtime-deck",
        "--title",
        "Focus Runtime Deck",
        "--brand-mode",
        "editorial-slate",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );
    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      [
        "meta:",
        '  title: "Focus Runtime Deck"',
        '  subtitle: "Runtime"',
        '  presenter: "Test"',
        '  org: "Test"',
        '  brand_mode: "editorial-slate"',
        "slides:",
        "  - id: cover",
        "    kind: cover",
        "    title: Focus Runtime Deck",
        "    steps: 4",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="focus-demo">',
        '  <div id="card-a" class="card-soft" data-focus="1">Alpha <mark id="hl-inline" class="hl-focus">key</mark></div>',
        '  <div id="card-b" class="card-soft" data-focus="2, 3">Beta</div>',
        '  <div id="card-c" class="card-soft" data-focus="3">Gamma</div>',
        '  <div id="card-bg" class="card-soft" data-focus="">Context</div>',
        '  <svg id="flow-svg" viewBox="0 0 240 60" aria-hidden="true">',
        '    <path id="wire-flow" class="sketch-path" data-flow d="M 10 15 L 220 15" marker-end="url(#arrow-blue)"></path>',
        '    <path id="wire-legacy" class="sketch-path" data-flow-wire d="M 10 30 L 220 30" marker-end="url(#arrow-teal)"></path>',
        '    <path id="wire-both" class="sketch-path" data-flow data-flow-wire d="M 10 45 L 220 45" marker-end="url(#arrow-ink)"></path>',
        "  </svg>",
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      [
        "#cover .focus-demo { display: grid; gap: 16px; padding: 64px 102px; font-size: 30px; }",
        "#cover #flow-svg { width: 240px; height: 60px; display: block; }",
        "#cover #flow-svg path { fill: none; stroke: var(--c-focus); stroke-width: 3; }",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "cover.yaml"),
      [
        "notes:",
        '  - - "▸ Alpha focuses."',
        '    - "Step one."',
        '  - - "▸ Beta focuses."',
        '    - "Step two shows one spotlight."',
        '  - - "▸ Beta and Gamma focus together."',
        '    - "Step three pairs two items."',
        '  - - "▸ All cards return to full contrast."',
        '    - "Step four clears focus."',
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync(
      "python3",
      [
        path.join(target, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(target, "dist"),
        "--strict",
      ],
      { stdio: "pipe" },
    );

    const launched = await dp.launch();
    browser = launched.browser;
    const page = await launched.context.newPage();
    await page.goto(dp.fileUrl(path.join(target, "dist", "deck.html")), { waitUntil: "load" });
    await page.waitForFunction(() => window.deck && typeof window.deck.go === "function");

    const readFocus = () =>
      page.evaluate(() =>
        ["card-a", "card-b", "card-c", "card-bg"].map((id) => {
          const el = document.getElementById(id);
          return {
            id,
            focused: el.classList.contains("is-focused"),
            dimmed: el.classList.contains("is-dimmed"),
          };
        }),
      );

    await page.evaluate(() => window.deck.go(1, 1));
    assert.deepEqual(await readFocus(), [
      { id: "card-a", focused: true, dimmed: false },
      { id: "card-b", focused: false, dimmed: true },
      { id: "card-c", focused: false, dimmed: true },
      { id: "card-bg", focused: false, dimmed: true },
    ]);

    await page.evaluate(() => window.deck.go(1, 2));
    assert.deepEqual(await readFocus(), [
      { id: "card-a", focused: false, dimmed: true },
      { id: "card-b", focused: true, dimmed: false },
      { id: "card-c", focused: false, dimmed: true },
      { id: "card-bg", focused: false, dimmed: true },
    ]);

    await page.evaluate(() => window.deck.go(1, 3));
    assert.deepEqual(await readFocus(), [
      { id: "card-a", focused: false, dimmed: true },
      { id: "card-b", focused: true, dimmed: false },
      { id: "card-c", focused: true, dimmed: false },
      { id: "card-bg", focused: false, dimmed: true },
    ]);

    await page.evaluate(() => window.deck.go(1, 4));
    assert.deepEqual(await readFocus(), [
      { id: "card-a", focused: false, dimmed: false },
      { id: "card-b", focused: false, dimmed: false },
      { id: "card-c", focused: false, dimmed: false },
      { id: "card-bg", focused: false, dimmed: false },
    ]);

    const pulses = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#flow-svg path.flow-pulse")).map((el) => ({
        pathLength: el.getAttribute("pathLength"),
        hasFlow: el.hasAttribute("data-flow"),
        hasFlowWire: el.hasAttribute("data-flow-wire"),
        hasId: el.hasAttribute("id"),
        hasMarkerEnd: el.hasAttribute("marker-end"),
        hasDraw: el.classList.contains("draw"),
      })),
    );
    assert.equal(pulses.length, 3, "must create exactly one .flow-pulse twin per wire without duplicating data-flow + data-flow-wire");
    for (const p of pulses) {
      assert.equal(p.pathLength, "600");
      assert.equal(p.hasFlow, false);
      assert.equal(p.hasFlowWire, false);
      assert.equal(p.hasId, false);
      assert.equal(p.hasMarkerEnd, false);
      assert.equal(p.hasDraw, false);
    }

    await page.evaluate(() => window.deck.go(1, 1));
    await page.emulateMedia({ media: "print" });
    const printState = await page.evaluate(() => ({
      dimmedOpacity: getComputedStyle(document.getElementById("card-b")).opacity,
      hlBg: getComputedStyle(document.getElementById("hl-inline")).backgroundColor,
    }));
    assert.equal(printState.dimmedOpacity, "1", "@media print must restore dimmed items to full legibility");
    assert.notEqual(printState.hlBg, "rgba(0, 0, 0, 0)", "@media print must preserve intentional .hl-focus background");
  } finally {
    if (browser) await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("quickstart-deck passes browser verify, arrows.js, and both --final-only and --all-steps PDF export", (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const tmp = makeTempDir("ode-qs-e2e-");
  const demoDir = path.join(REPO_ROOT, "examples", "quickstart-deck");
  const demoBuildDir = path.join(demoDir, "build");
  const hadBuildDir = fs.existsSync(demoBuildDir);
  const binPath = path.join(REPO_ROOT, "bin", "aa-de.mjs");
  try {
    const verifyOut = execFileSync(
      process.execPath,
      [binPath, "verify", demoDir, "--require-browser"],
      { encoding: "utf8", stdio: "pipe" },
    );
    assert.match(verifyOut, /verify: ALL CHECKS PASSED, 0 warning\(s\)/);

    const arrowsOut = execFileSync(
      process.execPath,
      [
        path.join(demoDir, "tools", "arrows.js"),
        "--deck",
        path.join(demoDir, "dist", "deck.html"),
        "--out",
        path.join(tmp, "arrows"),
      ],
      { encoding: "utf8", stdio: "pipe" },
    );
    const arrowsJson = JSON.parse(arrowsOut.trim());
    assert.equal(arrowsJson.ok, true);
    assert.equal(arrowsJson.violations, 0);
    assert.ok(arrowsJson.arrow_steps >= 4);

    const finalPdf = path.join(tmp, "final.pdf");
    const finalOut = execFileSync(
      process.execPath,
      [binPath, "export", demoDir, "--final-only", finalPdf],
      { encoding: "utf8", stdio: "pipe" },
    );
    assert.match(finalOut, /7 pages/);
    assert.match(fs.readFileSync(finalPdf).subarray(0, 8).toString("latin1"), /^%PDF-1\./);

    const allStepsPdf = path.join(tmp, "all-steps.pdf");
    const allStepsOut = execFileSync(
      process.execPath,
      [binPath, "export", demoDir, "--all-steps", allStepsPdf],
      { encoding: "utf8", stdio: "pipe" },
    );
    assert.match(allStepsOut, /14 pages/);
    assert.match(fs.readFileSync(allStepsPdf).subarray(0, 8).toString("latin1"), /^%PDF-1\./);
  } finally {
    if (!hadBuildDir) fs.rmSync(demoBuildDir, { recursive: true, force: true });
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("flow-pulse renders visibly independent of source selector and produces clear pixel contrast on quickstart connectors", async (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const { PNG } = _require("pngjs");
  const dp = _require(path.join(REPO_ROOT, "engine", "tools", "deckpage.js"));
  const tmp = makeTempDir("ode-flow-visible-");
  const target = path.join(tmp, "flow-selector-deck");
  let browser = null;
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "flow-selector-deck",
        "--title",
        "Flow Selector Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        "  <h1>Flow Selector Deck</h1>",
        '  <svg id="attr-only-svg" viewBox="0 0 240 48" aria-hidden="true">',
        '    <path id="attr-wire" data-flow d="M 10 24 L 220 24" marker-end="url(#arrow-blue)"></path>',
        "  </svg>",
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      [
        "#cover #attr-only-svg { width: 240px; height: 48px; display: block; }",
        "#cover #attr-only-svg path[data-flow] { fill: none; stroke: var(--c-focus); stroke-width: 3px; }",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync(
      "python3",
      [
        path.join(target, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(target, "dist"),
        "--strict",
      ],
      { stdio: "pipe" },
    );

    const launched = await dp.launch();
    browser = launched.browser;

    const p1 = await launched.context.newPage();
    await p1.goto(dp.fileUrl(path.join(target, "dist", "deck.html")), { waitUntil: "load" });
    await p1.waitForFunction(() => window.deck && typeof window.deck.go === "function");
    const attrWireResult = await p1.evaluate(() => {
      const src = document.getElementById("attr-wire");
      const twins = Array.from(document.querySelectorAll("#attr-only-svg path.flow-pulse"));
      const srcCs = getComputedStyle(src);
      const twinCs = twins[0] ? getComputedStyle(twins[0]) : null;
      return {
        twinCount: twins.length,
        srcStroke: srcCs.stroke,
        twinStroke: twinCs ? twinCs.stroke : null,
        twinWidth: twinCs ? parseFloat(twinCs.strokeWidth) : 0,
      };
    });
    assert.equal(attrWireResult.twinCount, 1);
    assert.notEqual(attrWireResult.srcStroke, "none");
    assert.notEqual(attrWireResult.twinStroke, "none", "twin must retain a visible stroke when source is styled only via path[data-flow]");
    assert.notEqual(attrWireResult.twinStroke, attrWireResult.srcStroke, "twin stroke must contrast with source wire color");
    assert.ok(attrWireResult.twinWidth >= 5, `expected twin stroke-width >= 5px, got ${attrWireResult.twinWidth}`);
    await p1.close();

    const p2 = await launched.context.newPage();
    await p2.goto(dp.fileUrl(path.join(REPO_ROOT, "examples", "quickstart-deck", "dist", "deck.html")), { waitUntil: "load" });
    await p2.waitForFunction(() => window.deck && typeof window.deck.go === "function");
    await p2.evaluate(() => window.deck.go("architecture", 3));
    await p2.evaluate(() => {
      document.querySelectorAll("#architecture path.flow-pulse").forEach((el) => {
        el.style.setProperty("animation", "none", "important");
        el.style.setProperty("stroke-dashoffset", "300", "important");
      });
    });
    const svgLoc = p2.locator("#architecture .arch-arrow svg").first();
    const withPulse = PNG.sync.read(await svgLoc.screenshot({ type: "png" }));
    await p2.evaluate(() => {
      document.querySelectorAll("#architecture path.flow-pulse").forEach((el) => {
        el.style.display = "none";
      });
    });
    const withoutPulse = PNG.sync.read(await svgLoc.screenshot({ type: "png" }));
    let changedPx = 0;
    for (let i = 0; i < withPulse.data.length; i += 4) {
      if (
        Math.abs(withPulse.data[i] - withoutPulse.data[i]) > 15 ||
        Math.abs(withPulse.data[i + 1] - withoutPulse.data[i + 1]) > 15 ||
        Math.abs(withPulse.data[i + 2] - withoutPulse.data[i + 2]) > 15
      ) {
        changedPx += 1;
      }
    }
    assert.ok(changedPx >= 150, `expected visibly distinct flow-pulse overlay (>= 150 changed pixels), got ${changedPx}`);
    await p2.close();
  } finally {
    if (browser) await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("hidden data-focus targets and targets inside hidden ancestors never dim visible peers", async (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const dp = _require(path.join(REPO_ROOT, "engine", "tools", "deckpage.js"));
  const tmp = makeTempDir("ode-focus-hidden-");
  const target = path.join(tmp, "focus-hidden-deck");
  let browser = null;
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "focus-hidden-deck",
        "--title",
        "Focus Hidden Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );
    fs.writeFileSync(
      path.join(target, "deck", "spec.yaml"),
      [
        "meta:",
        '  title: "Focus Hidden Deck"',
        '  subtitle: "Test"',
        '  presenter: "Test"',
        '  org: "Test"',
        '  brand_mode: "editorial-light"',
        "slides:",
        "  - id: cover",
        "    kind: cover",
        "    title: Focus Hidden Deck",
        "    steps: 3",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="vis-demo">',
        '  <div id="vis-peer" class="card-soft" data-in="1" data-focus="1">Visible peer</div>',
        '  <div id="direct-hidden" class="card-soft" data-in="3" data-focus="2 3">Direct hidden</div>',
        '  <div id="hidden-parent" data-in="3"><div id="nested-hidden" class="card-soft" data-focus="2">Nested hidden</div></div>',
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      "#cover .vis-demo { display: grid; gap: 16px; padding: 64px 102px; font-size: 30px; }\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "notes_parts", "cover.yaml"),
      [
        "notes:",
        '  - - "▸ Peer opens."',
        '    - "Step one."',
        '  - - "▸ Hidden targets stay off."',
        '    - "Peer stays undimmed on step two."',
        '  - - "▸ Direct target enters."',
        '    - "Step three spotlights the newly revealed card."',
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync(
      "python3",
      [
        path.join(target, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(target, "dist"),
        "--strict",
      ],
      { stdio: "pipe" },
    );

    const launched = await dp.launch();
    browser = launched.browser;
    const page = await launched.context.newPage();
    await page.goto(dp.fileUrl(path.join(target, "dist", "deck.html")), { waitUntil: "load" });
    await page.waitForFunction(() => window.deck && typeof window.deck.go === "function");

    const snapshot = () =>
      page.evaluate(() =>
        ["vis-peer", "direct-hidden", "nested-hidden"].map((id) => {
          const el = document.getElementById(id);
          return {
            id,
            focused: el.classList.contains("is-focused"),
            dimmed: el.classList.contains("is-dimmed"),
            opacity: getComputedStyle(el).opacity,
          };
        }),
      );

    await page.evaluate(() => window.deck.go(1, 2));
    assert.deepEqual(await snapshot(), [
      { id: "vis-peer", focused: false, dimmed: false, opacity: "1" },
      { id: "direct-hidden", focused: false, dimmed: false, opacity: "0" },
      { id: "nested-hidden", focused: false, dimmed: false, opacity: "1" },
    ]);

    await page.evaluate(() => window.deck.go(1, 3));
    const step3 = await snapshot();
    assert.equal(step3[0].focused, false);
    assert.equal(step3[0].dimmed, true);
    assert.equal(step3[1].focused, true);
    assert.equal(step3[1].dimmed, false);
    assert.equal(step3[2].focused, false);
    assert.equal(step3[2].dimmed, true);
  } finally {
    if (browser) await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("html.is-export screen mode keeps readable contrast across all brand modes and @media print preserves shared .hl-focus.is-focused", async (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const dp = _require(path.join(REPO_ROOT, "engine", "tools", "deckpage.js"));
  const tmp = makeTempDir("ode-export-contrast-");
  let browser = null;
  try {
    const launched = await dp.launch();
    browser = launched.browser;

    for (const mode of ["editorial-light", "editorial-slate", "editorial-ink"]) {
      const target = path.join(tmp, `deck-${mode}`);
      execFileSync(
        "python3",
        [
          path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
          target,
          "--slug",
          `deck-${mode}`,
          "--title",
          `Deck ${mode}`,
          "--brand-mode",
          mode,
          "--no-host-assets",
        ],
        { stdio: "pipe" },
      );
      fs.writeFileSync(
        path.join(target, "deck", "spec.yaml"),
        [
          "meta:",
          `  title: "Deck ${mode}"`,
          '  subtitle: "Test"',
          '  presenter: "Test"',
          '  org: "Test"',
          `  brand_mode: "${mode}"`,
          "slides:",
          "  - id: cover",
          "    kind: cover",
          `    title: "Deck ${mode}"`,
          "    steps: 2",
        ].join("\n") + "\n",
        "utf8",
      );
      fs.writeFileSync(
        path.join(target, "deck", "slides", "cover.html"),
        [
          '<div class="mode-demo">',
          '  <div id="focused-plain" class="card-soft" data-focus="1">Focused plain</div>',
          '  <div id="dimmed-peer" class="card-soft" data-focus="2">Dimmed peer</div>',
          '  <div id="shared-block" class="card-soft hl-focus hl-focus--good" data-focus="1">Shared block</div>',
          '  <p><mark id="shared-inline" class="hl-focus" data-focus="1">Shared inline</mark></p>',
          "</div>",
        ].join("\n") + "\n",
        "utf8",
      );
      fs.writeFileSync(
        path.join(target, "deck", "slides", "cover.css"),
        "#cover .mode-demo { display: grid; gap: 16px; padding: 64px 102px; font-size: 30px; }\n",
        "utf8",
      );
      fs.writeFileSync(
        path.join(target, "deck", "notes_parts", "cover.yaml"),
        [
          "notes:",
          '  - - "▸ Step one."',
          '    - "First beat."',
          '  - - "▸ Step two."',
          '    - "Second beat in export check."',
        ].join("\n") + "\n",
        "utf8",
      );
      execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
      execFileSync(
        "python3",
        [
          path.join(target, "deck", "build.py"),
          "--export",
          "--html-only",
          "--export-dir",
          path.join(target, "dist"),
          "--strict",
        ],
        { stdio: "pipe" },
      );

      const page = await launched.context.newPage();
      await page.goto(dp.fileUrl(path.join(target, "dist", "deck.html")) + "?export=1", { waitUntil: "load" });
      await page.waitForFunction(() => window.deck && typeof window.deck.go === "function");
      await page.evaluate(() => window.deck.go(1, 1));

      const exportState = await page.evaluate(() => ({
        isExport: document.documentElement.classList.contains("is-export"),
        peerHasDimmed: document.getElementById("dimmed-peer").classList.contains("is-dimmed"),
        peerOpacity: getComputedStyle(document.getElementById("dimmed-peer")).opacity,
        focusedBg: getComputedStyle(document.getElementById("focused-plain")).backgroundColor,
        focusedShadow: getComputedStyle(document.getElementById("focused-plain")).boxShadow,
      }));
      assert.equal(exportState.isExport, true);
      assert.equal(exportState.peerHasDimmed, true);
      assert.equal(exportState.peerOpacity, "1", `${mode}: html.is-export screen mode must keep dimmed peer at opacity 1`);
      assert.notEqual(exportState.focusedBg, "rgba(0, 0, 0, 0)");
      assert.notEqual(exportState.focusedShadow, "none");

      if (mode === "editorial-light") {
        await page.emulateMedia({ media: "print" });
        const printShared = await page.evaluate(() => ({
          plainBg: getComputedStyle(document.getElementById("focused-plain")).backgroundColor,
          plainShadow: getComputedStyle(document.getElementById("focused-plain")).boxShadow,
          sharedBlockBg: getComputedStyle(document.getElementById("shared-block")).backgroundColor,
          sharedBlockShadow: getComputedStyle(document.getElementById("shared-block")).boxShadow,
          sharedInlineBg: getComputedStyle(document.getElementById("shared-inline")).backgroundColor,
          sharedInlineShadow: getComputedStyle(document.getElementById("shared-inline")).boxShadow,
        }));
        assert.equal(printShared.plainBg, "rgba(0, 0, 0, 0)");
        assert.equal(printShared.plainShadow, "none");
        assert.notEqual(printShared.sharedBlockBg, "rgba(0, 0, 0, 0)", "print must preserve .hl-focus block background when sharing .is-focused");
        assert.notEqual(printShared.sharedBlockShadow, "none", "print must preserve .hl-focus block accent when sharing .is-focused");
        assert.notEqual(printShared.sharedInlineBg, "rgba(0, 0, 0, 0)", "print must preserve .hl-focus inline background when sharing .is-focused");
        assert.notEqual(printShared.sharedInlineShadow, "none", "print must preserve .hl-focus inline accent when sharing .is-focused");
      }
      await page.close();
    }

    const qsPage = await launched.context.newPage();
    await qsPage.goto(dp.fileUrl(path.join(REPO_ROOT, "examples", "quickstart-deck", "dist", "deck.html")) + "?export=1", { waitUntil: "load" });
    await qsPage.waitForFunction(() => window.deck && typeof window.deck.go === "function");
    for (const step of [2, 3, 4]) {
      await qsPage.evaluate((k) => window.deck.go("architecture", k), step);
      const opacities = await qsPage.evaluate(() =>
        Array.from(document.querySelectorAll("#architecture .arch-box.is-in")).map((el) => ({
          id: el.id,
          opacity: getComputedStyle(el).opacity,
        })),
      );
      assert.ok(opacities.length >= 2);
      for (const item of opacities) {
        assert.equal(item.opacity, "1", `quickstart architecture step ${step} (${item.id}) must stay opacity 1 in ?export=1`);
      }
    }
    await qsPage.close();
  } finally {
    if (browser) await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("flow-pulse preserves author geometry and visibility classes while overriding source paint", async (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const dp = _require(path.join(REPO_ROOT, "engine", "tools", "deckpage.js"));
  const tmp = makeTempDir("ode-flow-classes-");
  const target = path.join(tmp, "flow-classes-deck");
  let browser = null;
  try {
    execFileSync(
      "python3",
      [
        path.join(REPO_ROOT, "scripts", "scaffold-deck.py"),
        target,
        "--slug",
        "flow-classes-deck",
        "--title",
        "Flow Classes Deck",
        "--no-host-assets",
      ],
      { stdio: "pipe" },
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.html"),
      [
        '<div class="stage-minimal">',
        "  <h1>Flow Classes Deck</h1>",
        '  <svg id="class-route-svg" viewBox="0 0 280 96" aria-hidden="true">',
        '    <path id="class-wire" class="wire verify-route" data-flow d="M 12 24 L 260 24" marker-end="url(#arrow-blue)"></path>',
        '    <path id="attr-wire" class="wire" data-flow d="M 12 64 L 260 64" stroke="#2f6d65" stroke-width="2" stroke-dasharray="4 3" transform="translate(0 12)"></path>',
        "  </svg>",
        "</div>",
      ].join("\n") + "\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(target, "deck", "slides", "cover.css"),
      [
        "#cover #class-route-svg { width: 280px; height: 96px; display: block; }",
        "#cover path.wire { fill: none; stroke: #2f6d65; stroke-width: 2px; stroke-dasharray: 4 3; stroke-linecap: butt; }",
        "#cover path.verify-route { transform: translateY(16px); stroke: #2f6d65; }",
        "#cover.verify-hide path.verify-route { display: none; }",
      ].join("\n") + "\n",
      "utf8",
    );
    execFileSync("python3", [path.join(target, "tools", "merge_notes.py")], { stdio: "pipe" });
    execFileSync(
      "python3",
      [
        path.join(target, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(target, "dist"),
        "--strict",
      ],
      { stdio: "pipe" },
    );

    const launched = await dp.launch();
    browser = launched.browser;
    const page = await launched.context.newPage();
    await page.goto(dp.fileUrl(path.join(target, "dist", "deck.html")), { waitUntil: "load" });
    await page.waitForFunction(() => window.deck && typeof window.deck.go === "function");

    const beforeHide = await page.evaluate(() => {
      const readPair = (id) => {
        const src = document.getElementById(id);
        const twin = src.nextElementSibling;
        const srcCs = getComputedStyle(src);
        const twinCs = getComputedStyle(twin);
        return {
          twinIsPulse: twin.classList.contains("flow-pulse"),
          srcTransform: srcCs.transform,
          twinTransform: twinCs.transform,
          srcDisplay: srcCs.display,
          twinDisplay: twinCs.display,
          srcStroke: srcCs.stroke,
          twinStroke: twinCs.stroke,
          srcDash: srcCs.strokeDasharray,
          twinDash: twinCs.strokeDasharray,
          twinWidth: parseFloat(twinCs.strokeWidth),
          twinFill: twinCs.fill,
          twinMarkerEnd: twinCs.markerEnd,
          twinPointerEvents: twinCs.pointerEvents,
        };
      };
      return {
        classed: readPair("class-wire"),
        attributed: readPair("attr-wire"),
      };
    });

    assert.equal(beforeHide.classed.twinIsPulse, true);
    assert.equal(beforeHide.classed.srcTransform, "matrix(1, 0, 0, 1, 0, 16)");
    assert.equal(beforeHide.classed.twinTransform, "matrix(1, 0, 0, 1, 0, 16)");
    assert.notEqual(beforeHide.classed.srcDisplay, "none");
    assert.notEqual(beforeHide.classed.twinDisplay, "none");
    assert.equal(beforeHide.classed.srcStroke, "rgb(47, 109, 101)");
    assert.notEqual(beforeHide.classed.twinStroke, beforeHide.classed.srcStroke);
    assert.notEqual(beforeHide.classed.twinDash, beforeHide.classed.srcDash);
    assert.ok(beforeHide.classed.twinWidth >= 5.5, `expected twin stroke-width >= 5.5px, got ${beforeHide.classed.twinWidth}`);
    assert.equal(beforeHide.classed.twinFill, "none");
    assert.equal(beforeHide.classed.twinMarkerEnd, "none");
    assert.equal(beforeHide.classed.twinPointerEvents, "none");

    assert.equal(beforeHide.attributed.twinIsPulse, true);
    assert.equal(beforeHide.attributed.srcTransform, "matrix(1, 0, 0, 1, 0, 12)");
    assert.equal(beforeHide.attributed.twinTransform, "matrix(1, 0, 0, 1, 0, 12)");
    assert.equal(beforeHide.attributed.srcStroke, "rgb(47, 109, 101)");
    assert.notEqual(beforeHide.attributed.twinStroke, beforeHide.attributed.srcStroke);
    assert.notEqual(beforeHide.attributed.twinDash, beforeHide.attributed.srcDash);

    await page.evaluate(() => document.getElementById("cover").classList.add("verify-hide"));
    const whileHidden = await page.evaluate(() => {
      const src = document.getElementById("class-wire");
      const twin = src.nextElementSibling;
      return {
        srcDisplay: getComputedStyle(src).display,
        twinDisplay: getComputedStyle(twin).display,
      };
    });
    assert.equal(whileHidden.srcDisplay, "none");
    assert.equal(whileHidden.twinDisplay, "none");

    await page.evaluate(() => document.getElementById("cover").classList.remove("verify-hide"));
    const afterRestore = await page.evaluate(() => {
      const src = document.getElementById("class-wire");
      const twin = src.nextElementSibling;
      return {
        srcDisplay: getComputedStyle(src).display,
        twinDisplay: getComputedStyle(twin).display,
      };
    });
    assert.notEqual(afterRestore.srcDisplay, "none");
    assert.notEqual(afterRestore.twinDisplay, "none");
    await page.close();
  } finally {
    if (browser) await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("flow-pulse keeps pl-flow animating despite author class animation while honoring transform, display, reduced-motion, export, and print", async (t) => {
  if (!hasPlaywright()) {
    t.skip("Playwright/Chromium not installed in this environment");
    return;
  }
  const dp = _require(path.join(REPO_ROOT, "engine", "tools", "deckpage.js"));
  const tmp = makeTempDir("ode-flow-anim-");
  const target = path.join(tmp, "quickstart-copy");
  let browser = null;
  try {
    fs.cpSync(path.join(REPO_ROOT, "examples", "quickstart-deck"), target, { recursive: true });
    const archCssPath = path.join(target, "deck", "slides", "architecture.css");
    fs.appendFileSync(
      archCssPath,
      [
        "",
        "@keyframes wire-enter { from { opacity: 0 } to { opacity: 1 } }",
        "#architecture .sketch-path {",
        "  animation: wire-enter 150ms ease-out both;",
        "  stroke-dashoffset: 0;",
        "  transform: translateY(6px);",
        "}",
        "#architecture.verify-hide .sketch-path { display: none; }",
        "",
      ].join("\n"),
      "utf8",
    );
    execFileSync(
      "python3",
      [
        path.join(target, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(target, "dist"),
        "--strict",
      ],
      { stdio: "pipe" },
    );

    const launched = await dp.launch();
    browser = launched.browser;
    const page = await launched.context.newPage();
    await page.goto(dp.fileUrl(path.join(target, "dist", "deck.html")), { waitUntil: "load" });
    await page.waitForFunction(() => window.deck && typeof window.deck.go === "function");
    await page.evaluate(() => window.deck.go("architecture", 4));
    await page.waitForTimeout(220);

    const sample1 = await page.evaluate(() => {
      const srcs = Array.from(document.querySelectorAll("#architecture path.sketch-path[data-flow]"));
      const pulses = Array.from(document.querySelectorAll("#architecture path.flow-pulse"));
      return {
        srcAnimNames: srcs.map((el) => getComputedStyle(el).animationName),
        pulses: pulses.map((el) => {
          const cs = getComputedStyle(el);
          return {
            animationName: cs.animationName,
            animationIterationCount: cs.animationIterationCount,
            animationPlayState: cs.animationPlayState,
            strokeDashoffset: cs.strokeDashoffset,
            transform: cs.transform,
            display: cs.display,
          };
        }),
      };
    });
    assert.ok(sample1.pulses.length >= 2, "expected flow-pulse overlays on architecture slide");
    for (const name of sample1.srcAnimNames) {
      assert.equal(name, "wire-enter");
    }
    for (const p of sample1.pulses) {
      assert.equal(p.animationName, "pl-flow");
      assert.equal(p.animationIterationCount, "infinite");
      assert.equal(p.animationPlayState, "running");
      assert.equal(p.transform, "matrix(1, 0, 0, 1, 0, 6)");
      assert.notEqual(p.display, "none");
    }

    await page.waitForTimeout(140);
    const offsets2 = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#architecture path.flow-pulse")).map((el) => getComputedStyle(el).strokeDashoffset),
    );
    for (let i = 0; i < sample1.pulses.length; i += 1) {
      assert.notEqual(
        offsets2[i],
        sample1.pulses[i].strokeDashoffset,
        `flow-pulse[${i}] strokeDashoffset must animate across samples (stuck at ${offsets2[i]})`,
      );
    }

    await page.evaluate(() => document.getElementById("architecture").classList.add("verify-hide"));
    const hiddenDisplays = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#architecture path.flow-pulse")).map((el) => getComputedStyle(el).display),
    );
    for (const d of hiddenDisplays) assert.equal(d, "none");

    await page.evaluate(() => document.getElementById("architecture").classList.remove("verify-hide"));
    const restoredDisplays = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#architecture path.flow-pulse")).map((el) => getComputedStyle(el).display),
    );
    for (const d of restoredDisplays) assert.notEqual(d, "none");

    await page.emulateMedia({ reducedMotion: "reduce" });
    const reduced = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#architecture path.flow-pulse")).map((el) => {
        const cs = getComputedStyle(el);
        return { display: cs.display, animationName: cs.animationName };
      }),
    );
    for (const r of reduced) {
      assert.equal(r.display, "none");
      assert.equal(r.animationName, "none");
    }
    await page.emulateMedia({ reducedMotion: "no-preference" });

    await page.emulateMedia({ media: "print" });
    const printed = await page.evaluate(() =>
      Array.from(document.querySelectorAll("#architecture path.flow-pulse")).map((el) => {
        const cs = getComputedStyle(el);
        return { display: cs.display, animationName: cs.animationName };
      }),
    );
    for (const r of printed) {
      assert.equal(r.display, "none");
      assert.equal(r.animationName, "none");
    }
    await page.emulateMedia({ media: "screen" });
    await page.close();

    const exportPage = await launched.context.newPage();
    await exportPage.goto(dp.fileUrl(path.join(target, "dist", "deck.html")) + "?export=1", { waitUntil: "load" });
    await exportPage.waitForFunction(() => window.deck && typeof window.deck.go === "function");
    await exportPage.evaluate(() => window.deck.go("architecture", 4));
    const exported = await exportPage.evaluate(() => ({
      isExport: document.documentElement.classList.contains("is-export"),
      pulses: Array.from(document.querySelectorAll("#architecture path.flow-pulse")).map((el) => {
        const cs = getComputedStyle(el);
        return { display: cs.display, animationName: cs.animationName };
      }),
    }));
    assert.equal(exported.isExport, true);
    assert.ok(exported.pulses.length >= 2);
    for (const r of exported.pulses) {
      assert.equal(r.display, "none");
      assert.equal(r.animationName, "none");
    }
    await exportPage.close();
  } finally {
    if (browser) await browser.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
