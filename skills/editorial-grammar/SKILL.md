---
name: editorial-grammar
description: Brand-aware visual calm, readability, and narrative pacing defaults for Open Deck Engine v2 presentations.
---

# Editorial Grammar (Brand-Aware Defaults)

- **Visual calm & whitespace:** Keep slides breathable (`>= 75%` open space on content slides, `>= 88%` on dividers) and body text lecture-hall readable (`>= 28px` @1080p, enforced by `npx aa-de verify`), with readable footer chrome (`>= 16px`).
- **Brand-aware layouts (not rigid dogma):** Hairlines, booktabs (`table.ledger`), soft-rounded cards (`.card-soft`), two-tone accented headlines (`.headline-accent`), and ultra-minimal single-element slides (`.stage-minimal`, such as one centered QR code and short caption) are all valid when matched to the deck's brand mode. Avoid cramped multi-widget dashboards, dark takeaway walls, or dense bullet dumps.
- **Chromatic & shape discipline:** Lock each subsystem to one semantic channel across the deck and pair status colors with distinct shapes (`■` safe, `▲` risk, `●` open). Use `.hand-v2` margin notes sparingly (at most 1–3 per slide).
- **Narrative rhythm:** Alternate dense evidence slides with breathing anchors, avoid repeating the same visual layout on adjacent slides, frame conceptual slides around concrete questions, and end each slide's speaker notes with a spoken bridge into the next click.
