# Open Deck Engine (`aa-de`)

An open-source, 18-module editorial presentation engine for **1920x1080 HTML and lossless 16:9 PDF slide decks**, packaged as a zero-clone `npx` CLI and lean Agent Skills bundle.

Write plain `deck/spec.yaml`, semantic slide HTML, scoped CSS, and YAML speaker notes; compile into a self-contained offline HTML presentation (`dist/deck.html`) and exact 1920x1080 PDF (`dist/deck.pdf`).

## Dual Quickstart (Skills + `npx` CLI)

Core authoring and HTML bundling require only **Node.js >= 20** and **Python >= 3.10** with **PyYAML**.

### 1. Install the Agent Skills

```bash
npx skills add fruzzinn/aa-de
```

Installs the two lean craft skills (`editorial-grammar` and `rework-and-delivery`) for any Agent Skills-compatible coding agent.

### 2. Run the CLI Without Cloning

```bash
# Check local prerequisites (Node, Python, PyYAML, Chromium, QR/SVG tools)
npx aa-de doctor

# Scaffold a new v2 deck
npx aa-de init my-talk --title "My Talk"

# Merge speaker notes and build self-contained dist/deck.html
npx aa-de build my-talk

# Run deterministic verification (add --skip-browser without Chromium)
npx aa-de verify my-talk

# Talk-day atomic fast edit (notes -> build -> verify -> PDF)
npx aa-de fast-edit my-talk

# Export lossless 1920x1080 PDF (requires Playwright / Chromium)
npx aa-de export my-talk

# Decode QR assets and check live destination URLs
npx aa-de verify-qr my-talk --check-urls
```

Run directly from GitHub without a registry publish:

```bash
npx github:fruzzinn/aa-de doctor
npx github:fruzzinn/aa-de init my-talk --title "My Talk"
```

## What Is Included

- **Thin CLI (`bin/aa-de.mjs`):** `init`, `build`, `verify`, `fast-edit`, `export`, `verify-qr`, and `doctor [--json]`, safe for paths with spaces and symlinked installs.
- **18-module v2 engine (`engine/` + `engine/tools/`):**
  - Editorial visual grammar (`deck-v2-base.css`), 4-mode photo mounting (`photo-modes.css`), brand presets (`brand-v2.py`: `editorial-light`, `editorial-slate`, `editorial-ink` + JSON/YAML overrides)
  - Full presenter runtime (`player.js` + `player-v2-addons.js`): fixed `1920x1080` stage scaling, progressive `data-in`/`data-out`/`data-only` reveals, `.cin-bar`, Oxford-navy 4-zone footer, Press-to-Finish snap, 94% FLIP Lightbox, `[data-flow]` SVG pulses, citation spotlight, Overview (`Esc`/`O`), Speaker Notes (`N`/`S`), Fullscreen (`F`), Blackout (`B`)
  - Verification & export tools (`build-v2.py`, `export_pdf.js`, `encode-v2.py`, `verify.py`, `check_slide.py`, `measure.js`, `arrows.js`, `clipback.js`, `shoot.js`, `merge_notes.py`, `references.py`, `deckpage.js`, `decode_qr.mjs`)
- **Lean craft skills (`skills/`):**
  - `skills/editorial-grammar/SKILL.md` — brand-aware visual calm, `>= 28px` readability, soft-card & minimal single-element layouts, narrative pacing
  - `skills/rework-and-delivery/SKILL.md` — first-principles rework craft, exact brand assets & anti-spoiler checks, pre-delivery QR/freshness verification, talk-day fast edits
- **Optional media recipes (`docs/recipes/`):**
  - Opt-in guides for `vtracer` vector casts, `PaperBanana` diagrams, transparent Manim clips, and multi-modality rotation
- **Creative studio & QA scripts (`scripts/`):**
  - Scaffolder, talk-day fast editor (`fast-edit.mjs`), QR decoder & URL verifier (`verify-qr.py`), modality rotation linter, asset preflight gate, photo curator & rights inspector, P1–P4 photo integrator, `vtracer` + SVGO + CIEDE2000 tokenizer, RoughJS & parametric SVG compilers, PaperBanana QA CLI, and open-source hygiene checker (`scrub-check.mjs`)

## Using with AI Coding Agents

Install the skills with `npx skills add fruzzinn/aa-de` or point any coding agent at [`AGENTS.md`](AGENTS.md). It pairs concise craft & delivery skills with deterministic gates run via `npx aa-de verify` and `npx aa-de verify-qr`.

## Contributor Workflow

```bash
git clone https://github.com/fruzzinn/aa-de.git aa-de
cd aa-de
npm ci --ignore-scripts
npm run build   # rebuild examples/quickstart-deck/dist/deck.html
npm run check   # scrub + py_compile + syntax + tests + quickstart verify
npm pack --dry-run --json
```

## Documentation & Demo

- [Prerequisites (`docs/PREREQUISITES.md`)](docs/PREREQUISITES.md)
- [Authoring Guide (`docs/GUIDE.md`)](docs/GUIDE.md)
- [Editorial Grammar (`skills/editorial-grammar/SKILL.md`)](skills/editorial-grammar/SKILL.md) & [Rework & Delivery (`skills/rework-and-delivery/SKILL.md`)](skills/rework-and-delivery/SKILL.md)
- [Optional Media Recipes (`docs/recipes/`)](docs/recipes/vector-cast-vtracer.md)
- [Quickstart Demo HTML](examples/quickstart-deck/dist/deck.html) & [Quickstart Demo PDF](examples/quickstart-deck/dist/deck.pdf)

## License

[MIT](LICENSE)
