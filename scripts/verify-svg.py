#!/usr/bin/env python3
"""Track V3 Gate A: Deterministic SVG integrity, payload/path cap, active-content block, and live CPU Manim SVGMobject check."""
import argparse
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
import lxml.etree as ET

SVG_NS = "http://www.w3.org/2000/svg"
FORBIDDEN_TAGS = {
    "script", "foreignobject", "iframe", "object", "embed",
    "applet", "image", "style", "animate", "animatetransform",
    "animatemotion", "animatecolor", "set", "discard", "handler",
    "audio", "video",
}
UNSAFE_URI_RE = re.compile(r"^\s*(?:javascript|vbscript|data)\s*:", re.I)
EXTERNAL_URL_RE = re.compile(r"^\s*(?:https?|ftp|file)\s*:|^\s*//", re.I)
CSS_UNSAFE_RE = re.compile(r"@import|url\s*\(\s*[\"']?\s*(?:https?:|ftp:|file:|//|data:|javascript:|vbscript:)|(?:javascript|vbscript|data)\s*:", re.I)
SHAPE_TAGS = {"path", "rect", "circle", "ellipse", "polygon", "polyline", "line"}
VALID_ROOT_TAGS = {"svg", f"{{{SVG_NS}}}svg"}
VALID_SHAPE_TAGS = SHAPE_TAGS | {f"{{{SVG_NS}}}{t}" for t in SHAPE_TAGS}


def verify_svg(
    svg_path: Path,
    check_manim: bool = True,
    max_bytes: int = 122880,
    max_paths: int = 350,
    max_aspect_delta: float = 2.0,
) -> dict:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    raw = svg_path.read_text(errors="replace")
    fails = []
    if re.search(r"<image\b|data:image/", raw, re.I):
        fails.append("embedded raster <image> / data:image/ forbidden in true vector SVG")
    if re.search(r"<\?xml-stylesheet\b", raw, re.I):
        fails.append("xml-stylesheet processing instruction forbidden in SVG")
    if re.search(r'\b(?:fill|stroke)\s*=\s*["\']var\(', raw):
        fails.append("CSS var(...) inside fill/stroke presentation attribute breaks Manim SVGMobject")
    size = svg_path.stat().st_size
    if size > max_bytes:
        fails.append(f"SVG size {size} B > {max_bytes} B budget")

    vb = None
    vb_ar = None
    path_count = 0
    root = None
    try:
        parser = ET.XMLParser(resolve_entities=False, no_network=True)
        tree = ET.parse(str(svg_path), parser=parser)
        root = tree.getroot()
    except ET.XMLSyntaxError as exc:
        fails.append(f"malformed SVG XML: {exc}")

    if root is not None:
        if not isinstance(root.tag, str) or root.tag not in VALID_ROOT_TAGS:
            fails.append(f"root element must be lowercase <svg> in SVG namespace, got <{root.tag}>")
        vb = root.get("viewBox")
        if not vb:
            fails.append("missing explicit viewBox")
        else:
            try:
                nums = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if x]
            except ValueError:
                nums = []
            if len(nums) != 4 or not all(math.isfinite(x) for x in nums) or nums[2] <= 0 or nums[3] <= 0:
                fails.append(f"malformed or non-positive viewBox '{vb}'")
            else:
                vb_ar = nums[2] / nums[3]

        for el in root.iter():
            if not isinstance(el.tag, str):
                continue
            tag = el.tag.split("}")[-1].lower()
            if tag in FORBIDDEN_TAGS:
                fails.append(f"forbidden <{tag}> element in SVG")
            for k, v in el.attrib.items():
                attr_name = k.split("}")[-1].lower()
                if attr_name.startswith("on"):
                    fails.append(f"forbidden event handler attribute '{attr_name}'")
                val_str = str(v).strip()
                if UNSAFE_URI_RE.search(val_str) or EXTERNAL_URL_RE.search(val_str):
                    fails.append(f"forbidden URI scheme/external reference in attribute '{attr_name}'")
                if attr_name in ("href", "src") and not val_str.startswith("#"):
                    fails.append(f"external or non-fragment reference forbidden in '{attr_name}': {val_str[:80]}")
                if attr_name == "style" and CSS_UNSAFE_RE.search(val_str):
                    fails.append("forbidden CSS @import/url() inside style attribute")
                elif CSS_UNSAFE_RE.search(val_str):
                    fails.append(f"forbidden CSS/URI pattern in attribute '{attr_name}'")
                if attr_name in ("fill", "stroke") and val_str.lower().startswith("var("):
                    fails.append("CSS var(...) inside fill/stroke attribute breaks Manim SVGMobject")
            if el.tag in VALID_SHAPE_TAGS:
                path_count += 1

        if path_count == 0:
            fails.append("SVG contains 0 vector shapes")
        if path_count > max_paths:
            fails.append(f"path count {path_count} > {max_paths}")

    manim_ok = None
    manim_ar = None
    aspect_delta_pct = None
    if check_manim and not fails:
        try:
            with tempfile.TemporaryDirectory(prefix="verify_svg_") as tmp_dir:
                tmp_svg = Path(tmp_dir) / "input.svg"
                tmp_svg.write_bytes(svg_path.read_bytes())
                from manim import SVGMobject, tempconfig
                with tempconfig({"media_dir": tmp_dir}):
                    mob = SVGMobject(str(tmp_svg))
            if len(mob.submobjects) == 0 or mob.width <= 0 or mob.height <= 0:
                fails.append("Manim SVGMobject loaded empty/zero-size geometry")
                manim_ok = False
            else:
                manim_ar = round(float(mob.width) / float(mob.height), 4)
                if vb_ar is not None:
                    aspect_delta_pct = round(abs(manim_ar - vb_ar) / vb_ar * 100.0, 3)
                    if aspect_delta_pct > max_aspect_delta:
                        fails.append(
                            f"Manim SVGMobject aspect delta {aspect_delta_pct:.2f}% > {max_aspect_delta:.2f}% "
                            f"(manim_ar={manim_ar}, viewBox_ar={vb_ar:.4f})"
                        )
                manim_ok = not fails
        except Exception as e:
            fails.append(f"Manim SVGMobject import failed: {e}")
            manim_ok = False

    return {
        "ok": not fails,
        "path": str(svg_path),
        "bytes": size,
        "path_count": path_count,
        "viewBox": vb,
        "viewBox_ar": round(vb_ar, 4) if vb_ar is not None else None,
        "manim_ar": manim_ar,
        "aspect_delta_pct": aspect_delta_pct,
        "manim_svgmobject_ok": manim_ok,
        "fails": fails,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("svg", type=Path)
    ap.add_argument("--no-manim", action="store_true")
    ap.add_argument("--max-paths", type=int, default=350)
    ap.add_argument("--max-aspect-delta", type=float, default=2.0)
    a = ap.parse_args()
    res = verify_svg(a.svg, check_manim=(not a.no_manim), max_paths=a.max_paths, max_aspect_delta=a.max_aspect_delta)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
