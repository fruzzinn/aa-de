#!/usr/bin/env python3
"""Atomic Asset Preflight Gate for visual-to-slide handoff (SHA-256, edges, aspect, CREDITS.md, SVGMobject)."""
import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vector_qa_gate as vqa


def parse_credits_tokens(credits_txt: str) -> set[str]:
    """Extract structured asset IDs and normalized path tokens from CREDITS.md."""
    tokens: set[str] = set()
    lines = credits_txt.splitlines()

    def add_tok(val: str) -> None:
        cleaned = val.strip().strip("`\"'").strip()
        if cleaned:
            tokens.add(cleaned)
            tokens.add(cleaned.lstrip("./"))

    for i, ln in enumerate(lines):
        stripped = ln.strip()
        if "|" in stripped and stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in cells):
                continue
            if i + 1 < len(lines):
                nxt = lines[i + 1].strip()
                if nxt.startswith("|"):
                    nxt_cells = [c.strip() for c in nxt.strip("|").split("|")]
                    if all(set(c) <= set("-: ") for c in nxt_cells):
                        continue
            for cell in cells:
                add_tok(cell)
        for bt in re.findall(r"`([^`\n]+)`", stripped):
            add_tok(bt)
        for target in re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", stripped):
            add_tok(target)
        for m in re.finditer(r"(?:^|\s)(?:asset_id|id|file|path)\s*:\s*([^\s,|]+)", stripped, re.I):
            add_tok(m.group(1))
    return tokens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--deck-root", type=Path, required=True)
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--check", "--read-only", dest="check", action="store_true", help="Verify strictly without modifying manifest")
    ap.add_argument("--require-all-vector-verdicts", action="store_true", help="Require verified vision critic verdicts for all vector SVGs")
    a = ap.parse_args()

    if not a.manifest.is_file():
        print(json.dumps({"ok": False, "asset_count": 0, "fails": [f"missing manifest file: {a.manifest}"]}, indent=2))
        sys.exit(1)

    deck_root = a.deck_root.resolve()
    m = json.loads(a.manifest.read_text())
    credits_rel = str(m.get("credits_file", "CREDITS.md"))
    credits_p = (deck_root / credits_rel).resolve()
    fails = []
    if not credits_p.is_relative_to(deck_root):
        fails.append(f"credits_file '{credits_rel}' escapes --deck-root")
        credits_txt = ""
    else:
        credits_txt = credits_p.read_text(errors="replace") if credits_p.is_file() else ""
    credit_tokens = parse_credits_tokens(credits_txt)
    verify_svg_py = Path(__file__).resolve().parent / "verify-svg.py"
    has_verdicts_dir, verdicts_by_id, verdicts_by_path, rejected_by_sha, verdict_errs = vqa.load_vector_qa_state(deck_root)
    fails.extend(verdict_errs)
    require_all_verdicts = bool(a.require_all_vector_verdicts or m.get("require_all_vector_verdicts") is True)
    checked_svg_paths: set[str] = set()

    for aid, rec in (m.get("assets") or {}).items():
        if not isinstance(rec, dict):
            fails.append(f"{aid}: manifest entry must be a JSON object")
            continue
        asset_fails: list[str] = []
        updated_rec = copy.deepcopy(rec)
        if "status" in rec and rec["status"] != "VERIFIED":
            asset_fails.append(f"{aid}: asset status is {rec['status']!r} (must be 'VERIFIED')")
        if "critic_verdict" in rec and rec["critic_verdict"] != "PASS":
            asset_fails.append(f"{aid}: asset critic_verdict is {rec['critic_verdict']!r} (must be 'PASS')")
        if "critic_model" in rec:
            norm_cm, cm_err = vqa.normalize_critic_model(rec["critic_model"], allow_none=False)
            if cm_err or norm_cm != vqa.CANONICAL_CRITIC_MODEL:
                asset_fails.append(f"{aid}: asset critic_model is {rec['critic_model']!r} (must be '{vqa.CANONICAL_CRITIC_MODEL}')")
        raw_rel = str(rec.get("path") or "")
        norm_path = raw_rel.replace("\\", "/").lstrip("./")
        verdict_rec = verdicts_by_id.get(aid) or verdicts_by_path.get(norm_path)
        p = (deck_root / raw_rel).resolve()
        if not raw_rel or not p.is_relative_to(deck_root):
            asset_fails.append(f"{aid}: asset path '{raw_rel}' escapes --deck-root")
            fails.extend(asset_fails)
            continue
        if not p.is_file():
            asset_fails.append(f"{aid}: missing asset file {raw_rel}")
            if verdict_rec is not None and (verdict_rec.get("status") != "VERIFIED" or verdict_rec.get("verdict") != "PASS"):
                asset_fails.append(f"{aid}: vector QA verdict is {verdict_rec.get('verdict')!r} (status={verdict_rec.get('status')!r})")
            fails.extend(asset_fails)
            continue
        actual_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        expected_sha = str(rec.get("sha256") or "").strip().lower()
        if expected_sha:
            if expected_sha != actual_sha:
                asset_fails.append(f"{aid}: sha256 mismatch (manifest {expected_sha[:12]}... != actual {actual_sha[:12]}...)")
        elif a.check:
            asset_fails.append(f"{aid}: missing sha256 in manifest (required in --check mode)")
        else:
            updated_rec["sha256"] = actual_sha

        actual_bytes = p.stat().st_size
        if a.check and rec.get("bytes") is not None and int(rec["bytes"]) != actual_bytes:
            asset_fails.append(f"{aid}: byte size mismatch (manifest {rec['bytes']} != actual {actual_bytes})")
        elif not a.check:
            updated_rec["bytes"] = actual_bytes

        mod = rec.get("modality", "")
        if actual_sha in rejected_by_sha:
            rv = rejected_by_sha[actual_sha]
            asset_fails.append(f"{aid}: matches rejected/quarantined vector QA artifact ({rv.get('asset_id')!r}: {rv.get('verdict')!r})")
        if p.suffix.lower() == ".svg":
            checked_svg_paths.add(norm_path)
            if verdict_rec is not None and vqa.verdict_applies_to_sha(verdict_rec, actual_sha):
                v_err = vqa.check_verdict_is_pass(verdict_rec, actual_sha)
                if v_err:
                    asset_fails.append(f"{aid}: {v_err}")
            else:
                explicitly_requires = (
                    require_all_verdicts
                    or rec.get("require_vision_verdict") is True
                    or any(k in rec for k in ("critic_verdict", "critic_model", "status"))
                )
                is_cached_verified = bool(expected_sha and expected_sha == actual_sha)
                if explicitly_requires or (has_verdicts_dir and not is_cached_verified and (norm_path.startswith("deck/assets/vectors/") or mod in vqa.VECTOR_MODALITIES)):
                    asset_fails.append(f"{aid}: vector SVG '{norm_path}' missing verified {vqa.CANONICAL_CRITIC_MODEL} QA verdict")
            svg_env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "PYTHONDONTWRITEBYTECODE": "1"}
            r = subprocess.run([sys.executable, str(verify_svg_py), str(p)], env=svg_env, capture_output=True, text=True)
            if r.returncode != 0:
                asset_fails.append(f"{aid}: verify-svg failed -> {r.stdout.strip()[:240]}")
        elif p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            im = Image.open(p)
            if not a.check:
                updated_rec["natural_px"] = {"w": im.width, "h": im.height}
            slot = rec.get("slot_px") or {}
            if slot.get("w") and slot.get("h"):
                nat_ar = im.width / max(im.height, 1)
                slot_ar = slot["w"] / max(slot["h"], 1)
                delta_pct = abs(nat_ar - slot_ar) / slot_ar * 100.0
                if not a.check:
                    updated_rec["aspect_delta_pct"] = round(delta_pct, 2)
                if delta_pct > 3.0 and not rec.get("allow_aspect_letterbox"):
                    asset_fails.append(f"{aid}: aspect delta {delta_pct:.1f}% > 3.0% vs slot")
            if (rec.get("edge_check") or {}).get("mode") == "#FFFFFF":
                arr = np.asarray(im.convert("RGB"))
                border = np.concatenate([
                    arr[:6, :, :].reshape(-1, 3),
                    arr[-6:, :, :].reshape(-1, 3),
                    arr[:, :6, :].reshape(-1, 3),
                    arr[:, -6:, :].reshape(-1, 3),
                ])
                bmin = int(border.min())
                if not a.check:
                    updated_rec["edge_check"]["border_min_rgb"] = bmin
                if bmin < 253:
                    asset_fails.append(f"{aid}: #FFFFFF border min RGB {bmin} < 253")
        if mod == "M1_photo" and not rec.get("credit_exempt"):
            norm_path = raw_rel.replace("\\", "/").lstrip("./")
            if aid not in credit_tokens and norm_path not in credit_tokens:
                asset_fails.append(f"{aid}: M1_photo missing exact entry in {credits_p.name}")
        if mod == "M7a_playwright_ui" and rec.get("is_demo_ui") and not rec.get("sample_badge_applied"):
            asset_fails.append(f"{aid}: Demo UI capture missing mandatory 'Sample assessment' badge")
        if asset_fails:
            fails.extend(asset_fails)
        elif not a.check:
            m["assets"][aid] = updated_rec

    for scan_rel in ("deck/assets", "deck/media"):
        scan_dir = deck_root / scan_rel
        if not os.path.lexists(scan_dir) or scan_dir.is_symlink() or not scan_dir.is_dir():
            continue
        for cur_root, _, files in os.walk(scan_dir, followlinks=False):
            cur_p = Path(cur_root)
            for fname in sorted(files):
                fp = cur_p / fname
                if fp.suffix.lower() != ".svg" or fp.is_symlink() or not fp.is_file():
                    continue
                fp_real = vqa.verify_regular_contained(fp, deck_root)
                if fp_real is None:
                    continue
                rel_p = fp_real.relative_to(deck_root).as_posix()
                if rel_p in checked_svg_paths:
                    continue
                checked_svg_paths.add(rel_p)
                f_sha = hashlib.sha256(fp_real.read_bytes()).hexdigest()
                if f_sha in rejected_by_sha:
                    rv = rejected_by_sha[f_sha]
                    fails.append(f"{rel_p}: matches rejected/quarantined vector QA artifact ({rv.get('asset_id')!r}: {rv.get('verdict')!r})")
                    continue
                in_vectors = rel_p.startswith("deck/assets/vectors/")
                v_rec = verdicts_by_path.get(rel_p) or (verdicts_by_id.get(fp_real.stem) if in_vectors else None)
                if v_rec is not None and vqa.verdict_applies_to_sha(v_rec, f_sha):
                    v_err = vqa.check_verdict_is_pass(v_rec, f_sha)
                    if v_err:
                        fails.append(f"{rel_p}: {v_err}")
                elif require_all_verdicts or (has_verdicts_dir and in_vectors):
                    fails.append(f"{rel_p}: vector SVG '{rel_p}' missing verified {vqa.CANONICAL_CRITIC_MODEL} QA verdict")

    if not a.check:
        m["preflight_passed"] = (not fails)
        a.manifest.write_text(json.dumps(m, indent=2) + "\n")
    print(json.dumps({"ok": not fails, "check_only": a.check, "asset_count": len(m.get("assets") or {}), "fails": fails}, indent=2))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
