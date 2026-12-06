#!/usr/bin/env python3
"""Track V2 deterministic parametric SVG compilers (hd-primitives, unit-waffle, tufte-bars, tufte-data, pipeline-failure-map, exec-trace-diff)."""
import argparse
import html
import json
import math
import subprocess
import sys
from pathlib import Path


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def compile_hd_primitives(out_path: Path):
    """Pre-baked editorial double-stroke jittered rings, lassos & arrows (2.6px @0.9 + 1.8px @0.55)."""
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 320" preserveAspectRatio="xMidYMid meet">
  <defs>
    <g id="hd-lasso-a">
      <path d="M 8 14 C 90 10, 210 12, 306 13 C 309 60, 308 120, 305 166 C 210 169, 95 167, 10 165 C 8 118, 9 62, 11 9" fill="none" stroke="currentColor" stroke-width="2.6" stroke-opacity="0.90" stroke-linecap="round" vector-effect="non-scaling-stroke" pathLength="100"/>
      <path d="M 12 11 C 95 14, 212 9, 309 15 C 306 64, 305 122, 308 164 C 212 165, 92 170, 7 163 C 11 116, 12 60, 8 13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-opacity="0.55" stroke-linecap="round" vector-effect="non-scaling-stroke" pathLength="100"/>
    </g>
    <g id="hd-ring-a">
      <path d="M 80 12 C 138 10, 152 36, 148 64 C 144 96, 118 114, 74 112 C 24 110, 8 86, 12 52 C 16 22, 44 10, 86 14" fill="none" stroke="currentColor" stroke-width="2.6" stroke-opacity="0.90" stroke-linecap="round" vector-effect="non-scaling-stroke" pathLength="100"/>
      <path d="M 76 15 C 132 13, 150 38, 145 66 C 141 94, 114 112, 70 110 C 26 108, 11 82, 15 50 C 19 24, 48 13, 82 11" fill="none" stroke="currentColor" stroke-width="1.8" stroke-opacity="0.55" stroke-linecap="round" vector-effect="non-scaling-stroke" pathLength="100"/>
    </g>
    <g id="hd-arrow-a">
      <path d="M 10 70 Q 64 20 132 42" fill="none" stroke="currentColor" stroke-width="2.6" stroke-opacity="0.90" stroke-linecap="round" vector-effect="non-scaling-stroke" pathLength="100"/>
      <path d="M 120 30 L 134 43 L 117 49" fill="none" stroke="currentColor" stroke-width="2.6" stroke-opacity="0.90" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/>
    </g>
  </defs>
  <use href="#hd-lasso-a" x="20" y="20" color="#49596B"/>
  <use href="#hd-ring-a" x="360" y="40" color="#210ECA"/>
  <use href="#hd-arrow-a" x="560" y="60" color="#B0322A"/>
</svg>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg)
    return {"ok": True, "out": str(out_path)}


def compile_unit_waffle(spec: dict, out_path: Path):
    """Exact-math unit-grid waffle with strict arithmetic ratio parity assertion."""
    rows, cols = int(spec["rows"]), int(spec["cols"])
    hi = int(spec["highlighted"])
    if rows <= 0 or cols <= 0:
        raise ValueError(f"rows and cols must be positive, got {rows}x{cols}")
    total = rows * cols
    if hi < 0 or hi > total:
        raise ValueError(f"highlighted count {hi} outside valid range 0..{total}")
    pct = (hi / total) * 100.0
    if "expected_pct" in spec and abs(pct - float(spec["expected_pct"])) >= 0.15:
        raise ValueError(f"waffle ratio mismatch: {hi}/{total}={pct:.2f}% vs {spec['expected_pct']}%")
    cw, ch, gap = 24, 30, 8
    pad = 24
    W = pad * 2 + cols * (cw + gap) - gap
    H = pad * 2 + rows * (ch + gap) - gap
    hi_color = esc(spec.get("hi_color", "#0E6A61"))
    bg_color = esc(spec.get("bg_color", "#D5DCE6"))
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet">']
    idx = 0
    for r in range(rows):
        for c in range(cols):
            x = pad + c * (cw + gap)
            y = pad + r * (ch + gap)
            col = hi_color if idx < hi else bg_color
            cls = "tok-good" if idx < hi else "tok-muted"
            lines.append(f'  <rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="2" fill="{col}" class="{cls}"/>')
            idx += 1
    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n")
    return {"ok": True, "out": str(out_path), "highlighted": hi, "total": total, "pct": round(pct, 3)}


def compile_tufte_bars(spec: dict, out_path: Path):
    """Strict 2-color Tufte horizontal bars (#AAB8C9 baseline vs #0E6A61 hero, zero gridlines/legends)."""
    items = spec.get("items") or []
    if not (1 <= len(items) <= 8):
        raise ValueError(f"Tufte summary bar chart limited to 1..8 bars, got {len(items)}")
    vals = [float(it["value"]) for it in items]
    if any((not math.isfinite(v) or v < 0.0) for v in vals):
        raise ValueError("bar values must be finite and non-negative")
    explicit_max = spec.get("max_value")
    max_v = float(explicit_max) if explicit_max is not None else max(vals)
    if not math.isfinite(max_v) or max_v < 0.0:
        raise ValueError(f"invalid max_value: {explicit_max}")
    bh, gap, left, right, top = 36, 22, 260, 120, 30
    W = 920
    H = top * 2 + len(items) * (bh + gap)
    bar_w = W - left - right
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet">']
    lines.append(f'  <line x1="{left}" y1="{top - 10}" x2="{left}" y2="{H - top + 6}" stroke="#566D85" stroke-width="1.6"/>')
    for i, it in enumerate(items):
        y = top + i * (bh + gap)
        val = float(it["value"])
        bw = 4.0 if max_v <= 0.0 else max(4.0, (val / max_v) * bar_w)
        hero = bool(it.get("hero"))
        fill = "#0E6A61" if hero else "#AAB8C9"
        cls = "tok-good" if hero else "tok-muted"
        label = esc(it.get("label", ""))
        if label:
            lines.append(f'  <text x="{left - 14}" y="{y + bh * 0.68:.1f}" text-anchor="end" font-family="IBM Plex Sans, sans-serif" font-size="22" fill="#071B33">{label}</text>')
        lines.append(f'  <rect x="{left}" y="{y}" width="{bw:.1f}" height="{bh}" rx="2" fill="{fill}" class="{cls}"/>')
    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n")
    return {"ok": True, "out": str(out_path), "bars": len(items)}


def compile_tufte_data(spec: dict, out_path: Path):
    """Strict 2-color Tufte bars or multi-series line/slope chart (zero gridlines/chartjunk)."""
    kind = str(spec.get("kind") or ("series" if "series" in spec else "bars")).lower()
    if kind == "bars" or ("items" in spec and "series" not in spec):
        return compile_tufte_bars(spec, out_path)

    series = spec.get("series") or []
    if not (1 <= len(series) <= 6):
        raise ValueError(f"tufte-data series count must be 1..6, got {len(series)}")
    all_vals = []
    for s in series:
        pts = s.get("values") or []
        if len(pts) < 2:
            raise ValueError(f"series '{s.get('label', '')}' must contain at least 2 points")
        for v in pts:
            fv = float(v)
            if not math.isfinite(fv):
                raise ValueError("non-finite value in tufte-data series")
            all_vals.append(fv)

    W, H = 960, 460
    left, right, top, bottom = 90, 210, 42, 64
    plot_w, plot_h = W - left - right, H - top - bottom
    min_y, max_y = min(all_vals), max(all_vals)
    y_span = max(max_y - min_y, 1.0)
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet">']
    lines.append(f'  <line x1="{left}" y1="{top}" x2="{left}" y2="{H - bottom}" stroke="#566D85" stroke-width="1.6"/>')
    lines.append(f'  <line x1="{left}" y1="{H - bottom}" x2="{W - right}" y2="{H - bottom}" stroke="#566D85" stroke-width="1.6"/>')

    for s in series:
        vals = [float(v) for v in s["values"]]
        hero = bool(s.get("hero"))
        stroke = "#0E6A61" if hero else "#AAB8C9"
        cls = "tok-s-good" if hero else "tok-s-ink"
        sw = "3.4" if hero else "2.2"
        coords = []
        for idx, val in enumerate(vals):
            x = left + (idx / max(len(vals) - 1, 1)) * plot_w
            y = (H - bottom) - ((val - min_y) / y_span) * plot_h
            coords.append((x, y))
        d = " ".join(f"{'M' if idx == 0 else 'L'} {x:.1f} {y:.1f}" for idx, (x, y) in enumerate(coords))
        lines.append(f'  <path d="{d}" fill="none" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round" class="{cls}"/>')
        lx, ly = coords[-1]
        lines.append(f'  <circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.5" fill="{stroke}"/>')
        if s.get("label"):
            lines.append(f'  <text x="{lx + 12:.1f}" y="{ly + 6:.1f}" font-family="IBM Plex Sans, sans-serif" font-size="22" font-weight="{"600" if hero else "400"}" fill="{stroke}">{esc(s["label"])}</text>')

    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n")
    return {"ok": True, "out": str(out_path), "kind": kind, "series": len(series)}


def compile_exec_trace_diff(spec: dict, out_path: Path):
    """Stacked semantic execution trace verb-pills + optional 1-line inline git diff."""
    steps = spec.get("steps") or []
    if not (1 <= len(steps) <= 10):
        raise ValueError(f"exec-trace-diff expects 1..10 steps, got {len(steps)}")
    diff = spec.get("diff")
    row_h, gap, pad_x, pad_y = 54, 14, 28, 24
    diff_h = 128 if diff else 0
    W = 1200
    H = pad_y * 2 + len(steps) * (row_h + gap) + diff_h
    tone_map = {
        "focus": ("#E9ECFF", "#210ECA", "tok-focus"),
        "good": ("#D9EFEB", "#0E6A61", "tok-good"),
        "bad": ("#F6DEDB", "#B0322A", "tok-bad"),
        "muted": ("#EEF2F7", "#566D85", "tok-muted"),
        "ink": ("#EEF2F7", "#071B33", "tok-ink"),
    }
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet">']
    for i, st in enumerate(steps):
        y = pad_y + i * (row_h + gap)
        kind = str(st.get("kind", "focus")).lower()
        bg, fg, cls = tone_map.get(kind, tone_map["focus"])
        verb = esc(st.get("verb", f"STEP {i + 1}"))
        detail = esc(st.get("detail", ""))
        if i < len(steps) - 1:
            lines.append(f'  <line x1="{pad_x + 90}" y1="{y + row_h}" x2="{pad_x + 90}" y2="{y + row_h + gap}" stroke="#566D85" stroke-width="1.8"/>')
        lines.append(f'  <rect x="{pad_x}" y="{y}" width="180" height="{row_h}" rx="4" fill="{bg}" stroke="{fg}" stroke-width="1.6"/>')
        lines.append(f'  <text x="{pad_x + 90}" y="{y + 34}" text-anchor="middle" font-family="IBM Plex Mono, monospace" font-size="20" font-weight="600" fill="{fg}" class="{cls}">{verb}</text>')
        lines.append(f'  <text x="{pad_x + 204}" y="{y + 35}" font-family="IBM Plex Sans, sans-serif" font-size="24" fill="#071B33">{detail}</text>')

    if isinstance(diff, dict):
        dy = pad_y + len(steps) * (row_h + gap) + 12
        lines.append(f'  <line x1="{pad_x}" y1="{dy - 6}" x2="{W - pad_x}" y2="{dy - 6}" stroke="#C8D3E0" stroke-width="1.2"/>')
        if diff.get("file"):
            lines.append(f'  <text x="{pad_x}" y="{dy + 20}" font-family="IBM Plex Mono, monospace" font-size="18" fill="#566D85">{esc(diff["file"])}</text>')
        lines.append(f'  <rect x="{pad_x}" y="{dy + 32}" width="{W - 2 * pad_x}" height="38" rx="3" fill="#F6DEDB"/>')
        lines.append(f'  <text x="{pad_x + 14}" y="{dy + 57}" font-family="IBM Plex Mono, monospace" font-size="20" fill="#B0322A">- {esc(diff.get("removed", ""))}</text>')
        lines.append(f'  <rect x="{pad_x}" y="{dy + 76}" width="{W - 2 * pad_x}" height="38" rx="3" fill="#D9EFEB"/>')
        lines.append(f'  <text x="{pad_x + 14}" y="{dy + 101}" font-family="IBM Plex Mono, monospace" font-size="20" fill="#0E6A61">+ {esc(diff.get("added", ""))}</text>')

    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n")
    return {"ok": True, "out": str(out_path), "steps": len(steps), "has_diff": bool(diff)}


def compile_pipeline_failure(spec: dict, out_path: Path):
    """Pipeline-Docked Failure Map (nodes + pathLength=600 flow wires + x-aligned crimson badges)."""
    stages = spec["stages"]
    if not (2 <= len(stages) <= 6):
        raise ValueError(f"pipeline-failure-map expects 2..6 stages, got {len(stages)}")
    W, H = 1400, 340
    step_x = (W - 220) / max(len(stages) - 1, 1)
    cy = 120
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid meet">']
    for i in range(len(stages) - 1):
        x1 = 110 + i * step_x + 42
        x2 = 110 + (i + 1) * step_x - 42
        lines.append(f'  <path d="M {x1:.1f} {cy} L {x2:.1f} {cy}" fill="none" stroke="#233C57" stroke-width="2.4" class="link" data-flow-wire="1" pathLength="600"/>')
    for i, st in enumerate(stages):
        cx = 110 + i * step_x
        lines.append(f'  <circle cx="{cx:.1f}" cy="{cy}" r="36" fill="#F4F7FB" stroke="#071B33" stroke-width="2.2"/>')
        for j, _fail_idx in enumerate(st.get("watch_out_ids") or []):
            by = 215 + j * 48
            lines.append(f'  <line x1="{cx:.1f}" y1="{cy+36}" x2="{cx:.1f}" y2="{by-16}" stroke="#B0322A" stroke-width="1.6" stroke-dasharray="4 4"/>')
            lines.append(f'  <circle cx="{cx:.1f}" cy="{by}" r="16" fill="#B0322A" class="tok-bad"/>')
    lines.append("</svg>")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n")
    return {"ok": True, "out": str(out_path), "stages": len(stages)}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("hd-primitives"); p1.add_argument("--out", type=Path, required=True)
    p2 = sub.add_parser("unit-waffle"); p2.add_argument("--spec", type=Path, required=True); p2.add_argument("--out", type=Path, required=True)
    p3 = sub.add_parser("tufte-bars"); p3.add_argument("--spec", type=Path, required=True); p3.add_argument("--out", type=Path, required=True)
    p4 = sub.add_parser("tufte-data"); p4.add_argument("--spec", type=Path, required=True); p4.add_argument("--out", type=Path, required=True)
    p5 = sub.add_parser("pipeline-failure-map"); p5.add_argument("--spec", type=Path, required=True); p5.add_argument("--out", type=Path, required=True)
    p6 = sub.add_parser("exec-trace-diff"); p6.add_argument("--spec", type=Path, required=True); p6.add_argument("--out", type=Path, required=True)
    p7 = sub.add_parser("rough-hypothesis"); p7.add_argument("--spec", type=Path, required=True); p7.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    try:
        if a.cmd == "hd-primitives":
            print(json.dumps(compile_hd_primitives(a.out)))
        elif a.cmd == "unit-waffle":
            print(json.dumps(compile_unit_waffle(json.loads(a.spec.read_text()), a.out)))
        elif a.cmd == "tufte-bars":
            print(json.dumps(compile_tufte_bars(json.loads(a.spec.read_text()), a.out)))
        elif a.cmd == "tufte-data":
            print(json.dumps(compile_tufte_data(json.loads(a.spec.read_text()), a.out)))
        elif a.cmd == "pipeline-failure-map":
            print(json.dumps(compile_pipeline_failure(json.loads(a.spec.read_text()), a.out)))
        elif a.cmd == "exec-trace-diff":
            print(json.dumps(compile_exec_trace_diff(json.loads(a.spec.read_text()), a.out)))
        elif a.cmd == "rough-hypothesis":
            rc = Path(__file__).resolve().parent / "rough-compile.mjs"
            r = subprocess.run(["node", str(rc), str(a.spec), str(a.out)], capture_output=True, text=True, check=True)
            print(r.stdout.strip())
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
