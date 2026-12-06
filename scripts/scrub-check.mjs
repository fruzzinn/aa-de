import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { execFileSync, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DEFAULT_ROOT = path.resolve(__dirname, "..");

const PATTERN_RULES = [
  { name: "cgnat-ip", regex: /\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b/g },
  { name: "rfc1918-192", regex: /\b192\.168\.\d{1,3}\.\d{1,3}\b/g },
  { name: "rfc1918-172", regex: /\b172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b/g },
  { name: "rfc1918-10", regex: /\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b/g },
  { name: "private-ipv6-ula", regex: /\bf[cd][0-9a-f]{2}:[0-9a-f:]*:[0-9a-f]*(?![0-9a-f:])/gi },
  { name: "private-ipv6-linklocal", regex: /\bfe[89ab][0-9a-f]:[0-9a-f:]*:[0-9a-f]*(?![0-9a-f:])/gi },
  { name: "local-unix-path", regex: /(?:^|[\s"'(=`])\/(?:srv|Users|home)\/[A-Za-z0-9._-]+/g },
  { name: "local-win-path", regex: /\b[A-Za-z]:\\Users\\[A-Za-z0-9._-]+/g },
  { name: "private-registry-port", regex: /:(?:5000|50[5]0)\//g },
  { name: "email", regex: /\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|net)\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g },
  {
    name: "secret-token",
    regex: /\b(?:ghp_[A-Za-z0-9]{20,}|glpat-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b/g,
  },
  { name: "private-key", regex: /-----BEGIN [A-Z ]*PRIVATE KEY-----/g },
];

function loadExtraTerms(blocklistPath, envExtra) {
  const terms = [];
  if (blocklistPath) {
    const raw = fs.readFileSync(path.resolve(blocklistPath), "utf8");
    for (const line of raw.split(/\r?\n/)) {
      const cleaned = line.trim();
      if (!cleaned || cleaned.startsWith("#")) continue;
      terms.push(cleaned.toLowerCase());
    }
  }
  const envVal = envExtra ?? process.env.SCRUB_EXTRA_TERMS ?? "";
  if (envVal) {
    for (const part of String(envVal).split(",")) {
      const cleaned = part.trim();
      if (cleaned) terms.push(cleaned.toLowerCase());
    }
  }
  return Array.from(new Set(terms));
}

function walkFiles(rootDir) {
  const out = [];
  const skipDirs = new Set([".git", "node_modules", "__pycache__"]);
  function walk(dir) {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (skipDirs.has(entry.name)) continue;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.isFile()) out.push(full);
    }
  }
  walk(rootDir);
  return out;
}

function collectFiles(rootDir, useGit) {
  const files = new Set();
  let usedGit = false;
  if (useGit) {
    const res = spawnSync(
      "git",
      ["-C", rootDir, "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
      { encoding: "utf8" },
    );
    if (res.status === 0) {
      usedGit = true;
      for (const rel of res.stdout.split("\0")) {
        if (!rel) continue;
        const abs = path.join(rootDir, rel);
        if (fs.existsSync(abs) && fs.statSync(abs).isFile()) files.add(abs);
      }
    }
  }
  if (!usedGit) {
    for (const abs of walkFiles(rootDir)) files.add(abs);
  }
  for (const extra of [
    path.join(rootDir, "examples", "quickstart-deck", "dist", "deck.html"),
    path.join(rootDir, "examples", "quickstart-deck", "dist", "deck.pdf"),
  ]) {
    if (fs.existsSync(extra) && fs.statSync(extra).isFile()) files.add(extra);
  }
  return Array.from(files).sort();
}

function printableRun(buf) {
  return buf.toString("latin1").replace(/[^\x09\x0a\x0d\x20-\x7e]+/g, "\n");
}

export function extractPdfTextFallback(buf) {
  if (!Buffer.isBuffer(buf) || !buf.subarray(0, 5).equals(Buffer.from("%PDF-"))) {
    throw new Error("Invalid PDF header");
  }
  const chunks = [printableRun(buf)];
  const startMarker = Buffer.from("stream");
  const endMarker = Buffer.from("endstream");
  let offset = 0;
  while (offset < buf.length) {
    const sIdx = buf.indexOf(startMarker, offset);
    if (sIdx === -1) break;
    let dataStart = sIdx + startMarker.length;
    if (buf[dataStart] === 0x0d && buf[dataStart + 1] === 0x0a) dataStart += 2;
    else if (buf[dataStart] === 0x0a) dataStart += 1;
    else {
      offset = dataStart;
      continue;
    }
    const eIdx = buf.indexOf(endMarker, dataStart);
    if (eIdx === -1) break;
    let dataEnd = eIdx;
    while (dataEnd > dataStart && (buf[dataEnd - 1] === 0x0a || buf[dataEnd - 1] === 0x0d)) {
      dataEnd -= 1;
    }
    const rawStream = buf.subarray(dataStart, dataEnd);
    try {
      const inflated = zlib.inflateSync(rawStream);
      chunks.push(printableRun(inflated));
    } catch {
    }
    offset = eIdx + endMarker.length;
  }
  return chunks.join("\n");
}

function extractText(filePath, options = {}, meta = {}) {
  if (path.extname(filePath).toLowerCase() === ".pdf") {
    const buf = fs.readFileSync(filePath);
    const parts = [extractPdfTextFallback(buf)];
    let usedPdftotext = false;
    if (!options.forceNodePdf) {
      const which = spawnSync("which", ["pdftotext"], { encoding: "utf8" });
      if (which.status === 0) {
        const extracted = execFileSync("pdftotext", [filePath, "-"], {
          encoding: "utf8",
          maxBuffer: 20 * 1024 * 1024,
        });
        parts.push(extracted);
        usedPdftotext = true;
      }
    }
    if (!usedPdftotext) meta.usedPdfFallback = true;
    return parts.join("\n");
  }
  const buf = fs.readFileSync(filePath);
  if (buf.includes(0)) return null;
  return buf.toString("utf8");
}

function scanText(text, relPath, extraTerms) {
  const findings = [];
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    const lower = line.toLowerCase();
    for (let t = 0; t < extraTerms.length; t += 1) {
      if (lower.includes(extraTerms[t])) {
        findings.push({ file: relPath, line: i + 1, rule: `blocklist#${t + 1}` });
      }
    }
    for (const rule of PATTERN_RULES) {
      rule.regex.lastIndex = 0;
      if (rule.regex.test(line)) {
        findings.push({ file: relPath, line: i + 1, rule: rule.name });
      }
    }
  }
  return findings;
}

export function runScrubCheck(options = {}) {
  const rootDir = path.resolve(options.root || DEFAULT_ROOT);
  const useGit = options.useGit ?? !options.root;
  const extraTerms = loadExtraTerms(options.blocklist, options.extraTerms);
  const files = collectFiles(rootDir, useGit);
  const findings = [];
  let scannedCount = 0;
  const meta = { usedPdfFallback: false };

  for (const absPath of files) {
    const relPath = path.relative(rootDir, absPath) || path.basename(absPath);
    let text;
    try {
      text = extractText(absPath, { forceNodePdf: options.forceNodePdf }, meta);
    } catch (err) {
      findings.push({ file: relPath, line: 1, rule: `unreadable-pdf:${err.message}` });
      continue;
    }
    if (text === null) continue;
    scannedCount += 1;
    findings.push(...scanText(text, relPath, extraTerms));
  }

  return { ok: findings.length === 0, scannedCount, findings, usedPdfFallback: meta.usedPdfFallback };
}

function parseCli(argv) {
  let root = null;
  let blocklist = null;
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === "--root" && argv[i + 1]) {
      root = argv[i + 1];
      i += 1;
    } else if (argv[i] === "--blocklist" && argv[i + 1]) {
      blocklist = argv[i + 1];
      i += 1;
    }
  }
  return { root, blocklist };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const { root, blocklist } = parseCli(process.argv.slice(2));
  const result = runScrubCheck({ root, blocklist });
  if (result.usedPdfFallback) {
    console.log(
      "Note: pdftotext not found; PDFs scanned with pure-Node metadata + FlateDecode fallback (install poppler-utils for full vector glyph text extraction).",
    );
  }
  if (!result.ok) {
    console.error(`Scrub check failed with ${result.findings.length} finding(s):`);
    for (const f of result.findings) {
      console.error(`  ${f.file}:${f.line} [${f.rule}]`);
    }
    process.exit(1);
  }
  console.log(`Scrub check passed (${result.scannedCount} files scanned, 0 leaks).`);
}
