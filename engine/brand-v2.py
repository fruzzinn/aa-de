"""Open Deck Engine v2 brand presets and transparent Manim helpers (Manim CE >= 0.22.1, CPU-only)."""
from __future__ import annotations

import json
from pathlib import Path

BRAND_PRESETS = {
    "editorial-light": {
        "brand_mode": "editorial-light",
        "paper": "#FFFFFF",
        "ink": "#071B33",
        "ink2": "#233C57",
        "muted": "#566D85",
        "footer": "#002553",
        "focus": "#210ECA",
        "focus_ink": "#180A99",
        "focus_tint": "#E9ECFF",
        "good": "#0E6A61",
        "good_tint": "#D9EFEB",
        "bad": "#B0322A",
        "bad_tint": "#F6DEDB",
        "gold": "#8A6410",
        "gold_tint": "#F5EAD2",
    },
    "editorial-slate": {
        "brand_mode": "editorial-slate",
        "paper": "#FFFFFF",
        "ink": "#0F172A",
        "ink2": "#334155",
        "muted": "#64748B",
        "footer": "#0F172A",
        "focus": "#1684FF",
        "focus_ink": "#0E63CC",
        "focus_tint": "#EBF4FF",
        "good": "#0E6A61",
        "good_tint": "#D9EFEB",
        "bad": "#B0322A",
        "bad_tint": "#F6DEDB",
        "gold": "#8A6410",
        "gold_tint": "#F5EAD2",
    },
    "editorial-ink": {
        "brand_mode": "editorial-ink",
        "paper": "#FCFAF3",
        "ink": "#111827",
        "ink2": "#374151",
        "muted": "#6B7280",
        "footer": "#111827",
        "focus": "#1D4ED8",
        "focus_ink": "#1E40AF",
        "focus_tint": "#EFF6FF",
        "good": "#0F766E",
        "good_tint": "#CCFBF1",
        "bad": "#B91C1C",
        "bad_tint": "#FEE2E2",
        "gold": "#92400E",
        "gold_tint": "#FEF3C7",
    },
}

PALETTE = {
    "ink": "#071B33",
    "ink2": "#233C57",
    "muted": "#566D85",
    "focus": "#210ECA",
    "accent": "#1684FF",
    "good": "#0E6A61",
    "bad": "#B0322A",
    "gold": "#8A6410",
    "paper": "#FFFFFF",
}


def load_brand_preset(name: str = "editorial-light", custom_path: str | Path | None = None) -> dict[str, str]:
    """Return a merged brand palette from built-in presets and an optional JSON/YAML override file."""
    base = dict(BRAND_PRESETS.get(name, BRAND_PRESETS["editorial-light"]))
    if custom_path is not None:
        path = Path(custom_path)
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() in (".yaml", ".yml"):
            import yaml
            overrides = yaml.safe_load(raw) or {}
        else:
            overrides = json.loads(raw)
        if not isinstance(overrides, dict):
            raise ValueError(f"Brand override file must contain a mapping: {path}")
        for key, value in overrides.items():
            if isinstance(value, str):
                base[key] = value
    return base


def _require_manim():
    import numpy as np
    from manim import ImageMobject, ManimColor, SVGMobject, VGroup, VMobject
    return np, ImageMobject, ManimColor, SVGMobject, VGroup, VMobject


def load_cast_svg(svg_path: str | Path, height: float = 2.0):
    """Import a verified static-hex Track-V1 SVG cleanly (zero var()/clipPath)."""
    _, _, _, SVGMobject, _, _ = _require_manim()
    mob = SVGMobject(str(svg_path))
    mob.scale_to_fit_height(height)
    return mob


def dim_context_whiteblend(mob, factor: float = 0.25):
    """Blend RGB toward #FFFFFF at full fill_opacity=1.0 (eliminates stacked-path alpha double-darkening)."""
    np, _, ManimColor, _, _, _ = _require_manim()
    white = np.array([1.0, 1.0, 1.0])
    for sub in mob.family_members_with_points():
        fc = sub.get_fill_color()
        if fc is not None and sub.get_fill_opacity() > 0:
            rgb = np.array(fc.to_rgb())
            blended = rgb * factor + white * (1.0 - factor)
            sub.set_fill(ManimColor.from_rgb(blended), opacity=1.0)
        sc = sub.get_stroke_color()
        if sc is not None and sub.get_stroke_opacity() > 0:
            rgb = np.array(sc.to_rgb())
            blended = rgb * factor + white * (1.0 - factor)
            sub.set_stroke(ManimColor.from_rgb(blended), opacity=1.0)
    return mob


def crayon_box(target, color: str = "#49596B", pad: float = 0.16, seed: int = 42):
    """Hand-drawn double-stroke slightly jittered lasso with subtle corner overshoots."""
    np, _, _, _, VGroup, VMobject = _require_manim()
    rng = np.random.default_rng(seed)
    ul = target.get_corner(np.array([-1, 1, 0])) + np.array([-pad, pad, 0])
    ur = target.get_corner(np.array([1, 1, 0])) + np.array([pad, pad, 0])
    dr = target.get_corner(np.array([1, -1, 0])) + np.array([pad, -pad, 0])
    dl = target.get_corner(np.array([-1, -1, 0])) + np.array([-pad, -pad, 0])
    grp = VGroup()
    for sw, op in ((2.8, 0.90), (1.9, 0.55)):
        pts = [p + np.array([rng.uniform(-0.02, 0.02), rng.uniform(-0.02, 0.02), 0]) for p in (ul, ur, dr, dl, ul)]
        m = VMobject(stroke_color=color, stroke_width=sw, stroke_opacity=op)
        m.set_points_as_corners(pts)
        grp.add(m)
    return grp


def manim_photo_mobject(png_path: str | Path, height: float = 2.6):
    """Load an 8-bit RGBA/RGB photo cutout at native scale (requires Manim CE >= 0.22.1 + Pillow)."""
    _, ImageMobject, _, _, _, _ = _require_manim()
    im = ImageMobject(str(png_path))
    im.scale_to_fit_height(height)
    return im
