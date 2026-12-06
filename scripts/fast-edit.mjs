#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const SCRIPT_PATH = fs.realpathSync(fileURLToPath(import.meta.url));
const PACKAGE_ROOT = path.resolve(path.dirname(SCRIPT_PATH), "..");

function buildChildEnv(baseEnv = process.env) {
  const extraNodePaths = [path.join(PACKAGE_ROOT, "node_modules")];
  const parentDir = path.dirname(PACKAGE_ROOT);
  if (path.basename(parentDir) === "node_modules") {
    extraNodePaths.push(parentDir);
  }
  const existing = (baseEnv.NODE_PATH || "")
    .split(path.delimiter)
    .map((s) => s.trim())
    .filter(Boolean);
  const merged = [...existing];
  for (const p of extraNodePaths) {
    if (fs.existsSync(p) && !merged.includes(p)) merged.push(p);
  }
  return merged.length > 0 ? { ...baseEnv, NODE_PATH: merged.join(path.delimiter) } : { ...baseEnv };
}

const USAGE = "Usage: aa-de fast-edit <deck-dir> [--slide <id>] [--skip-pdf] [--skip-browser] [--check-urls]";

function parseArgs(argv) {
  const opts = {
    deckDir: null,
    slide: null,
    skipPdf: false,
    skipBrowser: false,
    checkUrls: false,
    help: false,
    error: null,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const arg = argv[i];
    if (arg === "-h" || arg === "--help") {
      opts.help = true;
      return opts;
    }
    if (arg === "--slide") {
      const next = argv[i + 1];
      if (!next || next.startsWith("-")) {
        opts.error = "Missing value for --slide";
        return opts;
      }
      opts.slide = next;
      i += 1;
    } else if (arg.startsWith("--slide=")) {
      const val = arg.slice("--slide=".length);
      if (!val) {
        opts.error = "Missing value for --slide";
        return opts;
      }
      opts.slide = val;
    } else if (arg === "--skip-pdf") {
      opts.skipPdf = true;
    } else if (arg === "--skip-browser") {
      opts.skipBrowser = true;
    } else if (arg === "--check-urls") {
      opts.checkUrls = true;
    } else if (arg.startsWith("-")) {
      opts.error = `Unknown option: ${arg}`;
      return opts;
    } else if (!opts.deckDir) {
      opts.deckDir = arg;
    } else {
      opts.error = `Unexpected argument: ${arg}`;
      return opts;
    }
  }
  return opts;
}

function validateSlideExists(deckRoot, slideId, env) {
  const specPath = path.join(deckRoot, "deck", "spec.yaml");
  const probe = spawnSync(
    "python3",
    [
      "-c",
      [
        "import sys, yaml",
        "spec = yaml.safe_load(open(sys.argv[1], encoding='utf-8')) or {}",
        "slides = spec.get('slides') or []",
        "ids = [str(s.get('id', '')) for s in slides if isinstance(s, dict)]",
        "sys.exit(0 if sys.argv[2] in ids else 1)",
      ].join("\n"),
      specPath,
      slideId,
    ],
    { encoding: "utf8", env },
  );
  if (probe.error) {
    return { ok: false, message: `Failed to validate slide id "${slideId}": ${probe.error.message}` };
  }
  if (probe.status !== 0) {
    const detail = (probe.stderr || "").trim();
    return {
      ok: false,
      message: detail || `Unknown slide id "${slideId}" in ${specPath}`,
    };
  }
  return { ok: true };
}

function runStep(label, cmd, args, cwd, env) {
  const res = spawnSync(cmd, args, { cwd, stdio: "inherit", env });
  if (res.status !== 0) {
    const err = new Error(`fast-edit failed at step: ${label}`);
    err.exitCode = res.status || 1;
    throw err;
  }
}

export function publishArtifacts(pairs, options = {}) {
  const fsOps = options.fsOps || fs;
  if (!Array.isArray(pairs) || pairs.length === 0) return;

  const existing = [];
  for (const { src, dest } of pairs) {
    let srcStat;
    try {
      srcStat = fsOps.lstatSync(src);
    } catch (err) {
      throw new Error(`staged artifact missing (${src}): ${err.message}`);
    }
    if (!srcStat.isFile()) {
      throw new Error(`staged artifact is not a regular file: ${src}`);
    }
    let destStat = null;
    try {
      destStat = fsOps.lstatSync(dest);
    } catch (err) {
      if (err && err.code !== "ENOENT") {
        throw new Error(`cannot inspect destination ${dest}: ${err.message}`);
      }
    }
    if (destStat) {
      if (destStat.isDirectory()) {
        const err = new Error(`destination is a directory (EISDIR): ${dest}`);
        err.code = "EISDIR";
        throw err;
      }
      if (!destStat.isFile()) {
        const err = new Error(`destination is not a regular file: ${dest}`);
        err.code = "EINVAL";
        throw err;
      }
    }
    existing.push({ src, dest, existed: Boolean(destStat) });
  }

  let ownedBackupDir = null;
  const backupDir =
    options.backupDir ||
    (ownedBackupDir = fsOps.mkdtempSync(path.join(path.dirname(pairs[0].dest), ".fast-edit-backup-")));
  fsOps.mkdirSync(backupDir, { recursive: true });

  const prepared = [];
  try {
    for (let i = 0; i < existing.length; i += 1) {
      const item = existing[i];
      let backupPath = null;
      if (item.existed) {
        backupPath = path.join(backupDir, `${i}-${path.basename(item.dest)}`);
        fsOps.copyFileSync(item.dest, backupPath);
      }
      prepared.push({ ...item, backupPath });
    }

    const committed = [];
    try {
      for (const item of prepared) {
        fsOps.renameSync(item.src, item.dest);
        committed.push(item);
      }
    } catch (publishErr) {
      const rollbackErrors = [];
      for (let i = committed.length - 1; i >= 0; i -= 1) {
        const item = committed[i];
        try {
          if (item.existed && item.backupPath) {
            try {
              fsOps.renameSync(item.backupPath, item.dest);
            } catch {
              fsOps.copyFileSync(item.backupPath, item.dest);
            }
          } else {
            try {
              fsOps.unlinkSync(item.dest);
            } catch (unlinkErr) {
              if (!unlinkErr || unlinkErr.code !== "ENOENT") throw unlinkErr;
            }
          }
        } catch (rbErr) {
          rollbackErrors.push(`${item.dest}: ${rbErr.message}`);
        }
      }
      const msg = rollbackErrors.length
        ? `failed to publish artifacts (${publishErr.message}); rollback errors: ${rollbackErrors.join("; ")}`
        : `failed to publish artifacts (${publishErr.message}); rolled back ${committed.length} file(s)`;
      const wrapped = new Error(msg);
      wrapped.code = publishErr.code;
      wrapped.cause = publishErr;
      wrapped.exitCode = publishErr.exitCode || 1;
      throw wrapped;
    }
  } finally {
    if (ownedBackupDir) {
      fsOps.rmSync(ownedBackupDir, { recursive: true, force: true });
    }
  }
}

function main(argv) {
  const opts = parseArgs(argv);
  if (opts.help) {
    console.log(USAGE);
    process.exit(0);
  }
  if (opts.error) {
    console.error(`${opts.error}\n${USAGE}`);
    process.exit(2);
  }
  if (!opts.deckDir) {
    console.error(USAGE);
    process.exit(2);
  }

  const deckRoot = path.resolve(opts.deckDir);
  if (!fs.existsSync(path.join(deckRoot, "deck", "spec.yaml"))) {
    console.error(`Not a valid Open Deck Engine directory (missing deck/spec.yaml): ${deckRoot}`);
    process.exit(2);
  }

  const childEnv = buildChildEnv(process.env);
  if (opts.slide) {
    const check = validateSlideExists(deckRoot, opts.slide, childEnv);
    if (!check.ok) {
      console.error(check.message);
      process.exit(2);
    }
  }
  const distDir = path.join(deckRoot, "dist");
  const distExisted = fs.existsSync(distDir);
  fs.mkdirSync(distDir, { recursive: true });
  const stageDir = fs.mkdtempSync(path.join(distDir, ".fast-edit-stage-"));
  const stagedHtml = path.join(stageDir, "deck.html");
  const stagedPdf = path.join(stageDir, "deck.pdf");
  const finalHtml = path.join(distDir, "deck.html");
  const finalPdf = path.join(distDir, "deck.pdf");
  const previewPath = opts.slide ? path.join(deckRoot, "deck", `.preview-${opts.slide}.html`) : null;

  let succeeded = false;
  try {
    runStep("merge_notes", "python3", [path.join(deckRoot, "tools", "merge_notes.py")], deckRoot, childEnv);
    runStep(
      "build",
      "python3",
      [
        path.join(deckRoot, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        stageDir,
        "--strict",
      ],
      deckRoot,
      childEnv,
    );

    if (opts.slide) {
      const args = [path.join(deckRoot, "tools", "check_slide.py"), opts.slide];
      if (opts.skipBrowser) args.push("--skip-browser");
      if (opts.checkUrls) args.push("--check-urls");
      runStep(`check_slide(${opts.slide})`, "python3", args, deckRoot, childEnv);
    } else {
      const args = [path.join(deckRoot, "tools", "verify.py"), "--no-build", "--html", stagedHtml];
      if (opts.skipBrowser) args.push("--skip-browser");
      if (opts.checkUrls) args.push("--check-urls");
      runStep("verify", "python3", args, deckRoot, childEnv);
    }

    let stagedPdfReady = false;
    if (!opts.skipPdf && !opts.skipBrowser) {
      const exp = spawnSync(
        process.execPath,
        [
          path.join(deckRoot, "deck", "export_pdf.js"),
          "--final-only",
          stagedHtml,
          stagedPdf,
        ],
        { cwd: deckRoot, encoding: "utf8", env: childEnv },
      );
      if (exp.status === 0) {
        if (exp.stdout) process.stdout.write(exp.stdout);
        if (!fs.existsSync(stagedPdf)) {
          const err = new Error("fast-edit PDF export exited 0 without creating staged deck.pdf");
          err.exitCode = 1;
          throw err;
        }
        stagedPdfReady = true;
      } else {
        const errText = (exp.stderr || exp.stdout || "").trim();
        if (/Cannot locate playwright|Executable doesn't exist|Failed to launch/i.test(errText)) {
          console.warn(`WARN [fast-edit] skipped PDF export (${errText.split("\n")[0]})`);
        } else {
          const err = new Error(errText || "fast-edit failed during PDF export");
          err.exitCode = exp.status || 1;
          throw err;
        }
      }
    }

    const pairs = [{ src: stagedHtml, dest: finalHtml }];
    if (stagedPdfReady) {
      pairs.push({ src: stagedPdf, dest: finalPdf });
    }
    publishArtifacts(pairs, { backupDir: path.join(stageDir, "backup") });
    succeeded = true;
  } catch (err) {
    console.error(err.message);
    process.exitCode = err.exitCode || 1;
  } finally {
    if (previewPath && fs.existsSync(previewPath)) {
      fs.unlinkSync(previewPath);
    }
    fs.rmSync(stageDir, { recursive: true, force: true });
    if (!succeeded && !distExisted) {
      try {
        if (fs.existsSync(distDir) && fs.readdirSync(distDir).length === 0) {
          fs.rmdirSync(distDir);
        }
      } catch {}
    }
  }

  if (succeeded) {
    console.log(`fast-edit complete: ${finalHtml}`);
  }
}

function isDirectInvocation() {
  if (!process.argv[1]) return false;
  try {
    return fs.realpathSync(process.argv[1]) === SCRIPT_PATH;
  } catch {
    return path.resolve(process.argv[1]) === SCRIPT_PATH;
  }
}

if (isDirectInvocation()) {
  main(process.argv.slice(2));
}
