#!/usr/bin/env python3
"""Strip outer #FFFFFF rect, flatten with Manim-safe SVGO, and CIELAB/CIEDE2000 tokenize fills/strokes.

Emits specificity-0 static hex presentation attributes (Manim SVGMobject compatible!) PLUS
semantic `.tok-*` CSS classes (overridden live by deck.css custom properties for brand switching!).
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import lxml.etree as ET
import numpy as np
import svgelements

SVG_NS = "http://www.w3.org/2000/svg"
SVGO_CFG = str(Path(__file__).resolve().parent / "svgo.manim.config.mjs")
LOCAL_SVGO_BIN = str(Path(__file__).resolve().parent.parent / "node_modules" / ".bin" / "svgo")
CONTAINER_SVGO_BIN = "/opt/deck-node/node_modules/.bin/svgo"


def resolve_svgo_bin() -> str:
    """Resolve the svgo binary from SVGO_BIN, PATH, NODE_PATH, local node_modules, or container paths."""
    env_bin = os.environ.get("SVGO_BIN", "").strip()
    if env_bin:
        p = Path(env_bin)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
        raise FileNotFoundError(f"SVGO_BIN is not an executable binary: {env_bin}")
    found = shutil.which("svgo")
    if found:
        return found
    candidates = []
    for entry in os.environ.get("NODE_PATH", "").split(os.pathsep):
        if entry.strip():
            candidates.append(Path(entry.strip()) / ".bin" / "svgo")
    candidates.extend([Path(LOCAL_SVGO_BIN), Path(CONTAINER_SVGO_BIN)])
    for cand in candidates:
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    raise FileNotFoundError(
        "svgo binary not found in PATH, NODE_PATH, local node_modules/.bin, or /opt/deck-node/node_modules/.bin"
    )

DEFAULT_TOKENS = {
    "ink": "#071B33",
    "ink2": "#233C57",
    "muted": "#566D85",
    "chip": "#EEF2F7",
    "focus": "#210ECA",
    "good": "#0E6A61",
    "good-tint": "#D9EFEB",
    "bad": "#B0322A",
    "bad-tint": "#F6DEDB",
    "gold": "#8A6410",
    "gold-tint": "#F5EAD2",
    "track": "#F2C14E",
    "paper": "#FFFFFF",
}
HUMAN_TONES = {
    "skin-light": "#F2D2BD",
    "skin-mid": "#D8A47F",
    "skin-warm": "#A56B46",
    "hair-dark": "#2C221E",
}


def hex_to_rgb(h: str) -> tuple[int, int, int] | None:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        return None
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_lab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    c = np.array(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    x = lin[0] * 0.4124564 + lin[1] * 0.3575761 + lin[2] * 0.1804375
    y = lin[0] * 0.2126729 + lin[1] * 0.7151522 + lin[2] * 0.0721750
    z = lin[0] * 0.0193339 + lin[1] * 0.1191920 + lin[2] * 0.9503041
    xyz = np.array([x / 0.95047, y / 1.00000, z / 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return float(116.0 * f[1] - 16.0), float(500.0 * (f[0] - f[1])), float(200.0 * (f[1] - f[2]))


def delta_e(lab1, lab2) -> float:
    """Compute CIEDE2000 color difference (Sharma, Wu, Dalal 2005) with kL=kC=kH=1."""
    l1, a1, b1 = lab1
    l2, a2, b2 = lab2
    c1 = math.hypot(a1, b1)
    c2 = math.hypot(a2, b2)
    c_bar = 0.5 * (c1 + c2)
    c_bar7 = c_bar ** 7
    g = 0.5 * (1.0 - math.sqrt(c_bar7 / (c_bar7 + 25.0 ** 7)))
    a1p = (1.0 + g) * a1
    a2p = (1.0 + g) * a2
    c1p = math.hypot(a1p, b1)
    c2p = math.hypot(a2p, b2)

    def hue_prime(ap, bp):
        if ap == 0.0 and bp == 0.0:
            return 0.0
        ang = math.degrees(math.atan2(bp, ap))
        return ang + 360.0 if ang < 0.0 else ang

    h1p = hue_prime(a1p, b1)
    h2p = hue_prime(a2p, b2)

    dl_p = l2 - l1
    dc_p = c2p - c1p
    if c1p * c2p == 0.0:
        dh_p = 0.0
    elif abs(h2p - h1p) <= 180.0:
        dh_p = h2p - h1p
    elif h2p - h1p > 180.0:
        dh_p = (h2p - h1p) - 360.0
    else:
        dh_p = (h2p - h1p) + 360.0

    d_h_p = 2.0 * math.sqrt(c1p * c2p) * math.sin(math.radians(dh_p / 2.0))

    l_bar_p = 0.5 * (l1 + l2)
    c_bar_p = 0.5 * (c1p + c2p)
    if c1p * c2p == 0.0:
        h_bar_p = h1p + h2p
    elif abs(h1p - h2p) <= 180.0:
        h_bar_p = 0.5 * (h1p + h2p)
    elif (h1p + h2p) < 360.0:
        h_bar_p = 0.5 * (h1p + h2p + 360.0)
    else:
        h_bar_p = 0.5 * (h1p + h2p - 360.0)

    t = (
        1.0
        - 0.17 * math.cos(math.radians(h_bar_p - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * h_bar_p))
        + 0.32 * math.cos(math.radians(3.0 * h_bar_p + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * h_bar_p - 63.0))
    )
    d_theta = 30.0 * math.exp(-(((h_bar_p - 275.0) / 25.0) ** 2))
    c_bar_p7 = c_bar_p ** 7
    r_c = 2.0 * math.sqrt(c_bar_p7 / (c_bar_p7 + 25.0 ** 7))
    l_term = (l_bar_p - 50.0) ** 2
    s_l = 1.0 + (0.015 * l_term) / math.sqrt(20.0 + l_term)
    s_c = 1.0 + 0.045 * c_bar_p
    s_h = 1.0 + 0.015 * c_bar_p * t
    r_t = -math.sin(math.radians(2.0 * d_theta)) * r_c

    return math.sqrt(
        (dl_p / s_l) ** 2
        + (dc_p / s_c) ** 2
        + (d_h_p / s_h) ** 2
        + r_t * (dc_p / s_c) * (d_h_p / s_h)
    )


def load_palette(tokens_path: Path | None, preserve_human: bool) -> dict[str, str]:
    pal = dict(DEFAULT_TOKENS)
    if tokens_path and tokens_path.exists():
        raw = json.loads(tokens_path.read_text())
        colors = raw.get("color") or raw
        for k, v in colors.items():
            if isinstance(v, str) and hex_to_rgb(v):
                pal[k.replace("_", "-")] = v.upper()
    if preserve_human:
        pal.update(HUMAN_TONES)
    return pal


def tokenize_svg(src: Path, dst: Path, tokens_path: Path | None, preserve_human: bool, asset_id: str):
    pal = load_palette(tokens_path, preserve_human)
    pal_labs = {k: rgb_to_lab(hex_to_rgb(v)) for k, v in pal.items()}
    white_lab = rgb_to_lab((255, 255, 255))

    svgo_bin = resolve_svgo_bin()
    with tempfile.NamedTemporaryFile(suffix=".svg", delete=False) as tf:
        tmp_svgo = Path(tf.name)
    try:
        subprocess.run([svgo_bin, "--config", SVGO_CFG, "-i", str(src), "-o", str(tmp_svgo)], check=True, capture_output=True)

        parsed_svg = svgelements.SVG.parse(str(tmp_svgo))
        svg_w = float(parsed_svg.width or 1000)
        svg_h = float(parsed_svg.height or 1000)
        total_area = max(svg_w * svg_h, 1.0)

        tree = ET.parse(str(tmp_svgo))
        root = tree.getroot()
        if not root.get("viewBox"):
            root.set("viewBox", f"0 0 {svg_w:g} {svg_h:g}")
        root.set("preserveAspectRatio", "xMidYMid meet")

        # Strip disallowed Manim tags (<clipPath>, <mask>, <filter>, <image>, <style>, <script>)
        for bad_tag in ("clipPath", "mask", "filter", "image", "style", "script", "foreignObject"):
            for el in root.findall(f".//{{{SVG_NS}}}{bad_tag}"):
                par = el.getparent()
                if par is not None:
                    par.remove(el)

        # Remove outer #FFFFFF background path(s) and snap fills/strokes to palette
        removed_bg = 0
        snapped = 0
        for el in list(root.iter()):
            if not isinstance(el.tag, str):
                continue
            tag = el.tag.split("}")[-1]
            if tag not in ("path", "rect", "circle", "ellipse", "polygon", "polyline", "line"):
                continue
            # Strip clip-path/mask/filter attributes
            for attr in ("clip-path", "mask", "filter", "style"):
                if attr in el.attrib:
                    del el.attrib[attr]
            fill = el.get("fill")
            if fill and fill not in ("none", "transparent"):
                rgb = hex_to_rgb(fill)
                if rgb:
                    lab = rgb_to_lab(rgb)
                    # Detect full-canvas outer white rect/path
                    if delta_e(lab, white_lab) <= 5.0 and tag == "path" and el.get("d"):
                        try:
                            bb = svgelements.Path(el.get("d")).bbox()
                            if bb and ((bb[2] - bb[0]) * (bb[3] - bb[1])) / total_area >= 0.88:
                                par = el.getparent()
                                if par is not None:
                                    par.remove(el)
                                    removed_bg += 1
                                    continue
                        except Exception:
                            pass
                    best_k = min(pal_labs, key=lambda k: delta_e(lab, pal_labs[k]))
                    el.set("fill", pal[best_k])
                    el.set("class", f"tok-{best_k}")
                    el.set("data-sem", best_k)
                    snapped += 1
            stroke = el.get("stroke")
            if stroke and stroke not in ("none", "transparent"):
                rgb = hex_to_rgb(stroke)
                if rgb:
                    lab = rgb_to_lab(rgb)
                    best_k = min(pal_labs, key=lambda k: delta_e(lab, pal_labs[k]))
                    el.set("stroke", pal[best_k])
                    prev_cls = el.get("class", "")
                    el.set("class", f"{prev_cls} tok-s-{best_k}".strip())

        if asset_id:
            root.set("data-asset-id", asset_id)
        dst.parent.mkdir(parents=True, exist_ok=True)
        tree.write(str(dst), encoding="utf-8", xml_declaration=False)
        return {"ok": True, "out": str(dst), "removed_bg_paths": removed_bg, "snapped_elements": snapped, "bytes": dst.stat().st_size}
    finally:
        tmp_svgo.unlink(missing_ok=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--tokens", type=Path)
    ap.add_argument("--preserve-human-tones", action="store_true")
    ap.add_argument("--asset-id", default="")
    a = ap.parse_args()
    try:
        res = tokenize_svg(a.src, a.dst, a.tokens, a.preserve_human_tones, a.asset_id)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        sys.exit(1)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
