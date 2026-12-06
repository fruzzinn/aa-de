#!/usr/bin/env python3
"""Scaffold a fresh Open Deck Engine v2 repository with the self-contained 18-module engine and CI."""
import argparse
import html
import json
import os
import shutil
import sys
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent.parent
BUNDLED_ENGINE_FILES = (
    ("engine/build-v2.py", "deck/build.py"),
    ("engine/player.js", "deck/player.js"),
    ("engine/export_pdf.js", "deck/export_pdf.js"),
    ("engine/deck-v2-base.css", "deck/deck-v2-base.css"),
    ("engine/photo-modes.css", "deck/photo-modes.css"),
    ("engine/player-v2-addons.js", "deck/player-v2-addons.js"),
    ("engine/brand-v2.py", "scenes/brand_v2.py"),
    ("engine/encode-v2.py", "scenes/encode_v2.py"),
    ("engine/tools/merge_notes.py", "tools/merge_notes.py"),
    ("engine/tools/verify.py", "tools/verify.py"),
    ("engine/tools/check_slide.py", "tools/check_slide.py"),
    ("engine/tools/references.py", "tools/references.py"),
    ("engine/tools/deckpage.js", "tools/deckpage.js"),
    ("engine/tools/decode_qr.mjs", "tools/decode_qr.mjs"),
    ("engine/tools/measure.js", "tools/measure.js"),
    ("engine/tools/clipback.js", "tools/clipback.js"),
    ("engine/tools/arrows.js", "tools/arrows.js"),
    ("engine/tools/shoot.js", "tools/shoot.js"),
)

BRAND_THEMES = {
    "editorial-light": {
        "paper": "#FFFFFF",
        "ink": "#071B33",
        "ink_2": "#233C57",
        "muted": "#566D85",
        "focus": "#210ECA",
        "focus_tint": "#E9ECFF",
        "good": "#0E6A61",
        "bad": "#B0322A",
        "gold": "#8A6410",
    },
    "editorial-slate": {
        "paper": "#FFFFFF",
        "ink": "#0F172A",
        "ink_2": "#334155",
        "muted": "#64748B",
        "focus": "#1684FF",
        "focus_tint": "#EBF4FF",
        "good": "#0E6A61",
        "bad": "#B0322A",
        "gold": "#8A6410",
    },
    "editorial-ink": {
        "paper": "#FCFAF3",
        "ink": "#111827",
        "ink_2": "#374151",
        "muted": "#6B7280",
        "focus": "#1D4ED8",
        "focus_tint": "#EFF6FF",
        "good": "#0F766E",
        "bad": "#B91C1C",
        "gold": "#92400E",
    },
}


def seed_starter_deck(
    t: Path,
    slug: str,
    title: str,
    brand_mode: str,
    presenter: str = "Presenter",
    org: str = "Open Deck Engine",
) -> None:
    """Write minimal valid deck config, starter cover slide, and v2-wired index.html if absent."""
    palette = BRAND_THEMES.get(brand_mode, BRAND_THEMES["editorial-light"])
    tokens = {
        "brand_mode": brand_mode,
        "font": {
            "display": "Instrument Serif",
            "text": "IBM Plex Sans",
            "mono": "IBM Plex Mono",
            "hand": "Caveat",
        },
        "stage": {"w": 1920, "h": 1080, "margin_x": 102},
        "size": {"l": 55, "m": 30, "s": 24},
        "color": dict(palette),
    }
    if not (t / "deck/tokens.json").exists():
        (t / "deck/tokens.json").write_text(json.dumps(tokens, indent=2) + "\n")

    if not (t / "deck/spec.yaml").exists():
        safe_title = json.dumps(title)
        safe_slug = json.dumps(slug)
        safe_mode = json.dumps(brand_mode)
        safe_presenter = json.dumps(presenter)
        safe_org = json.dumps(org)
        (t / "deck/spec.yaml").write_text(
            f"meta:\n"
            f"  title: {safe_title}\n"
            f"  subtitle: {safe_slug}\n"
            f"  presenter: {safe_presenter}\n"
            f"  org: {safe_org}\n"
            f"  brand_mode: {safe_mode}\n"
            f'  lang: "en"\n'
            f"chapters:\n"
            f"  1:\n"
            f'    label: "Overview"\n'
            f"slides:\n"
            f"  - id: cover\n"
            f"    kind: cover\n"
            f"    chapter: 1\n"
            f"    title: {safe_title}\n"
            f"    steps: 1\n"
        )

    if not (t / "deck/deck.css").exists():
        (t / "deck/deck.css").write_text(
            "html, body { margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden; background: var(--c-paper, #FFFFFF); color: var(--c-ink, #071B33); font-family: var(--font-text, system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif); }\n"
            "#stage { position: fixed; inset: 0; display: flex; align-items: center; justify-content: center; background: var(--c-paper, #FFFFFF); }\n"
            "#deck { position: relative; width: 1920px; height: 1080px; flex: none; transform: scale(var(--scale, 1)); transform-origin: center center; }\n"
            ".slide { display: none; position: relative; width: 1920px; height: 1080px; overflow: hidden; }\n"
            ".slide.is-active { display: block; }\n"
            "svg.defs { position: absolute; width: 0; height: 0; overflow: hidden; pointer-events: none; }\n"
            ".clips { position: relative; width: 100%; height: 100%; }\n"
            "video.clip, img.clip-poster { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain; opacity: 0; visibility: hidden; pointer-events: none; }\n"
            "video.clip.is-shown, img.clip-poster.is-shown { opacity: 1; visibility: visible; }\n"
            "[data-in]:not(.is-in), [data-out].is-out, [data-only]:not(.is-now) { opacity: 0; visibility: hidden; }\n"
            "footer.foot { position: absolute; left: 0; right: 0; bottom: 0; height: 56px; padding: 0 102px; display: grid; grid-template-columns: max-content max-content minmax(0, 1fr) max-content; align-items: center; gap: 24px; background: var(--c-footer, #002553); color: #FFFFFF; font-size: 16px; box-sizing: border-box; }\n"
            "html.is-overview #stage, html.is-overview #deck { background: #0F172A; }\n"
            "html.is-overview .slide { display: block; position: absolute; left: 0; top: 0; width: 1920px; height: 1080px; transform-origin: 0 0; transform: translate(var(--x, 0px), var(--y, 0px)) scale(var(--ov-k, 0.25)); outline: 6px solid rgba(255, 255, 255, 0.24); cursor: pointer; }\n"
            "html.is-overview .slide.is-picked { outline: 10px solid var(--c-track, #F2C14E); z-index: 5; }\n"
            "html.is-overview .cin-bar { display: none; }\n"
        )

    esc_title = html.escape(title, quote=True)
    esc_mode = html.escape(brand_mode, quote=True)

    if not (t / "deck/slides/cover.html").exists():
        (t / "deck/slides/cover.html").write_text(
            f'<div class="canvas-v2"><header class="slide-head"><h1>{esc_title}</h1></header></div>\n'
        )

    if not (t / "deck/notes_parts/cover.yaml").exists():
        (t / "deck/notes_parts/cover.yaml").write_text(
            f"notes:\n"
            f'  - - "▸ Cover opens."\n'
            f"    - {json.dumps(f'Welcome to {title}.')}\n"
        )

    if not (t / "references.bib").exists():
        (t / "references.bib").write_text("")

    if not (t / "CREDITS.md").exists():
        (t / "CREDITS.md").write_text("| Asset | File | Author | License | Credit Line |\n|---|---|---|---|---|\n")

    if not (t / "assets/manifest.json").exists():
        (t / "assets/manifest.json").write_text(json.dumps({"credits_file": "CREDITS.md", "assets": {}}, indent=2) + "\n")

    if not (t / "package.json").exists():
        (t / "package.json").write_text(json.dumps({"private": True, "type": "commonjs"}, indent=2) + "\n")

    if not (t / "deck/index.html").exists():
        deck_data = (
            json.dumps({
                "title": title,
                "presenter": presenter,
                "org": org,
                "slides": [{"id": "cover", "kind": "cover", "title": title, "steps": 1, "notes": [["▸ Cover opens.", f"Welcome to {title}."]]}],
            })
            .replace("<", "\\u003c")
            .replace(">", "\\u003e")
            .replace("&", "\\u0026")
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029")
        )
        (t / "deck/index.html").write_text(
            f'<!doctype html>\n<html lang="en" data-brand-mode="{esc_mode}">\n<head>\n'
            f'<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{esc_title}</title>\n'
            f'<link rel="stylesheet" href="deck.css">\n'
            f'<link rel="stylesheet" href="deck-v2-base.css">\n'
            f'<link rel="stylesheet" href="photo-modes.css">\n'
            f'</head>\n<body>\n<div id="stage"><main id="deck">\n'
            f'<section class="slide is-active" id="cover" data-kind="cover" data-chapter="1" data-steps="1" aria-label="{esc_title}">\n'
            f'<div class="stage-body"><div class="canvas-v2"><header class="slide-head"><h1>{esc_title}</h1></header></div></div>\n'
            f'</section>\n</main></div>\n'
            f'<script type="application/json" id="deck-data">{deck_data}</script>\n'
            f'<script src="player.js"></script>\n'
            f'<script src="player-v2-addons.js"></script>\n'
            f'</body>\n</html>\n'
        )


def fail(msg: str) -> None:
    print(json.dumps({"ok": False, "error": msg}))
    sys.exit(1)


def assert_safe_dest(root_real: Path, rel_path: str | Path) -> Path:
    dest = root_real / rel_path
    cur = root_real
    for part in Path(rel_path).parts:
        cur = cur / part
        if os.path.lexists(cur) and cur.is_symlink():
            fail(f"refusing to write through symlink inside target deck: {cur}")
    dest_real = dest.resolve(strict=False)
    if not dest_real.is_relative_to(root_real):
        fail(f"destination path escapes target deck root: {dest}")
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target_dir", type=Path)
    ap.add_argument("--slug", default=None)
    ap.add_argument("--title", default=None)
    ap.add_argument("--presenter", default="Presenter")
    ap.add_argument("--org", default="Open Deck Engine")
    ap.add_argument(
        "--brand-mode",
        default="editorial-light",
        choices=["editorial-light", "editorial-slate", "editorial-ink"],
    )
    ap.add_argument("--assets-root", type=Path, default=None)
    ap.add_argument("--no-host-assets", action="store_true")
    a = ap.parse_args()

    slug = a.slug or a.target_dir.name or "new-deck"
    title = a.title or slug.replace("-", " ").replace("_", " ").title()

    for src_rel, _dst_rel in BUNDLED_ENGINE_FILES:
        sp = ENGINE_ROOT / src_rel
        if not sp.is_file():
            fail(f"missing required bundled engine file: {sp}")

    env_assets = os.environ.get("DECK_ASSETS_ROOT", "").strip()
    explicit_assets = (a.assets_root is not None) or bool(env_assets)
    assets_root = a.assets_root if a.assets_root is not None else (Path(env_assets) if env_assets else None)
    if not a.no_host_assets and explicit_assets and assets_root is not None and not assets_root.is_dir():
        fail(f"configured assets root does not exist: {assets_root}")

    t = a.target_dir
    if os.path.lexists(t) and t.is_symlink():
        fail(f"target_dir must not be a symlink: {t}")
    t.mkdir(parents=True, exist_ok=True)
    root_real = t.resolve(strict=True)

    for d in (
        "assets/fonts", "assets/icons", "assets/logos",
        "deck/slides", "deck/notes_parts", "deck/assets/fonts", "deck/assets/icons",
        "deck/assets/logos", "deck/assets/photos/raw", "deck/assets/photos/web",
        "deck/assets/vectors", "deck/media/pb", "scenes", "tools", "grounding", ".work",
    ):
        assert_safe_dest(root_real, d).mkdir(parents=True, exist_ok=True)

    bundled_rel_set = {dst_rel for _, dst_rel in BUNDLED_ENGINE_FILES}
    for src_rel, dst_rel in BUNDLED_ENGINE_FILES:
        dst_path = assert_safe_dest(root_real, dst_rel)
        shutil.copy2(ENGINE_ROOT / src_rel, dst_path)

    host_assets_copied = False
    if not a.no_host_assets and assets_root is not None and assets_root.is_dir():
        base = assets_root / "engine-base"
        for sub in ("tools", "scenes"):
            sd = base / sub
            if sd.is_dir():
                for f in sd.glob("*"):
                    if f.is_file() and f"{sub}/{f.name}" not in bundled_rel_set:
                        shutil.copy2(f, assert_safe_dest(root_real, Path(sub) / f.name))
        for sub in ("fonts", "icons", "logos"):
            sd = assets_root / sub
            if sd.is_dir():
                for f in sd.iterdir():
                    if f.is_file():
                        shutil.copy2(f, assert_safe_dest(root_real, Path("assets") / sub / f.name))
                        shutil.copy2(f, assert_safe_dest(root_real, Path("deck/assets") / sub / f.name))
        host_assets_copied = True

    for seed_rel in (
        "deck/tokens.json", "deck/spec.yaml", "deck/deck.css",
        "deck/slides/cover.html", "deck/notes_parts/cover.yaml",
        "references.bib", "CREDITS.md", "assets/manifest.json", "package.json", "deck/index.html",
    ):
        assert_safe_dest(root_real, seed_rel)
    seed_starter_deck(root_real, slug, title, a.brand_mode, presenter=a.presenter, org=a.org)

    assert_safe_dest(root_real, ".gitignore").write_text(".work/preview/\n.work/pb/\n.work/photo_candidates/\ndeck/.preview-*.html\nbuild/media/\n__pycache__/\n")
    assert_safe_dest(root_real, ".gitlab-ci.yml").write_text("""image: node:22-bookworm-slim

stages: [verify]

deck:build-and-verify:
  stage: verify
  script:
    - apt-get update && apt-get install -y --no-install-recommends python3 python3-yaml
    - test -f deck/spec.yaml
    - python3 tools/merge_notes.py
    - python3 deck/build.py --strict
    - python3 tools/verify.py --no-build --skip-browser
""")
    print(json.dumps({
        "ok": True,
        "target": str(t),
        "slug": slug,
        "title": title,
        "brand_mode": a.brand_mode,
        "host_assets_copied": host_assets_copied,
    }))


if __name__ == "__main__":
    main()
