# Optional Recipe: Vector Cast & RoughJS (`vtracer`)

Use only when a deck needs custom identity-locked vector illustrations or sketchy diagrams.

- **Raster-to-SVG cast:** `python3 scripts/vectorize-art.py <in.png> <raw.svg>` followed by `python3 scripts/svg-tokenize.py <raw.svg> <out.svg> --tokens <deck>/deck/tokens.json` (runs `scripts/svgo.manim.config.mjs` and emits static hex fallbacks + `.tok-*` CSS classes).
- **Headless sketches & parametric primitives:** `node scripts/rough-compile.mjs` and `python3 scripts/svg-primitives.py`.
- **Deterministic SVG gate:** `python3 scripts/verify-svg.py <out.svg>` and optional Chromium dual-state QA via `node scripts/qa-svg-render.mjs`.
