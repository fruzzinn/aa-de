#!/usr/bin/env node
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const dp = require("./deckpage");

const args = dp.parseArgs(process.argv.slice(2), {
  deck: "deck/index.html",
  out: "build/qa/clipback.json",
  shots: "build/qa",
  slides: "",
  timeout: "20000",
});

(async () => {
  const timeout = Number(args.timeout) || 20000;
  const filter = args.slides ? new Set(String(args.slides).split(",").filter(Boolean)) : null;
  const { browser, context } = await dp.launch();
  const report = { ok: true, deck: args.deck, checked: 0, errors: [], slides: [] };

  try {
    const probePage = await context.newPage();
    await probePage.goto(dp.fileUrl(args.deck) + "#1.1", { waitUntil: "load", timeout });
    await probePage.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
    const allSlides = await dp.staticSlides(probePage);
    const clipMetaBySlide = await probePage.evaluate(() => {
      const out = {};
      for (const sec of document.querySelectorAll("section.slide")) {
        const rawSteps = Number(sec.dataset.steps);
        const slideSteps = Number.isSafeInteger(rawSteps) && rawSteps >= 1 ? rawSteps : 1;
        const videos = [...sec.querySelectorAll("video.clip, video[data-clip]")];
        const validClips = [];
        const invalidClips = [];
        const duplicateClips = [];
        const seen = new Set();
        for (const v of videos) {
          const rawClip = v.getAttribute("data-clip");
          const rawStr = rawClip == null ? "" : String(rawClip);
          if (!/^[1-9]\d*$/.test(rawStr)) {
            invalidClips.push({ raw: rawClip, step: null, reason: `invalid clip step ${JSON.stringify(rawClip)}` });
            continue;
          }
          const stepNum = Number(rawStr);
          if (!Number.isSafeInteger(stepNum) || stepNum < 1 || stepNum > slideSteps) {
            invalidClips.push({ raw: rawClip, step: stepNum, reason: `clip step ${stepNum} out of range 1..${slideSteps}` });
            continue;
          }
          if (seen.has(stepNum)) {
            duplicateClips.push({ step: stepNum, reason: `duplicate clip declaration for step ${stepNum}` });
            continue;
          }
          seen.add(stepNum);
          validClips.push(stepNum);
        }
        validClips.sort((a, b) => a - b);
        if (videos.length > 0) {
          out[sec.id] = { validClips, invalidClips, duplicateClips };
        }
      }
      return out;
    });
    await probePage.close();

    for (let slideIdx = 0; slideIdx < allSlides.length; slideIdx++) {
      const sl = allSlides[slideIdx];
      if (filter && !filter.has(sl.id)) continue;
      const meta = clipMetaBySlide[sl.id];
      if (!meta) continue;

      for (const bad of meta.invalidClips) {
        report.ok = false;
        const msg = `${sl.id}: ${bad.reason}`;
        report.errors.push(msg);
        report.slides.push({ id: sl.id, step: bad.step, ok: false, error: msg });
      }
      for (const dup of meta.duplicateClips) {
        report.ok = false;
        const msg = `${sl.id}: ${dup.reason}`;
        report.errors.push(msg);
        report.slides.push({ id: sl.id, step: dup.step, ok: false, error: msg });
      }

      const clipSteps = meta.validClips;
      if (!clipSteps.length) continue;

      for (const s of clipSteps) {
        report.checked += 1;
        const page = await context.newPage();
        try {
          await page.goto(dp.fileUrl(args.deck) + `#${encodeURIComponent(sl.id)}.${s}`, { waitUntil: "load", timeout });
          await page.waitForFunction(() => window.deck && typeof window.deck.go === "function", null, { timeout });
          await page.evaluate(() => Promise.resolve(window.deck.ready && window.deck.ready()));

          if (s < sl.steps || slideIdx < allSlides.length - 1) {
            await page.keyboard.press("ArrowRight");
            await page.evaluate(() => Promise.resolve(window.deck.ready && window.deck.ready()));
            await page.waitForTimeout(200);
            await page.keyboard.press("ArrowLeft");
            await page.evaluate(() => Promise.resolve(window.deck.ready && window.deck.ready()));
            await page.waitForTimeout(250);
          } else if (s > 1 || slideIdx > 0) {
            await page.keyboard.press("ArrowLeft");
            await page.evaluate(() => Promise.resolve(window.deck.ready && window.deck.ready()));
            await page.waitForTimeout(200);
            await page.keyboard.press("ArrowRight");
            await page.evaluate(() => Promise.resolve(window.deck.ready && window.deck.ready()));
            await page.waitForTimeout(250);
          } else {
            await page.keyboard.press("Escape");
            await page.waitForTimeout(150);
            await page.keyboard.press("Enter");
            await page.evaluate(() => Promise.resolve(window.deck.ready && window.deck.ready()));
            await page.waitForTimeout(250);
          }

          await page.evaluate(async (stepNum) => {
            const sec = document.querySelector("section.slide.is-active");
            if (!sec) return;
            const targetVid = sec.querySelector(`video.clip[data-clip="${stepNum}"]`);
            if (targetVid && targetVid.readyState < 2 && !targetVid.error) {
              await new Promise((resolve) => {
                const done = () => {
                  targetVid.removeEventListener("loadeddata", done);
                  targetVid.removeEventListener("error", done);
                  resolve();
                };
                targetVid.addEventListener("loadeddata", done, { once: true });
                targetVid.addEventListener("error", done, { once: true });
                setTimeout(done, 3000);
              });
            }
            const targetImg = sec.querySelector(`img.clip-poster[data-poster-for="${stepNum}"]`);
            if (targetImg && !targetImg.complete) {
              await new Promise((resolve) => {
                const done = () => {
                  targetImg.removeEventListener("load", done);
                  targetImg.removeEventListener("error", done);
                  resolve();
                };
                targetImg.addEventListener("load", done, { once: true });
                targetImg.addEventListener("error", done, { once: true });
                setTimeout(done, 3000);
              });
            }
          }, s);

          const state = await page.evaluate(async ([sid, stepNum]) => {
            const sec = document.getElementById(sid);
            if (!sec) return { active: false, layer: "none", shownMediaOk: false, videoOk: false, posterOk: false, allSourcesOk: false, sourceChecks: [] };
            const vid = sec.querySelector("video.clip.is-shown");
            const img = sec.querySelector("img.clip-poster.is-shown");
            const targetVid = sec.querySelector(`video.clip[data-clip="${stepNum}"]`);
            const targetImg = sec.querySelector(`img.clip-poster[data-poster-for="${stepNum}"]`);
            const isVideoOk = (v) => Boolean(v && !v.error && v.readyState >= 2 && v.videoWidth > 0 && v.videoHeight > 0);
            const isImgOk = (im) => Boolean(im && im.complete && im.naturalWidth > 0 && im.naturalHeight > 0);
            const layer = img ? "poster" : (vid ? "video" : "none");
            const shownMediaOk = layer === "poster" ? isImgOk(img) : (layer === "video" ? isVideoOk(vid) : false);

            const sourceSpecs = [];
            if (targetVid) {
              for (const el of targetVid.querySelectorAll("source")) {
                sourceSpecs.push({
                  src: el.getAttribute("src") || "",
                  resolved: el.src || "",
                  type: el.getAttribute("type") || "",
                  hasTypeAttr: el.hasAttribute("type"),
                  fromSourceEl: true,
                });
              }
              if (targetVid.hasAttribute("src")) {
                sourceSpecs.push({
                  src: targetVid.getAttribute("src") || "",
                  resolved: targetVid.src || "",
                  type: "",
                  hasTypeAttr: false,
                  fromSourceEl: false,
                });
              }
            }

            const sourceChecks = [];
            for (const spec of sourceSpecs) {
              if (!spec.resolved) {
                sourceChecks.push({ src: spec.src, type: spec.type, ok: false, error: "empty source URL" });
                continue;
              }
              const probe = document.createElement("video");
              probe.muted = true;
              probe.playsInline = true;
              probe.preload = "auto";
              if (spec.hasTypeAttr) {
                const declType = spec.type.trim();
                const support = declType ? probe.canPlayType(declType) : "";
                if (!support) {
                  sourceChecks.push({
                    src: spec.src,
                    type: spec.type,
                    canPlayType: support,
                    ok: false,
                    error: `unsupported or invalid MIME type ${JSON.stringify(spec.type)}`,
                  });
                  continue;
                }
              }
              let sEl = null;
              if (spec.fromSourceEl) {
                sEl = document.createElement("source");
                sEl.src = spec.resolved;
                if (spec.type) sEl.type = spec.type;
                probe.appendChild(sEl);
              } else {
                probe.src = spec.resolved;
              }
              const check = await new Promise((resolve) => {
                let settled = false;
                let timer = null;
                const finish = () => {
                  if (settled) return;
                  settled = true;
                  if (timer) clearTimeout(timer);
                  probe.removeEventListener("loadeddata", finish);
                  probe.removeEventListener("error", finish);
                  if (sEl) sEl.removeEventListener("error", finish);
                  const ok = Boolean(!probe.error && probe.readyState >= 2 && probe.videoWidth > 0 && probe.videoHeight > 0);
                  resolve({
                    src: spec.src,
                    type: spec.type,
                    ok,
                    readyState: probe.readyState,
                    videoWidth: probe.videoWidth,
                    videoHeight: probe.videoHeight,
                    errorCode: probe.error ? probe.error.code : null,
                  });
                  if (sEl) sEl.remove();
                  else probe.removeAttribute("src");
                  probe.load();
                };
                probe.addEventListener("loadeddata", finish, { once: true });
                probe.addEventListener("error", finish, { once: true });
                if (sEl) sEl.addEventListener("error", finish, { once: true });
                if (probe.readyState >= 2 || probe.error) {
                  finish();
                  return;
                }
                timer = setTimeout(finish, 4000);
                probe.load();
              });
              sourceChecks.push(check);
            }

            return {
              active: sec.classList.contains("is-active"),
              at: sec.dataset.at || null,
              layer,
              clip: vid ? +vid.dataset.clip : (img ? +img.dataset.posterFor : null),
              shownMediaOk,
              videoOk: isVideoOk(targetVid),
              posterOk: targetImg ? isImgOk(targetImg) : true,
              allSourcesOk: sourceChecks.length > 0 && sourceChecks.every((c) => c.ok),
              sourceChecks,
            };
          }, [sl.id, s]);
          const ok = Boolean(
            state.active &&
            Number(state.at) === s &&
            state.clip === s &&
            (state.layer === "video" || state.layer === "poster") &&
            state.shownMediaOk &&
            state.videoOk &&
            state.posterOk &&
            state.allSourcesOk
          );
          if (!ok) report.ok = false;
          if (args.shots) {
            fs.mkdirSync(path.resolve(args.shots), { recursive: true });
            await page.screenshot({ path: path.join(args.shots, `${sl.id}-${s}-back.png`) });
          }
          report.slides.push({ id: sl.id, step: s, ok, ...state });
        } finally {
          await page.close();
        }
      }
    }
  } finally {
    await browser.close();
  }

  if (args.out) {
    fs.mkdirSync(path.dirname(path.resolve(args.out)), { recursive: true });
    fs.writeFileSync(args.out, JSON.stringify(report, null, 2));
  }
  console.log(JSON.stringify(report, null, 2));
  if (!report.ok) process.exit(1);
})().catch((e) => { console.error(e); process.exit(1); });
