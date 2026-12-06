#!/usr/bin/env node
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { resolveChromiumExecutable } from "../scripts/node-resolve.mjs";

const SCRIPT_PATH = fs.realpathSync(fileURLToPath(import.meta.url));
const PACKAGE_ROOT = path.resolve(path.dirname(SCRIPT_PATH), "..");
const require = createRequire(SCRIPT_PATH);

function readPackageMeta() {
  return JSON.parse(fs.readFileSync(path.join(PACKAGE_ROOT, "package.json"), "utf8"));
}

function buildChildEnv(baseEnv = process.env) {
  const candidates = [path.join(PACKAGE_ROOT, "node_modules")];
  const parentDir = path.dirname(PACKAGE_ROOT);
  if (path.basename(parentDir) === "node_modules") {
    candidates.push(parentDir);
  }
  const existing = (baseEnv.NODE_PATH || "")
    .split(path.delimiter)
    .map((s) => s.trim())
    .filter(Boolean);
  const merged = [...existing];
  for (const dir of candidates) {
    if (fs.existsSync(dir) && !merged.includes(dir)) {
      merged.push(dir);
    }
  }
  return merged.length > 0 ? { ...baseEnv, NODE_PATH: merged.join(path.delimiter) } : { ...baseEnv };
}

function canResolveNodePkg(pkgName) {
  const envPaths = (process.env.NODE_PATH || "")
    .split(path.delimiter)
    .map((s) => s.trim())
    .filter(Boolean);
  const searchPaths = [
    ...envPaths,
    path.join(PACKAGE_ROOT, "node_modules"),
    PACKAGE_ROOT,
    "/opt/deck-node/node_modules",
    path.join(os.homedir(), ".local/lib/node_modules/@playwright/mcp/node_modules"),
  ];
  for (const base of searchPaths) {
    try {
      require.resolve(pkgName, { paths: [base] });
      return true;
    } catch {}
  }
  try {
    require.resolve(pkgName);
    return true;
  } catch {}
  return false;
}

function findExecutable(name) {
  const pathEnv = process.env.PATH || "";
  const exts = process.platform === "win32" ? [".exe", ".cmd", ".bat", ""] : [""];
  for (const dir of pathEnv.split(path.delimiter)) {
    if (!dir) continue;
    for (const ext of exts) {
      const candidate = path.join(dir, name + ext);
      try {
        const st = fs.statSync(candidate);
        if (!st.isFile()) continue;
        fs.accessSync(candidate, fs.constants.X_OK);
        return candidate;
      } catch {}
    }
  }
  return null;
}

function probePython() {
  const probeScript = [
    "import importlib.util, json, sys",
    "info = {",
    "  'version': f'{sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}',",
    "  'major': sys.version_info[0],",
    "  'minor': sys.version_info[1],",
    "  'pyyaml': None,",
    "  'pyzbar': bool(importlib.util.find_spec('pyzbar')),",
    "  'cv2': bool(importlib.util.find_spec('cv2')),",
    "  'zxingcpp': bool(importlib.util.find_spec('zxingcpp')),",
    "  'cairosvg': bool(importlib.util.find_spec('cairosvg')),",
    "}",
    "try:",
    "  import yaml",
    "  info['pyyaml'] = getattr(yaml, '__version__', 'installed')",
    "except Exception:",
    "  info['pyyaml'] = None",
    "print(json.dumps(info))",
  ].join("\n");

  const res = spawnSync("python3", ["-c", probeScript], { encoding: "utf8", env: process.env });
  if (res.error) {
    return { found: false, error: res.error.code || res.error.message };
  }
  if (res.status !== 0) {
    return { found: false, error: (res.stderr || res.stdout || `exit ${res.status}`).trim() };
  }
  try {
    return { found: true, ...JSON.parse(res.stdout.trim()) };
  } catch {
    return { found: false, error: "invalid python3 probe output" };
  }
}

function requirePython({ needYaml = true, asJson = false } = {}) {
  const failMsg = (msg) => {
    if (asJson) {
      console.log(JSON.stringify({ ok: false, checked_count: 0, fails: [msg], warns: [], findings: [] }, null, 2));
    } else {
      console.error(msg);
    }
    process.exit(1);
  };
  const py = probePython();
  if (!py.found) {
    failMsg("Missing required dependency: python3 (>= 3.10). Install Python 3.10+ and retry.");
  }
  if (py.major < 3 || (py.major === 3 && py.minor < 10)) {
    failMsg(`Unsupported python3 version ${py.version} (requires >= 3.10).`);
  }
  if (needYaml && !py.pyyaml) {
    failMsg("Missing required Python package: PyYAML. Install with: pip install pyyaml (or apt install python3-yaml).");
  }
}

function splitOptionalDir(args) {
  if (args.length === 0) return { dir: ".", rest: [] };
  if (args[0] === "--") {
    return args.length > 1 ? { dir: args[1], rest: args.slice(2) } : { dir: ".", rest: [] };
  }
  if (args[0].startsWith("-")) {
    return { dir: ".", rest: args };
  }
  return { dir: args[0], rest: args.slice(1) };
}

function assertDeckFile(deckRoot, relPath, hint) {
  if (!fs.existsSync(deckRoot) || !fs.statSync(deckRoot).isDirectory()) {
    console.error(`Deck directory not found: ${deckRoot}`);
    process.exit(1);
  }
  const full = path.join(deckRoot, relPath);
  if (!fs.existsSync(full)) {
    console.error(`Missing expected deck file (${relPath}) in ${deckRoot}${hint ? ` — ${hint}` : ""}`);
    process.exit(1);
  }
  return full;
}

function runCommand(cmd, args, options = {}) {
  const res = spawnSync(cmd, args, {
    cwd: options.cwd || process.cwd(),
    env: options.env || buildChildEnv(),
    stdio: "inherit",
  });
  if (res.error) {
    console.error(`Failed to run ${cmd}: ${res.error.message}`);
    process.exit(1);
  }
  if (res.signal) {
    console.error(`Command ${cmd} terminated by signal ${res.signal}`);
    process.exit(1);
  }
  return res.status ?? 1;
}

function printHelp(version) {
  console.log(`aa-de v${version} — Open Deck Engine CLI

Usage:
  aa-de <command> [options]

Commands:
  init <dir> [args...]        Scaffold a new v2 deck directory
  build [dir] [args...]       Merge notes and build self-contained dist/deck.html
  verify [dir] [args...]      Run deterministic deck verification (--no-build)
  fast-edit [dir] [args...]   Merge, build, verify, and atomically publish HTML/PDF
  export [dir] [args...]      Export lossless 1920x1080 PDF (--final-only default)
  verify-qr [dir] [args...]   Decode QR assets and validate destination URLs
  doctor [--json]             Check local Node, Python, PyYAML, Chromium, and QR/SVG tools

Global options:
  -h, --help                  Show this help message
  -v, --version               Print package version`);
}

function cmdInit(args) {
  if (args.length === 0) {
    console.error('Missing target directory.\nUsage: aa-de init <dir> [--title "<Title>"] [--brand-mode editorial-light]');
    process.exit(2);
  }
  requirePython({ needYaml: false });
  const script = path.join(PACKAGE_ROOT, "scripts", "scaffold-deck.py");
  process.exit(runCommand("python3", [script, ...args]));
}

function cmdBuild(args) {
  const { dir, rest } = splitOptionalDir(args);
  if (rest.includes("--help") || rest.includes("-h")) {
    console.log("Usage: aa-de build [dir] [--export-dir <path>] [--final] [--out <path>]");
    process.exit(0);
  }
  const deckRoot = path.resolve(dir);
  const mergeNotes = assertDeckFile(deckRoot, path.join("tools", "merge_notes.py"), 'run "aa-de init <dir>" first');
  const buildScript = assertDeckFile(deckRoot, path.join("deck", "build.py"), 'run "aa-de init <dir>" first');
  requirePython({ needYaml: true });

  const env = buildChildEnv();
  const mergeCode = runCommand("python3", [mergeNotes], { env });
  if (mergeCode !== 0) process.exit(mergeCode);

  const hasFlag = (name) => rest.some((a) => a === name || a.startsWith(`${name}=`));
  const buildArgs = [buildScript];
  if (!hasFlag("--export")) buildArgs.push("--export");
  if (!hasFlag("--html-only")) buildArgs.push("--html-only");
  if (!hasFlag("--export-dir")) buildArgs.push("--export-dir", path.join(deckRoot, "dist"));
  if (!hasFlag("--strict")) buildArgs.push("--strict");
  buildArgs.push(...rest);

  process.exit(runCommand("python3", buildArgs, { env }));
}

function cmdVerify(args) {
  if (args.includes("-h") || args.includes("--help")) {
    console.log("Usage: aa-de verify [dir] [--html <path>] [--skip-browser] [--require-browser] [--check-urls] [--skip-qr]");
    process.exit(0);
  }
  const { dir, rest } = splitOptionalDir(args);
  const deckRoot = path.resolve(dir);
  const verifyScript = assertDeckFile(deckRoot, path.join("tools", "verify.py"), 'run "aa-de init <dir>" first');
  requirePython({ needYaml: true });

  const verifyArgs = rest.includes("--no-build") ? [verifyScript, ...rest] : [verifyScript, "--no-build", ...rest];
  process.exit(runCommand("python3", verifyArgs));
}

function cmdFastEdit(args) {
  if (args.includes("-h") || args.includes("--help")) {
    console.log("Usage: aa-de fast-edit [dir] [--slide <id>] [--skip-pdf] [--skip-browser] [--check-urls]");
    process.exit(0);
  }
  const { dir, rest } = splitOptionalDir(args);
  const deckRoot = path.resolve(dir);
  assertDeckFile(deckRoot, path.join("deck", "spec.yaml"), 'run "aa-de init <dir>" first');
  requirePython({ needYaml: true });

  const script = path.join(PACKAGE_ROOT, "scripts", "fast-edit.mjs");
  process.exit(runCommand(process.execPath, [script, deckRoot, ...rest]));
}

function cmdExport(args) {
  if (args.includes("--help") || args.includes("-h")) {
    console.log("Usage: aa-de export [dir] [--final-only|--all-steps] [input.html] [output.pdf]");
    process.exit(0);
  }

  let dir = ".";
  let rest = args;
  if (args.length > 0 && !args[0].startsWith("-")) {
    const first = args[0];
    const resolvedFirst = path.resolve(first);
    const stat = fs.existsSync(resolvedFirst) ? fs.statSync(resolvedFirst) : null;
    const isExistingDir = Boolean(stat && stat.isDirectory());
    const looksLikeFile =
      !isExistingDir &&
      (Boolean(stat && stat.isFile()) || /\.(?:html?|pdf)$/i.test(first));
    if (!looksLikeFile) {
      dir = first;
      rest = args.slice(1);
    }
  } else if (args[0] === "--") {
    if (args.length > 1) {
      dir = args[1];
      rest = args.slice(2);
    } else {
      rest = [];
    }
  }

  const deckRoot = path.resolve(dir);
  const exportScript = assertDeckFile(deckRoot, path.join("deck", "export_pdf.js"), 'run "aa-de init <dir>" first');

  let finalOnly = true;
  const passthroughFlags = [];
  const positionals = [];
  for (const arg of rest) {
    if (arg === "--final-only") {
      finalOnly = true;
    } else if (arg === "--no-final-only" || arg === "--all-steps") {
      finalOnly = false;
    } else if (arg.startsWith("-")) {
      passthroughFlags.push(arg);
    } else {
      positionals.push(arg);
    }
  }

  if (positionals.length > 2) {
    console.error("Too many positional arguments for export. Expected at most [input.html] [output.pdf].");
    process.exit(2);
  }

  let htmlPath = path.join(deckRoot, "dist", "deck.html");
  let pdfPath = path.join(deckRoot, "dist", "deck.pdf");
  if (positionals.length === 2) {
    htmlPath = path.resolve(positionals[0]);
    pdfPath = path.resolve(positionals[1]);
  } else if (positionals.length === 1) {
    if (/\.pdf$/i.test(positionals[0])) {
      pdfPath = path.resolve(positionals[0]);
    } else {
      htmlPath = path.resolve(positionals[0]);
    }
  }

  if (!fs.existsSync(htmlPath)) {
    console.error(`Missing HTML input: ${htmlPath} (run "aa-de build" first).`);
    process.exit(1);
  }

  const exportArgs = [exportScript];
  if (finalOnly) exportArgs.push("--final-only");
  exportArgs.push(...passthroughFlags, htmlPath, pdfPath);

  process.exit(runCommand(process.execPath, exportArgs));
}

function cmdVerifyQr(args) {
  if (args.includes("-h") || args.includes("--help")) {
    console.log("Usage: aa-de verify-qr [dir|file] [--check-urls] [--json] [--timeout <sec>]");
    process.exit(0);
  }
  const { dir, rest } = splitOptionalDir(args);
  const target = path.resolve(dir);
  requirePython({ needYaml: true, asJson: rest.includes("--json") });

  const script = path.join(PACKAGE_ROOT, "scripts", "verify-qr.py");
  process.exit(runCommand("python3", [script, target, ...rest]));
}

function cmdDoctor(args) {
  let asJson = false;
  for (const arg of args) {
    if (arg === "--json") {
      asJson = true;
    } else if (arg === "-h" || arg === "--help") {
      console.log("Usage: aa-de doctor [--json]");
      process.exit(0);
    } else {
      console.error(`Unknown option for doctor: ${arg}`);
      process.exit(2);
    }
  }

  const pkg = readPackageMeta();
  const nodeVersion = process.versions.node;
  const nodeMajor = Number(nodeVersion.split(".")[0]);
  const nodeOk = Number.isFinite(nodeMajor) && nodeMajor >= 20;

  const py = probePython();
  const pythonOk = py.found && (py.major > 3 || (py.major === 3 && py.minor >= 10));
  const pyyamlOk = pythonOk && Boolean(py.pyyaml);

  const chromiumPath = resolveChromiumExecutable();
  const hasPlaywright = canResolveNodePkg("playwright-core") || canResolveNodePkg("playwright");
  const chromiumOk = Boolean(chromiumPath);

  const qrDecoders = [];
  if (findExecutable("zbarimg")) qrDecoders.push("zbarimg");
  if (py.found && py.pyzbar) qrDecoders.push("pyzbar");
  if (py.found && py.cv2) qrDecoders.push("cv2");
  if (py.found && py.zxingcpp) qrDecoders.push("zxingcpp");
  if (canResolveNodePkg("jsqr") && canResolveNodePkg("pngjs")) qrDecoders.push("jsqr+pngjs");

  const svgRenderers = [];
  if (findExecutable("rsvg-convert")) svgRenderers.push("rsvg-convert");
  if (findExecutable("resvg")) svgRenderers.push("resvg");
  if (py.found && py.cairosvg) svgRenderers.push("cairosvg");
  if (findExecutable("magick")) svgRenderers.push("magick");
  else if (findExecutable("convert")) svgRenderers.push("convert");
  if (chromiumOk) svgRenderers.push("chromium");

  const checks = [
    {
      id: "node",
      name: "Node.js >= 20",
      required: true,
      ok: nodeOk,
      status: nodeOk ? "ok" : "fail",
      detail: `v${nodeVersion}`,
      hint: "Install Node.js >= 20 from https://nodejs.org/",
    },
    {
      id: "python3",
      name: "Python >= 3.10",
      required: true,
      ok: pythonOk,
      status: pythonOk ? "ok" : "fail",
      detail: py.found ? `v${py.version}` : `not found (${py.error})`,
      hint: "Install Python >= 3.10 (apt install python3 / brew install python)",
    },
    {
      id: "pyyaml",
      name: "PyYAML",
      required: true,
      ok: pyyamlOk,
      status: pyyamlOk ? "ok" : "fail",
      detail: pyyamlOk ? String(py.pyyaml) : "not installed",
      hint: "Install PyYAML: pip install pyyaml (or apt install python3-yaml)",
    },
    {
      id: "chromium",
      name: "Chromium",
      required: false,
      ok: chromiumOk,
      status: chromiumOk ? "ok" : "warn",
      detail: chromiumOk
        ? `${chromiumPath}${hasPlaywright ? " (Playwright ready)" : " (Playwright package not on NODE_PATH)"}`
        : "not found",
      hint: "Optional for PDF/browser QA: npm install --no-save playwright && npx playwright install chromium",
    },
    {
      id: "qr_decoders",
      name: "QR decoders",
      required: false,
      ok: qrDecoders.length > 0,
      status: qrDecoders.length > 0 ? "ok" : "warn",
      detail: qrDecoders.length > 0 ? qrDecoders.join(", ") : "none found",
      hint: "Optional for QR checks: apt install zbar-tools (or npm install for bundled jsqr+pngjs)",
    },
    {
      id: "svg_renderers",
      name: "SVG renderers (QR)",
      required: false,
      ok: svgRenderers.length > 0,
      status: svgRenderers.length > 0 ? "ok" : "warn",
      detail: svgRenderers.length > 0 ? svgRenderers.join(", ") : "none found",
      hint: "Optional for SVG QR checks: apt install librsvg2-bin (or install resvg / cairosvg / Chromium)",
    },
  ];

  const coreOk = nodeOk && pythonOk && pyyamlOk;

  if (asJson) {
    console.log(JSON.stringify({ ok: coreOk, core_ok: coreOk, version: pkg.version, checks }, null, 2));
  } else {
    console.log(`aa-de doctor (v${pkg.version})`);
    for (const c of checks) {
      const tag = c.status === "ok" ? "[OK]  " : c.status === "warn" ? "[WARN]" : "[FAIL]";
      console.log(`  ${tag} ${c.name}: ${c.detail}`);
      if (!c.ok || (c.id === "chromium" && !hasPlaywright)) {
        console.log(`         -> ${c.hint}`);
      }
    }
    console.log(coreOk ? "Core prerequisites healthy (Node + Python + PyYAML)." : "Core prerequisites missing; install failed items above.");
  }

  process.exit(coreOk ? 0 : 1);
}

function main(argv) {
  const pkg = readPackageMeta();
  const [cmd, ...rest] = argv;

  if (!cmd || cmd === "-h" || cmd === "--help" || cmd === "help") {
    printHelp(pkg.version);
    process.exit(0);
  }
  if (cmd === "-v" || cmd === "--version") {
    console.log(pkg.version);
    process.exit(0);
  }

  switch (cmd) {
    case "init":
      cmdInit(rest);
      break;
    case "build":
      cmdBuild(rest);
      break;
    case "verify":
      cmdVerify(rest);
      break;
    case "fast-edit":
      cmdFastEdit(rest);
      break;
    case "export":
      cmdExport(rest);
      break;
    case "verify-qr":
      cmdVerifyQr(rest);
      break;
    case "doctor":
      cmdDoctor(rest);
      break;
    default:
      console.error(`Unknown command: ${cmd}\nRun "aa-de --help" for usage.`);
      process.exit(2);
  }
}

main(process.argv.slice(2));
