# Prerequisites

Open Deck Engine splits dependencies into three clear tiers so you only install what your deck actually uses.

## Tier 1: Core Build & HTML Preview (Required)

Everything needed to scaffold v2 decks, author slides and notes, run static verification (`verify.py --skip-browser`), bundle self-contained `dist/deck.html`, and run `npm run check`:

- **Python >= 3.10** with **PyYAML** (`pip install pyyaml` or `sudo apt-get install -y python3-yaml`)
- **Node.js >= 20** (includes `node --test` and native ESM); run `npm ci --ignore-scripts` to install the pinned `jsqr` + `pngjs` QR decoder packages
- **Any modern web browser** (Chrome, Firefox, Safari, Edge) to open `dist/deck.html` directly via `file://`

### QR Verification Backends (Required only when a deck includes QR assets)

QR verification (`tools/verify.py`, `scripts/verify-qr.py`) fails closed unless a standard SVG renderer and QR decoder are available (or `--skip-qr` is passed):

- **SVG -> PNG renderer** (any one of): `rsvg-convert` (`librsvg2-bin`), `resvg`, `cairosvg`, ImageMagick (`magick`/`convert`), or Chromium
- **QR decoder** (any one of): `zbarimg` (`zbar-tools`), `pyzbar`, `cv2` (`opencv-python`), or the pinned `jsqr` + `pngjs` npm packages (`npm ci --ignore-scripts`)

```bash
# Ubuntu / Debian (native CLI tools)
sudo apt-get update && sudo apt-get install -y --no-install-recommends librsvg2-bin zbar-tools
```

Verify Tier 1 tools:

```bash
python3 --version
python3 -c "import yaml; print(yaml.__version__)"
node -v
```

## Tier 2: PDF Export, Arrows QA & Visual Checks (Optional)

Needed for lossless 1920x1080 PDF export (`export_pdf.js`), live SVG connector verification (`tools/arrows.js`), clip verification (`tools/clipback.js`), full-resolution step screenshots (`tools/shoot.js`), and browser-backed `tools/verify.py`:

- **Playwright** (`playwright` or `playwright-core`) + **Chromium**

### Playwright (recommended, cross-platform)

```bash
npm install --no-save playwright
npx playwright install chromium
```

### System Chromium / Chrome (optional binary override via `CHROME_PATH` / `CHROMIUM_PATH`)

- **macOS (Homebrew):** `brew install --cask google-chrome` *(or use `npx playwright install chromium` above)*
- **Ubuntu / Debian:** `sudo apt-get update && sudo apt-get install -y chromium` *(or `chromium-browser`)*
- **Fedora:** `sudo dnf install -y chromium`

Run with a custom Chromium or Playwright path:

```bash
CHROME_PATH=/path/to/chromium NODE_PATH=/path/to/node_modules npm run export
```

## Tier 3: Optional Rich Media Studio (Not Required for Core Decks)

Install only if you author animated Manim clips, AI-to-Vector cast SVGs, RoughJS sketches, or P1–P4 processed photography:

- **Manim CE >= 0.22.1** (`pip install manim`) + **pycairo** — transparent CPU-only causal motion scenes (`engine/brand-v2.py`, `engine/encode-v2.py`)
- **ffmpeg** with `libvpx-vp9` — RGBA `ALPHA_MODE=1` WebM encoding (`engine/encode-v2.py`)
- **Rust `vtracer`** (`pip install "vtracer<1.0"`) + **SVGO** (`npm install -D svgo`) + **lxml**, **numpy**, **svgelements** — AI-to-Vector cast pipeline (`scripts/vectorize-art.py`, `scripts/svg-tokenize.py`, `scripts/verify-svg.py`)
- **RoughJS** (`npm install -D roughjs`) — headless sketchy SVG hypothesis compilation (`scripts/rough-compile.mjs`)
- **Pillow**, **SciPy**, **Poppler (`pdfinfo`, `pdftotext`)**, and optional **rembg** — photo curation, P1–P4 adaptation checks, and PaperBanana diagram QA
