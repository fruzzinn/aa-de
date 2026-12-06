#!/usr/bin/env python3
"""Merge per-slide YAML files from deck/notes_parts/<id>.yaml into deck/notes.yaml in spec.yaml order."""
import argparse
import os
import re
import sys
from pathlib import Path
import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from verify import load_yaml_strict

SPEC = ROOT / "deck" / "spec.yaml"
PARTS = ROOT / "deck" / "notes_parts"
OUT = ROOT / "deck" / "notes.yaml"
SLIDE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _resolve_contained(base: Path, target: Path, label: str) -> Path:
    base_real = base.resolve()
    target_real = target.resolve(strict=False)
    if not target_real.is_relative_to(base_real):
        sys.exit(f"unsafe path: {label} escapes {base_real}")
    if os.path.lexists(target) and target.is_symlink():
        sys.exit(f"unsafe path: {label} must not be a symlink")
    return target_real


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="Exit non-zero if any non-reference slide lacks notes_parts")
    a = ap.parse_args()

    if not SPEC.is_file():
        sys.exit("missing deck/spec.yaml")
    try:
        spec = load_yaml_strict(SPEC.read_text())
    except yaml.YAMLError as exc:
        sys.exit(f"YAML error in deck/spec.yaml: {exc}")
    if spec is None:
        spec = {}
    elif not isinstance(spec, dict):
        sys.exit("malformed deck/spec.yaml (expected mapping)")
    raw_slides = spec.get("slides")
    if raw_slides is not None and not isinstance(raw_slides, list):
        sys.exit(f"malformed deck/spec.yaml 'slides' (expected list, got {type(raw_slides).__name__})")

    merged = {}
    missing = []
    malformed = []
    for sl in raw_slides or []:
        if not isinstance(sl, dict) or not isinstance(sl.get("id"), str) or not sl["id"].strip():
            sys.exit("malformed deck/spec.yaml: every slide must be a mapping with a non-empty string 'id'")
        sid = sl["id"]
        if not SLIDE_ID_RE.fullmatch(sid):
            sys.exit(f"invalid slide id '{sid}': must match {SLIDE_ID_RE.pattern}")
        if sl.get("kind") == "references":
            merged[sid] = {
                "title": sl.get("title", "References"),
                "notes": [["▸ References listed on screen.", "All works cited across this session."]],
                "cite": [],
            }
            continue
        p = PARTS / f"{sid}.yaml"
        p_real = _resolve_contained(PARTS, p, f"notes_parts/{sid}.yaml")
        if not p_real.is_file():
            missing.append(sid)
            continue
        try:
            data = load_yaml_strict(p_real.read_text())
        except yaml.YAMLError as exc:
            sys.exit(f"YAML error in {p_real.name}: {exc}")
        if data is None:
            data = {}
        elif isinstance(data, dict) and sid in data:
            data = data[sid]
        if not isinstance(data, dict):
            malformed.append(sid)
        merged[sid] = data

    if missing:
        sys.stderr.write(f"WARNING: missing notes_parts for: {missing}\n")
        if a.strict:
            sys.exit(1)
    if malformed:
        sys.stderr.write(f"WARNING: malformed notes_parts for: {malformed}\n")
        if a.strict:
            sys.exit(1)

    deck_dir = ROOT / "deck"
    out_real = _resolve_contained(deck_dir, OUT, "deck/notes.yaml")
    out_real.parent.mkdir(parents=True, exist_ok=True)
    out_real.write_text("# Auto-merged from deck/notes_parts/*.yaml\n\n" + yaml.safe_dump(merged, sort_keys=False, allow_unicode=True, width=120))
    print(f"Merged {len(merged)} slide note entries into {out_real}")


if __name__ == "__main__":
    main()
