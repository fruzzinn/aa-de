# Optional Recipe: Editorial Photos (`P1`–`P4`)

Use licensed, rights-audited photography with `engine/photo-modes.css` and deterministic 3-way provenance parity across `deck/assets/photos/`, `assets/manifest.json`, and `CREDITS.md`.

## Hard Safety Rule
- **NEVER AI-edit (`P1`) real people, real events, or forensic evidence.** Restrict `P1` theme adaptation strictly to `conceptual_metaphor` photos under derivative-permissive licenses (`CC0`, `PDM`, or `CC-BY` without `ND`/`NC`/`SA`).

## 4-Mode Mounting Classes (`engine/photo-modes.css`)
- **`P1` Conceptual Theme Adaptation (`.photo-p1-stage`):** Full-bleed hairline-framed conceptual stage; audit structural preservation with `python3 scripts/check-photo-adaptation.py` (`SSIM >= 0.42`, `Sobel cosine >= 0.55`, `changed >= 0.015`).
- **`P2` Documentary / Forensic (`.photo-p2-window`, `.specimen-card`):** Zero AI distortion; mount screenshots in `.photo-p2-window` (with `.photo-p2-chrome` / `.photo-p2-dot`) or evidence crops in `.specimen-card` (with optional `.sample-badge`).
- **`P3` Editorial Harmonization (`.photo-p3-harmonized` / `.photo-p3-melt`):** Skin-protected print grade with a soft radial `#FFFFFF` vignette for calm integration on white ground.
- **`P4` Cutout / Still Life (`.photo-p4-cutout` / `.photo-p4-multiply`):** Pure-white `#FFFFFF` border lock (`mix-blend-mode: multiply`) or offline CPU cutout with soft contact shadow.
- **Micro Attribution (`.photo-credit-micro`):** Subtle right-aligned credit line directly beneath a figure, paired with `CREDITS.md` and slide footer attribution.

## Workflow Scripts
1. **Discover:** `python3 scripts/curate-photo.py` queries Wikimedia Commons + Openverse CC API v1 with resolution floors, watermark domain filtering, and perceptual deduplication.
2. **Audit rights metadata:** `python3 scripts/inspect-rights-metadata.py <raw-image>` scans EXIF, XMP, PNG text chunks, and JPEG APP13 IPTC-IIM for `"editorial only"` or `"no manipulation"` restrictions before locking any asset.
3. **Integrate:** `python3 scripts/integrate-photo.py` renders `P1`–`P4` outputs into `deck/assets/photos/web/`.
4. **Verify provenance parity:** Record every non-exempt photo in `assets/manifest.json` and `CREDITS.md`, then run `npx aa-de verify <dir>` to verify parity.
