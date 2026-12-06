#!/usr/bin/env python3
"""Four-mode stylistic photo integration (P1 Kontext/stage, P2 forensic, P3 editorial/vignette, P4a white-lock, P4b CPU rembg)."""
import argparse
import base64
import io
import json
import os
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from scipy.ndimage import distance_transform_edt


def save_magic_safe(raw: bytes, out_base: Path) -> Path:
    im = Image.open(io.BytesIO(raw))
    out_base.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_base)
    return out_base


def hermite_white_lock(im: Image.Image, thresh: int = 246) -> Image.Image:
    arr = np.asarray(im.convert("RGB"), dtype=np.float32)
    mn = arr.min(axis=2)
    mask = mn >= thresh
    # Only snap border-connected near-white pixels
    h, w = mask.shape
    visited = np.zeros_like(mask, dtype=bool)
    stack = []
    for x in range(w):
        if mask[0, x]: stack.append((0, x))
        if mask[h - 1, x]: stack.append((h - 1, x))
    for y in range(h):
        if mask[y, 0]: stack.append((y, 0))
        if mask[y, w - 1]: stack.append((y, w - 1))
    while stack:
        cy, cx = stack.pop()
        if visited[cy, cx]: continue
        visited[cy, cx] = True
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not visited[ny, nx]:
                stack.append((ny, nx))
    arr[visited] = 255.0
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def p3_editorial_grade(im: Image.Image, vignette: bool = True, fx: float = 0.5, fy: float = 0.45) -> Image.Image:
    im = ImageOps.exif_transpose(im).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    # Lift crushed blacks subtly toward #071B33 archival slate floor (7, 27, 51)
    arr[:, :, 0] = np.clip(arr[:, :, 0] * 0.97 + 7.0 * 0.03, 0, 255)
    arr[:, :, 1] = np.clip(arr[:, :, 1] * 0.97 + 27.0 * 0.03, 0, 255)
    arr[:, :, 2] = np.clip(arr[:, :, 2] * 0.96 + 51.0 * 0.04, 0, 255)
    if vignette:
        h, w, _ = arr.shape
        yy, xx = np.mgrid[0:h, 0:w]
        dist = np.sqrt(((xx / max(w, 1) - fx) / 0.52) ** 2 + ((yy / max(h, 1) - fy) / 0.52) ** 2)
        blend = np.clip((dist - 0.62) / 0.34, 0.0, 1.0) ** 2
        arr = arr * (1.0 - blend[:, :, None]) + 255.0 * blend[:, :, None]
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def p4b_cpu_cutout(im: Image.Image) -> Image.Image:
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ.setdefault("U2NET_HOME", str(Path.home() / ".u2net"))
    from rembg import new_session, remove
    sess = new_session("isnet-general-use", providers=["CPUExecutionProvider"])
    buf = io.BytesIO()
    ImageOps.exif_transpose(im).convert("RGB").save(buf, format="PNG")
    cut = Image.open(io.BytesIO(remove(buf.getvalue(), session=sess))).convert("RGBA")
    arr = np.asarray(cut, dtype=np.uint8).copy()
    alpha = arr[:, :, 3]
    # Foreground color defringe using nearest solid interior pixel
    solid = alpha >= 220
    if solid.any():
        _, inds = distance_transform_edt(~solid, return_indices=True)
        edge = (alpha > 8) & (~solid)
        arr[edge, 0] = arr[inds[0][edge], inds[1][edge], 0]
        arr[edge, 1] = arr[inds[0][edge], inds[1][edge], 1]
        arr[edge, 2] = arr[inds[0][edge], inds[1][edge], 2]
    # Add soft elliptical #071B33 ground shadow
    out_im = Image.fromarray(arr, "RGBA")
    canvas = Image.new("RGBA", (out_im.width + 16, out_im.height + 24), (0, 0, 0, 0))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    sd.ellipse(
        (int(canvas.width * 0.18), canvas.height - 26, int(canvas.width * 0.82), canvas.height - 6),
        fill=(7, 27, 51, 36),
    )
    sh = sh.filter(ImageFilter.GaussianBlur(8))
    canvas.alpha_composite(sh)
    canvas.alpha_composite(out_im, (8, 8))
    return canvas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--mode", required=True, choices=["P1-together", "P2", "P3-vignette", "P3-grade", "P4a-whitelock", "P4b-cutout"])
    ap.add_argument("--prompt", default="")
    ap.add_argument("--model", default="black-forest-labs/FLUX.1-kontext-pro")
    ap.add_argument("--aspect-ratio", default="16:9")
    ap.add_argument("--fx", type=float, default=0.5)
    ap.add_argument("--fy", type=float, default=0.45)
    ap.add_argument("--callback-out", type=Path)
    a = ap.parse_args()

    im = ImageOps.exif_transpose(Image.open(a.src))
    a.out.parent.mkdir(parents=True, exist_ok=True)

    if a.mode == "P2":
        im.convert("RGB").save(a.out, quality=92)
    elif a.mode == "P3-vignette":
        p3_editorial_grade(im, vignette=True, fx=a.fx, fy=a.fy).save(a.out, quality=92)
    elif a.mode == "P3-grade":
        p3_editorial_grade(im, vignette=False).save(a.out, quality=92)
    elif a.mode == "P4a-whitelock":
        hermite_white_lock(im).save(a.out)
    elif a.mode == "P4b-cutout":
        p4b_cpu_cutout(im).save(a.out)
    elif a.mode == "P1-together":
        from together import Together
        client = Together()
        buf = io.BytesIO()
        im.convert("RGB").save(buf, format="PNG")
        b64_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        resp = client.images.generate(
            model=a.model,
            prompt=a.prompt,
            image_url=b64_uri,
            steps=28,
            output_format="png",
            response_format="base64",
            extra_body={"aspect_ratio": a.aspect_ratio},
        )
        raw = base64.b64decode(resp.data[0].b64_json)
        save_magic_safe(raw, a.out)

    if a.callback_out:
        cb = Image.open(a.out).convert("RGB")
        cb.thumbnail((320, 240), Image.Resampling.LANCZOS)
        a.callback_out.parent.mkdir(parents=True, exist_ok=True)
        cb.save(a.callback_out)

    fin = Image.open(a.out)
    print(json.dumps({"ok": True, "mode": a.mode, "out": str(a.out), "size": [fin.width, fin.height], "img_mode": fin.mode}))


if __name__ == "__main__":
    main()
