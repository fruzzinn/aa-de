---
name: rework-and-delivery
description: Irreducible craft rules for deck reworks, asset fidelity, visual self-inspection, pre-delivery verification, and talk-day fast edits.
---

# Rework & Delivery Playbook

- **A rework is a rework:** When the audience, framing, or talk goal shifts, rethink visual metaphors, animations, and slide structure from scratch rather than swapping copy onto an old slide.
- **Simplify without dumbing down:** Cut redundant panels, captions, and chrome ruthlessly. When one centered visual (for example, a single QR code with a short prompt) carries the beat, ship that single-element `.stage-minimal` slide instead of filling space.
- **Exact brand assets & anti-spoiler inspection:** Pass official brand logos and mascots as direct image inputs rather than generating lookalikes. Inspect visual assets before shipping to verify no embedded text spoilers give away the punchline ahead of the reveal.
- **Visual self-inspection & aloud rehearsal:** Before shipping, render full-resolution `1920x1080` step screenshots (`node <dir>/tools/shoot.js --deck <dir>/dist/deck.html --out <dir>/build/qa`) and run connector checks (`node <dir>/tools/arrows.js --deck <dir>/dist/deck.html --out <dir>/build/arrows`). Inspect the full-resolution PNGs directly (never tiny contact sheets), and read the speaker notes click-by-click to catch unexpanded acronyms, stiff transitions, or visual crowding.
- **Pre-delivery QR, URL & freshness gate:** Before presenting, run `npx aa-de verify-qr <deck-dir> --check-urls` to verify decoded QR payloads and live destination URLs, and run `npx aa-de verify <deck-dir>` to confirm geometry (`tools/measure.js`) and `<= 10`-year citation freshness (marking older classics explicitly as historical).
- **Talk-day fast edit path:** For rapid 2-minute targeted edits without multi-manifest ceremony, run `npx aa-de fast-edit <deck-dir>` (or `--slide <id>` for a single slide) to merge notes, build `dist/deck.html`, run `verify.py`, and re-export `dist/deck.pdf` in one step (or run `npx aa-de build <deck-dir>` and `npx aa-de export <deck-dir>` individually).
