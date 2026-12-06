# Authoring Guide

This guide walks through creating, styling, verifying, and exporting presentations with the Open Deck Engine v2 18-module architecture.

## 1. Scaffold a New Deck

```bash
python3 scripts/scaffold-deck.py my-talk \
  --title "My Technical Talk" \
  --presenter "Alex Rivera" \
  --org "Systems Group" \
  --brand-mode editorial-light
```

Available built-in brand presets (`engine/brand-v2.py` & `engine/deck-v2-base.css`):
- `editorial-light` — pure `#FFFFFF` paper, midnight navy `#071B33` ink, cobalt-indigo `#210ECA` focus
- `editorial-slate` — crisp slate ink `#0F172A`, bright cobalt `#1684FF` focus
- `editorial-ink` — warm archival paper `#FCFAF3`, deep charcoal `#111827` ink, classic blue `#1D4ED8` focus

You can also override any token in `deck/tokens.json` or pass a JSON/YAML override file to `load_brand_preset()` in `engine/brand-v2.py`.

## 2. Deck Directory Anatomy

```text
my-talk/
├── deck/
│   ├── spec.yaml            # Metadata, chapters, ordered slide definitions & step counts
│   ├── tokens.json          # Brand mode, fonts, 1920x1080 stage dimensions, color tokens
│   ├── deck.css             # Core stage & hairline editorial primitives
│   ├── deck-v2-base.css     # Editorial grammar, .cin-bar, booktabs, .hand-v2, [data-flow], PB-2
│   ├── photo-modes.css      # 4-mode P1-P4 editorial photo mounting
│   ├── player.js            # Core 1920x1080 runtime, reveals, arrow draw-on, overview, notes
│   ├── player-v2-addons.js  # Press-to-Finish, 94% FLIP Lightbox, .cin-bar, fitTitles, B blackout
│   ├── build.py             # Compiler (copied from engine/build-v2.py)
│   ├── export_pdf.js        # Lossless 1920x1080 Playwright PDF exporter
│   ├── slides/<id>.html     # Per-slide figure/body markup (zero inline style= attributes)
│   ├── slides/<id>.css      # Scoped slide styles (every selector starts with #<id>)
│   └── notes_parts/<id>.yaml# Per-slide speaker notes (merged into deck/notes.yaml)
├── tools/                   # verify.py, check_slide.py, measure.js, arrows.js, clipback.js, shoot.js, merge_notes.py, references.py
├── scenes/                  # brand_v2.py, encode_v2.py for optional transparent Manim clips
├── assets/manifest.json     # Atomic asset manifest
├── CREDITS.md               # Photo and media attribution ledger
└── references.bib           # Optional BibTeX entries for APA citations
```

## 3. Writing Slides & Editorial Grammar

Read `skills/editorial-grammar/SKILL.md` for the full visual system:
- **Canvas:** Fixed `1920x1080` stage with `102px` side margins, eyebrow-free monochrome `55px` `h2` headers (`<= 6` words), and a `56px` Oxford-navy 4-zone footer beneath the `24px` `.cin-bar`.
- **Whitespace & Hairlines:** Maintain `78%–94%` pure `#FFFFFF` ground. Prefer `0px`-radius `1px` hairlines, 4-rule booktabs (`table.ledger`), warm parchment (`#FCFAF3`) for formal definitions, and unboxed bold bottom verdicts.
- **Scoped CSS:** Keep styles out of HTML attributes (`build.py` warns on inline `style=`). Place per-slide styles in `deck/slides/<id>.css` prefixed with `#<slide-id>`.
- **Progressive Reveals:** Use `data-in="1"`, `data-in="2"`, `data-out="3"`, or `data-only="2"` matched to `steps:` in `deck/spec.yaml`.
- **Live SVG Arrows & Flow Pulses:** Add `<path class="sketch-path" data-flow ... marker-end="url(#arrow-blue)">` inside slide `<svg>` elements. `player.js` animates stroke draw-on on forward arrival, `player-v2-addons.js` overlays subtle `[data-flow]` pulses, and `tools/arrows.js` verifies connector geometry in headless Chromium.
- **Editorial Photos (P1–P4):** Use `photo-modes.css` classes (`.photo-p1-stage`, `.photo-p2-window`, `.specimen-card`, `.photo-p3-harmonized`, `.photo-p4-cutout`) and run `scripts/inspect-rights-metadata.py` + `tools/verify.py` for rights inspection and `CREDITS.md` parity.

## 4. Speaker Notes & Citations

Place per-slide notes in `deck/notes_parts/<id>.yaml`:

```yaml
notes:
  - - "▸ Slide opens with the three-stage diagram."
    - "Start with plain text files."
    - "One build command validates every token, slide rule, and citation."
```

- Start bullet 1 of each step with `▸ ` describing what changed on screen.
- Keep `2–5` bullets per step, vary bullet lengths for natural spoken cadence, and avoid em/en dashes or AI-slop clichés (enforced by `tools/verify.py`).
- Merge notes before building: `python3 my-talk/tools/merge_notes.py`.

## 5. Building, Verifying, Fast Edits & Exporting

```bash
# Talk-day 2-minute fast edit (merge notes + build + verify + export PDF)
npm run fast-edit -- my-talk
npm run fast-edit -- my-talk --slide architecture   # single-slide verify + rebuild

# Merge speaker notes
python3 my-talk/tools/merge_notes.py

# Compile deck/index.html + self-contained single-file dist/deck.html
python3 my-talk/deck/build.py --export --html-only --export-dir my-talk/dist --strict

# Static quality gate (titles, FK grade, notes rhythm, AI-slop bans, QR syntax, source freshness)
python3 my-talk/tools/verify.py --no-build --skip-browser

# Pre-delivery live QR URL verification + full Chromium geometry (measure.js: >=28px body, overflow, footer)
python3 scripts/verify-qr.py my-talk --check-urls
python3 my-talk/tools/verify.py --no-build --check-urls

# Full visual & PDF pipeline (requires Tier 2 Chromium / Playwright)
node my-talk/deck/export_pdf.js --final-only my-talk/dist/deck.html my-talk/dist/deck.pdf
node my-talk/tools/arrows.js --deck my-talk/dist/deck.html --out my-talk/build/arrows
node my-talk/tools/shoot.js --deck my-talk/dist/deck.html --out my-talk/build/qa
```

Omit `--final-only` in `export_pdf.js` if you want one PDF page per incremental reveal step instead of one page per slide.

## 6. Presenter Keyboard Controls

| Key / Gesture | Action |
| --- | --- |
| `ArrowRight`, `ArrowDown`, `Space`, `PageDown` | Next step (or Press-to-Finish snap on active animation) |
| `ArrowLeft`, `ArrowUp`, `PageUp`, `Backspace` | Previous step or slide |
| `Home` / `End` | Jump to first / last slide |
| `Esc` or `O` | Toggle Overview grid (click any slide to jump) |
| `N` or `S` | Open synchronized Speaker Notes window |
| `F` | Toggle fullscreen |
| `B` | Toggle instant Oxford-navy blackout overlay |
| Click figure / photo | Launch 94% FLIP Lightbox zoom (press any key or click to close) |

## 7. Optional Media Recipes & Verification Reference

Core authoring needs only `skills/editorial-grammar/SKILL.md` and `skills/rework-and-delivery/SKILL.md`. Advanced studio workflows are documented as optional recipes under `docs/recipes/`:
- **Modality rotation (optional):** `docs/recipes/modality-rotation.md` + `scripts/modality-plan-lint.py`
- **Vector cast & RoughJS (optional):** `docs/recipes/vector-cast-vtracer.md` + `scripts/vectorize-art.py`, `scripts/svg-tokenize.py`, `scripts/rough-compile.mjs`, `scripts/verify-svg.py`
- **PaperBanana diagrams (optional):** `docs/recipes/paperbanana-diagrams.md` + `scripts/paperbanana-slide-qa.py`
- **Transparent Manim clips (optional):** `docs/recipes/manim-transparent-clips.md` + `engine/brand-v2.py`, `engine/encode-v2.py`
- **Photo curation & rights:** `scripts/curate-photo.py`, `scripts/inspect-rights-metadata.py`, `scripts/integrate-photo.py`, `scripts/check-photo-adaptation.py`
- **QR & URL verification:** `scripts/verify-qr.py <deck> --check-urls`
- **Asset preflight:** `scripts/asset-preflight.py`
- **Release hygiene check:** `node scripts/scrub-check.mjs` (pass out-of-repo terms via `--blocklist <file>` or comma-separated `SCRUB_EXTRA_TERMS` without committing them)
