#!/usr/bin/env python3
"""Track V1 AI-to-Vector pipeline: pure-white border snap -> denoise -> Rust vtracer -> svg-tokenize."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
import vtracer


def precondition_raster(src: Path, dst: Path) -> None:
    im = Image.open(src).convert("RGB")
    arr = np.asarray(im, dtype=np.uint8).copy()
    # Corner flood-fill near-white snap to exact (255,255,255)
    near_white = arr.min(axis=2) >= 242
    h, w = near_white.shape
    vis = np.zeros_like(near_white, dtype=bool)
    stack = [(0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)]
    while stack:
        y, x = stack.pop()
        if vis[y, x] or not near_white[y, x]:
            continue
        vis[y, x] = True
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and not vis[ny, nx] and near_white[ny, nx]:
                stack.append((ny, nx))
    arr[vis] = 255
    # Tight crop foreground + 32px symmetric pure-white pad
    fg = ~vis
    if fg.any():
        ys, xs = np.where(fg)
        crop = Image.fromarray(arr[ys.min():ys.max()+1, xs.min():xs.max()+1], "RGB")
        padded = Image.new("RGB", (crop.width + 64, crop.height + 64), (255, 255, 255))
        padded.paste(crop, (32, 32))
    else:
        padded = Image.fromarray(arr, "RGB")
    if max(padded.size) < 1024:
        scale = 1024.0 / max(padded.size)
        padded = padded.resize((int(padded.width * scale), int(padded.height * scale)), Image.Resampling.LANCZOS)
    padded = padded.filter(ImageFilter.MedianFilter(size=3))
    padded.save(dst)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", type=Path)
    ap.add_argument("dst", type=Path)
    ap.add_argument("--tokens", type=Path)
    ap.add_argument("--preserve-human-tones", action="store_true")
    ap.add_argument("--asset-id", default="")
    ap.add_argument("--hierarchical", default="stacked", choices=["stacked", "cutout"])
    ap.add_argument("--filter-speckle", type=int, default=12)
    ap.add_argument("--color-precision", type=int, default=6)
    ap.add_argument("--layer-difference", type=int, default=24)
    ap.add_argument("--corner-threshold", type=int, default=55)
    ap.add_argument("--length-threshold", type=float, default=4.5)
    a = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        pre = td_p / "pre.png"
        raw_svg = td_p / "raw.svg"
        precondition_raster(a.src, pre)
        vtracer.convert_image_to_svg_py(
            str(pre), str(raw_svg),
            colormode="color", hierarchical=a.hierarchical, mode="spline",
            filter_speckle=a.filter_speckle, color_precision=a.color_precision,
            layer_difference=a.layer_difference, corner_threshold=a.corner_threshold,
            length_threshold=a.length_threshold, max_iterations=12, splice_threshold=45,
            path_precision=2,
        )
        tok_py = Path(__file__).resolve().parent / "svg-tokenize.py"
        cmd = [sys.executable, str(tok_py), str(raw_svg), str(a.dst), "--asset-id", a.asset_id or a.dst.stem]
        if a.tokens:
            cmd.extend(["--tokens", str(a.tokens)])
        if a.preserve_human_tones:
            cmd.append("--preserve-human-tones")
        r = subprocess.run(cmd, capture_output=True, text=True, check=True)
        print(r.stdout.strip())


if __name__ == "__main__":
    main()
