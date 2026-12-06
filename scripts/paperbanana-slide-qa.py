#!/usr/bin/env python3
"""PaperBanana-Slide CPU-only CLI: scope-check, retrieve, lint-blueprint, render-together, prep, pil-patch, package."""
import argparse
import base64
import hashlib
import io
import json
import math
import os
import re
import shutil
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PB_BENCH_DIR = Path(os.environ.get("PAPERBANANA_BENCH_DIR", str(Path.home() / ".cache" / "paperbanana-bench")))
PB_REF_JSON = PB_BENCH_DIR / "diagram/ref.json"
PB_IMG_DIR = PB_BENCH_DIR / "diagram/images"
DECK_ASSETS_ROOT = Path(os.environ.get("DECK_ASSETS_ROOT", str(Path(__file__).resolve().parent.parent / "assets")))
QUANT_BAN_RE = re.compile(
    r"\b(bar\s+chart|line\s+chart|scatter\s+plot|roc\s+curve|pr\s+curve|"
    r"data\s+table|dot\s+matrix|waffle\s+grid|confidence\s+interval|scaling\s+plot)\b",
    re.I,
)
HANDLE_LEAK_RE = re.compile(r"\b(Panel\s+[A-Z0-9]|Bracket\s+[A-Z0-9]|Node\s+\d+|Figure\s+\d+|Fig\.\s*\d+)\b", re.I)
NUM_RE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)(?![\w])")


def parse_aspect_ratio(spec: str) -> float:
    parts = spec.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"invalid aspect ratio '{spec}', expected W:H")
    w, h = float(parts[0]), float(parts[1])
    if w <= 0 or h <= 0:
        raise ValueError(f"non-positive aspect ratio '{spec}'")
    return w / h


def cmd_scope_check(args):
    plan = json.loads(args.slide_plan.read_text())
    slides = plan.get("slides") or []
    pb_slides = [(i, s) for i, s in enumerate(slides) if s.get("modality") == "M3_paperbanana"]
    target = next(((i, s) for i, s in enumerate(slides) if s.get("id") == args.slide_id), None)
    errs = []
    if not target:
        errs.append(f"slide_id '{args.slide_id}' not found in slide_plan.json")
    else:
        idx, sl = target
        if sl.get("modality") != "M3_paperbanana":
            errs.append(f"slide '{args.slide_id}' modality is '{sl.get('modality')}', not M3_paperbanana")
        intent = f"{sl.get('title', '')} {sl.get('visual_intent', '')}"
        if QUANT_BAN_RE.search(intent):
            errs.append(f"HARD-BAN: PaperBanana forbidden for quantitative chart/table intent: {intent[:100]}")
        for oi, os_ in pb_slides:
            if oi != idx and abs(oi - idx) < 3:
                errs.append(f"min_gap violated with {os_.get('id')} (distance {abs(oi-idx)} < 3)")
    if len(pb_slides) > 3:
        errs.append(f"deck has {len(pb_slides)} PaperBanana slides (max 3)")
    print(json.dumps({"ok": not errs, "slide_id": args.slide_id, "pb_count": len(pb_slides), "errors": errs}, indent=2))
    sys.exit(0 if not errs else 2)


def cmd_retrieve(args):
    if not PB_REF_JSON.exists():
        print(json.dumps({"ok": True, "exemplars": [], "warning": "PaperBananaBench ref.json absent"}))
        return
    refs = json.loads(PB_REF_JSON.read_text())
    q_words = set(re.findall(r"[a-z0-9]{3,}", args.query.lower()))
    scored = []
    for item in refs:
        text = " ".join([
            str(item.get("category", "")),
            str(item.get("visual_intent", "")),
            str(item.get("caption", "")),
            str(item.get("filename", "")),
        ]).lower()
        overlap = sum(1 for w in q_words if w in text)
        ratio = str((item.get("additional_info") or {}).get("rounded_ratio", ""))
        ratio_boost = 2.0 if ratio in ("16:9", "3:2") else 0.0
        img_rel = item.get("path_to_gt_image") or item.get("image_path") or ""
        img_p = PB_IMG_DIR / Path(img_rel).name if img_rel else None
        if img_p and img_p.exists():
            scored.append((overlap + ratio_boost, item, str(img_p)))
    scored.sort(key=lambda x: x[0], reverse=True)
    top = [
        {
            "score": round(sc, 2),
            "id": it.get("id", Path(ip).stem),
            "category": it.get("category", ""),
            "ratio": (it.get("additional_info") or {}).get("rounded_ratio", ""),
            "visual_intent": str(it.get("visual_intent", ""))[:260],
            "image_path": ip,
        }
        for sc, it, ip in scored[: args.top_k]
    ]
    print(json.dumps({"ok": True, "exemplars": top}, indent=2))


def cmd_lint_blueprint(args):
    bp = json.loads(args.blueprint.read_text())
    errs = []
    facts_txt = ""
    if not args.source_facts or not args.source_facts.is_file():
        errs.append("--source-facts file is required and must exist for blueprint grounding")
    else:
        facts_txt = args.source_facts.read_text()
    allowed_nums = set(NUM_RE.findall(facts_txt))

    nodes = bp.get("nodes") or []
    edges = bp.get("edges") or []
    if not (3 <= len(nodes) <= 10):
        errs.append(f"node count {len(nodes)} outside projection cap 3..10")
    if len(edges) > 14:
        errs.append(f"edge count {len(edges)} > 14")
    whitelist = []
    node_ids = set()
    for idx, n in enumerate(nodes):
        if not isinstance(n, dict):
            errs.append(f"node {idx}: expected object")
            whitelist.append("")
            continue
        raw_id = n.get("id")
        if raw_id is not None:
            sid = str(raw_id).strip()
            if not sid:
                errs.append(f"node {idx}: empty node id")
            elif sid in node_ids:
                errs.append(f"duplicate node id '{sid}'")
            else:
                node_ids.add(sid)
        lbl = str(n.get("label", "")).strip()
        whitelist.append(lbl)
        if not (1 <= len(lbl.split()) <= 4) or len(lbl) > 28:
            errs.append(f"node label '{lbl}' must be 1..4 words and <=28 chars")
        if HANDLE_LEAK_RE.search(lbl):
            errs.append(f"internal handle leak in label '{lbl}'")
        if facts_txt:
            for num in NUM_RE.findall(lbl):
                if ("." in num or int(num) >= 10) and num not in allowed_nums:
                    errs.append(f"ungrounded number '{num}' in label '{lbl}'")

    def valid_endpoint(ep) -> bool:
        if isinstance(ep, int) and not isinstance(ep, bool):
            return 0 <= ep < len(nodes)
        if isinstance(ep, str):
            return ep in node_ids
        return False

    for idx, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errs.append(f"edge {idx}: expected object")
            continue
        src = edge.get("from") if "from" in edge else edge.get("source")
        dst = edge.get("to") if "to" in edge else edge.get("target")
        if not valid_endpoint(src) or not valid_endpoint(dst):
            errs.append(f"edge {idx}: invalid endpoint ({src!r} -> {dst!r})")

    print(json.dumps({
        "ok": not errs, "node_count": len(nodes), "edge_count": len(edges),
        "verbatim_label_whitelist": whitelist, "errors": errs,
    }, indent=2))
    sys.exit(0 if not errs else 1)


def cmd_prep(args):
    exp_ar = parse_aspect_ratio(args.expected_aspect)
    im = Image.open(args.src).convert("RGB")
    src_ar = im.width / max(im.height, 1)
    src_aspect_delta_pct = abs(src_ar - exp_ar) / exp_ar * 100.0
    arr = np.asarray(im, dtype=np.uint8).copy()
    near_white = arr.min(axis=2) >= 246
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
    fg = ~vis
    has_fg = bool(fg.any())
    if has_fg:
        ys, xs = np.where(fg)
        crop = Image.fromarray(arr[ys.min():ys.max()+1, xs.min():xs.max()+1], "RGB")
        out_im = Image.new("RGB", (crop.width + 48, crop.height + 48), (255, 255, 255))
        out_im.paste(crop, (24, 24))
    else:
        out_im = Image.fromarray(arr, "RGB")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(args.out)

    oarr = np.asarray(out_im)
    corners = [oarr[:12, :12], oarr[:12, -12:], oarr[-12:, :12], oarr[-12:, -12:]]
    max_diff = max(int(255 - c.min()) for c in corners)
    white_ratio = float((oarr.min(axis=2) >= 248).mean())
    fg_ratio = float((oarr.min(axis=2) < 246).mean())
    out_ar = out_im.width / max(out_im.height, 1)
    aspect_delta_pct = abs(out_ar - exp_ar) / exp_ar * 100.0
    aspect_ok = (aspect_delta_pct <= args.aspect_tol_pct) and (out_im.width > out_im.height)
    tiles = []
    if args.tiles_dir:
        args.tiles_dir.mkdir(parents=True, exist_ok=True)
        tw, th = out_im.width // 3, out_im.height // 2
        for r in range(2):
            for c in range(3):
                x0, y0 = max(0, c * tw - 24), max(0, r * th - 24)
                x1, y1 = min(out_im.width, (c + 1) * tw + 24), min(out_im.height, (r + 1) * th + 24)
                tile = out_im.crop((x0, y0, x1, y1))
                tile = tile.resize((tile.width * 2, tile.height * 2), Image.Resampling.LANCZOS)
                tp = args.tiles_dir / f"tile_r{r}_c{c}.png"
                tile.save(tp)
                tiles.append(str(tp))
    ok = has_fg and (fg_ratio >= 0.01) and (max_diff == 0) and (out_im.width >= 1000) and (white_ratio >= 0.40) and aspect_ok
    print(json.dumps({
        "ok": ok, "out": str(args.out), "size": [out_im.width, out_im.height],
        "src_aspect_ratio": round(src_ar, 4), "out_aspect_ratio": round(out_ar, 4),
        "src_aspect_delta_pct": round(src_aspect_delta_pct, 2),
        "aspect_delta_pct": round(aspect_delta_pct, 2), "aspect_ok": aspect_ok,
        "has_foreground": has_fg, "fg_ratio": round(fg_ratio, 4),
        "max_corner_diff": max_diff, "white_ratio": round(white_ratio, 3), "tiles": tiles,
    }, indent=2))
    sys.exit(0 if ok else 1)


def cmd_pil_patch(args):
    """Surgical single-line interior text patch with immutable *_prepatch.png backup."""
    backup = args.image.with_name(args.image.stem + "_prepatch.png")
    if not backup.exists():
        shutil.copy2(args.image, backup)
    im = Image.open(args.image).convert("RGB")
    x0, y0, x1, y1 = [int(v) for v in args.box.split(",")]
    arr = np.asarray(im)
    ix0, iy0, ix1, iy1 = x0 + 4, y0 + 4, x1 - 4, y1 - 4
    patch = arr[iy0:iy1, ix0:ix1]
    luma = patch.mean(axis=2)
    bright = patch[luma > 180]
    bg = tuple(int(v) for v in np.median(bright, axis=0)) if len(bright) else (255, 255, 255)
    dark_rows = np.where((luma < 75).any(axis=1))[0]
    if len(dark_rows):
        ry0, ry1 = iy0 + int(dark_rows[0]) - 2, iy0 + int(dark_rows[-1]) + 3
    else:
        ry0, ry1 = iy0, iy1
    draw = ImageDraw.Draw(im)
    draw.rectangle((ix0, ry0, ix1, ry1), fill=bg)
    font_candidates = [
        str(DECK_ASSETS_ROOT / "fonts/IBMPlexSans-SemiBold.ttf"),
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    font_p = next((f for f in font_candidates if Path(f).exists()), None)
    fsize = max(14, int((ry1 - ry0) * 0.85))
    font = ImageFont.truetype(font_p, fsize) if font_p else ImageFont.load_default()
    draw.text((ix0 + 4, ry0), args.text, fill=(7, 27, 51), font=font)
    im.save(args.image)
    print(json.dumps({"ok": True, "patched": str(args.image), "backup": str(backup), "bg": bg, "text": args.text}))


def cmd_package(args):
    """Package verified PaperBanana diagram, optional PB-2 regions.json, blueprint, and SHA-256 manifest."""
    errs = []
    if not args.diagram.is_file():
        errs.append(f"missing diagram file: {args.diagram}")
    regions_data = None
    if args.mode == "PB-2" and (not args.regions or not args.regions.is_file()):
        errs.append("--regions JSON file is required when --mode PB-2")
    elif args.regions:
        if not args.regions.is_file():
            errs.append(f"missing regions file: {args.regions}")
        else:
            raw_reg = json.loads(args.regions.read_text())
            reg_list = raw_reg.get("regions") if isinstance(raw_reg, dict) else raw_reg
            if not isinstance(reg_list, list) or not reg_list:
                errs.append("regions JSON must contain a non-empty list of region boxes")
            else:
                for idx, reg in enumerate(reg_list):
                    if not isinstance(reg, dict):
                        errs.append(f"region {idx}: expected object")
                        continue
                    bbox = reg.get("bbox")
                    if (
                        not isinstance(bbox, list)
                        or len(bbox) != 4
                        or not all(
                            isinstance(v, (int, float))
                            and not isinstance(v, bool)
                            and math.isfinite(float(v))
                            and 0.0 <= float(v) <= 1.0
                            for v in bbox
                        )
                        or float(bbox[0]) >= float(bbox[2])
                        or float(bbox[1]) >= float(bbox[3])
                    ):
                        errs.append(f"region {idx}: invalid normalized bbox {bbox!r}")
                regions_data = raw_reg

    if errs:
        print(json.dumps({"ok": False, "slide_id": args.slide_id, "errors": errs}, indent=2))
        sys.exit(1)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    im = Image.open(args.diagram)
    dst_diag = args.out_dir / f"diagram{args.diagram.suffix or '.png'}"
    shutil.copy2(args.diagram, dst_diag)
    manifest = {
        "slide_id": args.slide_id,
        "mode": args.mode,
        "diagram": dst_diag.name,
        "sha256": hashlib.sha256(dst_diag.read_bytes()).hexdigest(),
        "size": [im.width, im.height],
    }
    if args.regions and regions_data is not None:
        dst_reg = args.out_dir / "regions.json"
        shutil.copy2(args.regions, dst_reg)
        reg_list = regions_data.get("regions") if isinstance(regions_data, dict) else regions_data
        manifest["regions"] = dst_reg.name
        manifest["regions_count"] = len(reg_list)
    if args.blueprint and args.blueprint.is_file():
        dst_bp = args.out_dir / "blueprint.json"
        shutil.copy2(args.blueprint, dst_bp)
        manifest["blueprint"] = dst_bp.name

    manifest_p = args.out_dir / "manifest.json"
    manifest_p.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"ok": True, "out_dir": str(args.out_dir), "manifest": str(manifest_p), **manifest}, indent=2))


def cmd_render_together(args):
    from together import Together
    client = Together()
    prompt = args.prompt_file.read_text()
    models = [args.model, "black-forest-labs/FLUX.2-flex", "openai/gpt-image-2", "ideogram/ideogram-4.0"]
    last_err = ""
    for m in models:
        try:
            kwargs = {"model": m, "prompt": prompt, "response_format": "base64"}
            if "gemini-3-pro-image" in m:
                kwargs.update({"width": 2688, "height": 1536})
            elif "FLUX.2" in m:
                kwargs.update({"width": 1344, "height": 768, "output_format": "png", "steps": 32})
            resp = client.images.generate(**kwargs)
            raw = base64.b64decode(resp.data[0].b64_json)
            im = Image.open(io.BytesIO(raw))
            args.out.parent.mkdir(parents=True, exist_ok=True)
            im.save(args.out)
            print(json.dumps({"ok": True, "model": m, "out": str(args.out), "size": [im.width, im.height]}))
            return
        except Exception as e:
            last_err = f"{m}: {e}"
            if "403" in str(e) or "400" in str(e) or "404" in str(e):
                continue
    sys.exit(f"render-together failed: {last_err}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("scope-check"); p1.add_argument("--slide-plan", type=Path, required=True); p1.add_argument("--slide-id", required=True)
    p2 = sub.add_parser("retrieve"); p2.add_argument("--query", required=True); p2.add_argument("--top-k", type=int, default=5)
    p3 = sub.add_parser("lint-blueprint"); p3.add_argument("--blueprint", type=Path, required=True); p3.add_argument("--source-facts", type=Path)
    p4 = sub.add_parser("prep"); p4.add_argument("--src", type=Path, required=True); p4.add_argument("--out", type=Path, required=True); p4.add_argument("--tiles-dir", type=Path); p4.add_argument("--expected-aspect", default="16:9"); p4.add_argument("--aspect-tol-pct", type=float, default=8.0)
    p5 = sub.add_parser("pil-patch"); p5.add_argument("--image", type=Path, required=True); p5.add_argument("--box", required=True); p5.add_argument("--text", required=True)
    p6 = sub.add_parser("render-together"); p6.add_argument("--prompt-file", type=Path, required=True); p6.add_argument("--out", type=Path, required=True); p6.add_argument("--model", default="google/gemini-3-pro-image")
    p7 = sub.add_parser("package"); p7.add_argument("--slide-id", required=True); p7.add_argument("--diagram", type=Path, required=True); p7.add_argument("--out-dir", type=Path, required=True); p7.add_argument("--regions", type=Path); p7.add_argument("--blueprint", type=Path); p7.add_argument("--mode", default="PB-1", choices=["PB-1", "PB-2"])
    a = ap.parse_args()
    {
        "scope-check": cmd_scope_check,
        "retrieve": cmd_retrieve,
        "lint-blueprint": cmd_lint_blueprint,
        "prep": cmd_prep,
        "pil-patch": cmd_pil_patch,
        "render-together": cmd_render_together,
        "package": cmd_package,
    }[a.cmd](a)


if __name__ == "__main__":
    main()
