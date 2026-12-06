#!/usr/bin/env python3
"""Quantitative Mode P1 / P2 / P3 / P4 pixel auditor (luma SSIM, Sobel edge cosine, changed share, border whiteness)."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from scipy.ndimage import sobel


def luma_ssim(a: np.ndarray, b: np.ndarray) -> float:
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ma, mb = a.mean(), b.mean()
    va, vb = a.var(), b.var()
    cov = ((a - ma) * (b - mb)).mean()
    return float(((2 * ma * mb + c1) * (2 * cov + c2)) / ((ma ** 2 + mb ** 2 + c1) * (va + vb + c2)))


def sobel_cos(a: np.ndarray, b: np.ndarray) -> float:
    ea = np.hypot(sobel(a, axis=0), sobel(a, axis=1)).ravel()
    eb = np.hypot(sobel(b, axis=0), sobel(b, axis=1)).ravel()
    denom = float(np.linalg.norm(ea) * np.linalg.norm(eb))
    return float(np.dot(ea, eb) / denom) if denom > 1e-6 else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", type=Path, required=True)
    ap.add_argument("--web", type=Path, required=True)
    ap.add_argument("--mode", default="P1", choices=["P1", "P2", "P3", "P3-grade", "P4a", "P4b"])
    a = ap.parse_args()

    w_im = ImageOps.exif_transpose(Image.open(a.web))
    r_raw = ImageOps.exif_transpose(Image.open(a.raw))
    raw_ar = r_raw.width / max(r_raw.height, 1)
    web_ar = w_im.width / max(w_im.height, 1)
    aspect_delta_pct = abs(web_ar - raw_ar) / raw_ar * 100.0
    r_im = r_raw.convert("RGB").resize((256, 256), Image.Resampling.LANCZOS)
    w_rgb = w_im.convert("RGB").resize((256, 256), Image.Resampling.LANCZOS)
    ra, wa = np.asarray(r_im, dtype=np.float32), np.asarray(w_rgb, dtype=np.float32)
    rl = 0.299 * ra[:, :, 0] + 0.587 * ra[:, :, 1] + 0.114 * ra[:, :, 2]
    wl = 0.299 * wa[:, :, 0] + 0.587 * wa[:, :, 1] + 0.114 * wa[:, :, 2]

    ssim = luma_ssim(rl, wl)
    edge = sobel_cos(rl, wl)
    changed = float((np.abs(wa - ra).max(axis=2) > 25).mean())

    full = np.asarray(w_im.convert("RGB"))
    border = np.concatenate([
        full[:6, :, :].reshape(-1, 3),
        full[-6:, :, :].reshape(-1, 3),
        full[:, :6, :].reshape(-1, 3),
        full[:, -6:, :].reshape(-1, 3),
    ])
    border_min = int(border.min())
    border_med = float(np.median(border))

    fails = []
    fg_share = None
    perim_max_alpha = None
    perim_opaque_share = None
    if a.mode == "P1":
        if ssim < 0.42:
            fails.append(f"P1 luma SSIM {ssim:.3f} < 0.42 (over-hallucinated)")
        if edge < 0.55:
            fails.append(f"P1 Sobel edge cos {edge:.3f} < 0.55")
        if changed < 0.015:
            fails.append(f"P1 changed pixel share {changed:.4f} < 0.015 (no-op)")
    elif a.mode == "P2":
        if aspect_delta_pct > 2.0:
            fails.append(f"P2 aspect ratio delta {aspect_delta_pct:.2f}% > 2.0%")
        if ssim < 0.94:
            fails.append(f"P2 documentary fidelity SSIM {ssim:.3f} < 0.94")
    elif a.mode == "P3":
        if border_med < 250:
            fails.append(f"P3 white-melt border median {border_med:.1f} < 250")
    elif a.mode == "P3-grade":
        if aspect_delta_pct > 2.0:
            fails.append(f"P3-grade aspect ratio delta {aspect_delta_pct:.2f}% > 2.0%")
        if ssim < 0.85:
            fails.append(f"P3-grade luma SSIM {ssim:.3f} < 0.85")
        if edge < 0.90:
            fails.append(f"P3-grade Sobel edge cos {edge:.3f} < 0.90")
    elif a.mode == "P4a":
        if border_min < 253:
            fails.append(f"P4a perimeter min RGB {border_min} < 253")
    elif a.mode == "P4b":
        if w_im.mode != "RGBA":
            fails.append(f"P4b expected RGBA, got {w_im.mode}")
        else:
            al = np.asarray(w_im)[:, :, 3]
            corners = [int(al[0, 0]), int(al[0, -1]), int(al[-1, 0]), int(al[-1, -1])]
            if any(c != 0 for c in corners):
                fails.append(f"P4b non-transparent corners {corners}")
            perim = np.concatenate([al[0, :], al[-1, :], al[1:-1, 0], al[1:-1, -1]])
            perim_max_alpha = int(perim.max())
            perim_opaque_share = round(float((perim > 16).mean()), 4)
            if perim_opaque_share > 0.02 or perim_max_alpha > 48:
                fails.append(
                    f"P4b non-transparent perimeter (max_alpha={perim_max_alpha}, opaque_share={perim_opaque_share:.4f})"
                )
            fg_share = round(float((al >= 128).mean()), 4)
            if fg_share < 0.02:
                fails.append(f"P4b empty/insufficient opaque foreground share {fg_share:.4f} < 0.02")

    out = {
        "ok": not fails,
        "mode": a.mode,
        "ssim": round(ssim, 4),
        "sobel_cos": round(edge, 4),
        "changed_share": round(changed, 4),
        "aspect_delta_pct": round(aspect_delta_pct, 2),
        "border_min_rgb": border_min,
        "border_median_rgb": round(border_med, 1),
        "fails": fails,
    }
    if fg_share is not None:
        out["fg_alpha_share"] = fg_share
    if perim_max_alpha is not None:
        out["perimeter_max_alpha"] = perim_max_alpha
        out["perimeter_opaque_share"] = perim_opaque_share
    print(json.dumps(out, indent=2))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
