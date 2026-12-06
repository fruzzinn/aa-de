# Optional Recipe: Projection-Grade Diagrams (`PaperBanana`)

Use only for 1–3 flagship conceptual architecture diagrams where plain inline SVG is not enough. Never use for quantitative charts or tables.

## Projection-Grade Diagram Hygiene
- **Pure-white ground & margin:** Solid `#FFFFFF` across all 4 corners with `>= 8%` clear outer margin (`16:9` aspect ratio). Zero cream/tinted outer canvas, zero outer enclosing border, zero drop shadows, and zero glossy 3D bevels.
- **Structural restraint:** Strictly `3–10` functional nodes (`6–8` sweet spot) and `<= 14` directed edges with clear left-to-right or top-to-bottom causal flow.
- **Projection-scale labels:** `1–4` plain words (`<= 28` characters) in clean geometric sans-serif at `>= 28px`-equivalent on `1920x1080` (`>= 3.8%` of image height), grounded verbatim in verified source facts.
- **Zero baked chrome:** Never bake slide titles, `"Figure 1"` captions, unrequested legends, or handwritten notes into the raster graphic (overlay `.hand-v2` callouts in HTML/SVG instead).

## Pipeline Commands & Stage Classes
- **Blueprint & scope check:** `python3 scripts/paperbanana-slide-qa.py scope-check` and `lint-blueprint` (`3–10` nodes, `<= 14` edges, `1–4` word fact-grounded labels).
- **Prep & micro-patch:** `python3 scripts/paperbanana-slide-qa.py prep` for pure-white `#FFFFFF` edge snap and `2x` zoom tiles; `pil-patch` for isolated single-line label fixes.
- **Stage classes:** Mount inside `.pb-stage` (`engine/deck-v2-base.css`) with optional `.pb-scrim-svg` progressive spotlight.
