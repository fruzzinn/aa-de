import test from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const BIN_PATH = path.join(REPO_ROOT, "bin", "aa-de.mjs");
const PKG = JSON.parse(fs.readFileSync(path.join(REPO_ROOT, "package.json"), "utf8"));
const _require = createRequire(import.meta.url);

const QR_PYTHON_DOCS_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 33 33"><rect width="33" height="33" fill="#ffffff"/><path fill="#000000" d="M4 4h1v1h-1zM5 4h1v1h-1zM6 4h1v1h-1zM7 4h1v1h-1zM8 4h1v1h-1zM9 4h1v1h-1zM10 4h1v1h-1zM14 4h1v1h-1zM17 4h1v1h-1zM18 4h1v1h-1zM19 4h1v1h-1zM22 4h1v1h-1zM23 4h1v1h-1zM24 4h1v1h-1zM25 4h1v1h-1zM26 4h1v1h-1zM27 4h1v1h-1zM28 4h1v1h-1zM4 5h1v1h-1zM10 5h1v1h-1zM13 5h1v1h-1zM18 5h1v1h-1zM19 5h1v1h-1zM22 5h1v1h-1zM28 5h1v1h-1zM4 6h1v1h-1zM6 6h1v1h-1zM7 6h1v1h-1zM8 6h1v1h-1zM10 6h1v1h-1zM12 6h1v1h-1zM15 6h1v1h-1zM20 6h1v1h-1zM22 6h1v1h-1zM24 6h1v1h-1zM25 6h1v1h-1zM26 6h1v1h-1zM28 6h1v1h-1zM4 7h1v1h-1zM6 7h1v1h-1zM7 7h1v1h-1zM8 7h1v1h-1zM10 7h1v1h-1zM13 7h1v1h-1zM16 7h1v1h-1zM18 7h1v1h-1zM22 7h1v1h-1zM24 7h1v1h-1zM25 7h1v1h-1zM26 7h1v1h-1zM28 7h1v1h-1zM4 8h1v1h-1zM6 8h1v1h-1zM7 8h1v1h-1zM8 8h1v1h-1zM10 8h1v1h-1zM13 8h1v1h-1zM16 8h1v1h-1zM17 8h1v1h-1zM18 8h1v1h-1zM19 8h1v1h-1zM22 8h1v1h-1zM24 8h1v1h-1zM25 8h1v1h-1zM26 8h1v1h-1zM28 8h1v1h-1zM4 9h1v1h-1zM10 9h1v1h-1zM14 9h1v1h-1zM15 9h1v1h-1zM16 9h1v1h-1zM18 9h1v1h-1zM19 9h1v1h-1zM22 9h1v1h-1zM28 9h1v1h-1zM4 10h1v1h-1zM5 10h1v1h-1zM6 10h1v1h-1zM7 10h1v1h-1zM8 10h1v1h-1zM9 10h1v1h-1zM10 10h1v1h-1zM12 10h1v1h-1zM14 10h1v1h-1zM16 10h1v1h-1zM18 10h1v1h-1zM20 10h1v1h-1zM22 10h1v1h-1zM23 10h1v1h-1zM24 10h1v1h-1zM25 10h1v1h-1zM26 10h1v1h-1zM27 10h1v1h-1zM28 10h1v1h-1zM12 11h1v1h-1zM15 11h1v1h-1zM17 11h1v1h-1zM19 11h1v1h-1zM20 11h1v1h-1zM4 12h1v1h-1zM5 12h1v1h-1zM6 12h1v1h-1zM8 12h1v1h-1zM9 12h1v1h-1zM10 12h1v1h-1zM11 12h1v1h-1zM12 12h1v1h-1zM16 12h1v1h-1zM17 12h1v1h-1zM18 12h1v1h-1zM21 12h1v1h-1zM22 12h1v1h-1zM26 12h1v1h-1zM11 13h1v1h-1zM13 13h1v1h-1zM15 13h1v1h-1zM16 13h1v1h-1zM20 13h1v1h-1zM21 13h1v1h-1zM22 13h1v1h-1zM28 13h1v1h-1zM6 14h1v1h-1zM8 14h1v1h-1zM9 14h1v1h-1zM10 14h1v1h-1zM11 14h1v1h-1zM12 14h1v1h-1zM14 14h1v1h-1zM15 14h1v1h-1zM16 14h1v1h-1zM17 14h1v1h-1zM21 14h1v1h-1zM24 14h1v1h-1zM26 14h1v1h-1zM27 14h1v1h-1zM28 14h1v1h-1zM7 15h1v1h-1zM13 15h1v1h-1zM14 15h1v1h-1zM16 15h1v1h-1zM17 15h1v1h-1zM19 15h1v1h-1zM22 15h1v1h-1zM27 15h1v1h-1zM5 16h1v1h-1zM6 16h1v1h-1zM7 16h1v1h-1zM10 16h1v1h-1zM11 16h1v1h-1zM12 16h1v1h-1zM14 16h1v1h-1zM15 16h1v1h-1zM16 16h1v1h-1zM17 16h1v1h-1zM19 16h1v1h-1zM21 16h1v1h-1zM22 16h1v1h-1zM25 16h1v1h-1zM27 16h1v1h-1zM28 16h1v1h-1zM5 17h1v1h-1zM6 17h1v1h-1zM7 17h1v1h-1zM9 17h1v1h-1zM11 17h1v1h-1zM13 17h1v1h-1zM14 17h1v1h-1zM15 17h1v1h-1zM20 17h1v1h-1zM21 17h1v1h-1zM22 17h1v1h-1zM25 17h1v1h-1zM28 17h1v1h-1zM4 18h1v1h-1zM10 18h1v1h-1zM11 18h1v1h-1zM12 18h1v1h-1zM17 18h1v1h-1zM20 18h1v1h-1zM22 18h1v1h-1zM23 18h1v1h-1zM26 18h1v1h-1zM27 18h1v1h-1zM28 18h1v1h-1zM5 19h1v1h-1zM6 19h1v1h-1zM7 19h1v1h-1zM8 19h1v1h-1zM9 19h1v1h-1zM11 19h1v1h-1zM13 19h1v1h-1zM16 19h1v1h-1zM17 19h1v1h-1zM18 19h1v1h-1zM19 19h1v1h-1zM22 19h1v1h-1zM24 19h1v1h-1zM27 19h1v1h-1zM4 20h1v1h-1zM6 20h1v1h-1zM10 20h1v1h-1zM11 20h1v1h-1zM13 20h1v1h-1zM14 20h1v1h-1zM15 20h1v1h-1zM16 20h1v1h-1zM17 20h1v1h-1zM20 20h1v1h-1zM21 20h1v1h-1zM22 20h1v1h-1zM23 20h1v1h-1zM24 20h1v1h-1zM25 20h1v1h-1zM12 21h1v1h-1zM17 21h1v1h-1zM18 21h1v1h-1zM20 21h1v1h-1zM24 21h1v1h-1zM25 21h1v1h-1zM27 21h1v1h-1zM28 21h1v1h-1zM4 22h1v1h-1zM5 22h1v1h-1zM6 22h1v1h-1zM7 22h1v1h-1zM8 22h1v1h-1zM9 22h1v1h-1zM10 22h1v1h-1zM12 22h1v1h-1zM17 22h1v1h-1zM18 22h1v1h-1zM19 22h1v1h-1zM20 22h1v1h-1zM22 22h1v1h-1zM24 22h1v1h-1zM25 22h1v1h-1zM27 22h1v1h-1zM28 22h1v1h-1zM4 23h1v1h-1zM10 23h1v1h-1zM12 23h1v1h-1zM17 23h1v1h-1zM20 23h1v1h-1zM24 23h1v1h-1zM25 23h1v1h-1zM27 23h1v1h-1zM28 23h1v1h-1zM4 24h1v1h-1zM6 24h1v1h-1zM7 24h1v1h-1zM8 24h1v1h-1zM10 24h1v1h-1zM12 24h1v1h-1zM13 24h1v1h-1zM14 24h1v1h-1zM17 24h1v1h-1zM20 24h1v1h-1zM21 24h1v1h-1zM22 24h1v1h-1zM23 24h1v1h-1zM24 24h1v1h-1zM25 24h1v1h-1zM4 25h1v1h-1zM6 25h1v1h-1zM7 25h1v1h-1zM8 25h1v1h-1zM10 25h1v1h-1zM14 25h1v1h-1zM17 25h1v1h-1zM19 25h1v1h-1zM20 25h1v1h-1zM23 25h1v1h-1zM24 25h1v1h-1zM25 25h1v1h-1zM26 25h1v1h-1zM4 26h1v1h-1zM6 26h1v1h-1zM7 26h1v1h-1zM8 26h1v1h-1zM10 26h1v1h-1zM12 26h1v1h-1zM13 26h1v1h-1zM14 26h1v1h-1zM17 26h1v1h-1zM19 26h1v1h-1zM21 26h1v1h-1zM24 26h1v1h-1zM28 26h1v1h-1zM4 27h1v1h-1zM10 27h1v1h-1zM12 27h1v1h-1zM13 27h1v1h-1zM16 27h1v1h-1zM17 27h1v1h-1zM18 27h1v1h-1zM19 27h1v1h-1zM20 27h1v1h-1zM21 27h1v1h-1zM24 27h1v1h-1zM25 27h1v1h-1zM27 27h1v1h-1zM4 28h1v1h-1zM5 28h1v1h-1zM6 28h1v1h-1zM7 28h1v1h-1zM8 28h1v1h-1zM9 28h1v1h-1zM10 28h1v1h-1zM12 28h1v1h-1zM15 28h1v1h-1zM16 28h1v1h-1zM17 28h1v1h-1zM18 28h1v1h-1zM20 28h1v1h-1zM21 28h1v1h-1zM23 28h1v1h-1zM27 28h1v1h-1zM28 28h1v1h-1z"/></svg>\n';

function makeTempDir(prefix) {
  return fs.mkdtempSync(path.join(os.tmpdir(), prefix));
}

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

function makeSymlinkedBin(tmpDir) {
  const binDir = path.join(tmpDir, "linked bin");
  fs.mkdirSync(binDir, { recursive: true });
  const linkPath = path.join(binDir, "aa-de");
  fs.symlinkSync(BIN_PATH, linkPath);
  return linkPath;
}

function runCli(binPath, args, { cwd, env } = {}) {
  return spawnSync(binPath, args, {
    cwd,
    env: env || process.env,
    encoding: "utf8",
  });
}

test("aa-de symlinked CLI handles --help, --version, doctor, and doctor --json from an external temp dir", () => {
  const tmp = makeTempDir("aa-de-cli-meta-");
  const workDir = path.join(tmp, "external workspace");
  fs.mkdirSync(workDir, { recursive: true });
  const cli = makeSymlinkedBin(tmp);

  try {
    const mode = fs.statSync(BIN_PATH).mode;
    assert.ok((mode & 0o111) !== 0, "bin/aa-de.mjs must be executable");

    const ver = runCli(cli, ["--version"], { cwd: workDir });
    assert.equal(ver.status, 0, ver.stderr);
    assert.equal(ver.stdout.trim(), PKG.version);

    const verShort = runCli(cli, ["-v"], { cwd: workDir });
    assert.equal(verShort.status, 0, verShort.stderr);
    assert.equal(verShort.stdout.trim(), PKG.version);

    const help = runCli(cli, ["--help"], { cwd: workDir });
    assert.equal(help.status, 0, help.stderr);
    assert.match(help.stdout, /init <dir>/);
    assert.match(help.stdout, /doctor \[--json\]/);

    const docHuman = runCli(cli, ["doctor"], { cwd: workDir });
    assert.equal(docHuman.status, 0, docHuman.stderr);
    assert.match(docHuman.stdout, /Node\.js >= 20/);
    assert.match(docHuman.stdout, /Python >= 3\.10/);
    assert.match(docHuman.stdout, /PyYAML/);

    const docJson = runCli(cli, ["doctor", "--json"], { cwd: workDir });
    assert.equal(docJson.status, 0, docJson.stderr);
    const parsed = JSON.parse(docJson.stdout);
    assert.equal(parsed.ok, true);
    assert.equal(parsed.core_ok, true);
    assert.equal(parsed.version, PKG.version);
    const byId = Object.fromEntries(parsed.checks.map((c) => [c.id, c]));
    assert.equal(byId.node.ok, true);
    assert.equal(byId.python3.ok, true);
    assert.equal(byId.pyyaml.ok, true);
    assert.ok(byId.chromium);
    assert.ok(byId.qr_decoders);
    assert.ok(byId.svg_renderers);
    assert.match(byId.qr_decoders.detail, /jsqr\+pngjs|zbarimg|cv2|pyzbar/);

    const noPyEnv = { ...process.env, PATH: path.dirname(process.execPath) };
    const docMissingPy = runCli(process.execPath, [cli, "doctor", "--json"], {
      cwd: workDir,
      env: noPyEnv,
    });
    assert.equal(docMissingPy.status, 1);
    const missingParsed = JSON.parse(docMissingPy.stdout);
    assert.equal(missingParsed.ok, false);
    assert.equal(missingParsed.core_ok, false);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de symlinked CLI executes full lifecycle (init -> build -> verify -> verify-qr -> fast-edit -> export) with spaces in deck path", () => {
  const tmp = makeTempDir("aa-de-cli-lifecycle-");
  const workDir = path.join(tmp, "outside folder");
  fs.mkdirSync(workDir, { recursive: true });
  const cli = makeSymlinkedBin(tmp);
  const deckRel = "My Space Talk";
  const deckAbs = path.join(workDir, deckRel);

  try {
    const initRes = runCli(
      cli,
      ["init", deckRel, "--title", "My Space Talk", "--brand-mode", "editorial-slate", "--no-host-assets"],
      { cwd: workDir },
    );
    assert.equal(initRes.status, 0, initRes.stderr);
    const initMeta = JSON.parse(initRes.stdout.trim());
    assert.equal(initMeta.ok, true);
    assert.ok(fs.existsSync(path.join(deckAbs, "deck", "spec.yaml")));

    const qrDir = path.join(deckAbs, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    fs.writeFileSync(path.join(qrDir, "join-qr.svg"), QR_PYTHON_DOCS_SVG, "utf8");
    fs.writeFileSync(
      path.join(deckAbs, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>My Space Talk</h1><img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="Docs QR"></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(deckAbs, "deck", "slides", "cover.css"),
      "#cover .qr-code { width: 240px; height: 240px; display: block; }\n",
      "utf8",
    );

    const buildRes = runCli(cli, ["build", deckRel], { cwd: workDir });
    assert.equal(buildRes.status, 0, buildRes.stderr);
    const builtHtml = path.join(deckAbs, "dist", "deck.html");
    assert.ok(fs.existsSync(builtHtml), "dist/deck.html must exist after build");
    assert.match(fs.readFileSync(builtHtml, "utf8"), /My Space Talk/);

    const buildFromInside = runCli(cli, ["build", "--strict"], { cwd: deckAbs });
    assert.equal(buildFromInside.status, 0, buildFromInside.stderr);

    const verifyRes = runCli(cli, ["verify", deckRel, "--skip-browser"], { cwd: workDir });
    assert.equal(verifyRes.status, 0, verifyRes.stdout + verifyRes.stderr);

    const verifyFromInside = runCli(cli, ["verify", "--skip-browser"], { cwd: deckAbs });
    assert.equal(verifyFromInside.status, 0, verifyFromInside.stdout + verifyFromInside.stderr);

    const qrRes = runCli(cli, ["verify-qr", deckRel, "--json"], { cwd: workDir });
    assert.equal(qrRes.status, 0, qrRes.stdout + qrRes.stderr);
    const qrParsed = JSON.parse(qrRes.stdout);
    assert.equal(qrParsed.ok, true);
    assert.equal(qrParsed.checked_count, 1);
    assert.equal(qrParsed.findings[0].payload, "https://docs.python.org/3/");
    assert.equal(qrParsed.findings[0].syntax_ok, true);

    const fastEditSkipRes = runCli(cli, ["fast-edit", deckRel, "--skip-browser"], { cwd: workDir });
    assert.equal(fastEditSkipRes.status, 0, fastEditSkipRes.stdout + fastEditSkipRes.stderr);
    assert.match(fastEditSkipRes.stdout, /fast-edit complete:/);

    if (hasPlaywright()) {
      const fastEditFull = runCli(cli, ["fast-edit", deckRel], { cwd: workDir });
      assert.equal(fastEditFull.status, 0, fastEditFull.stdout + fastEditFull.stderr);
      const pdfPath = path.join(deckAbs, "dist", "deck.pdf");
      assert.ok(fs.existsSync(pdfPath), "fast-edit should publish dist/deck.pdf when Chromium is present");

      const customPdf = path.join(workDir, "custom out.pdf");
      const exportRes = runCli(cli, ["export", deckRel, customPdf], { cwd: workDir });
      assert.equal(exportRes.status, 0, exportRes.stdout + exportRes.stderr);
      assert.ok(fs.existsSync(customPdf));
      const pdfHead = fs.readFileSync(customPdf).subarray(0, 8).toString("latin1");
      assert.match(pdfHead, /^%PDF-1\./);
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de export forwards default and override args without duplicating --final-only", () => {
  const tmp = makeTempDir("aa-de-cli-export-args-");
  const workDir = path.join(tmp, "work space");
  const deckDir = path.join(workDir, "Talk Deck");
  fs.mkdirSync(path.join(deckDir, "deck"), { recursive: true });
  fs.mkdirSync(path.join(deckDir, "dist"), { recursive: true });
  fs.writeFileSync(path.join(deckDir, "dist", "deck.html"), "<!doctype html><html></html>\n", "utf8");
  fs.writeFileSync(path.join(workDir, "alt slide.html"), "<!doctype html><html></html>\n", "utf8");
  fs.writeFileSync(
    path.join(deckDir, "deck", "export_pdf.js"),
    "console.log(JSON.stringify(process.argv.slice(2)));\n",
    "utf8",
  );
  const cli = makeSymlinkedBin(tmp);

  try {
    const defRes = runCli(cli, ["export", "Talk Deck"], { cwd: workDir });
    assert.equal(defRes.status, 0, defRes.stderr);
    assert.deepEqual(JSON.parse(defRes.stdout), [
      "--final-only",
      path.join(deckDir, "dist", "deck.html"),
      path.join(deckDir, "dist", "deck.pdf"),
    ]);

    const noDupRes = runCli(cli, ["export", "Talk Deck", "--final-only"], { cwd: workDir });
    assert.equal(noDupRes.status, 0, noDupRes.stderr);
    const noDupArgs = JSON.parse(noDupRes.stdout);
    assert.equal(noDupArgs.filter((a) => a === "--final-only").length, 1);

    const allStepsRes = runCli(cli, ["export", "Talk Deck", "--all-steps"], { cwd: workDir });
    assert.equal(allStepsRes.status, 0, allStepsRes.stderr);
    assert.deepEqual(JSON.parse(allStepsRes.stdout), [
      path.join(deckDir, "dist", "deck.html"),
      path.join(deckDir, "dist", "deck.pdf"),
    ]);

    const customBothRes = runCli(cli, ["export", "Talk Deck", "alt slide.html", "out deck.pdf"], { cwd: workDir });
    assert.equal(customBothRes.status, 0, customBothRes.stderr);
    assert.deepEqual(JSON.parse(customBothRes.stdout), [
      "--final-only",
      path.join(workDir, "alt slide.html"),
      path.join(workDir, "out deck.pdf"),
    ]);

    const insideRes = runCli(cli, ["export"], { cwd: deckDir });
    assert.equal(insideRes.status, 0, insideRes.stderr);
    assert.deepEqual(JSON.parse(insideRes.stdout), [
      "--final-only",
      path.join(deckDir, "dist", "deck.html"),
      path.join(deckDir, "dist", "deck.pdf"),
    ]);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de reports clear non-zero errors on unknown commands, missing args, and missing deck dirs", () => {
  const tmp = makeTempDir("aa-de-cli-errors-");
  const cli = makeSymlinkedBin(tmp);

  try {
    const unknown = runCli(cli, ["not-a-command"], { cwd: tmp });
    assert.equal(unknown.status, 2);
    assert.match(unknown.stderr, /Unknown command: not-a-command/);

    const initNoArg = runCli(cli, ["init"], { cwd: tmp });
    assert.equal(initNoArg.status, 2);
    assert.match(initNoArg.stderr, /Missing target directory/);

    const badDoctorFlag = runCli(cli, ["doctor", "--bogus"], { cwd: tmp });
    assert.equal(badDoctorFlag.status, 2);
    assert.match(badDoctorFlag.stderr, /Unknown option/);

    for (const sub of ["build", "verify", "fast-edit", "export", "verify-qr"]) {
      const missing = runCli(cli, [sub, "does-not-exist"], { cwd: tmp });
      assert.notEqual(missing.status, 0, `${sub} must fail for missing dir`);
      assert.match(missing.stderr, /not found/i);
    }

    const emptyDeck = path.join(tmp, "empty-dir");
    fs.mkdirSync(emptyDeck, { recursive: true });
    const missingScripts = runCli(cli, ["build", emptyDeck], { cwd: tmp });
    assert.equal(missingScripts.status, 1);
    assert.match(missingScripts.stderr, /Missing expected deck file/);

    const noHtmlDeck = path.join(tmp, "no-html-deck");
    fs.mkdirSync(path.join(noHtmlDeck, "deck"), { recursive: true });
    fs.writeFileSync(path.join(noHtmlDeck, "deck", "export_pdf.js"), "process.exit(0);\n", "utf8");
    const missingHtml = runCli(cli, ["export", noHtmlDeck], { cwd: tmp });
    assert.equal(missingHtml.status, 1);
    assert.match(missingHtml.stderr, /Missing HTML input/);

    const noPyEnv = { ...process.env, PATH: path.dirname(process.execPath) };
    const missingPy = runCli(process.execPath, [cli, "init", "no-py-deck"], { cwd: tmp, env: noPyEnv });
    assert.equal(missingPy.status, 1);
    assert.match(missingPy.stderr, /Missing required dependency: python3/);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("npm pack --dry-run --json includes required runtime/skill files and excludes tests, examples, and CI configs", () => {
  const res = spawnSync("npm", ["pack", "--dry-run", "--json"], {
    cwd: REPO_ROOT,
    encoding: "utf8",
  });
  assert.equal(res.status, 0, res.stderr);
  const packed = JSON.parse(res.stdout);
  assert.ok(Array.isArray(packed) && packed.length === 1);
  const entry = packed[0];
  assert.equal(entry.name, "aa-de");

  const paths = new Set(entry.files.map((f) => f.path));
  for (const required of [
    "package.json",
    "README.md",
    "LICENSE",
    "AGENTS.md",
    "bin/aa-de.mjs",
    "engine/build-v2.py",
    "engine/export_pdf.js",
    "engine/tools/verify.py",
    "engine/tools/decode_qr.mjs",
    "scripts/scaffold-deck.py",
    "scripts/fast-edit.mjs",
    "scripts/verify-qr.py",
    "skills/editorial-grammar/SKILL.md",
    "skills/rework-and-delivery/SKILL.md",
    "docs/GUIDE.md",
    "docs/recipes/editorial-photos.md",
    "docs/recipes/paperbanana-diagrams.md",
  ]) {
    assert.ok(paths.has(required), `packed tarball must include ${required}`);
  }

  for (const filePath of paths) {
    assert.ok(!filePath.startsWith("tests/"), `packed tarball must exclude tests/: ${filePath}`);
    assert.ok(!filePath.startsWith("examples/"), `packed tarball must exclude examples/: ${filePath}`);
    assert.ok(!filePath.startsWith(".github/"), `packed tarball must exclude .github/: ${filePath}`);
    assert.ok(!filePath.includes("__pycache__/"), `packed tarball must exclude __pycache__: ${filePath}`);
    assert.ok(!filePath.endsWith(".pyc"), `packed tarball must exclude .pyc: ${filePath}`);
    assert.notEqual(filePath, ".gitlab-ci.yml", "packed tarball must exclude .gitlab-ci.yml");
  }
});

test("skills preserve lean footprint, standalone CLI completeness, focus/inspection guidance, and deleted pruned files", () => {
  assert.equal(fs.existsSync(path.join(REPO_ROOT, "skills", "humanizer", "SKILL.md")), false);
  assert.equal(fs.existsSync(path.join(REPO_ROOT, "CLAUDE.md")), false);

  for (const rel of ["skills/editorial-grammar/SKILL.md", "skills/rework-and-delivery/SKILL.md"]) {
    const raw = fs.readFileSync(path.join(REPO_ROOT, rel), "utf8");
    const lines = raw.trimEnd().split("\n");
    assert.ok(lines.length <= 24, `${rel} must remain lean (got ${lines.length} lines)`);
    assert.equal(lines[0], "---", `${rel} must start with YAML frontmatter`);
    const endIdx = lines.indexOf("---", 1);
    assert.ok(endIdx > 1, `${rel} must close YAML frontmatter`);
    const fm = lines.slice(1, endIdx).join("\n");
    assert.match(fm, /^name:\s+[a-z0-9-]+$/m);
    assert.match(fm, /^description:\s+.+$/m);
    assert.match(raw, /npx aa-de /);
    assert.doesNotMatch(raw, /python3 scripts\//);
    assert.doesNotMatch(raw, /npm run fast-edit/);
  }

  const grammar = fs.readFileSync(path.join(REPO_ROOT, "skills", "editorial-grammar", "SKILL.md"), "utf8");
  for (const needle of [
    "npx aa-de init",
    "npx aa-de build",
    "npx aa-de verify",
    "npx aa-de export",
    "npx aa-de verify-qr",
    "npx aa-de fast-edit",
    "deck/spec.yaml",
    "deck/slides/<id>.html",
    "deck/slides/<id>.css",
    "deck/notes_parts/<id>.yaml",
    "data-focus",
    ".hl-focus",
    'marker-end="url(#arrow-blue)"',
    "#arrow-ink",
    "#arrow-teal",
    "#arrow-purple",
    "tools/arrows.js",
    ".hand-v2",
    ".ed-verdict",
    ".ed-parchment",
  ]) {
    assert.ok(grammar.includes(needle), `editorial-grammar SKILL.md missing ${needle}`);
  }

  const rework = fs.readFileSync(path.join(REPO_ROOT, "skills", "rework-and-delivery", "SKILL.md"), "utf8");
  for (const needle of ["tools/shoot.js", "tools/arrows.js", "full-resolution", "click-by-click"]) {
    assert.ok(rework.includes(needle), `rework-and-delivery SKILL.md missing ${needle}`);
  }
});

test("failed HTML-only aa-de build preserves the last good dist/deck.pdf", () => {
  const tmp = makeTempDir("aa-de-p1-pdf-preserve-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "preserve-talk");

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Preserve Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);

    const pdfPath = path.join(deckDir, "dist", "deck.pdf");
    if (hasPlaywright()) {
      const exp = runCli(cli, ["export", deckDir], { cwd: tmp });
      assert.equal(exp.status, 0, exp.stdout + exp.stderr);
    } else {
      fs.writeFileSync(pdfPath, "%PDF-1.5\n%last-good-pdf\n%%EOF\n", "latin1");
    }
    assert.ok(fs.existsSync(pdfPath), "dist/deck.pdf must exist before failing HTML-only build");
    const expectedHash = sha256File(pdfPath);
    const expectedSize = fs.statSync(pdfPath).size;

    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="canvas-v2"><header class="slide-head"><h1 style="color: red">Preserve Talk</h1></header></div>\n',
      "utf8",
    );

    const failedBuild = runCli(cli, ["build", deckDir], { cwd: tmp });
    assert.notEqual(failedBuild.status, 0, "strict build must fail on inline style warning");
    assert.ok(fs.existsSync(pdfPath), "dist/deck.pdf must be preserved after failed HTML-only build");
    assert.equal(sha256File(pdfPath), expectedHash);
    assert.equal(fs.statSync(pdfPath).size, expectedSize);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de verify catches violations after build --out preview.html and rejects stale HTML", () => {
  const tmp = makeTempDir("aa-de-p2-stale-verify-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "stale-talk");

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Stale Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);

    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="canvas-v2"><header class="slide-head"><h1>Stale Talk</h1></header><p class="tiny-note">Too small 12px text</p></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.css"),
      "#cover .tiny-note { font-size: 12px; }\n",
      "utf8",
    );

    const staleBeforeRebuild = runCli(cli, ["verify", deckDir, "--skip-browser"], { cwd: tmp });
    assert.notEqual(staleBeforeRebuild.status, 0, "verify must reject stale deck/index.html before rebuild");
    assert.match(staleBeforeRebuild.stdout + staleBeforeRebuild.stderr, /FAIL \[build\].*stale/i);

    const previewOut = path.join(deckDir, "deck", "preview.html");
    const previewBuild = runCli(cli, ["build", deckDir, "--out", previewOut], { cwd: tmp });
    assert.equal(previewBuild.status, 0, previewBuild.stdout + previewBuild.stderr);
    assert.ok(fs.existsSync(previewOut));

    if (hasPlaywright()) {
      const verifyBrowser = runCli(cli, ["verify", deckDir, "--require-browser"], { cwd: tmp });
      assert.notEqual(
        verifyBrowser.status,
        0,
        "verify --require-browser must not pass against stale deck/index.html after build --out preview.html",
      );
      assert.match(verifyBrowser.stdout + verifyBrowser.stderr, /FAIL \[font\].*12\.?0?px < 28px/);
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de verify-qr rejects deck subdirectories and preserves JSON error payloads", () => {
  const tmp = makeTempDir("aa-de-p2-qr-target-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "qr-talk");

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "QR Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    const qrDir = path.join(deckDir, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    fs.writeFileSync(path.join(qrDir, "join-qr.svg"), QR_PYTHON_DOCS_SVG, "utf8");
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>QR Talk</h1><img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="Docs QR"></div>\n',
      "utf8",
    );

    const subPlain = runCli(cli, ["verify-qr", path.join(deckDir, "deck")], { cwd: tmp });
    assert.notEqual(subPlain.status, 0, "verify-qr must reject <deck>/deck subdirectory");
    assert.match(subPlain.stderr, /not a deck root/i);

    const subJson = runCli(cli, ["verify-qr", path.join(deckDir, "deck"), "--json"], { cwd: tmp });
    assert.notEqual(subJson.status, 0, "verify-qr --json must exit non-zero for <deck>/deck");
    const subParsed = JSON.parse(subJson.stdout);
    assert.equal(subParsed.ok, false);
    assert.equal(subParsed.checked_count, 0);
    assert.ok(subParsed.fails.some((f) => /not a deck root/i.test(f)));

    const missingJson = runCli(cli, ["verify-qr", path.join(tmp, "no-such-deck"), "--json"], { cwd: tmp });
    assert.notEqual(missingJson.status, 0, "verify-qr --json must exit non-zero for missing path");
    const missingParsed = JSON.parse(missingJson.stdout);
    assert.equal(missingParsed.ok, false);
    assert.equal(missingParsed.checked_count, 0);
    assert.ok(missingParsed.fails.some((f) => /not found/i.test(f)));

    const arbitraryDir = path.join(tmp, "plain-dir");
    fs.mkdirSync(arbitraryDir, { recursive: true });
    const arbitraryJson = runCli(cli, ["verify-qr", arbitraryDir, "--json"], { cwd: tmp });
    assert.notEqual(arbitraryJson.status, 0);
    const arbitraryParsed = JSON.parse(arbitraryJson.stdout);
    assert.equal(arbitraryParsed.ok, false);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("fresh deck scaffolded inside an ESM (type: module) project succeeds in verify and export", () => {
  const tmp = makeTempDir("aa-de-p2-esm-parent-");
  const cli = makeSymlinkedBin(tmp);
  const esmProject = path.join(tmp, "esm-app");
  fs.mkdirSync(esmProject, { recursive: true });
  fs.writeFileSync(
    path.join(esmProject, "package.json"),
    JSON.stringify({ name: "esm-app", private: true, type: "module" }, null, 2) + "\n",
    "utf8",
  );
  const deckRel = "esm-talk";
  const deckAbs = path.join(esmProject, deckRel);

  try {
    const initRes = runCli(cli, ["init", deckRel, "--title", "ESM Talk", "--no-host-assets"], { cwd: esmProject });
    assert.equal(initRes.status, 0, initRes.stdout + initRes.stderr);

    const deckPkg = JSON.parse(fs.readFileSync(path.join(deckAbs, "package.json"), "utf8"));
    assert.equal(deckPkg.type, "commonjs");
    assert.equal(deckPkg.private, true);

    const buildRes = runCli(cli, ["build", deckRel], { cwd: esmProject });
    assert.equal(buildRes.status, 0, buildRes.stdout + buildRes.stderr);

    const cjsLoad = runCli(
      process.execPath,
      ["-e", `require(${JSON.stringify(path.join(deckAbs, "tools", "deckpage.js"))})`],
      { cwd: esmProject },
    );
    assert.equal(cjsLoad.status, 0, cjsLoad.stderr);

    const decodeHelp = runCli(process.execPath, [path.join(deckAbs, "tools", "decode_qr.mjs")], { cwd: esmProject });
    assert.equal(decodeHelp.status, 1);
    assert.match(decodeHelp.stderr, /Usage: node decode_qr\.mjs/);

    const qrRes = runCli(cli, ["verify-qr", deckRel, "--json"], { cwd: esmProject });
    assert.equal(qrRes.status, 0, qrRes.stdout + qrRes.stderr);

    if (hasPlaywright()) {
      const verifyRes = runCli(cli, ["verify", deckRel, "--require-browser"], { cwd: esmProject });
      assert.equal(verifyRes.status, 0, verifyRes.stdout + verifyRes.stderr);

      const exportRes = runCli(cli, ["export", deckRel], { cwd: esmProject });
      assert.equal(exportRes.status, 0, exportRes.stdout + exportRes.stderr);
      const pdfPath = path.join(deckAbs, "dist", "deck.pdf");
      assert.ok(fs.existsSync(pdfPath));
      assert.match(fs.readFileSync(pdfPath).subarray(0, 8).toString("latin1"), /^%PDF-1\./);
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de fast-edit handles --help and rejects invalid/incomplete options with zero file writes", () => {
  const tmp = makeTempDir("aa-de-p2-fast-edit-flags-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "fast-flags-talk");

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Fast Flags Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);

    const htmlPath = path.join(deckDir, "dist", "deck.html");
    const pdfPath = path.join(deckDir, "dist", "deck.pdf");
    const idxPath = path.join(deckDir, "deck", "index.html");
    fs.writeFileSync(pdfPath, "%PDF-1.5\n%sentinel\n%%EOF\n", "latin1");

    const baseHtmlHash = sha256File(htmlPath);
    const basePdfHash = sha256File(pdfPath);
    const baseIdxHash = sha256File(idxPath);

    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="canvas-v2"><header class="slide-head"><h1>Mutated Unbuilt Title</h1></header></div>\n',
      "utf8",
    );

    const assertUnchanged = (label) => {
      assert.equal(sha256File(htmlPath), baseHtmlHash, `${label}: dist/deck.html must not be modified`);
      assert.equal(sha256File(pdfPath), basePdfHash, `${label}: dist/deck.pdf must not be modified`);
      assert.equal(sha256File(idxPath), baseIdxHash, `${label}: deck/index.html must not be modified`);
    };

    const helpOnly = runCli(cli, ["fast-edit", "--help"], { cwd: tmp });
    assert.equal(helpOnly.status, 0, helpOnly.stderr);
    assert.match(helpOnly.stdout, /Usage: aa-de fast-edit/);
    assertUnchanged("fast-edit --help");

    const helpWithDir = runCli(cli, ["fast-edit", deckDir, "--help", "--skip-browser"], { cwd: tmp });
    assert.equal(helpWithDir.status, 0, helpWithDir.stderr);
    assert.match(helpWithDir.stdout, /Usage: aa-de fast-edit/);
    assertUnchanged("fast-edit <dir> --help --skip-browser");

    const unknownFlag = runCli(cli, ["fast-edit", deckDir, "--unknown-flag"], { cwd: tmp });
    assert.equal(unknownFlag.status, 2);
    assert.match(unknownFlag.stderr, /Unknown option: --unknown-flag/);
    assertUnchanged("fast-edit --unknown-flag");

    const missingSlideVal = runCli(cli, ["fast-edit", deckDir, "--slide"], { cwd: tmp });
    assert.equal(missingSlideVal.status, 2);
    assert.match(missingSlideVal.stderr, /Missing value for --slide/);
    assertUnchanged("fast-edit --slide");

    const emptySlideEq = runCli(cli, ["fast-edit", deckDir, "--slide="], { cwd: tmp });
    assert.equal(emptySlideEq.status, 2);
    assert.match(emptySlideEq.stderr, /Missing value for --slide/);
    assertUnchanged("fast-edit --slide=");

    const unknownSlide = runCli(cli, ["fast-edit", deckDir, "--slide=no-such-slide"], { cwd: tmp });
    assert.equal(unknownSlide.status, 2);
    assert.match(unknownSlide.stderr, /Unknown slide id "no-such-slide"/);
    assertUnchanged("fast-edit --slide=no-such-slide");
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de export recognizes existing deck directories whose names end in .pdf or .html", () => {
  const tmp = makeTempDir("aa-de-p2-export-ext-dir-");
  const cli = makeSymlinkedBin(tmp);

  try {
    for (const dirName of ["report.pdf", "slides.html"]) {
      assert.equal(
        runCli(cli, ["init", dirName, "--title", `Deck ${dirName}`, "--no-host-assets"], { cwd: tmp }).status,
        0,
      );
      assert.equal(runCli(cli, ["build", dirName], { cwd: tmp }).status, 0);

      const deckAbs = path.join(tmp, dirName);
      if (hasPlaywright()) {
        const expRes = runCli(cli, ["export", dirName], { cwd: tmp });
        assert.equal(expRes.status, 0, expRes.stdout + expRes.stderr);
        const outPdf = path.join(deckAbs, "dist", "deck.pdf");
        assert.ok(fs.existsSync(outPdf), `${dirName}/dist/deck.pdf must be created`);
        assert.match(fs.readFileSync(outPdf).subarray(0, 8).toString("latin1"), /^%PDF-1\./);
      } else {
        fs.writeFileSync(
          path.join(deckAbs, "deck", "export_pdf.js"),
          "console.log(JSON.stringify(process.argv.slice(2)));\n",
          "utf8",
        );
        const expRes = runCli(cli, ["export", dirName], { cwd: tmp });
        assert.equal(expRes.status, 0, expRes.stdout + expRes.stderr);
        assert.deepEqual(JSON.parse(expRes.stdout), [
          "--final-only",
          path.join(deckAbs, "dist", "deck.html"),
          path.join(deckAbs, "dist", "deck.pdf"),
        ]);
      }
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("aa-de verify rejects stale dist/deck.html when build --export-dir refreshes only deck/index.html and preview", () => {
  const tmp = makeTempDir("aa-de-r2-stale-dist-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "conference");
  const previewDir = path.join(deckDir, "preview");

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Conference", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="canvas-v2"><header class="slide-head"><h1>Conference</h1></header><p class="tiny-note">Too small 12px text</p></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.css"),
      "#cover .tiny-note { font-size: 12px; }\n",
      "utf8",
    );
    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);

    const distHtml = path.join(deckDir, "dist", "deck.html");
    const staleDistHash = sha256File(distHtml);

    if (hasPlaywright()) {
      const explicitBad = runCli(cli, ["verify", deckDir, "--html", distHtml, "--require-browser"], { cwd: tmp });
      assert.notEqual(explicitBad.status, 0);
      assert.match(explicitBad.stdout + explicitBad.stderr, /FAIL \[font\].*12\.?0?px < 28px/);
    }

    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="canvas-v2"><header class="slide-head"><h1>Conference</h1></header><p class="body-note">Legible 32px text</p></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.css"),
      "#cover .body-note { font-size: 32px; }\n",
      "utf8",
    );

    const previewBuild = runCli(cli, ["build", deckDir, "--export-dir", previewDir], { cwd: tmp });
    assert.equal(previewBuild.status, 0, previewBuild.stdout + previewBuild.stderr);
    assert.equal(sha256File(distHtml), staleDistHash, "preview export must leave dist/deck.html untouched");
    assert.ok(fs.existsSync(path.join(previewDir, "deck.html")));

    const staleSkip = runCli(cli, ["verify", deckDir, "--skip-browser"], { cwd: tmp });
    assert.notEqual(staleSkip.status, 0, "default verify must fail when dist/deck.html is stale");
    assert.match(staleSkip.stdout + staleSkip.stderr, /FAIL \[build\].*stale dist\/deck\.html/i);

    if (hasPlaywright()) {
      const staleBrowser = runCli(cli, ["verify", deckDir, "--require-browser"], { cwd: tmp });
      assert.notEqual(staleBrowser.status, 0, "default verify --require-browser must reject stale dist/deck.html");
      const out = staleBrowser.stdout + staleBrowser.stderr;
      assert.match(out, /FAIL \[build\].*stale dist\/deck\.html/i);
      assert.match(out, /FAIL \[font\].*12\.?0?px < 28px/);

      const previewOk = runCli(
        cli,
        ["verify", deckDir, "--html", path.join(previewDir, "deck.html"), "--require-browser"],
        { cwd: tmp },
      );
      assert.equal(previewOk.status, 0, previewOk.stdout + previewOk.stderr);
    }

    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);
    const rebuiltVerify = runCli(
      cli,
      ["verify", deckDir, hasPlaywright() ? "--require-browser" : "--skip-browser"],
      { cwd: tmp },
    );
    assert.equal(rebuiltVerify.status, 0, rebuiltVerify.stdout + rebuiltVerify.stderr);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("notes-only edits invalidate deck-source-sha256 until rebuilt", () => {
  const tmp = makeTempDir("aa-de-r2-notes-stale-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "notes-talk");
  const distHtml = path.join(deckDir, "dist", "deck.html");
  const idxHtml = path.join(deckDir, "deck", "index.html");
  const partPath = path.join(deckDir, "deck", "notes_parts", "cover.yaml");
  const notesYamlPath = path.join(deckDir, "deck", "notes.yaml");
  const browserFlag = hasPlaywright() ? "--require-browser" : "--skip-browser";

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Notes Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);
    assert.equal(runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp }).status, 0);

    const updatedSentence = "Fresh spoken sentence for the audience.";
    fs.writeFileSync(
      partPath,
      `notes:\n  - - "▸ Cover opens."\n    - "${updatedSentence}"\n`,
      "utf8",
    );

    const staleDefault = runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp });
    assert.notEqual(staleDefault.status, 0, "default verify must reject stale HTML after notes_parts edit");
    assert.match(staleDefault.stdout + staleDefault.stderr, /FAIL \[build\].*stale/i);

    const staleExplicit = runCli(cli, ["verify", deckDir, "--html", distHtml, browserFlag], { cwd: tmp });
    assert.notEqual(staleExplicit.status, 0, "verify --html dist/deck.html must reject stale HTML after notes_parts edit");
    assert.match(staleExplicit.stdout + staleExplicit.stderr, /FAIL \[build\].*stale/i);

    const staleIdx = runCli(cli, ["verify", deckDir, "--html", idxHtml, "--skip-browser"], { cwd: tmp });
    assert.notEqual(staleIdx.status, 0, "verify --html deck/index.html must reject stale HTML after notes_parts edit");
    assert.match(staleIdx.stdout + staleIdx.stderr, /FAIL \[build\].*stale/i);

    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);
    const freshDefault = runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp });
    assert.equal(freshDefault.status, 0, freshDefault.stdout + freshDefault.stderr);
    const freshExplicit = runCli(cli, ["verify", deckDir, "--html", distHtml, browserFlag], { cwd: tmp });
    assert.equal(freshExplicit.status, 0, freshExplicit.stdout + freshExplicit.stderr);
    assert.match(fs.readFileSync(distHtml, "utf8"), new RegExp(updatedSentence));

    fs.rmSync(partPath);
    const directBuild = spawnSync(
      "python3",
      [
        path.join(deckDir, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(deckDir, "dist"),
        "--strict",
      ],
      { cwd: deckDir, encoding: "utf8" },
    );
    assert.equal(directBuild.status, 0, directBuild.stderr);
    assert.equal(runCli(cli, ["verify", deckDir, "--skip-browser"], { cwd: tmp }).status, 0);

    const mergedSentence = "Direct notes yaml spoken revision.";
    fs.writeFileSync(
      notesYamlPath,
      `cover:\n  notes:\n    - - "▸ Cover opens."\n      - "${mergedSentence}"\n`,
      "utf8",
    );
    const staleMerged = runCli(cli, ["verify", deckDir, "--html", distHtml, "--skip-browser"], { cwd: tmp });
    assert.notEqual(staleMerged.status, 0, "verify must reject stale HTML after direct deck/notes.yaml edit");
    assert.match(staleMerged.stdout + staleMerged.stderr, /FAIL \[build\].*stale/i);

    const directRebuild = spawnSync(
      "python3",
      [
        path.join(deckDir, "deck", "build.py"),
        "--export",
        "--html-only",
        "--export-dir",
        path.join(deckDir, "dist"),
        "--strict",
      ],
      { cwd: deckDir, encoding: "utf8" },
    );
    assert.equal(directRebuild.status, 0, directRebuild.stderr);
    const freshMerged = runCli(cli, ["verify", deckDir, "--html", distHtml, "--skip-browser"], { cwd: tmp });
    assert.equal(freshMerged.status, 0, freshMerged.stdout + freshMerged.stderr);
    assert.match(fs.readFileSync(distHtml, "utf8"), new RegExp(mergedSentence));
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("unlisted draft slides with unfinished QR references do not fail build, verify, or verify-qr", () => {
  const tmp = makeTempDir("aa-de-r2-unlisted-draft-qr-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "draft-qr-talk");
  const distHtml = path.join(deckDir, "dist", "deck.html");
  const browserFlag = hasPlaywright() ? "--require-browser" : "--skip-browser";

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Draft QR Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    const qrDir = path.join(deckDir, "deck", "assets", "qr");
    fs.mkdirSync(qrDir, { recursive: true });
    fs.writeFileSync(path.join(qrDir, "join-qr.svg"), QR_PYTHON_DOCS_SVG, "utf8");
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="stage-minimal"><h1>Draft QR Talk</h1><img class="qr-code" src="assets/qr/join-qr.svg" data-qr-url="https://docs.python.org/3/" alt="Docs QR"></div>\n',
      "utf8",
    );
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.css"),
      "#cover .qr-code { width: 240px; height: 240px; display: block; }\n",
      "utf8",
    );
    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "unlisted-draft.html"),
      '<div class="stage-minimal"><h2>Unlisted Draft</h2><img class="qr-code" src="assets/qr/missing-unfinished-qr.svg" data-qr-url="http://localhost:3000/todo" alt="Draft QR"></div>\n',
      "utf8",
    );

    const buildRes = runCli(cli, ["build", deckDir], { cwd: tmp });
    assert.equal(buildRes.status, 0, buildRes.stdout + buildRes.stderr);

    const verifyDefault = runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp });
    assert.equal(verifyDefault.status, 0, verifyDefault.stdout + verifyDefault.stderr);

    const verifyExplicit = runCli(cli, ["verify", deckDir, "--html", distHtml, browserFlag], { cwd: tmp });
    assert.equal(verifyExplicit.status, 0, verifyExplicit.stdout + verifyExplicit.stderr);

    const qrRes = runCli(cli, ["verify-qr", deckDir, "--json"], { cwd: tmp });
    assert.equal(qrRes.status, 0, qrRes.stdout + qrRes.stderr);
    const qrParsed = JSON.parse(qrRes.stdout);
    assert.equal(qrParsed.ok, true);
    assert.equal(qrParsed.checked_count, 1);

    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "unlisted-draft-after-build.html"),
      '<div class="stage-minimal"><img class="qr-code" src="assets/qr/another-missing-qr.svg" alt="Draft"></div>\n',
      "utf8",
    );
    const verifyAfterUnlisted = runCli(cli, ["verify", deckDir, "--skip-browser"], { cwd: tmp });
    assert.equal(verifyAfterUnlisted.status, 0, verifyAfterUnlisted.stdout + verifyAfterUnlisted.stderr);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("direct tools/verify.py without --no-build preserves dist/deck.html on strict build and browser failures", () => {
  const tmp = makeTempDir("aa-de-r3-direct-verify-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "direct-talk");
  const distHtml = path.join(deckDir, "dist", "deck.html");
  const idxHtml = path.join(deckDir, "deck", "index.html");
  const verifyPy = path.join(deckDir, "tools", "verify.py");

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Direct Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);

    const goodDistHash = sha256File(distHtml);
    const goodIdxHash = sha256File(idxHtml);

    fs.writeFileSync(
      path.join(deckDir, "deck", "slides", "cover.html"),
      '<div class="canvas-v2"><header class="slide-head"><h1 style="color: red">Direct Talk</h1></header></div>\n',
      "utf8",
    );
    const lintFail = spawnSync("python3", [verifyPy, "--skip-browser"], { cwd: deckDir, encoding: "utf8" });
    assert.notEqual(lintFail.status, 0, "direct verify.py --skip-browser must fail on inline style");
    assert.match(lintFail.stdout + lintFail.stderr, /FAIL \[(?:build|css)\]/);
    assert.ok(fs.existsSync(distHtml), "dist/deck.html must not be deleted on failed direct verify.py");
    assert.equal(sha256File(distHtml), goodDistHash, "dist/deck.html must stay byte-for-byte unchanged on lint failure");
    assert.equal(sha256File(idxHtml), goodIdxHash, "deck/index.html must stay byte-for-byte unchanged on lint failure");

    if (hasPlaywright()) {
      fs.writeFileSync(
        path.join(deckDir, "deck", "slides", "cover.html"),
        '<div class="canvas-v2"><header class="slide-head"><h1>Direct Talk</h1></header><p class="tiny-note">Rejected 12px text</p></div>\n',
        "utf8",
      );
      fs.writeFileSync(
        path.join(deckDir, "deck", "slides", "cover.css"),
        "#cover .tiny-note { font-size: 12px; }\n",
        "utf8",
      );
      const browserFail = spawnSync("python3", [verifyPy, "--require-browser"], { cwd: deckDir, encoding: "utf8" });
      assert.notEqual(browserFail.status, 0, "direct verify.py --require-browser must fail on 12px font gate");
      assert.match(browserFail.stdout + browserFail.stderr, /FAIL \[font\].*12\.?0?px < 28px/);
      assert.ok(fs.existsSync(distHtml), "dist/deck.html must still exist after failed direct browser verify");
      assert.equal(sha256File(distHtml), goodDistHash, "dist/deck.html must not be overwritten on failed direct verify");
      assert.equal(sha256File(idxHtml), goodIdxHash, "deck/index.html must not be overwritten on failed direct verify");
      assert.doesNotMatch(fs.readFileSync(distHtml, "utf8"), /Rejected 12px text/);
    }
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test("CSS @import edits invalidate deck-source-sha256 while unimported draft CSS is ignored", () => {
  const tmp = makeTempDir("aa-de-r3-css-import-");
  const cli = makeSymlinkedBin(tmp);
  const deckDir = path.join(tmp, "import-talk");
  const distHtml = path.join(deckDir, "dist", "deck.html");
  const previewDir = path.join(deckDir, "preview");
  const deckCssPath = path.join(deckDir, "deck", "deck.css");
  const supportCssPath = path.join(deckDir, "deck", "slides", "support.css");
  const nestedCssPath = path.join(deckDir, "deck", "slides", "nested-support.css");
  const draftCssPath = path.join(deckDir, "deck", "slides", "unlisted-draft.css");
  const browserFlag = hasPlaywright() ? "--require-browser" : "--skip-browser";

  try {
    assert.equal(
      runCli(cli, ["init", deckDir, "--title", "Import Talk", "--no-host-assets"], { cwd: tmp }).status,
      0,
    );
    fs.writeFileSync(nestedCssPath, ".nested-token { letter-spacing: 0.01em; }\n", "utf8");
    fs.writeFileSync(
      supportCssPath,
      '@import "nested-support.css";\n.support-accent { border-radius: 4px; }\n',
      "utf8",
    );
    fs.writeFileSync(draftCssPath, ".draft-only { opacity: 0.5; }\n", "utf8");
    const origDeckCss = fs.readFileSync(deckCssPath, "utf8");
    fs.writeFileSync(deckCssPath, `@import "slides/support.css";\n${origDeckCss}`, "utf8");

    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);
    const cleanVerify = runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp });
    assert.equal(cleanVerify.status, 0, cleanVerify.stdout + cleanVerify.stderr);

    fs.writeFileSync(draftCssPath, ".draft-only { opacity: 0.2; }\n", "utf8");
    const afterDraftCss = runCli(cli, ["verify", deckDir, "--skip-browser"], { cwd: tmp });
    assert.equal(afterDraftCss.status, 0, "editing unimported draft CSS must not invalidate deck-source-sha256");

    const staleDistHash = sha256File(distHtml);
    fs.writeFileSync(
      supportCssPath,
      '@import "nested-support.css";\n.support-accent { border-radius: 12px; }\n',
      "utf8",
    );
    const previewBuild = runCli(cli, ["build", deckDir, "--export-dir", previewDir], { cwd: tmp });
    assert.equal(previewBuild.status, 0, previewBuild.stdout + previewBuild.stderr);
    assert.equal(sha256File(distHtml), staleDistHash);

    const staleDefault = runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp });
    assert.notEqual(staleDefault.status, 0, "default verify must reject stale dist/deck.html after imported CSS edit");
    assert.match(staleDefault.stdout + staleDefault.stderr, /FAIL \[build\].*stale dist\/deck\.html/i);

    const staleExplicit = runCli(cli, ["verify", deckDir, "--html", distHtml, browserFlag], { cwd: tmp });
    assert.notEqual(staleExplicit.status, 0, "explicit verify of dist/deck.html must reject stale imported CSS");
    assert.match(staleExplicit.stdout + staleExplicit.stderr, /FAIL \[build\].*stale built HTML/i);

    const freshPreview = runCli(
      cli,
      ["verify", deckDir, "--html", path.join(previewDir, "deck.html"), browserFlag],
      { cwd: tmp },
    );
    assert.equal(freshPreview.status, 0, freshPreview.stdout + freshPreview.stderr);

    assert.equal(runCli(cli, ["build", deckDir], { cwd: tmp }).status, 0);
    const rebuiltVerify = runCli(cli, ["verify", deckDir, browserFlag], { cwd: tmp });
    assert.equal(rebuiltVerify.status, 0, rebuiltVerify.stdout + rebuiltVerify.stderr);

    fs.writeFileSync(nestedCssPath, ".nested-token { letter-spacing: 0.04em; }\n", "utf8");
    const staleNested = runCli(cli, ["verify", deckDir, "--skip-browser"], { cwd: tmp });
    assert.notEqual(staleNested.status, 0, "transitive nested CSS @import edit must invalidate deck-source-sha256");
    assert.match(staleNested.stdout + staleNested.stderr, /FAIL \[build\].*stale dist\/deck\.html/i);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});
