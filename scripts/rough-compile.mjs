#!/usr/bin/env node
/**
 * Zero-browser headless RoughJS compiler emitting clean SVG paths compatible with both HTML [data-draw] and Manim SVGMobject.
 * Usage: node scripts/rough-compile.mjs <spec.json> <out.svg>
 */
import fs from "node:fs";
import { resolveNodePackage } from "./node-resolve.mjs";

const rough = resolveNodePackage("roughjs");

function escapeXmlAttr(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

const [specPath, outPath] = process.argv.slice(2);
if (!specPath || !outPath) {
  console.error("usage: rough-compile.mjs <spec.json> <out.svg>");
  process.exit(2);
}

const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
const w = Number(spec.width ?? 1200);
const h = Number(spec.height ?? 620);
if (!Number.isFinite(w) || w <= 0 || !Number.isFinite(h) || h <= 0) {
  console.error("invalid width/height in rough spec");
  process.exit(1);
}
const gen = rough.generator({
  options: { seed: spec.seed || 42, roughness: spec.roughness ?? 1.5, bowing: spec.bowing ?? 1.3 },
});

const SUPPORTED_TYPES = new Set(["rect", "ellipse", "line", "curve", "path"]);
const shapes = spec.shapes;
if (!Array.isArray(shapes) || shapes.length === 0) {
  console.log(JSON.stringify({ ok: false, error: "rough spec must contain a non-empty shapes array" }));
  process.exit(1);
}

const lines = [`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid meet">`];
let pathCount = 0;
for (let idx = 0; idx < shapes.length; idx++) {
  const item = shapes[idx];
  if (!item || typeof item !== "object" || !SUPPORTED_TYPES.has(item.type)) {
    console.log(JSON.stringify({ ok: false, error: `unknown shape type "${item?.type}" at shapes[${idx}]` }));
    process.exit(1);
  }
  const opts = {
    stroke: item.stroke || "#071B33",
    strokeWidth: item.strokeWidth ?? 2.4,
    fill: item.fill || "none",
    fillStyle: item.fillStyle || "hachure",
    roughness: item.roughness ?? spec.roughness ?? 1.5,
    seed: item.seed ?? spec.seed ?? 42,
  };
  let drawable;
  if (item.type === "rect") drawable = gen.rectangle(item.x, item.y, item.w, item.h, opts);
  else if (item.type === "ellipse") drawable = gen.ellipse(item.cx, item.cy, item.w, item.h, opts);
  else if (item.type === "line") drawable = gen.line(item.x1, item.y1, item.x2, item.y2, opts);
  else if (item.type === "curve") drawable = gen.curve(item.points, opts);
  else if (item.type === "path") drawable = gen.path(item.d, opts);
  for (const p of gen.toPaths(drawable)) {
    pathCount += 1;
    const stroke = escapeXmlAttr(p.stroke || opts.stroke);
    const fill = escapeXmlAttr(p.fill || "none");
    const sw = escapeXmlAttr(p.strokeWidth || opts.strokeWidth);
    const cls = item.class ? ` class="${escapeXmlAttr(item.class)}"` : "";
    const draw = item.draw ? ` data-draw="1" pathLength="100"` : "";
    lines.push(
      `  <path d="${escapeXmlAttr(p.d)}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round"${cls}${draw}/>`,
    );
  }
}
if (pathCount === 0) {
  console.log(JSON.stringify({ ok: false, error: "rough spec emitted 0 SVG paths" }));
  process.exit(1);
}
lines.push("</svg>");
fs.writeFileSync(outPath, lines.join("\n") + "\n");
console.log(JSON.stringify({ ok: true, out: outPath, shapes: shapes.length, paths: pathCount }));
