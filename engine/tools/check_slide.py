#!/usr/bin/env python3
"""Self-contained per-slide verification gate safe for parallel slide authors."""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import verify as V


class _SectionExtractor(HTMLParser):
    def __init__(self, src: str, sid: str):
        super().__init__(convert_charrefs=True)
        self.src = src
        self.sid = sid
        self.offs = [0]
        i = 0
        while True:
            j = src.find("\n", i)
            if j == -1:
                break
            self.offs.append(j + 1)
            i = j + 1
        self._in_script = 0
        self._in_style = 0
        self._depth = 0
        self._start: int | None = None
        self.result: str | None = None

    def _off(self) -> int:
        ln, col = self.getpos()
        return self.offs[ln - 1] + col

    def handle_starttag(self, tag, attrs):
        if self.result is not None:
            return
        low = tag.lower()
        if low == "script" and self._in_style == 0:
            self._in_script += 1
            return
        if low == "style" and self._in_script == 0:
            self._in_style += 1
            return
        if self._in_script > 0 or self._in_style > 0:
            return
        if low == "section":
            if self._depth == 0:
                if next((v for k, v in attrs if k and k.lower() == "id"), None) == self.sid:
                    self._start = self._off()
                    self._depth = 1
            else:
                self._depth += 1

    def handle_endtag(self, tag):
        if self.result is not None:
            return
        low = tag.lower()
        if low == "script" and self._in_script > 0:
            self._in_script -= 1
            return
        if low == "style" and self._in_style > 0:
            self._in_style -= 1
            return
        if self._in_script > 0 or self._in_style > 0:
            return
        if low == "section" and self._depth > 0:
            self._depth -= 1
            if self._depth == 0 and self._start is not None:
                close_gt = self.src.find(">", self._off())
                if close_gt != -1:
                    self.result = self.src[self._start : close_gt + 1]


def _extract_section_html(html_txt: str, sid: str) -> str | None:
    parser = _SectionExtractor(html_txt, sid)
    parser.feed(html_txt)
    parser.close()
    return parser.result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slide_id")
    ap.add_argument("--skip-browser", action="store_true")
    ap.add_argument("--require-browser", action="store_true")
    ap.add_argument("--check-urls", action="store_true")
    ap.add_argument("--skip-qr", action="store_true")
    ap.add_argument("--out-dir", type=Path, default=None)
    a = ap.parse_args()

    sid = a.slide_id
    spec_p = ROOT / "deck" / "spec.yaml"
    if not spec_p.is_file():
        sys.exit("missing deck/spec.yaml")
    try:
        spec = V.load_yaml_strict(spec_p.read_text())
    except yaml.YAMLError as exc:
        sys.exit(f"YAML error in deck/spec.yaml: {exc}")
    if spec is None:
        spec = {}
    elif not isinstance(spec, dict):
        sys.exit("malformed deck/spec.yaml (expected mapping)")
    raw_slides = spec.get("slides")
    if raw_slides is not None and not isinstance(raw_slides, list):
        sys.exit(f"malformed deck/spec.yaml 'slides' (expected list, got {type(raw_slides).__name__})")
    sl = next((s for s in (raw_slides or []) if isinstance(s, dict) and s.get("id") == sid), None)
    if not sl:
        sys.exit(f"unknown slide id '{sid}'")

    raw_steps = sl.get("steps", 1)
    expected_steps = V._parse_steps(raw_steps)
    if expected_steps is None:
        sys.exit(f"deck/spec.yaml: slide '{sid}' has invalid steps {raw_steps!r} (expected integer >= 1)")
    fails: dict[str, list[str]] = defaultdict(list)
    warns: dict[str, list[str]] = defaultdict(list)

    cited: set[str] = set()
    note_entry = None
    if sl.get("kind") != "references":
        part_p = ROOT / "deck" / "notes_parts" / f"{sid}.yaml"
        notes_p = ROOT / "deck" / "notes.yaml"
        parse_failed = False
        if part_p.is_file():
            try:
                raw = V.load_yaml_strict(part_p.read_text())
                if isinstance(raw, dict) and sid in raw:
                    if not isinstance(raw[sid], dict):
                        fails["notes"].append(
                            f"{sid}: malformed notes in {part_p.name} ('{sid}' expected mapping, got {type(raw[sid]).__name__})"
                        )
                        parse_failed = True
                    else:
                        raw = raw[sid]
                note_entry = raw
            except yaml.YAMLError as exc:
                fails["notes"].append(f"{sid}: YAML error in {part_p.name}: {exc}")
                parse_failed = True
        elif notes_p.is_file():
            try:
                merged = V.load_yaml_strict(notes_p.read_text())
            except yaml.YAMLError as exc:
                fails["notes"].append(f"{sid}: YAML error in notes.yaml: {exc}")
                parse_failed = True
            else:
                if merged is None:
                    note_entry = None
                elif not isinstance(merged, dict):
                    fails["notes"].append(f"{sid}: malformed deck/notes.yaml (expected mapping)")
                    parse_failed = True
                else:
                    note_entry = merged.get(sid)
        if not parse_failed:
            V.validate_notes_entry(sid, sl, note_entry, cited, fails, warns)
            V.check_notes_rhythm([sl], {sid: note_entry}, fails)

    V.check_citations_exist(ROOT, cited, fails, spec=spec)

    prev = ROOT / "deck" / f".preview-{sid}.html"
    build_r = subprocess.run(
        [sys.executable, str(ROOT / "deck" / "build.py"), "--out", str(prev)],
        capture_output=True,
        text=True,
    )
    if build_r.returncode != 0:
        fails["build"].append((build_r.stderr or build_r.stdout).strip()[-400:])
    for ln in build_r.stderr.splitlines():
        if "clip media/" in ln or "last-frame" in ln:
            continue
        is_slide_warn = bool(re.search(rf"(?<![\w-]){re.escape(sid)}(?![\w-])", ln))
        is_bib_warn = "references.bib" in ln or (
            sl.get("kind") == "references" and ("references overflow" in ln or "citation rendering failed" in ln)
        )
        if is_slide_warn or is_bib_warn:
            fails["build"].append(ln.replace("warning: ", ""))

    if prev.is_file():
        html_txt = prev.read_text()
        sec_html = _extract_section_html(html_txt, sid)
        if sec_html is None:
            fails["html"].append(f"preview missing <section id=\"{sid}\">")
        else:
            fails["assets"].extend(V.validate_local_asset_refs(ROOT / "deck", sec_html))
            slide_css_p = ROOT / "deck" / "slides" / f"{sid}.css"
            if os.path.lexists(slide_css_p):
                resolved_css = V._resolve_deck_file(ROOT / "deck", "slides", f"{sid}.css")
                if resolved_css is None:
                    fails["assets"].append(f"invalid slide css: deck/slides/{sid}.css")
                else:
                    fails["assets"].extend(
                        V.validate_css_asset_refs(ROOT / "deck", resolved_css.read_text(encoding="utf-8", errors="replace"))
                    )
            V.find_ai_slop_in_html(sec_html, fails["ai-slop"], strip_footer=True)
            V.validate_slide_html_and_css(ROOT, [sl], html_txt, fails, only_slide_ids={sid})
            V.check_qr_codes(ROOT, sec_html, fails, warns, check_urls=a.check_urls, skip_qr=a.skip_qr)
        parsed_sections, _ = V.extract_html_structure(html_txt)
        sec_map = {s_id: st for s_id, st in parsed_sections}
        if sid not in sec_map or sec_map[sid] != expected_steps:
            fails["html"].append(f"{sid}: preview steps {sec_map.get(sid)} != spec steps {expected_steps}")

    out_dir = a.out_dir or (ROOT / ".work" / "preview" / sid)
    if not a.skip_browser and prev.is_file():
        try:
            probe = V.run_browser_probe(prev, out_dir / "measure.json", viewports=[], slides_filter=[sid])
            V.apply_measure_results(probe, fails)
        except V.BrowserUnavailableError as exc:
            if a.require_browser:
                fails["measure"].append(str(exc))
            else:
                warns["browser"].append(f"skipped browser geometry checks ({exc})")
        except Exception as exc:
            fails["measure"].append(str(exc))

    for rule, items in fails.items():
        for it in items:
            print(f"FAIL [{rule}] {it}")
    for rule, items in warns.items():
        for it in items:
            print(f"WARN [{rule}] {it}")
    nf = sum(len(v) for v in fails.values())
    nw = sum(len(v) for v in warns.values())
    print(f"check_slide {sid}: {'FAIL (' + str(nf) + ')' if nf else 'PASS'}, {nw} warning(s)")
    sys.exit(1 if nf else 0)


if __name__ == "__main__":
    main()
