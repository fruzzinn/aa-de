#!/usr/bin/env python3
"""Deterministic 7-Modality Decision Matrix & Modality-Rotation Linter for .work/slide_plan.json."""
import argparse
import json
import re
import sys
from pathlib import Path

VALID_MODALITIES = {
    "M1_photo", "M2a_vector_cast", "M2b_rough_sketch", "M3_paperbanana",
    "M4_manim_scene", "M5a_tufte_chart", "M5b_booktabs", "M5c_unit_waffle",
    "M5d_ghost_specimen", "M6_sculpture", "M7a_playwright_ui", "M7b_trace_diff",
}
VISUAL_REQUEST_MODALITY_ALIASES = {
    "M1": "M1_photo",
    "M2": "M2_vector",
    "M2_vector": "M2_vector",
    "M3": "M3_paperbanana",
    "M4": "M4_manim_scene",
    "M5": "M5",
    "M6": "M6_sculpture",
    "M7": "M7",
}
VISUALS_SUPPORTED_MODALITIES = frozenset({
    "M1",
    "M1_photo",
    "M2",
    "M2_vector",
    "M2a_vector_cast",
    "M2b_rough_sketch",
    "M3",
    "M3_paperbanana",
    "M5",
    "M5d_ghost_specimen",
    "M6",
    "M6_sculpture",
    "M7",
    "M7a_playwright_ui",
    "M7b_trace_diff",
})
VALID_OWNERS = {"visuals", "slides", "structure"}
BANNED_ARCHETYPES = {
    "three_col_cards", "bento_grid", "dark_banner_summary", "bullet_wall",
    "four_card_grid", "saas_dashboard_cards",
}
QUANT_RE = re.compile(
    r"\b(bar\s+chart|line\s+chart|scatter\s+plot|roc\s+curve|pr\s+curve|"
    r"confusion\s+matrix|dot\s+matrix|data\s+table|confidence\s+interval|scaling\s+curve)\b",
    re.I,
)


def base_modality(m: str) -> str:
    return m.split("_", 1)[0]


def normalize_visual_request_modality(raw_mod) -> str | None:
    if not isinstance(raw_mod, str):
        return None
    if raw_mod in VALID_MODALITIES:
        return raw_mod
    return VISUAL_REQUEST_MODALITY_ALIASES.get(raw_mod)


def lint_plan(plan: dict) -> list[str]:
    if not isinstance(plan, dict):
        return ["slide_plan.json must be a JSON object"]
    errs = []
    slides = plan.get("slides")
    if not isinstance(slides, list) or not slides:
        return ["slide_plan.json has no slides"]

    pb_indices = []
    manim_count = 0
    dense_run = 0
    white_targets = []
    seen_slide_ids: set[str] = set()

    for i, sl in enumerate(slides):
        if not isinstance(sl, dict):
            errs.append(f"slide_{i+1}: slide entry must be an object")
            continue
        has_id = "id" in sl
        has_slide_id = "slide_id" in sl
        if has_id and has_slide_id and sl["id"] != sl["slide_id"]:
            errs.append(f"slide_{i+1}: conflicting id '{sl['id']}' and slide_id '{sl['slide_id']}'")
        raw_sid = sl.get("id")
        if not isinstance(raw_sid, str) or not raw_sid.strip():
            sid = f"slide_{i+1}"
            errs.append(f"{sid}: missing non-empty slide id")
        else:
            sid = raw_sid.strip()
            if sid in seen_slide_ids:
                errs.append(f"{sid}: duplicate slide id")
            seen_slide_ids.add(sid)
        raw_mod = sl.get("modality")
        mod = raw_mod if isinstance(raw_mod, str) else ""
        raw_arch = sl.get("layoutArchetype")
        arch = raw_arch.strip() if isinstance(raw_arch, str) else ""
        if mod not in VALID_MODALITIES:
            errs.append(f"{sid}: invalid modality '{raw_mod}'")
        if arch in BANNED_ARCHETYPES:
            errs.append(f"{sid}: banned layoutArchetype '{arch}' (editorial hairline rule)")
        if i > 0 and isinstance(slides[i - 1], dict):
            prev = slides[i - 1]
            prev_raw_mod = prev.get("modality")
            prev_mod = prev_raw_mod if isinstance(prev_raw_mod, str) else ""
            prev_raw_arch = prev.get("layoutArchetype")
            prev_arch = prev_raw_arch.strip() if isinstance(prev_raw_arch, str) else ""
            if mod and mod == prev_mod:
                errs.append(f"{sid}: consecutive duplicate modality '{mod}' with {prev.get('id')}")
            if arch and arch == prev_arch:
                errs.append(f"{sid}: consecutive duplicate layoutArchetype '{arch}' with {prev.get('id')}")

        if mod == "M3_paperbanana":
            pb_indices.append(i)
            intent = f"{sl.get('title', '')} {sl.get('visual_intent', '')}"
            if QUANT_RE.search(intent):
                errs.append(f"{sid}: PaperBanana HARD-BANNED on quantitative plot/table intent: {intent[:90]}")
        if mod == "M4_manim_scene":
            manim_count += 1

        wt = sl.get("target_white_pct")
        if isinstance(wt, (int, float)):
            white_targets.append(float(wt))
            if mod == "M6_sculpture" and wt < 88:
                errs.append(f"{sid}: sculptural divider target_white_pct={wt} < 88")
            if wt < 83:
                dense_run += 1
                if dense_run > 2:
                    errs.append(f"{sid}: >2 consecutive dense slides (<83% white) without a breathing anchor")
            else:
                dense_run = 0

    if len(pb_indices) > 3:
        errs.append(f"PaperBanana quota exceeded: {len(pb_indices)} slides (max 3)")
    for a, b in zip(pb_indices, pb_indices[1:]):
        if (b - a) < 3:
            errs.append(f"PaperBanana min_gap violated: indices {a} and {b} (need gap >= 3)")

    duration = float(plan.get("duration_min", 15))
    max_manim = max(4, round(duration / 4.0))
    if manim_count > max_manim:
        errs.append(f"Manim clip cap exceeded: {manim_count} clips for {duration:.0f}-min talk (max {max_manim})")

    if white_targets and (sum(white_targets) / len(white_targets)) < 75.0:
        errs.append(f"Mean target_white_pct {sum(white_targets)/len(white_targets):.1f}% < 75%")

    # Validate visual_requests contract if present
    vreqs = plan.get("visual_requests")
    if vreqs is not None and not isinstance(vreqs, list):
        errs.append("visual_requests must be a list")
    else:
        seen_asset_ids: set[str] = set()
        for idx, req in enumerate(vreqs or []):
            if not isinstance(req, dict):
                errs.append(f"visual_request[{idx}]: entry must be an object")
                continue
            raw_aid = req.get("asset_id")
            if not isinstance(raw_aid, str) or not raw_aid.strip():
                aid = f"[{idx}]"
                errs.append(f"visual_request {aid}: asset_id must be a non-empty string")
            else:
                aid = raw_aid.strip()
                if aid in seen_asset_ids:
                    errs.append(f"visual_request {aid}: duplicate asset_id")
                seen_asset_ids.add(aid)
            raw_mod = req.get("modality")
            vmod = normalize_visual_request_modality(raw_mod)
            if vmod is None:
                errs.append(f"visual_request {aid}: invalid modality '{raw_mod}'")
            raw_owner = req.get("owner_role")
            if not isinstance(raw_owner, str) or not raw_owner.strip():
                errs.append(f"visual_request {aid}: missing required field 'owner_role'")
            elif raw_owner not in VALID_OWNERS:
                errs.append(f"visual_request {aid}: invalid owner_role '{raw_owner}'")
            elif raw_owner == "visuals" and vmod is not None and raw_mod not in VISUALS_SUPPORTED_MODALITIES:
                errs.append(f"visual_request {aid}: modality '{raw_mod}' is not supported by owner_role 'visuals'")
            if not req.get("slot_px"):
                errs.append(f"visual_request {aid}: missing required field 'slot_px'")
            if vmod == "M1_photo" and req.get("photo_mode") in ("P1", "P4a"):
                if req.get("referent_class") in ("real_person_or_event", "forensic_evidence"):
                    errs.append(f"visual_request {aid}: AI edit mode {req.get('photo_mode')} forbidden for {req.get('referent_class')}")

    return errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan_json", type=Path)
    a = ap.parse_args()
    try:
        plan = json.loads(a.plan_json.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        out = {"ok": False, "violations": [f"invalid JSON: {exc}"], "slide_count": 0}
        print(json.dumps(out, indent=2))
        sys.exit(1)
    errs = lint_plan(plan)
    slides = plan.get("slides") if isinstance(plan, dict) else None
    slide_count = len(slides) if isinstance(slides, list) else 0
    out = {"ok": not errs, "violations": errs, "slide_count": slide_count}
    print(json.dumps(out, indent=2))
    sys.exit(0 if not errs else 1)


if __name__ == "__main__":
    main()
