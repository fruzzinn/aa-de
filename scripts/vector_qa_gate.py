#!/usr/bin/env python3
"""Independent read-only multimodal vision vector QA gate, staged atomic promotion, quarantine, and backfill CLI."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CANONICAL_CRITIC_MODEL = os.environ.get("DECK_VECTOR_CRITIC_MODEL", "multimodal-vision-critic")
DEFAULT_CRITIC_CMD = os.environ.get("DECK_VECTOR_CRITIC_CMD", "")
STAGING_REL_DIR = Path(".work/staging/vectors")
QUARANTINE_REL_DIR = Path(".work/quarantine/vectors")
VERDICTS_REL_DIR = Path(".work/qa/vector_verdicts")
AUDIT_REL_DIR = Path(".work/qa/vector_audit")
TARGET_VECTORS_REL_DIR = Path("deck/assets/vectors")
ASSET_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
VECTOR_MODALITIES = frozenset({"M2", "M2_vector", "M2a_vector_cast", "M2b_rough_sketch"})
FAILURE_KIND_CONTENT = "content_rejection"
FAILURE_KIND_INTEGRITY = "integrity_rejection"
FAILURE_KIND_TRANSIENT = "transient_error"
SCRIPTS_DIR = Path(__file__).resolve().parent
MANIM_PYTHON = Path(os.environ.get("MANIM_PYTHON", sys.executable))


def normalize_critic_model(raw_model, *, allow_none: bool = True) -> tuple[str | None, str | None]:
    if raw_model is None:
        if allow_none:
            return CANONICAL_CRITIC_MODEL, None
        return None, f"critic_model must be a non-empty string (default '{CANONICAL_CRITIC_MODEL}'); got None"
    if not isinstance(raw_model, str) or not raw_model.strip():
        return None, f"critic_model must be a non-empty string; got {raw_model!r}"
    return raw_model.strip(), None


def is_valid_asset_id(asset_id) -> bool:
    return isinstance(asset_id, str) and bool(ASSET_ID_RE.fullmatch(asset_id))


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def ensure_safe_dir_chain(root: Path, rel: Path, *, create: bool = True) -> Path | None:
    root_real = root.resolve()
    cur = root_real
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return None
        if os.path.lexists(cur):
            if not cur.is_dir():
                return None
        elif create:
            cur.mkdir(mode=0o755, exist_ok=True)
        else:
            return None
    resolved = cur.resolve()
    if not resolved.is_relative_to(root_real):
        return None
    return resolved


def verify_regular_contained(path: Path, root: Path) -> Path | None:
    root_real = root.resolve()
    if not os.path.lexists(path) or path.is_symlink():
        return None
    try:
        real = path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if not real.is_relative_to(root_real) or not real.is_file():
        return None
    cur = path
    while cur != root and cur != cur.parent:
        if cur.is_symlink():
            return None
        cur = cur.parent
    return real


def atomic_write_bytes(dest: Path, data: bytes) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest.parent / f".{dest.name}.tmp.{secrets.token_hex(8)}"
    try:
        with open(tmp_path, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, dest)
    except BaseException:
        try:
            if os.path.lexists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def atomic_write_json(dest: Path, payload: dict) -> None:
    raw = (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode("utf-8")
    atomic_write_bytes(dest, raw)


def extract_json_object(raw_text: str) -> dict | None:
    txt = (raw_text or "").strip()
    if not txt:
        return None
    try:
        parsed = json.loads(txt)
        if isinstance(parsed, dict):
            return parsed
    except ValueError:
        pass
    for match in reversed(list(re.finditer(r"```(?:json)?\s*(\{.*?\})\s*```", txt, re.S | re.I))):
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            continue
    dec = json.JSONDecoder()
    for idx in range(len(txt) - 1, -1, -1):
        if txt[idx] != "{":
            continue
        try:
            parsed, _ = dec.raw_decode(txt[idx:])
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            continue
    return None


def _python_for_manim() -> str:
    if MANIM_PYTHON.is_file():
        return str(MANIM_PYTHON)
    return sys.executable


def run_verify_svg(svg_path: Path, *, verify_svg_runner=None) -> tuple[bool, dict, str]:
    if callable(verify_svg_runner):
        res = verify_svg_runner(svg_path)
        if isinstance(res, dict):
            ok = res.get("ok") is True and res.get("manim_svgmobject_ok") is True
            err = "" if ok else "; ".join(str(x) for x in (res.get("fails") or ["verify_svg_runner failed"]))
            return ok, res, err
        return False, {}, "verify_svg_runner returned non-dict result"
    verify_py = SCRIPTS_DIR / "verify-svg.py"
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "NVIDIA_VISIBLE_DEVICES": "none", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("PYTHONPATH", None)
    proc = subprocess.run([_python_for_manim(), str(verify_py), str(svg_path)], env=env, capture_output=True, text=True)
    parsed = extract_json_object(proc.stdout) or {}
    ok = proc.returncode == 0 and parsed.get("ok") is True and parsed.get("manim_svgmobject_ok") is True
    err = "" if ok else ("; ".join(str(x) for x in parsed.get("fails", [])) or proc.stdout.strip() or proc.stderr.strip() or f"verify-svg exited {proc.returncode}")
    return ok, parsed, err


def run_qa_render(svg_path: Path, qa_png_path: Path, *, qa_render_runner=None) -> tuple[bool, str]:
    qa_png_path.parent.mkdir(parents=True, exist_ok=True)
    if callable(qa_render_runner):
        res = qa_render_runner(svg_path, qa_png_path)
        if isinstance(res, dict):
            if res.get("ok") is not True:
                return False, str(res.get("error") or "qa_render_runner returned ok=false")
        elif res is False:
            return False, "qa_render_runner returned False"
        if not qa_png_path.is_file() or qa_png_path.stat().st_size == 0:
            return False, f"qa_render_runner did not produce non-empty PNG at {qa_png_path}"
        return True, ""
    qa_mjs = SCRIPTS_DIR / "qa-svg-render.mjs"
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "NVIDIA_VISIBLE_DEVICES": "none"}
    proc = subprocess.run(["node", str(qa_mjs), str(svg_path), str(qa_png_path)], env=env, capture_output=True, text=True)
    parsed = extract_json_object(proc.stdout) or {}
    ok = proc.returncode == 0 and parsed.get("ok") is True and qa_png_path.is_file() and qa_png_path.stat().st_size > 0
    err = "" if ok else str(parsed.get("error") or proc.stdout.strip() or proc.stderr.strip() or f"qa-svg-render exited {proc.returncode}")
    return ok, err


def build_critic_prompt(
    asset_id: str,
    staged_svg_rel: str,
    qa_png_rel: str,
    svg_sha256: str,
    qa_png_sha256: str,
    *,
    cast_sheet_rel: str | None = None,
) -> str:
    cast_line = f"- Reference cast sheet: `{cast_sheet_rel}`\n" if cast_sheet_rel else ""
    return (
        f"You are the independent read-only multimodal vision vector QA critic ({CANONICAL_CRITIC_MODEL}).\n"
        f"Inspect the staged SVG and its orchestrator-rendered dual-state QA PNG (100% active + 0.25 dimmed on #FFFFFF).\n"
        f"- asset_id: `{asset_id}`\n"
        f"- staged_svg_path: `{staged_svg_rel}`\n"
        f"- svg_sha256: `{svg_sha256}`\n"
        f"- qa_png_path: `{qa_png_rel}`\n"
        f"- qa_png_sha256: `{qa_png_sha256}`\n"
        f"{cast_line}\n"
        f"Audit visual fidelity, clean flat 3-4 color editorial geometry on pure #FFFFFF, absence of stray text/artifacts/clipping, "
        f"and legibility at 100% active and 0.25 dimmed opacity.\n"
        f"Return ONLY a single JSON object with keys:\n"
        f'{{"asset_id": "{asset_id}", "verdict": "PASS" | "FAIL", "critic_model": "{CANONICAL_CRITIC_MODEL}", '
        f'"svg_path": "{staged_svg_rel}", "qa_png_path": "{qa_png_rel}", '
        f'"svg_sha256": "{svg_sha256}", "qa_png_sha256": "{qa_png_sha256}", "summary": "<concise critique>"}}\n'
    )


def _reject_json_constant(token: str):
    raise ValueError(f"non-finite JSON constant {token!r}")


def _parse_strict_single_json_object(raw_text: str, label: str = "vision critic stdout") -> tuple[dict | None, str | None]:
    txt = (raw_text or "").strip()
    if not txt:
        return None, f"{label} returned empty output"
    dec = json.JSONDecoder(parse_constant=_reject_json_constant)
    try:
        parsed, end_idx = dec.raw_decode(txt)
    except ValueError:
        return None, f"{label} is not a single valid JSON object"
    if txt[end_idx:].strip():
        return None, f"{label} contained multiple JSON objects or trailing non-JSON data"
    if not isinstance(parsed, dict):
        return None, f"{label} JSON must be an object"
    return parsed, None


def _contains_json_object(text: str) -> bool:
    dec = json.JSONDecoder(parse_constant=_reject_json_constant)
    for idx, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            parsed, _ = dec.raw_decode(text[idx:])
            if isinstance(parsed, dict):
                return True
        except ValueError:
            continue
    return False


def _is_wrapper_envelope(obj: dict) -> bool:
    if "response" in obj and ("status" in obj or "backend" in obj or "exit_code" in obj):
        return True
    if "status" in obj and "verdict" not in obj and "asset_id" not in obj:
        return True
    return False


def _parse_critic_response_text(text: str) -> tuple[dict | None, str | None]:
    txt = text.strip()
    if not txt:
        return None, "vision critic wrapper returned empty response"
    parsed, strict_err = _parse_strict_single_json_object(txt, "vision critic response")
    if strict_err is None and parsed is not None:
        return parsed, None
    if txt.startswith("{"):
        return None, strict_err or "vision critic response is not a single valid JSON object"
    matches = list(re.finditer(r"```(?:json)?\s*(.*?)\s*```", txt, re.S | re.I))
    if len(matches) > 1:
        return None, "vision critic response contained multiple ambiguous JSON blocks"
    if len(matches) == 1:
        m = matches[0]
        parsed_block, block_err = _parse_strict_single_json_object(m.group(1), "vision critic fenced block")
        if block_err or parsed_block is None:
            return None, block_err or "vision critic fenced block is not valid JSON"
        outside = txt[:m.start()] + "\n" + txt[m.end():]
        if _contains_json_object(outside):
            return None, "vision critic response contained ambiguous JSON outside fenced block"
        return parsed_block, None
    return None, "vision critic response is not valid JSON"


def _unwrap_critic_output(parsed: dict) -> tuple[dict | None, str | None]:
    if not _is_wrapper_envelope(parsed):
        return parsed, None
    if "verdict" in parsed:
        return None, "vision critic wrapper returned ambiguous mixed envelope and verdict"
    status = parsed.get("status")
    if status != "SUCCESS":
        return None, f"vision critic wrapper returned non-SUCCESS status {status!r}"
    exit_code = parsed.get("exit_code")
    if exit_code is not None and (isinstance(exit_code, bool) or exit_code != 0):
        return None, f"vision critic wrapper returned non-zero exit_code {exit_code!r}"
    if "model" in parsed and parsed["model"] is not None:
        env_model, env_err = normalize_critic_model(parsed["model"], allow_none=False)
        if env_err or env_model != CANONICAL_CRITIC_MODEL:
            return None, f"vision critic wrapper returned disallowed model {parsed['model']!r}"
    resp = parsed.get("response")
    if isinstance(resp, dict):
        if _is_wrapper_envelope(resp):
            return None, "vision critic wrapper returned nested envelope in response"
        return resp, None
    if isinstance(resp, str):
        inner, inner_err = _parse_critic_response_text(resp)
        if inner_err or inner is None:
            return None, inner_err or "vision critic wrapper response could not be parsed"
        if _is_wrapper_envelope(inner):
            return None, "vision critic wrapper returned nested envelope in response"
        return inner, None
    return None, "vision critic wrapper returned missing or invalid response"


def _resolve_reported_path(deck_root_real: Path, raw_path: str) -> Path | None:
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    p = Path(raw_path.strip())
    cand = p if p.is_absolute() else (deck_root_real / p)
    return verify_regular_contained(cand, deck_root_real)


def _invoke_vision_critic_classified(
    deck_repo: Path,
    asset_id: str,
    staged_svg: Path,
    qa_png: Path,
    svg_sha256: str,
    qa_png_sha256: str,
    critic_model: str,
    *,
    critic_runner=None,
    critic_cmd=None,
    cast_sheet_rel: str | None = None,
) -> tuple[dict | None, str | None, str | None]:
    canonical_model, model_err = normalize_critic_model(critic_model, allow_none=False)
    if model_err or canonical_model is None:
        return None, model_err or "invalid critic_model", FAILURE_KIND_INTEGRITY
    deck_root_real = deck_repo.resolve()
    staged_svg_real = verify_regular_contained(staged_svg, deck_root_real)
    qa_png_real = verify_regular_contained(qa_png, deck_root_real)
    if staged_svg_real is None or qa_png_real is None:
        return None, "staged SVG or QA PNG missing or escapes deck_repo", FAILURE_KIND_INTEGRITY
    staged_svg_rel = staged_svg_real.relative_to(deck_root_real).as_posix()
    qa_png_rel = qa_png_real.relative_to(deck_root_real).as_posix()
    prompt = build_critic_prompt(
        asset_id,
        staged_svg_rel,
        qa_png_rel,
        svg_sha256,
        qa_png_sha256,
        cast_sheet_rel=cast_sheet_rel,
    )
    critic_bin = str(critic_cmd or os.environ.get("DECK_VECTOR_CRITIC_CMD") or DEFAULT_CRITIC_CMD)
    with tempfile.TemporaryDirectory(prefix="vec_qa_") as td:
        prompt_file = Path(td) / f"{asset_id}_critic_prompt.md"
        prompt_file.write_text(prompt, encoding="utf-8")
        cmd = [
            critic_bin,
            "--cwd",
            str(deck_root_real),
            "--model",
            canonical_model,
            "--prompt-file",
            str(prompt_file),
        ]
        if callable(critic_runner):
            raw_res = critic_runner(
                cmd=cmd,
                cwd=deck_root_real,
                model=canonical_model,
                prompt_file=prompt_file,
                prompt=prompt,
                asset_id=asset_id,
                staged_svg=staged_svg_real,
                qa_png=qa_png_real,
                svg_sha256=svg_sha256,
                qa_png_sha256=qa_png_sha256,
            )
            if isinstance(raw_res, dict):
                parsed = raw_res
            elif isinstance(raw_res, str):
                parsed, parse_err = _parse_strict_single_json_object(raw_res, "vision critic runner output")
                if parse_err or parsed is None:
                    return None, parse_err or "vision critic returned non-JSON or empty output", FAILURE_KIND_TRANSIENT
            else:
                return None, "critic_runner returned invalid response type", FAILURE_KIND_TRANSIENT
        else:
            if not critic_bin or not Path(critic_bin).is_file():
                return None, f"read-only vision critic wrapper missing at '{critic_bin}' (set DECK_VECTOR_CRITIC_CMD)", FAILURE_KIND_TRANSIENT
            env = {
                **os.environ,
                "CUDA_VISIBLE_DEVICES": "",
                "NVIDIA_VISIBLE_DEVICES": "none",
            }
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True)
            if proc.returncode != 0:
                detail = (proc.stderr.strip() or proc.stdout.strip())[:240]
                return None, f"vision critic wrapper exited {proc.returncode}: {detail}", FAILURE_KIND_TRANSIENT
            parsed, parse_err = _parse_strict_single_json_object(proc.stdout, "vision critic stdout")
            if parse_err or parsed is None:
                return None, parse_err or "vision critic returned non-JSON or empty output", FAILURE_KIND_TRANSIENT

    if not isinstance(parsed, dict):
        return None, "vision critic returned non-JSON or empty output", FAILURE_KIND_TRANSIENT
    parsed, unwrap_err = _unwrap_critic_output(parsed)
    if unwrap_err or not isinstance(parsed, dict):
        return None, unwrap_err or "vision critic wrapper returned invalid payload", FAILURE_KIND_TRANSIENT
    if parsed.get("asset_id") != asset_id:
        return None, f"vision critic asset_id mismatch: expected {asset_id!r}, got {parsed.get('asset_id')!r}", FAILURE_KIND_INTEGRITY
    verdict = parsed.get("verdict")
    if verdict not in ("PASS", "FAIL"):
        return None, f"vision critic returned invalid verdict {verdict!r}", FAILURE_KIND_INTEGRITY
    summary = parsed.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        return None, "vision critic returned empty summary", FAILURE_KIND_INTEGRITY
    if "critic_model" in parsed and parsed["critic_model"] is not None:
        rep_model, rep_err = normalize_critic_model(parsed["critic_model"], allow_none=False)
        if rep_err or rep_model != CANONICAL_CRITIC_MODEL:
            return None, f"vision critic returned disallowed critic_model {parsed['critic_model']!r}", FAILURE_KIND_INTEGRITY
    rep_svg = _resolve_reported_path(deck_root_real, parsed.get("svg_path"))
    if rep_svg != staged_svg_real:
        return None, f"vision critic svg_path mismatch: expected '{staged_svg_rel}', got {parsed.get('svg_path')!r}", FAILURE_KIND_INTEGRITY
    rep_png = _resolve_reported_path(deck_root_real, parsed.get("qa_png_path"))
    if rep_png != qa_png_real:
        return None, f"vision critic qa_png_path mismatch: expected '{qa_png_rel}', got {parsed.get('qa_png_path')!r}", FAILURE_KIND_INTEGRITY
    rep_svg_sha = str(parsed.get("svg_sha256") or "").strip().lower()
    if rep_svg_sha != svg_sha256:
        return None, f"vision critic svg_sha256 mismatch: expected {svg_sha256[:12]}..., got {rep_svg_sha[:12]}...", FAILURE_KIND_INTEGRITY
    rep_png_sha = str(parsed.get("qa_png_sha256") or "").strip().lower()
    if rep_png_sha != qa_png_sha256:
        return None, f"vision critic qa_png_sha256 mismatch: expected {qa_png_sha256[:12]}..., got {rep_png_sha[:12]}...", FAILURE_KIND_INTEGRITY
    return {
        "asset_id": asset_id,
        "verdict": verdict,
        "critic_model": CANONICAL_CRITIC_MODEL,
        "svg_path": staged_svg_rel,
        "qa_png_path": qa_png_rel,
        "svg_sha256": svg_sha256,
        "qa_png_sha256": qa_png_sha256,
        "summary": summary.strip(),
    }, None, None


def invoke_vision_critic(
    deck_repo: Path,
    asset_id: str,
    staged_svg: Path,
    qa_png: Path,
    svg_sha256: str,
    qa_png_sha256: str,
    critic_model: str,
    *,
    critic_runner=None,
    critic_cmd=None,
    cast_sheet_rel: str | None = None,
) -> tuple[dict | None, str | None]:
    out, err, _kind = _invoke_vision_critic_classified(
        deck_repo,
        asset_id,
        staged_svg,
        qa_png,
        svg_sha256,
        qa_png_sha256,
        critic_model,
        critic_runner=critic_runner,
        critic_cmd=critic_cmd,
        cast_sheet_rel=cast_sheet_rel,
    )
    return out, err


@contextmanager
def _asset_lock(verdicts_dir: Path, asset_id: str):
    lock_path = verdicts_dir / f".{asset_id}.lock"
    with open(lock_path, "a+b") as lock_fh:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)


def _record_timestamp_ns(rec: dict | None, fallback_path: Path | None = None) -> int:
    if isinstance(rec, dict):
        ts_ns = rec.get("verified_at_ns")
        if isinstance(ts_ns, int) and not isinstance(ts_ns, bool) and ts_ns > 0:
            return ts_ns
        ts_s = rec.get("verified_at")
        if isinstance(ts_s, (int, float)) and not isinstance(ts_s, bool) and ts_s > 0:
            return int(ts_s * 1_000_000_000)
    if fallback_path is not None:
        try:
            return int(fallback_path.stat().st_mtime_ns)
        except OSError:
            return 0
    return 0


def _verdict_model_valid(raw_model) -> bool:
    norm, err = normalize_critic_model(raw_model, allow_none=False)
    return err is None and norm == CANONICAL_CRITIC_MODEL


def _is_valid_pass_verdict(rec: dict | None) -> bool:
    if not isinstance(rec, dict):
        return False
    sha = str(rec.get("svg_sha256") or "").strip().lower()
    tpath = str(rec.get("target_svg_path") or "").strip().replace("\\", "/").lstrip("./")
    return (
        rec.get("status") == "VERIFIED"
        and rec.get("verdict") == "PASS"
        and _verdict_model_valid(rec.get("critic_model"))
        and rec.get("manim_svgmobject_ok") is not False
        and bool(SHA256_RE.fullmatch(sha))
        and bool(tpath)
    )


def _read_canonical_verdict(verdicts_dir: Path, asset_id: str, deck_root_real: Path) -> tuple[dict | None, bytes | None]:
    vpath = verdicts_dir / f"{asset_id}.json"
    vreal = verify_regular_contained(vpath, deck_root_real)
    if vreal is None:
        return None, None
    try:
        raw = vreal.read_bytes()
        rec = json.loads(raw.decode("utf-8"))
        return (rec if isinstance(rec, dict) else None), raw
    except (OSError, ValueError):
        return None, None


def _append_audit_event(deck_root_real: Path, asset_id: str, event: dict) -> str:
    audit_dir = ensure_safe_dir_chain(deck_root_real, AUDIT_REL_DIR, create=True)
    if audit_dir is None:
        return ""
    audit_path = audit_dir / f"{asset_id}.jsonl"
    if os.path.lexists(audit_path) and (audit_path.is_symlink() or not audit_path.is_file()):
        return ""
    line = (json.dumps(event, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    fd = os.open(str(audit_path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)
    return audit_path.relative_to(deck_root_real).as_posix()


def _reconcile_quarantine_for_pass(
    deck_root_real: Path,
    asset_id: str,
    svg_sha: str,
    verified_at_ns: int,
) -> str | None:
    q_dir = ensure_safe_dir_chain(deck_root_real, QUARANTINE_REL_DIR / asset_id, create=False)
    if q_dir is None:
        return None
    q_svg = q_dir / f"{asset_id}.svg"
    q_svg_real = verify_regular_contained(q_svg, deck_root_real)
    if q_svg_real is None:
        return None
    if sha256_bytes(q_svg_real.read_bytes()) != svg_sha:
        return None
    arch_rel = AUDIT_REL_DIR / asset_id / f"reconciled_{verified_at_ns}_{svg_sha[:12]}"
    arch_dir = ensure_safe_dir_chain(deck_root_real, arch_rel, create=True)
    if arch_dir is None:
        return None
    for fname in (f"{asset_id}.svg", f"{asset_id}_qa.png", f"{asset_id}_verdict.json"):
        src = q_dir / fname
        src_real = verify_regular_contained(src, deck_root_real)
        if src_real is None:
            continue
        atomic_write_bytes(arch_dir / fname, src_real.read_bytes())
        try:
            src_real.unlink()
        except OSError:
            pass
    try:
        if not any(q_dir.iterdir()):
            q_dir.rmdir()
    except OSError:
        pass
    return arch_dir.relative_to(deck_root_real).as_posix()


def _quarantine_artifacts(
    deck_root_real: Path,
    asset_id: str,
    svg_bytes: bytes | None,
    qa_png_bytes: bytes | None,
) -> str | None:
    q_dir = ensure_safe_dir_chain(deck_root_real, QUARANTINE_REL_DIR / asset_id, create=True)
    if q_dir is None:
        return None
    q_svg = q_dir / f"{asset_id}.svg"
    if svg_bytes is not None:
        atomic_write_bytes(q_svg, svg_bytes)
    if qa_png_bytes is not None:
        atomic_write_bytes(q_dir / f"{asset_id}_qa.png", qa_png_bytes)
    return q_svg.relative_to(deck_root_real).as_posix() if svg_bytes is not None else q_dir.relative_to(deck_root_real).as_posix()


def _record_failure_locked(
    deck_root_real: Path,
    verdicts_dir: Path,
    asset_id: str,
    target_rel: str,
    reason: str,
    *,
    svg_bytes: bytes | None = None,
    qa_png_bytes: bytes | None = None,
    svg_sha256: str = "",
    qa_png_sha256: str = "",
    staged_svg_rel: str = "",
    qa_png_rel: str = "",
    critic_model: str = CANONICAL_CRITIC_MODEL,
    manim_ok: bool = False,
    promote_to_target: bool = True,
    pre_existing_target_sha: str | None = None,
    cleanup_unverified_target: bool = False,
    failure_kind: str = FAILURE_KIND_CONTENT,
    attempt_id: str = "",
    attempt_started_ns: int | None = None,
) -> dict:
    existing_verdict, _existing_raw = _read_canonical_verdict(verdicts_dir, asset_id, deck_root_real)
    existing_pass = _is_valid_pass_verdict(existing_verdict)
    existing_pass_sha = str(existing_verdict.get("svg_sha256") or "").strip().lower() if existing_pass else ""
    existing_pass_target_live = False
    if existing_pass:
        ep_rel = str(existing_verdict.get("target_svg_path") or "").strip().replace("\\", "/").lstrip("./")
        ep_real = verify_regular_contained(deck_root_real / ep_rel, deck_root_real) if ep_rel else None
        if ep_real is not None and sha256_bytes(ep_real.read_bytes()) == existing_pass_sha:
            existing_pass_target_live = True

    target_path = deck_root_real / target_rel
    target_real = verify_regular_contained(target_path, deck_root_real)
    cur_target_sha = sha256_bytes(target_real.read_bytes()) if target_real is not None else None
    target_matches_canonical_pass = bool(cur_target_sha and existing_pass and cur_target_sha == existing_pass_sha)
    target_matches_pre_existing = bool(cur_target_sha and pre_existing_target_sha is not None and cur_target_sha == pre_existing_target_sha)

    target_retained = False
    if promote_to_target and target_real is not None:
        if target_matches_canonical_pass or target_matches_pre_existing or not cleanup_unverified_target:
            target_retained = True
        else:
            if svg_bytes is None:
                svg_bytes = target_real.read_bytes()
                svg_sha256 = cur_target_sha or sha256_bytes(svg_bytes)
            try:
                target_real.unlink()
            except OSError:
                pass

    stale_same_sha_win = bool(
        promote_to_target
        and target_matches_canonical_pass
        and svg_sha256
        and svg_sha256 == existing_pass_sha
        and attempt_started_ns is not None
        and _record_timestamp_ns(existing_verdict) >= attempt_started_ns
    )
    should_quarantine = (failure_kind != FAILURE_KIND_TRANSIENT) and not stale_same_sha_win
    quarantine_rel = _quarantine_artifacts(deck_root_real, asset_id, svg_bytes, qa_png_bytes) if should_quarantine else None

    now_ns = time.time_ns()
    verdict_rec = {
        "asset_id": asset_id,
        "attempt_id": attempt_id or secrets.token_hex(6),
        "status": "FAILED",
        "verdict": "FAIL",
        "failure_kind": failure_kind,
        "critic_model": critic_model,
        "svg_sha256": svg_sha256,
        "qa_png_sha256": qa_png_sha256,
        "staged_svg_path": staged_svg_rel,
        "qa_png_path": qa_png_rel,
        "target_svg_path": target_rel,
        "quarantine_path": quarantine_rel,
        "manim_svgmobject_ok": manim_ok,
        "reason": reason,
        "verified_at": now_ns // 1_000_000_000,
        "verified_at_ns": now_ns,
    }
    audit_rel = _append_audit_event(deck_root_real, asset_id, verdict_rec)

    preserve_canonical_verdict = (
        target_retained
        or (existing_pass_target_live and existing_pass_sha != svg_sha256)
        or (existing_pass_target_live and failure_kind == FAILURE_KIND_TRANSIENT)
    )
    if preserve_canonical_verdict:
        if should_quarantine:
            q_dir = ensure_safe_dir_chain(deck_root_real, QUARANTINE_REL_DIR / asset_id, create=True)
            if q_dir is not None:
                atomic_write_json(q_dir / f"{asset_id}_verdict.json", verdict_rec)
                verdict_rel = (QUARANTINE_REL_DIR / asset_id / f"{asset_id}_verdict.json").as_posix()
            else:
                verdict_rel = audit_rel
        else:
            verdict_rel = audit_rel
    else:
        atomic_write_json(verdicts_dir / f"{asset_id}.json", verdict_rec)
        verdict_rel = (VERDICTS_REL_DIR / f"{asset_id}.json").as_posix()
        if should_quarantine:
            q_dir = ensure_safe_dir_chain(deck_root_real, QUARANTINE_REL_DIR / asset_id, create=True)
            if q_dir is not None:
                atomic_write_json(q_dir / f"{asset_id}_verdict.json", verdict_rec)

    return {
        "asset_id": asset_id,
        "attempt_id": verdict_rec["attempt_id"],
        "svg_path": "",
        "quarantine_path": quarantine_rel or "",
        "verdict_path": verdict_rel,
        "audit_path": audit_rel,
        "failure_kind": failure_kind,
        "manim_svgmobject_ok": manim_ok,
        "critic_model": critic_model,
        "critic_verdict": "FAIL",
        "svg_sha256": svg_sha256,
        "qa_png_sha256": qa_png_sha256,
        "status": "FAILED",
        "error": reason,
    }


def _fail_and_quarantine(
    deck_root_real: Path,
    verdicts_dir: Path,
    asset_id: str,
    target_rel: str,
    reason: str,
    *,
    svg_bytes: bytes | None = None,
    qa_png_bytes: bytes | None = None,
    svg_sha256: str = "",
    qa_png_sha256: str = "",
    staged_svg_rel: str = "",
    qa_png_rel: str = "",
    critic_model: str = CANONICAL_CRITIC_MODEL,
    manim_ok: bool = False,
    promote_to_target: bool = True,
    pre_existing_target_sha: str | None = None,
    cleanup_unverified_target: bool = False,
    failure_kind: str = FAILURE_KIND_CONTENT,
    attempt_id: str = "",
    attempt_started_ns: int | None = None,
) -> dict:
    with _asset_lock(verdicts_dir, asset_id):
        return _record_failure_locked(
            deck_root_real,
            verdicts_dir,
            asset_id,
            target_rel,
            reason,
            svg_bytes=svg_bytes,
            qa_png_bytes=qa_png_bytes,
            svg_sha256=svg_sha256,
            qa_png_sha256=qa_png_sha256,
            staged_svg_rel=staged_svg_rel,
            qa_png_rel=qa_png_rel,
            critic_model=critic_model,
            manim_ok=manim_ok,
            promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=failure_kind,
            attempt_id=attempt_id,
            attempt_started_ns=attempt_started_ns,
        )


def gate_and_promote_vector(
    deck_repo: Path,
    asset_id: str,
    *,
    critic_model=None,
    staged_svg_override: Path | None = None,
    verify_svg_runner=None,
    qa_render_runner=None,
    critic_runner=None,
    critic_cmd=None,
    promote_to_target: bool = True,
    pre_existing_target_sha: str | None = None,
    cleanup_unverified_target: bool = False,
) -> dict:
    canonical_model, model_err = normalize_critic_model(critic_model, allow_none=True)
    if model_err or canonical_model is None:
        return {
            "asset_id": str(asset_id),
            "svg_path": "",
            "manim_svgmobject_ok": False,
            "critic_model": "",
            "critic_verdict": "FAIL",
            "status": "FAILED",
            "error": model_err or "invalid critic_model",
        }
    if not is_valid_asset_id(asset_id):
        return {
            "asset_id": str(asset_id),
            "svg_path": "",
            "manim_svgmobject_ok": False,
            "critic_model": canonical_model,
            "critic_verdict": "FAIL",
            "status": "FAILED",
            "error": f"invalid asset_id {asset_id!r}",
        }
    attempt_id = secrets.token_hex(6)
    attempt_started_ns = time.time_ns()
    deck_root_real = deck_repo.resolve()
    verdicts_dir = ensure_safe_dir_chain(deck_root_real, VERDICTS_REL_DIR, create=True)
    if verdicts_dir is None:
        return {
            "asset_id": asset_id,
            "svg_path": "",
            "manim_svgmobject_ok": False,
            "critic_model": canonical_model,
            "critic_verdict": "FAIL",
            "status": "FAILED",
            "error": "unsafe or symlinked .work/qa/vector_verdicts directory",
        }
    target_rel = (TARGET_VECTORS_REL_DIR / f"{asset_id}.svg").as_posix()
    staging_dir = ensure_safe_dir_chain(deck_root_real, STAGING_REL_DIR / asset_id, create=True)
    if staging_dir is None:
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            "unsafe or symlinked .work/staging/vectors directory",
            critic_model=canonical_model, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=FAILURE_KIND_INTEGRITY,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )

    staged_svg = staged_svg_override if staged_svg_override is not None else (staging_dir / f"{asset_id}.svg")
    staged_svg_real = verify_regular_contained(staged_svg, deck_root_real)
    if staged_svg_real is not None and not promote_to_target and staged_svg_override is not None:
        target_rel = staged_svg_real.relative_to(deck_root_real).as_posix()
    if staged_svg_real is None:
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            f"missing or unsafe staged SVG at '{staged_svg}'",
            critic_model=canonical_model, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=FAILURE_KIND_CONTENT,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )
    staged_svg_rel = staged_svg_real.relative_to(deck_root_real).as_posix()
    svg_bytes = staged_svg_real.read_bytes()
    svg_sha = sha256_bytes(svg_bytes)

    manim_ok, _verify_res, verify_err = run_verify_svg(staged_svg_real, verify_svg_runner=verify_svg_runner)
    if not manim_ok:
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            f"orchestrator verify-svg failed: {verify_err}",
            svg_bytes=svg_bytes, svg_sha256=svg_sha, staged_svg_rel=staged_svg_rel,
            critic_model=canonical_model, manim_ok=False, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=FAILURE_KIND_CONTENT,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )

    qa_png_path = staging_dir / f"{asset_id}.{attempt_id}_qa.png"
    render_ok, render_err = run_qa_render(staged_svg_real, qa_png_path, qa_render_runner=qa_render_runner)
    qa_png_real = verify_regular_contained(qa_png_path, deck_root_real) if render_ok else None
    if not render_ok or qa_png_real is None:
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            f"orchestrator qa-svg-render failed: {render_err}",
            svg_bytes=svg_bytes, svg_sha256=svg_sha, staged_svg_rel=staged_svg_rel,
            critic_model=canonical_model, manim_ok=True, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=FAILURE_KIND_CONTENT,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )
    qa_png_rel = qa_png_real.relative_to(deck_root_real).as_posix()
    qa_png_bytes = qa_png_real.read_bytes()
    qa_png_sha = sha256_bytes(qa_png_bytes)

    if sha256_bytes(staged_svg_real.read_bytes()) != svg_sha:
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            "staged SVG mutated between verify-svg and QA render",
            svg_bytes=svg_bytes, qa_png_bytes=qa_png_bytes, svg_sha256=svg_sha,
            qa_png_sha256=qa_png_sha, staged_svg_rel=staged_svg_rel, qa_png_rel=qa_png_rel,
            critic_model=canonical_model, manim_ok=True, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=FAILURE_KIND_INTEGRITY,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )

    cast_sheet = deck_root_real / "grounding/cast_sheet.png"
    cast_sheet_rel = "grounding/cast_sheet.png" if verify_regular_contained(cast_sheet, deck_root_real) is not None else None
    critic_out, critic_err, critic_failure_kind = _invoke_vision_critic_classified(
        deck_root_real,
        asset_id,
        staged_svg_real,
        qa_png_real,
        svg_sha,
        qa_png_sha,
        canonical_model,
        critic_runner=critic_runner,
        critic_cmd=critic_cmd,
        cast_sheet_rel=cast_sheet_rel,
    )
    if critic_err or critic_out is None:
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            f"vision critic failed: {critic_err}",
            svg_bytes=svg_bytes, qa_png_bytes=qa_png_bytes, svg_sha256=svg_sha,
            qa_png_sha256=qa_png_sha, staged_svg_rel=staged_svg_rel, qa_png_rel=qa_png_rel,
            critic_model=canonical_model, manim_ok=True, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=critic_failure_kind or FAILURE_KIND_TRANSIENT,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )
    if critic_out["verdict"] != "PASS":
        return _fail_and_quarantine(
            deck_root_real, verdicts_dir, asset_id, target_rel,
            f"vision critic rejected asset: {critic_out['summary']}",
            svg_bytes=svg_bytes, qa_png_bytes=qa_png_bytes, svg_sha256=svg_sha,
            qa_png_sha256=qa_png_sha, staged_svg_rel=staged_svg_rel, qa_png_rel=qa_png_rel,
            critic_model=canonical_model, manim_ok=True, promote_to_target=promote_to_target,
            pre_existing_target_sha=pre_existing_target_sha,
            cleanup_unverified_target=cleanup_unverified_target,
            failure_kind=FAILURE_KIND_CONTENT,
            attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
        )

    with _asset_lock(verdicts_dir, asset_id):
        recheck_svg = verify_regular_contained(staged_svg_real, deck_root_real)
        recheck_png = verify_regular_contained(qa_png_real, deck_root_real)
        if (
            recheck_svg is None
            or recheck_png is None
            or sha256_bytes(recheck_svg.read_bytes()) != svg_sha
            or sha256_bytes(recheck_png.read_bytes()) != qa_png_sha
        ):
            return _record_failure_locked(
                deck_root_real, verdicts_dir, asset_id, target_rel,
                "staged SVG or QA PNG tampered after vision critic approval",
                svg_bytes=svg_bytes, qa_png_bytes=qa_png_bytes, svg_sha256=svg_sha,
                qa_png_sha256=qa_png_sha, staged_svg_rel=staged_svg_rel, qa_png_rel=qa_png_rel,
                critic_model=canonical_model, manim_ok=True, promote_to_target=promote_to_target,
                pre_existing_target_sha=pre_existing_target_sha,
                cleanup_unverified_target=cleanup_unverified_target,
                failure_kind=FAILURE_KIND_INTEGRITY,
                attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
            )

        target_path = None
        if promote_to_target:
            target_dir = ensure_safe_dir_chain(deck_root_real, TARGET_VECTORS_REL_DIR, create=True)
            if target_dir is None:
                return _record_failure_locked(
                    deck_root_real, verdicts_dir, asset_id, target_rel,
                    "unsafe or symlinked deck/assets/vectors directory",
                    svg_bytes=svg_bytes, qa_png_bytes=qa_png_bytes, svg_sha256=svg_sha,
                    qa_png_sha256=qa_png_sha, staged_svg_rel=staged_svg_rel, qa_png_rel=qa_png_rel,
                    critic_model=canonical_model, manim_ok=True, promote_to_target=False,
                    failure_kind=FAILURE_KIND_INTEGRITY,
                    attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
                )
            target_path = target_dir / f"{asset_id}.svg"
            if target_path.is_symlink():
                return _record_failure_locked(
                    deck_root_real, verdicts_dir, asset_id, target_rel,
                    f"refusing to promote over symlink '{target_rel}'",
                    svg_bytes=svg_bytes, qa_png_bytes=qa_png_bytes, svg_sha256=svg_sha,
                    qa_png_sha256=qa_png_sha, staged_svg_rel=staged_svg_rel, qa_png_rel=qa_png_rel,
                    critic_model=canonical_model, manim_ok=True, promote_to_target=False,
                    failure_kind=FAILURE_KIND_INTEGRITY,
                    attempt_id=attempt_id, attempt_started_ns=attempt_started_ns,
                )

        verdict_path = verdicts_dir / f"{asset_id}.json"
        _prev_rec, prev_verdict_bytes = _read_canonical_verdict(verdicts_dir, asset_id, deck_root_real)
        now_ns = time.time_ns()
        verdict_rec = {
            "asset_id": asset_id,
            "attempt_id": attempt_id,
            "status": "VERIFIED",
            "verdict": "PASS",
            "critic_model": canonical_model,
            "svg_sha256": svg_sha,
            "qa_png_sha256": qa_png_sha,
            "staged_svg_path": staged_svg_rel,
            "qa_png_path": qa_png_rel,
            "target_svg_path": target_rel,
            "manim_svgmobject_ok": True,
            "summary": critic_out["summary"],
            "verified_at": now_ns // 1_000_000_000,
            "verified_at_ns": now_ns,
        }
        atomic_write_json(verdict_path, verdict_rec)

        if promote_to_target and target_path is not None:
            try:
                atomic_write_bytes(target_path, svg_bytes)
            except BaseException:
                try:
                    if prev_verdict_bytes is not None:
                        atomic_write_bytes(verdict_path, prev_verdict_bytes)
                    else:
                        verdict_path.unlink()
                except OSError:
                    pass
                raise

        reconciled_path = _reconcile_quarantine_for_pass(deck_root_real, asset_id, svg_sha, now_ns)
        audit_event = dict(verdict_rec)
        if reconciled_path:
            audit_event["reconciled_quarantine_path"] = reconciled_path
        audit_rel = _append_audit_event(deck_root_real, asset_id, audit_event)

    return {
        "asset_id": asset_id,
        "attempt_id": attempt_id,
        "svg_path": target_rel,
        "verdict_path": (VERDICTS_REL_DIR / f"{asset_id}.json").as_posix(),
        "audit_path": audit_rel,
        "manim_svgmobject_ok": True,
        "critic_model": canonical_model,
        "critic_verdict": "PASS",
        "svg_sha256": svg_sha,
        "qa_png_sha256": qa_png_sha,
        "summary": critic_out["summary"],
        "status": "VERIFIED",
    }


def load_vector_qa_state(deck_root: Path) -> tuple[bool, dict[str, dict], dict[str, dict], dict[str, dict], list[str]]:
    deck_root_real = deck_root.resolve()
    verdicts_by_id: dict[str, dict] = {}
    verdicts_by_path: dict[str, dict] = {}
    rejected_by_sha: dict[str, dict] = {}
    errors: list[str] = []

    quarantine_by_sha: dict[str, tuple[int, dict]] = {}
    q_dir = deck_root_real / QUARANTINE_REL_DIR
    if os.path.lexists(q_dir) and not q_dir.is_symlink() and q_dir.is_dir():
        for cur_root, _, files in os.walk(q_dir, followlinks=False):
            cur_p = Path(cur_root)
            for fname in sorted(files):
                fp = cur_p / fname
                if fp.suffix.lower() != ".svg" or fp.is_symlink() or not fp.is_file():
                    continue
                q_real = verify_regular_contained(fp, deck_root_real)
                if q_real is None:
                    continue
                q_sha = sha256_bytes(q_real.read_bytes())
                comp_rec = None
                comp_p = verify_regular_contained(q_real.parent / f"{q_real.stem}_verdict.json", deck_root_real)
                if comp_p is not None:
                    try:
                        cand = json.loads(comp_p.read_text(encoding="utf-8"))
                        if isinstance(cand, dict) and str(cand.get("svg_sha256") or "").strip().lower() == q_sha:
                            comp_rec = cand
                    except (OSError, ValueError):
                        comp_rec = None
                if comp_rec is not None and comp_rec.get("failure_kind") == FAILURE_KIND_TRANSIENT:
                    continue
                q_ts_ns = _record_timestamp_ns(comp_rec, q_real)
                q_rec = {
                    "asset_id": str((comp_rec or {}).get("asset_id") or q_real.stem),
                    "verdict": "QUARANTINED",
                    "status": "FAILED",
                    "failure_kind": str((comp_rec or {}).get("failure_kind") or FAILURE_KIND_CONTENT),
                    "verified_at_ns": q_ts_ns,
                }
                prev_q = quarantine_by_sha.get(q_sha)
                if prev_q is None or q_ts_ns >= prev_q[0]:
                    quarantine_by_sha[q_sha] = (q_ts_ns, q_rec)

    verdicts_dir = deck_root_real / VERDICTS_REL_DIR
    if not os.path.lexists(verdicts_dir):
        for q_sha, (_q_ts, q_rec) in quarantine_by_sha.items():
            rejected_by_sha[q_sha] = q_rec
        return False, verdicts_by_id, verdicts_by_path, rejected_by_sha, errors

    cur = deck_root_real
    for part in VERDICTS_REL_DIR.parts:
        cur = cur / part
        if cur.is_symlink():
            errors.append(f"vector QA verdicts path '{cur.relative_to(deck_root_real)}' must not be a symlink")
            for q_sha, (_q_ts, q_rec) in quarantine_by_sha.items():
                rejected_by_sha[q_sha] = q_rec
            return True, verdicts_by_id, verdicts_by_path, rejected_by_sha, errors
    verdicts_real = verdicts_dir.resolve()
    if not verdicts_real.is_relative_to(deck_root_real) or not verdicts_real.is_dir():
        errors.append("vector QA verdicts path '.work/qa/vector_verdicts' is not a valid directory")
        for q_sha, (_q_ts, q_rec) in quarantine_by_sha.items():
            rejected_by_sha[q_sha] = q_rec
        return True, verdicts_by_id, verdicts_by_path, rejected_by_sha, errors

    passed_ts_by_sha: dict[str, int] = {}
    rejected_verdicts_by_sha: dict[str, tuple[int, dict]] = {}

    for entry in sorted(verdicts_real.iterdir(), key=lambda p: p.name):
        if entry.name.startswith(".") and entry.name.endswith(".lock"):
            continue
        if entry.is_symlink() or not entry.is_file() or entry.suffix.lower() != ".json":
            errors.append(f"invalid entry '{entry.name}' in .work/qa/vector_verdicts")
            continue
        try:
            rec = json.loads(entry.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            errors.append(f"unreadable vector QA verdict '{entry.name}': {exc}")
            continue
        if not isinstance(rec, dict):
            errors.append(f"vector QA verdict '{entry.name}' must be a JSON object")
            continue
        aid = str(rec.get("asset_id") or "").strip()
        tpath = str(rec.get("target_svg_path") or "").strip().replace("\\", "/").lstrip("./")
        sha = str(rec.get("svg_sha256") or "").strip().lower()
        v_ts_ns = _record_timestamp_ns(rec, entry)
        is_pass = _is_valid_pass_verdict(rec)
        if is_pass:
            passed_ts_by_sha[sha] = max(passed_ts_by_sha.get(sha, 0), v_ts_ns)
        elif SHA256_RE.fullmatch(sha) and rec.get("failure_kind") != FAILURE_KIND_TRANSIENT:
            prev_r = rejected_verdicts_by_sha.get(sha)
            if prev_r is None or v_ts_ns >= prev_r[0]:
                rejected_verdicts_by_sha[sha] = (v_ts_ns, rec)
        if aid:
            if aid in verdicts_by_id and verdicts_by_id[aid].get("svg_sha256") != rec.get("svg_sha256"):
                errors.append(f"conflicting vector QA verdicts for asset '{aid}'")
            verdicts_by_id[aid] = rec
        if tpath:
            if tpath in verdicts_by_path and verdicts_by_path[tpath].get("svg_sha256") != rec.get("svg_sha256"):
                errors.append(f"conflicting vector QA verdicts for '{tpath}'")
            verdicts_by_path[tpath] = rec

    for q_sha, (q_ts_ns, q_rec) in quarantine_by_sha.items():
        pass_ts = passed_ts_by_sha.get(q_sha)
        rej_entry = rejected_verdicts_by_sha.get(q_sha)
        rej_ts = rej_entry[0] if rej_entry is not None else -1
        if pass_ts is not None and pass_ts >= q_ts_ns and pass_ts > rej_ts:
            continue
        rejected_by_sha[q_sha] = q_rec

    for r_sha, (r_ts_ns, r_rec) in rejected_verdicts_by_sha.items():
        pass_ts = passed_ts_by_sha.get(r_sha)
        if pass_ts is not None and pass_ts > r_ts_ns:
            continue
        rejected_by_sha[r_sha] = r_rec

    return True, verdicts_by_id, verdicts_by_path, rejected_by_sha, errors


def verdict_applies_to_sha(verdict_rec: dict, actual_sha: str) -> bool:
    if verdict_rec.get("status") == "VERIFIED" and verdict_rec.get("verdict") == "PASS":
        return True
    v_sha = str(verdict_rec.get("svg_sha256") or "").strip().lower()
    if not SHA256_RE.fullmatch(v_sha):
        return True
    return v_sha == actual_sha


def check_verdict_is_pass(verdict_rec: dict, actual_sha: str) -> str | None:
    v_sha = str(verdict_rec.get("svg_sha256") or "").strip().lower()
    if (
        verdict_rec.get("status") != "VERIFIED"
        or verdict_rec.get("verdict") != "PASS"
        or not _verdict_model_valid(verdict_rec.get("critic_model"))
    ):
        return (
            f"vector QA rejected/unverified (verdict={verdict_rec.get('verdict')!r}, "
            f"status={verdict_rec.get('status')!r}, critic_model={verdict_rec.get('critic_model')!r})"
        )
    if not SHA256_RE.fullmatch(v_sha) or v_sha != actual_sha:
        return f"vector QA sha256 mismatch (verdict {v_sha[:12]}... != actual {actual_sha[:12]}...)"
    return None


def backfill_cached_vectors(
    deck_root: Path,
    *,
    manifest_path: Path | None = None,
    asset_ids: list[str] | None = None,
    critic_model=None,
    update_manifest: bool = False,
    verify_svg_runner=None,
    qa_render_runner=None,
    critic_runner=None,
    critic_cmd=None,
) -> dict:
    canonical_model, model_err = normalize_critic_model(critic_model, allow_none=True)
    if model_err or canonical_model is None:
        return {"ok": False, "error": model_err or "invalid critic_model", "backfilled": [], "failed": []}
    deck_root_real = deck_root.resolve()
    targets: list[tuple[str, Path]] = []
    manifest_data = None
    m_path = manifest_path or (deck_root_real / "assets/manifest.json")
    if m_path.is_file():
        manifest_data = json.loads(m_path.read_text(encoding="utf-8"))
        for aid, rec in (manifest_data.get("assets") or {}).items():
            if not isinstance(rec, dict):
                continue
            raw_rel = str(rec.get("path") or "").strip()
            if not raw_rel.lower().endswith(".svg"):
                continue
            if asset_ids and aid not in asset_ids:
                continue
            p = verify_regular_contained(deck_root_real / raw_rel, deck_root_real)
            if p is not None:
                targets.append((aid, p))
    else:
        vec_dir = deck_root_real / TARGET_VECTORS_REL_DIR
        if vec_dir.is_dir():
            for fp in sorted(vec_dir.glob("*.svg")):
                aid = fp.stem
                if asset_ids and aid not in asset_ids:
                    continue
                p = verify_regular_contained(fp, deck_root_real)
                if p is not None:
                    targets.append((aid, p))

    backfilled: list[dict] = []
    failed: list[dict] = []
    for aid, svg_p in targets:
        res = gate_and_promote_vector(
            deck_root_real,
            aid,
            critic_model=canonical_model,
            staged_svg_override=svg_p,
            verify_svg_runner=verify_svg_runner,
            qa_render_runner=qa_render_runner,
            critic_runner=critic_runner,
            critic_cmd=critic_cmd,
            promote_to_target=False,
        )
        if res.get("status") == "VERIFIED":
            backfilled.append(res)
            if update_manifest and isinstance(manifest_data, dict):
                rec = (manifest_data.get("assets") or {}).get(aid)
                if isinstance(rec, dict):
                    rec["critic_model"] = canonical_model
                    rec["critic_verdict"] = "PASS"
                    rec["status"] = "VERIFIED"
                    rec["require_vision_verdict"] = True
        else:
            failed.append(res)

    if update_manifest and isinstance(manifest_data, dict) and backfilled and not failed:
        atomic_write_json(m_path, manifest_data)

    return {
        "ok": bool(targets) and not failed,
        "critic_model": canonical_model,
        "backfilled": backfilled,
        "failed": failed,
    }


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    bf = sub.add_parser("backfill")
    bf.add_argument("--deck-root", type=Path, required=True)
    bf.add_argument("--manifest", type=Path, default=None)
    bf.add_argument("--asset-id", action="append", default=None)
    bf.add_argument("--critic-model", default=None)
    bf.add_argument("--critic-cmd", default=None)
    bf.add_argument("--update-manifest", action="store_true")
    a = ap.parse_args()
    if a.cmd == "backfill":
        out = backfill_cached_vectors(
            a.deck_root,
            manifest_path=a.manifest,
            asset_ids=a.asset_id,
            critic_model=a.critic_model,
            update_manifest=a.update_manifest,
            critic_cmd=a.critic_cmd,
        )
        print(json.dumps(out, indent=2, allow_nan=False))
        sys.exit(0 if out["ok"] else 1)


if __name__ == "__main__":
    main()
