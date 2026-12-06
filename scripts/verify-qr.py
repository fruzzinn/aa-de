#!/usr/bin/env python3
"""Decode QR images/SVGs in an Open Deck Engine deck and validate destination URLs."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ENGINE_TOOLS = Path(__file__).resolve().parent.parent / "engine" / "tools"
if str(_ENGINE_TOOLS) not in sys.path:
    sys.path.insert(0, str(_ENGINE_TOOLS))

from verify import (
    _active_slide_ids,
    _check_live_qr_url,
    _decode_qr_image,
    _resolve_deck_file,
    _validate_qr_url,
    load_yaml_strict,
    scan_qr_sources,
)


def validate_destination_url(raw: str) -> tuple[bool, str]:
    return _validate_qr_url(raw)


def check_live_url(url: str, timeout: float = 8.0) -> tuple[bool, str]:
    return _check_live_qr_url(url, timeout=timeout)


def decode_qr_file(img_path: Path, decoder_cmd: str | None = None) -> tuple[list[str] | None, str]:
    return _decode_qr_image(img_path, decoder_cmd=decoder_cmd)


def _invalid_target_result(msg: str) -> dict:
    return {
        "ok": False,
        "checked_count": 0,
        "fails": [msg],
        "warns": [],
        "findings": [],
        "invalid_target": True,
    }


def scan_deck_qr(
    target: Path,
    check_urls: bool = False,
    decoder_cmd: str | None = None,
    timeout: float = 8.0,
) -> dict:
    if not target.exists():
        return _invalid_target_result(f"target path not found: {target}")
    if target.is_file():
        res = scan_qr_sources(
            deck_root=None,
            html_sources=[],
            extra_files=[target],
            check_urls=check_urls,
            decoder_cmd=decoder_cmd,
            timeout=timeout,
        )
    else:
        deck_root = target.resolve()
        is_deck_root = (
            (deck_root / "deck" / "spec.yaml").is_file()
            or (deck_root / "deck" / "slides").is_dir()
            or (deck_root / "deck" / "index.html").is_file()
        )
        if not is_deck_root:
            if (deck_root / "spec.yaml").is_file() or (deck_root / "slides").is_dir():
                return _invalid_target_result(
                    f"not a deck root directory (looks like a deck/ subdirectory; pass parent '{deck_root.parent}'): {target}"
                )
            return _invalid_target_result(
                f"not a valid deck root directory (missing deck/spec.yaml, deck/slides/, or deck/index.html): {target}"
            )
        spec_path = deck_root / "deck" / "spec.yaml"
        slides_dir = deck_root / "deck" / "slides"
        html_paths: list[Path] = []
        if spec_path.is_file():
            try:
                loaded_spec = load_yaml_strict(spec_path.read_text(encoding="utf-8", errors="replace"))
            except Exception as exc:
                return _invalid_target_result(f"invalid deck/spec.yaml: {exc}")
            if loaded_spec is not None and not isinstance(loaded_spec, dict):
                return _invalid_target_result("malformed deck/spec.yaml (expected mapping)")
            for sid in _active_slide_ids(deck_root):
                hp = _resolve_deck_file(deck_root / "deck", "slides", f"{sid}.html")
                if hp is not None:
                    html_paths.append(hp)
        elif slides_dir.is_dir():
            html_paths = sorted(slides_dir.glob("*.html"))
        idx_html = deck_root / "deck" / "index.html"
        if not html_paths and idx_html.is_file():
            html_paths = [idx_html]
        html_sources = [(hp.name, hp.read_text(encoding="utf-8", errors="replace")) for hp in html_paths]
        res = scan_qr_sources(
            deck_root=deck_root,
            html_sources=html_sources,
            check_urls=check_urls,
            decoder_cmd=decoder_cmd,
            timeout=timeout,
        )

    return {
        "ok": res["ok"],
        "checked_count": res["checked_count"],
        "fails": res["fails"],
        "warns": res["warns"],
        "findings": res["findings"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", type=Path, help="Deck root directory or single QR image/SVG file")
    ap.add_argument("--check-urls", action="store_true", help="Perform live HTTP HEAD/GET check on decoded URLs")
    ap.add_argument("--decoder-cmd", default=None, help="External QR decoder command returning payload lines on stdout")
    ap.add_argument("--timeout", type=float, default=8.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    res = scan_deck_qr(a.target, check_urls=a.check_urls, decoder_cmd=a.decoder_cmd, timeout=a.timeout)
    invalid_target = bool(res.pop("invalid_target", False))
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        for w in res["warns"]:
            print(f"WARN [qr] {w}")
        for f in res["fails"]:
            print(f"FAIL [qr] {f}", file=sys.stderr if invalid_target else sys.stdout)
        if not invalid_target:
            print(f"verify-qr: {'PASS' if res['ok'] else 'FAIL'} ({res['checked_count']} item(s))")
    sys.exit(0 if res["ok"] else (2 if invalid_target else 1))


if __name__ == "__main__":
    main()
