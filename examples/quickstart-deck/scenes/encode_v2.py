#!/usr/bin/env python3
"""Encode serial transparent Manim section MOVs into RGBA stills (s0..sN.png) + ALPHA_MODE=1 VP9 WebM."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from PIL import Image


def probe_frame_count(mov: Path) -> int:
    """Probe exact decoded frame count via ffprobe."""
    r = subprocess.run(
        [
            "ffprobe", "-v", "error", "-count_frames",
            "-select_streams", "v:0",
            "-show_entries", "stream=nb_read_frames",
            "-of", "default=nokey=1:noprint_wrappers=1",
            str(mov),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    raw = r.stdout.strip()
    count = int(raw)
    if count < 1:
        raise ValueError(f"{mov} has zero frames ({count})")
    return count


def extract_exact_last_frame(mov: Path, still: Path) -> int:
    """Deterministically extract the exact final frame (index frame_count - 1) as RGBA PNG."""
    frame_count = probe_frame_count(mov)
    last_idx = frame_count - 1
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(mov),
            "-vf", f"select=eq(n\\,{last_idx})",
            "-fps_mode", "passthrough",
            "-frames:v", "1",
            "-pix_fmt", "rgba",
            str(still),
        ],
        check=True,
    )
    return frame_count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--media-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--crf", type=int, default=32)
    a = ap.parse_args()

    movs = sorted(a.media_dir.rglob("sections/*.mov"))
    if not movs:
        sys.exit(f"no section .mov files found under {a.media_dir}")
    a.out_dir.mkdir(parents=True, exist_ok=True)
    emitted = []
    s0 = a.out_dir / "s0.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(movs[0]), "-frames:v", "1", "-pix_fmt", "rgba", str(s0)], check=True)
    for idx, mov in enumerate(movs, 1):
        webm = a.out_dir / f"t{idx}.webm"
        still = a.out_dir / f"s{idx}.png"
        subprocess.run([
            "ffmpeg", "-y", "-v", "error", "-i", str(mov),
            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", str(a.crf), "-b:v", "0",
            "-r", str(a.fps), "-g", "15", "-auto-alt-ref", "0", "-metadata:s:v:0", "alpha_mode=1",
            str(webm),
        ], check=True)
        frame_count = extract_exact_last_frame(mov, still)
        im = Image.open(still)
        assert im.mode == "RGBA" and im.getpixel((0, 0))[3] == 0, f"{still} failed RGBA corner alpha==0 check"
        emitted.append({
            "step": idx, "webm": str(webm), "webm_kb": round(webm.stat().st_size / 1024, 1),
            "still": str(still), "frames": frame_count,
        })
    print(json.dumps({"ok": True, "s0": str(s0), "clips": emitted}, indent=2))


if __name__ == "__main__":
    main()
