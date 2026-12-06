import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");

function collectJsFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...collectJsFiles(full));
    else if (entry.isFile() && /\.(?:m?js)$/.test(entry.name)) out.push(full);
  }
  return out.sort();
}

const files = [
  ...collectJsFiles(path.join(REPO_ROOT, "bin")),
  ...collectJsFiles(path.join(REPO_ROOT, "engine")),
  ...collectJsFiles(path.join(REPO_ROOT, "scripts")),
];

for (const file of files) {
  execFileSync(process.execPath, ["--check", file], { stdio: "inherit" });
}
console.log(`Node syntax check passed (${files.length} files).`);
