# Optional Recipe: Projection-Grade Diagrams (`PaperBanana`)

Use only for 1–3 flagship conceptual architecture diagrams where plain inline SVG is not enough. Never use for quantitative charts or tables.

- **Blueprint & scope check:** `python3 scripts/paperbanana-slide-qa.py scope-check` and `lint-blueprint` (`3–10` nodes, `<= 14` edges, `1–4` word labels grounded in facts).
- **Prep & micro-patch:** `python3 scripts/paperbanana-slide-qa.py prep` for pure-white `#FFFFFF` edge snap and `2x` zoom tiles; `pil-patch` for isolated single-line label fixes.
- **Stage classes:** Mount inside `.pb-stage` (`engine/deck-v2-base.css`) with optional `.pb-scrim-svg` progressive spotlight.
