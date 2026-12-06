#!/usr/bin/env node
/**
 * Track V3 Gate B: Renders an SVG at 1920x1080 in headless Chromium (CPU software rasterization)
 * showing Left=100% active state and Right=0.25 dimmed state on #FFFFFF for multimodal vision critic audit.
 */
import fs from "node:fs";
import path from "node:path";
import { launchChromium } from "./node-resolve.mjs";

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

const [svgPath, outPng] = process.argv.slice(2);
if (!svgPath || !outPng) {
  console.error("usage: qa-svg-render.mjs <in.svg> <out_qa.png>");
  process.exit(2);
}

const svgTxt = fs.readFileSync(svgPath, "utf8");
if (/<\?xml-stylesheet\b/i.test(svgTxt)) {
  console.log(JSON.stringify({ ok: false, error: `rejected unsafe/active SVG content in ${path.basename(svgPath)}: xml-stylesheet` }));
  process.exit(1);
}

const safeLabel = escapeHtml(path.basename(svgPath));

const browser = await launchChromium();
try {
  const page = await browser.newPage({ viewport: { width: 1920, height: 1080 } });
  const xmlAudit = await page.evaluate((rawSvg) => {
    const SVG_NS = "http://www.w3.org/2000/svg";
    const XLINK_NS = "http://www.w3.org/1999/xlink";
    const FORBIDDEN_TAGS = new Set([
      "script", "foreignobject", "iframe", "object", "embed",
      "applet", "image", "style", "animate", "animatetransform",
      "animatemotion", "animatecolor", "set", "discard", "handler",
      "audio", "video",
    ]);
    const UNSAFE_URI_RE = /^\s*(?:javascript|vbscript|data)\s*:/i;
    const EXTERNAL_URL_RE = /^\s*(?:https?|ftp|file)\s*:|^\s*\/\//i;
    const CSS_UNSAFE_RE = /@import|url\s*\(\s*["']?\s*(?:https?:|ftp:|file:|\/\/|data:|javascript:|vbscript:)|(?:javascript|vbscript|data)\s*:/i;

    const doc = new DOMParser().parseFromString(rawSvg, "application/xml");
    if (doc.getElementsByTagName("parsererror").length > 0) {
      return { ok: false, error: "malformed SVG XML" };
    }
    for (const child of Array.from(doc.childNodes)) {
      if (child.nodeType === 7 && String(child.target || "").toLowerCase() === "xml-stylesheet") {
        return { ok: false, error: "xml-stylesheet processing instruction forbidden in SVG" };
      }
    }
    const root = doc.documentElement;
    if (!root || root.localName !== "svg" || (root.namespaceURI !== null && root.namespaceURI !== SVG_NS)) {
      const got = root ? root.tagName : "none";
      return { ok: false, error: `root element must be lowercase <svg> in SVG namespace, got <${got}>` };
    }

    let needsNsNormalize = root.namespaceURI === null;
    const walk = [root];
    while (walk.length > 0) {
      const el = walk.pop();
      if (el.namespaceURI === null) {
        needsNsNormalize = true;
      } else if (el.namespaceURI !== SVG_NS) {
        return { ok: false, error: `forbidden SVG namespace "${el.namespaceURI}"` };
      }
      const tag = String(el.localName || "").toLowerCase();
      if (FORBIDDEN_TAGS.has(tag)) {
        return { ok: false, error: `forbidden <${tag}> element in SVG` };
      }
      for (const attr of Array.from(el.attributes)) {
        if (attr.namespaceURI === "http://www.w3.org/2000/xmlns/" || attr.name === "xmlns" || attr.name.startsWith("xmlns:")) {
          if (attr.name === "xmlns") {
            if (attr.value === "") {
              needsNsNormalize = true;
            } else if (attr.value !== SVG_NS) {
              return { ok: false, error: `forbidden SVG namespace "${attr.value}"` };
            }
          }
          if (attr.name.startsWith("xmlns:") && attr.value !== SVG_NS && attr.value !== XLINK_NS) {
            return { ok: false, error: `forbidden XML namespace declaration "${attr.name}=${attr.value}"` };
          }
          continue;
        }
        const attrName = String(attr.localName || attr.name).toLowerCase();
        if (attrName.startsWith("on")) {
          return { ok: false, error: `forbidden event handler attribute "${attrName}"` };
        }
        const val = String(attr.value || "").trim();
        if (UNSAFE_URI_RE.test(val) || EXTERNAL_URL_RE.test(val)) {
          return { ok: false, error: `forbidden URI scheme or external reference in attribute "${attrName}"` };
        }
        if ((attrName === "href" || attrName === "src") && !val.startsWith("#")) {
          return { ok: false, error: `external or non-fragment reference forbidden in "${attrName}"` };
        }
        if (CSS_UNSAFE_RE.test(val)) {
          return { ok: false, error: `forbidden CSS/URI pattern in attribute "${attrName}"` };
        }
      }
      for (const child of Array.from(el.children)) {
        walk.push(child);
      }
    }

    let normalizedSvg = rawSvg;
    if (needsNsNormalize) {
      const outDoc = document.implementation.createDocument(SVG_NS, "svg", null);
      const copyAttrs = (srcEl, dstEl) => {
        for (const attr of Array.from(srcEl.attributes)) {
          if (attr.name === "xmlns" || attr.namespaceURI === "http://www.w3.org/2000/xmlns/") continue;
          const ns = attr.prefix === "xlink" && !attr.namespaceURI ? XLINK_NS : attr.namespaceURI;
          if (ns) dstEl.setAttributeNS(ns, attr.name, attr.value);
          else dstEl.setAttribute(attr.name, attr.value);
        }
      };
      const cloneSubtree = (srcNode) => {
        if (srcNode.nodeType === 1) {
          const ns = srcNode.namespaceURI === null ? SVG_NS : srcNode.namespaceURI;
          const outEl = outDoc.createElementNS(ns, srcNode.localName);
          copyAttrs(srcNode, outEl);
          for (const ch of Array.from(srcNode.childNodes)) {
            const cloned = cloneSubtree(ch);
            if (cloned) outEl.appendChild(cloned);
          }
          return outEl;
        }
        if (srcNode.nodeType === 3 || srcNode.nodeType === 4 || srcNode.nodeType === 8) {
          return outDoc.importNode(srcNode, false);
        }
        return null;
      };
      copyAttrs(root, outDoc.documentElement);
      for (const ch of Array.from(root.childNodes)) {
        const cloned = cloneSubtree(ch);
        if (cloned) outDoc.documentElement.appendChild(cloned);
      }
      normalizedSvg = new XMLSerializer().serializeToString(outDoc.documentElement);
    }

    return { ok: true, normalizedSvg };
  }, svgTxt);

  if (!xmlAudit.ok) {
    console.log(JSON.stringify({ ok: false, error: `rejected unsafe/active SVG content in ${path.basename(svgPath)}: ${xmlAudit.error}` }));
    process.exitCode = 1;
  } else {
    const svgDataUri = `data:image/svg+xml;base64,${Buffer.from(xmlAudit.normalizedSvg, "utf8").toString("base64")}`;
    const html = `<!doctype html><html><head><style>
  html, body { margin:0; padding:0; width:1920px; height:1080px; background:#FFFFFF; font-family: sans-serif; color:#071B33; }
  .grid { display:grid; grid-template-columns: 1fr 1fr; width:1920px; height:1080px; }
  .cell { display:flex; flex-direction:column; align-items:center; justify-content:center; padding:64px; box-sizing:border-box; border-right:1px solid rgba(7,27,52,.16); }
  .cell:last-child { border-right:none; }
  .lbl { font-size:24px; font-weight:600; color:#566D85; margin-bottom:24px; }
  .box { width:760px; height:760px; display:flex; align-items:center; justify-content:center; }
  .box img { max-width:100%; max-height:100%; width:auto; height:auto; }
  .dim { opacity: 0.25; }
</style></head><body>
  <div class="grid">
    <div class="cell"><div class="lbl">100% Active (${safeLabel})</div><div class="box"><img src="${svgDataUri}" alt=""></div></div>
    <div class="cell"><div class="lbl">0.25 Dimmed Context Check</div><div class="box dim"><img src="${svgDataUri}" alt=""></div></div>
  </div>
</body></html>`;

    await page.setContent(html, { waitUntil: "load" });
    const renderCheck = await page.evaluate(async () => {
      const imgs = Array.from(document.querySelectorAll(".box img"));
      const states = [];
      for (const img of imgs) {
        try {
          await img.decode();
        } catch {}
        const rect = img.getBoundingClientRect();
        states.push({
          complete: img.complete,
          naturalWidth: img.naturalWidth,
          naturalHeight: img.naturalHeight,
          rectWidth: rect.width,
          rectHeight: rect.height,
        });
      }
      const allDecoded =
        imgs.length === 2 &&
        states.every(
          (s) =>
            s.complete &&
            s.naturalWidth > 0 &&
            s.naturalHeight > 0 &&
            s.rectWidth > 0 &&
            s.rectHeight > 0,
        );
      let nonWhitePixels = 0;
      let canvasError = null;
      if (allDecoded) {
        try {
          const activeImg = imgs[0];
          const rect = activeImg.getBoundingClientRect();
          const canvas = document.createElement("canvas");
          canvas.width = Math.min(760, Math.max(64, Math.round(rect.width)));
          canvas.height = Math.min(760, Math.max(64, Math.round(rect.height)));
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = "#FFFFFF";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          ctx.drawImage(activeImg, 0, 0, canvas.width, canvas.height);
          const data = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
          for (let i = 0; i < data.length; i += 4) {
            if (data[i] < 254 || data[i + 1] < 254 || data[i + 2] < 254) {
              nonWhitePixels += 1;
            }
          }
        } catch (err) {
          canvasError = String(err && err.message ? err.message : err);
        }
      }
      return { allDecoded, states, nonWhitePixels, canvasError };
    });

    if (!renderCheck.allDecoded || renderCheck.canvasError || renderCheck.nonWhitePixels === 0) {
      console.log(
        JSON.stringify({
          ok: false,
          error: !renderCheck.allDecoded
            ? "SVG failed to decode or produced zero dimensions in Chromium"
            : renderCheck.canvasError
              ? `canvas pixel inspection failed: ${renderCheck.canvasError}`
              : "SVG rendered completely blank (#FFFFFF) inside render box",
          images: renderCheck.states,
          non_white_pixels: renderCheck.nonWhitePixels,
        }),
      );
      process.exitCode = 1;
    } else {
      fs.mkdirSync(path.dirname(outPng), { recursive: true });
      await page.screenshot({ path: outPng });
      console.log(JSON.stringify({ ok: true, out: outPng, non_white_pixels: renderCheck.nonWhitePixels }));
    }
  }
} finally {
  await browser.close();
}
