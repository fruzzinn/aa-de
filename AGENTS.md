# Open Deck Engine (`aa-de`) — Agent Instructions

## Commands
- Doctor: `npx aa-de doctor` (`--json` for machine-readable output)
- Scaffold: `npx aa-de init <dir> --title "<Title>" --brand-mode editorial-light`
- Build HTML: `npx aa-de build <dir>` (merges notes and writes self-contained `<dir>/dist/deck.html`)
- Talk-day fast edit: `npx aa-de fast-edit <dir> [--slide <id>]`
- Verify: `npx aa-de verify <dir>` (geometry via `tools/measure.js`, FK grade, rhythm, QR, freshness; add `--check-urls` or `--skip-browser`)
- QR & PDF & Arrows: `npx aa-de verify-qr <dir> --check-urls`, `npx aa-de export <dir>`, `node <dir>/tools/arrows.js --deck <dir>/dist/deck.html --out <dir>/build/arrows`
- Repo gate (contributors): `npm run check`

## Craft & Delivery Rules
Read `skills/editorial-grammar/SKILL.md` (brand-aware calm, `>= 28px` body text, `>= 16px` footers, optional `.card-soft` / `.stage-minimal` slides) and `skills/rework-and-delivery/SKILL.md` (rework from first principles, exact brand assets, anti-spoiler check, pre-delivery QR/freshness checks). Optional media pipelines (`vtracer`, `PaperBanana`, `Manim`, modality rotation) live under `docs/recipes/`.
