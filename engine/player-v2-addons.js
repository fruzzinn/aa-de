/**
 * Open Deck Engine v2 Runtime Ergonomics:
 *   1. Press-to-Finish (capture-phase keydown snapping in-flight videos / CSS draws before advancing)
 *   2. FLIP Q&A Lightbox (click any figure/photo/PaperBanana >=90px to zoom 94% over key-locked scrim)
 *   3. Proportional step-granular `.cin-bar` chapter progress bar + click-to-jump
 *   4. `fitTitles()` single-line monochrome h2 shrink-to-fit (prevents wrapping or lockup collision)
 *   5. Living `[data-flow]` connector pulses (`pathLength="600"`, randomized negative delays)
 *   6. Bidirectional `src-focus` citation <-> claim spotlighting (`#FFC857` halo + 0.28 dim)
 *   7. Instant navy blackout (`B` key) & DOMContentLoaded-safe initialization
 */
(function () {
  "use strict";

  // 1. Capture-phase Press-to-Finish (loads ahead of navigation key handler)
  window.addEventListener("keydown", function (ev) {
    if (ev.target && ev.target.closest && ev.target.closest(".cin-seg")) return;
    if (ev.key !== "ArrowRight" && ev.key !== " " && ev.key !== "PageDown") return;
    const active = document.querySelector("section.is-active, section[aria-current='page']");
    if (!active) return;
    let snapped = false;
    active.querySelectorAll("video").forEach((v) => {
      if (!v.paused && !v.loop && Number.isFinite(v.duration) && v.duration - v.currentTime > 0.06) {
        try { v.currentTime = Math.max(0, v.duration - 0.05); v.pause(); } catch {}
        if (typeof v.onended === "function") v.onended();
        snapped = true;
      }
    });
    active.querySelectorAll(".is-drawing").forEach((el) => {
      el.classList.remove("is-drawing");
      el.classList.add("is-drawn");
      if (typeof el.getAnimations === "function") {
        el.getAnimations().forEach((a) => { try { a.finish(); } catch {} });
      }
      snapped = true;
    });
    if (snapped) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
    }
  }, true);

  // 2. FLIP Q&A Lightbox (key-locked scrim, lifts PB-2 scrim during zoom)
  let lbOpen = null;
  function closeLightbox() {
    if (!lbOpen) return;
    lbOpen.remove();
    lbOpen = null;
  }
  document.addEventListener("click", function (ev) {
    if (lbOpen) { closeLightbox(); return; }
    const target = ev.target && ev.target.closest && ev.target.closest("img.pb-img, .specimen-card img, .photo-p1-stage, .photo-p2-window img, [data-zoom]");
    if (!target || target.closest("footer, .top-brand, [data-nozoom]")) return;
    const r = target.getBoundingClientRect();
    if (Math.max(r.width, r.height) < 90) return;
    if (!document.body) return;
    const scrim = document.createElement("div");
    scrim.style.cssText = "position:fixed;inset:0;z-index:9000;background:rgba(7,27,52,0.88);display:flex;align-items:center;justify-content:center;cursor:zoom-out;opacity:0;transition:opacity 240ms ease;";
    const clone = target.cloneNode(true);
    clone.style.cssText = "max-width:94vw;max-height:94vh;width:auto;height:auto;background:#FFFFFF;border-radius:10px;padding:16px;box-shadow:0 24px 72px rgba(0,0,0,0.45);object-fit:contain;transform:scale(0.92);transition:transform 300ms cubic-bezier(.22,.61,.36,1);";
    scrim.appendChild(clone);
    document.body.appendChild(scrim);
    lbOpen = scrim;
    requestAnimationFrame(() => { scrim.style.opacity = "1"; clone.style.transform = "scale(1)"; });
  });
  window.addEventListener("keydown", function (ev) {
    if (!lbOpen) return;
    ev.preventDefault();
    ev.stopImmediatePropagation();
    closeLightbox();
  }, true);

  let blackout = null;
  window.addEventListener("keydown", function (ev) {
    if (!blackout) return;
    if (ev.key === "b" || ev.key === "B") {
      if (ev.target && /INPUT|TEXTAREA/.test(ev.target.tagName)) return;
      blackout.classList.toggle("open");
    } else if (ev.key === "Escape" && blackout.classList.contains("open")) {
      blackout.classList.remove("open");
    }
  });

  function buildChapterGroups(allSlides) {
    const groups = [];
    allSlides.forEach((sec, idx) => {
      if (sec.dataset.kind === "references") return;
      const slideNum = idx + 1;
      const steps = Math.max(1, parseInt(sec.dataset.steps || "1", 10) || 1);
      const key = sec.dataset.chapter || sec.id || String(slideNum);
      const footLabel = sec.querySelector(".foot-chap-name")?.textContent?.trim();
      const fallbackLabel = sec.dataset.chapterLabel || footLabel || (sec.dataset.kind === "cover" ? "Intro" : (sec.getAttribute("aria-label") || sec.id || `Part ${key}`));
      const last = groups[groups.length - 1];
      if (last && last.key === key && sec.dataset.chapter) {
        last.entries.push({ slideNum, id: sec.id, steps });
        last.totalSteps += steps;
        if (footLabel && last.label === last.fallbackLabel) {
          last.label = footLabel;
        }
      } else {
        groups.push({
          key,
          label: fallbackLabel,
          fallbackLabel,
          entries: [{ slideNum, id: sec.id, steps }],
          totalSteps: steps,
        });
      }
    });
    return groups;
  }

  function initCinBar() {
    const allSlides = Array.from(document.querySelectorAll("#deck > section.slide, section[data-steps]"));
    if (!allSlides.length) return;
    const groups = buildChapterGroups(allSlides);
    if (!groups.length) return;

    const mountHost = document.getElementById("stage") || document.body;
    if (!mountHost) return;
    let bar = mountHost.querySelector("nav.cin-bar");
    if (!bar) {
      bar = document.createElement("nav");
      bar.className = "cin-bar";
      bar.setAttribute("aria-label", "Deck progress");
      mountHost.appendChild(bar);
    } else {
      bar.textContent = "";
    }

    const segRecords = groups.map((g) => {
      const seg = document.createElement("div");
      seg.className = "cin-seg";
      seg.setAttribute("role", "button");
      seg.setAttribute("tabindex", "0");
      seg.style.flex = String(Math.max(1, g.totalSteps));
      seg.dataset.chapter = g.key;
      seg.dataset.totalSteps = String(g.totalSteps);
      seg.dataset.startSlide = String(g.entries[0].slideNum);

      const lab = document.createElement("span");
      lab.className = "cin-lab";
      lab.textContent = g.label;

      const line = document.createElement("div");
      line.className = "cin-line";
      const fill = document.createElement("div");
      fill.className = "cin-fill";
      line.appendChild(fill);

      seg.appendChild(lab);
      seg.appendChild(line);
      bar.appendChild(seg);

      const navigateToOffset = (offsetSteps) => {
        let rem = Math.min(Math.max(0, offsetSteps), g.totalSteps - 1);
        let target = g.entries[0];
        let targetStep = 1;
        for (const ent of g.entries) {
          if (rem < ent.steps) {
            target = ent;
            targetStep = rem + 1;
            break;
          }
          rem -= ent.steps;
        }
        if (window.deck && typeof window.deck.go === "function") {
          Promise.resolve(window.deck.go(target.slideNum, targetStep)).finally(updateCinBar);
        } else {
          location.hash = `#${target.slideNum}.${targetStep}`;
        }
      };

      seg.addEventListener("click", (ev) => {
        const rect = seg.getBoundingClientRect();
        const rel = rect.width > 0 ? Math.min(0.9999, Math.max(0, (ev.clientX - rect.left) / rect.width)) : 0;
        navigateToOffset(Math.floor(rel * g.totalSteps));
      });
      seg.addEventListener("keydown", (ev) => {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          ev.stopPropagation();
          navigateToOffset(0);
        }
      });

      return { group: g, seg, fill };
    });

    function readCurrentPosition() {
      if (window.deck && window.deck.current && Number.isFinite(window.deck.current.slide)) {
        return {
          slideNum: window.deck.current.slide,
          step: Math.max(1, window.deck.current.step || 1),
        };
      }
      const active = document.querySelector("section.is-active, section[aria-current='page']");
      if (active) {
        const idx = allSlides.indexOf(active);
        return {
          slideNum: idx >= 0 ? idx + 1 : 1,
          step: Math.max(1, parseInt(active.dataset.at || "1", 10) || 1),
        };
      }
      return { slideNum: 1, step: 1 };
    }

    function updateCinBar() {
      const { slideNum, step } = readCurrentPosition();
      for (const rec of segRecords) {
        let completed = 0;
        let isActiveGroup = false;
        for (const ent of rec.group.entries) {
          if (slideNum > ent.slideNum) {
            completed += ent.steps;
          } else if (slideNum === ent.slideNum) {
            completed += Math.min(ent.steps, step);
            isActiveGroup = true;
          }
        }
        const frac = Math.min(1, Math.max(0, completed / Math.max(1, rec.group.totalSteps)));
        rec.fill.style.transform = `scaleX(${frac.toFixed(4)})`;
        rec.seg.classList.toggle("is-active", isActiveGroup);
      }
    }

    updateCinBar();
    window.addEventListener("hashchange", updateCinBar);
    window.addEventListener("keydown", () => requestAnimationFrame(updateCinBar));
    const deckEl = document.getElementById("deck") || document.body;
    if (typeof MutationObserver === "function" && deckEl) {
      const obs = new MutationObserver(() => updateCinBar());
      obs.observe(deckEl, { attributes: true, subtree: true, attributeFilter: ["class", "data-at"] });
    }
  }

  function initEnhancements() {
    if (!document.getElementById("deck-blackout") && document.body) {
      blackout = document.createElement("div");
      blackout.id = "deck-blackout";
      document.body.appendChild(blackout);
    } else {
      blackout = document.getElementById("deck-blackout");
    }

    initCinBar();

    const FLOW_STRIP_ATTRS = [
      "data-flow",
      "data-flow-wire",
      "data-flow-init",
      "id",
      "marker-start",
      "marker-mid",
      "marker-end",
      "data-from",
      "data-to",
      "fill",
      "fill-opacity",
      "stroke",
      "stroke-width",
      "stroke-dasharray",
      "stroke-dashoffset",
      "stroke-linecap",
      "stroke-opacity",
    ];
    const FLOW_STRIP_STYLES = [
      "fill",
      "fill-opacity",
      "stroke",
      "stroke-width",
      "stroke-dasharray",
      "stroke-dashoffset",
      "stroke-linecap",
      "stroke-opacity",
      "marker-start",
      "marker-mid",
      "marker-end",
      "filter",
      "animation",
      "animation-name",
      "animation-duration",
      "animation-timing-function",
      "animation-delay",
      "animation-iteration-count",
      "animation-direction",
      "animation-fill-mode",
      "animation-play-state",
      "pointer-events",
    ];

    document.querySelectorAll("path[data-flow], path[data-flow-wire]").forEach((p) => {
      if (p.dataset.flowInit) return;
      p.dataset.flowInit = "1";
      const cs = getComputedStyle(p);
      const baseStroke = cs.stroke && cs.stroke !== "none" ? cs.stroke : "";
      const baseWidth = parseFloat(cs.strokeWidth);
      const twin = p.cloneNode(false);
      for (const attr of FLOW_STRIP_ATTRS) twin.removeAttribute(attr);
      for (const prop of FLOW_STRIP_STYLES) twin.style.removeProperty(prop);
      twin.classList.remove("draw", "is-drawing", "is-drawn");
      twin.classList.add("flow-pulse");
      twin.setAttribute("aria-hidden", "true");
      twin.setAttribute("pathLength", "600");
      if (baseStroke) twin.style.setProperty("--flow-base-stroke", baseStroke);
      if (Number.isFinite(baseWidth) && baseWidth > 0) {
        twin.style.setProperty("--flow-pulse-width", `${Math.max(5.5, Math.min(10, baseWidth * 2)).toFixed(1)}px`);
      }
      twin.style.setProperty("--flow-pulse-delay", (-Math.random() * 3.2).toFixed(2) + "s");
      p.parentNode && p.parentNode.insertBefore(twin, p.nextSibling);
    });

    document.querySelectorAll("section[data-kind='concept'] .slide-head h2").forEach((h2) => {
      let fs = 55;
      while (fs > 44 && h2.scrollWidth > 1220) {
        fs -= 1;
        h2.style.fontSize = fs + "px";
      }
    });

    document.addEventListener("pointerover", (ev) => {
      const ref = ev.target && ev.target.closest && ev.target.closest("[data-src-n]");
      if (!ref) return;
      const n = ref.getAttribute("data-src-n");
      const sec = ref.closest("section");
      if (!sec) return;
      sec.querySelectorAll(`[data-src-n="${n}"]`).forEach((el) => el.classList.add("src-hl"));
    });
    document.addEventListener("pointerout", (ev) => {
      const ref = ev.target && ev.target.closest && ev.target.closest("[data-src-n]");
      if (!ref) return;
      const sec = ref.closest("section");
      if (!sec) return;
      sec.querySelectorAll(".src-hl").forEach((el) => el.classList.remove("src-hl"));
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", initEnhancements);
  else initEnhancements();
})();
