#!/usr/bin/env python3
"""Assemble deck/index.html from tokens, spec, notes, per-slide HTML/CSS figures and Manim clips.

    python3 deck/build.py                   -> deck/index.html (+ deck/assets/ copied from assets/)
    python3 deck/build.py --strict          -> exit 1 on any warning
    python3 deck/build.py --export          -> also build/export-test/deck.html + deck.pdf
    python3 deck/build.py --final --strict  -> also build/deck.pdf via deck/export_pdf.js
    python3 deck/build.py --export --final --strict -> also build/deck.html + build/deck.pdf
"""
import argparse
import base64
import hashlib
import html
import ipaddress
import json
import math
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

import yaml

DECK = Path(__file__).resolve().parent
ROOT = DECK.parent
sys.path.insert(0, str(ROOT / "tools"))

WARNINGS = []


def warn(msg):
    WARNINGS.append(msg)
    print(f"warning: {msg}", file=sys.stderr)


# ---------------------------------------------------------------- font metrics (stdlib TTF reader)

class Font:
    def __init__(self, path):
        d = Path(path).read_bytes()
        n = struct.unpack(">H", d[4:6])[0]
        t = {}
        for i in range(n):
            tag, _, off, ln = struct.unpack(">4sIII", d[12 + 16 * i:28 + 16 * i])
            t[tag.decode("latin1")] = (off, ln)
        self.upm = struct.unpack(">H", d[t["head"][0] + 18:t["head"][0] + 20])[0]
        nh = struct.unpack(">H", d[t["hhea"][0] + 34:t["hhea"][0] + 36])[0]
        o = t["hmtx"][0]
        self.adv = [struct.unpack(">H", d[o + 4 * i:o + 4 * i + 2])[0] for i in range(nh)]
        self.cmap = self._cmap(d, t["cmap"][0])

    @staticmethod
    def _cmap(d, base):
        n = struct.unpack(">H", d[base + 2:base + 4])[0]
        subs = {}
        for i in range(n):
            pid, eid, off = struct.unpack(">HHI", d[base + 4 + 8 * i:base + 12 + 8 * i])
            subs[(pid, eid)] = base + off
        m = {}
        for key in [(3, 10), (0, 4), (3, 1), (0, 3)]:
            if key not in subs:
                continue
            o = subs[key]
            fmt = struct.unpack(">H", d[o:o + 2])[0]
            if fmt == 12:
                ng = struct.unpack(">I", d[o + 12:o + 16])[0]
                for g in range(ng):
                    s, e, gid = struct.unpack(">III", d[o + 16 + 12 * g:o + 28 + 12 * g])
                    for c in range(s, min(e, 0x2FFFF) + 1):
                        m[c] = gid + c - s
                return m
            if fmt == 4:
                seg = struct.unpack(">H", d[o + 6:o + 8])[0] // 2
                ends = struct.unpack(f">{seg}H", d[o + 14:o + 14 + 2 * seg])
                p = o + 16 + 2 * seg
                starts = struct.unpack(f">{seg}H", d[p:p + 2 * seg])
                deltas = struct.unpack(f">{seg}h", d[p + 2 * seg:p + 4 * seg])
                ro_base = p + 4 * seg
                ros = struct.unpack(f">{seg}H", d[ro_base:ro_base + 2 * seg])
                for i in range(seg):
                    for c in range(starts[i], ends[i] + 1):
                        if c == 0xFFFF:
                            continue
                        if ros[i] == 0:
                            gid = (c + deltas[i]) & 0xFFFF
                        else:
                            a = ro_base + 2 * i + ros[i] + 2 * (c - starts[i])
                            gid = struct.unpack(">H", d[a:a + 2])[0]
                            gid = (gid + deltas[i]) & 0xFFFF if gid else 0
                        m[c] = gid
                return m
        return m

    def has(self, ch):
        return self.cmap.get(ord(ch), 0) != 0

    def width(self, text, size, tracking=0.0):
        a = self.adv
        w = 0
        for ch in text:
            g = self.cmap.get(ord(ch), 0)
            w += a[g] if g < len(a) else a[-1]
        return w / self.upm * size + tracking * size * len(text)


class FallbackFont:
    def __init__(self, avg_advance: float = 0.54):
        self.avg_advance = avg_advance

    def has(self, _ch):
        return True

    def width(self, text, size, tracking=0.0):
        return len(text) * size * self.avg_advance + tracking * size * len(text)


URL_BREAK = re.compile(r"(?<=[/\-_?=&])|(?=\.)")


def wrap_lines(text, font, size, first_w, rest_w):
    space = font.width(" ", size)
    lines, cur, avail = 1, 0.0, first_w
    for word in text.split():
        pieces = [p for p in URL_BREAK.split(word) if p] if word.startswith("http") else [word]
        for k, piece in enumerate(pieces):
            w = font.width(piece, size)
            need = w if cur == 0 else cur + (space if k == 0 else 0) + w
            if need <= avail:
                cur = need
                continue
            if cur > 0:
                lines += 1
                avail, cur = rest_w, 0.0
            while w > avail:
                lines += 1
                w -= avail
                avail = rest_w
            cur = w
    return lines


def esc(s):
    return html.escape(str(s), quote=True)


def emph(s):
    return re.sub(r"\*([^*]+)\*", r"<em>\1</em>", esc(s))


def plain(s):
    return re.sub(r"\*([^*]+)\*", r"\1", str(s))


def display_fix(markup, font):
    out = []
    for part in re.split(r"(<[^>]+>|&[a-z#0-9]+;)", markup):
        if not part:
            continue
        if part.startswith("<"):
            out.append(part)
            continue
        if part.startswith("&") and part.endswith(";"):
            ch = html.unescape(part)
            out.append(part if font.has(ch) else f'<span class="glyph">{part}</span>')
            continue
        out.append(re.sub(r"([^\s]+)", lambda m: "".join(
            c if font.has(c) else f'<span class="glyph">{esc(c)}</span>' for c in m.group(1)), part))
    return "".join(out)


def words(s):
    return len(re.findall(r"[A-Za-z0-9$%][\w'’.,$%-]*", plain(s)))


class _StrictSafeLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        return _construct_strict_mapping(self, node, deep=deep)


def _construct_strict_mapping(loader, node, deep=False):
    if not isinstance(node, yaml.MappingNode):
        raise yaml.constructor.ConstructorError(
            None, None, f"expected a mapping node, but found {node.id}", node.start_mark
        )
    visiting = getattr(loader, "_strict_visiting", None)
    if visiting is None:
        visiting = set()
        loader._strict_visiting = visiting
    if id(node) in visiting:
        raise yaml.constructor.ConstructorError(
            "while constructing a mapping", node.start_mark, "found recursive merge node", node.start_mark
        )
    visiting.add(id(node))
    try:
        explicit = {}
        merged_sources = []
        saw_nan = False
        for key_node, value_node in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                if merged_sources:
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping", node.start_mark, "found duplicate merge key '<<'", key_node.start_mark
                    )
                merged_sources.append((key_node, value_node))
                continue
            key = loader.construct_object(key_node, deep=True)
            if isinstance(key, float) and math.isnan(key):
                if saw_nan:
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping", node.start_mark, "found duplicate NaN key", key_node.start_mark
                    )
                saw_nan = True
            try:
                present = key in explicit
            except TypeError as exc:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping", node.start_mark, f"found unhashable key ({exc})", key_node.start_mark
                ) from exc
            if present:
                existing_key = next(k for k in explicit if k == key)
                if type(existing_key) is not type(key):
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping",
                        node.start_mark,
                        f"found colliding key {key!r} ({type(key).__name__}) conflicting with {existing_key!r} ({type(existing_key).__name__})",
                        key_node.start_mark,
                    )
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping", node.start_mark, f"found duplicate key {key!r}", key_node.start_mark
                )
            explicit[key] = loader.construct_object(value_node, deep=deep)

        mapping = {}
        mapping_has_nan = False

        def _merge_submapping(sub, subnode):
            nonlocal mapping_has_nan
            for mk, mv in sub.items():
                if isinstance(mk, float) and math.isnan(mk):
                    if mapping_has_nan:
                        continue
                    mapping_has_nan = True
                    mapping[mk] = mv
                    continue
                if mk in mapping:
                    existing_key = next(ek for ek in mapping if ek == mk)
                    if type(existing_key) is not type(mk):
                        raise yaml.constructor.ConstructorError(
                            "while constructing a mapping",
                            node.start_mark,
                            f"found colliding merged key {mk!r} ({type(mk).__name__}) conflicting with {existing_key!r} ({type(existing_key).__name__})",
                            subnode.start_mark,
                        )
                    continue
                mapping[mk] = mv

        for _kn, vn in merged_sources:
            if isinstance(vn, yaml.MappingNode):
                _merge_submapping(_construct_strict_mapping(loader, vn, deep=deep), vn)
            elif isinstance(vn, yaml.SequenceNode):
                for subnode in vn.value:
                    if not isinstance(subnode, yaml.MappingNode):
                        raise yaml.constructor.ConstructorError(
                            "while constructing a mapping", node.start_mark, "expected a mapping for merging", subnode.start_mark
                        )
                    _merge_submapping(_construct_strict_mapping(loader, subnode, deep=deep), subnode)
            else:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping", node.start_mark, "expected a mapping or list of mappings for merging", vn.start_mark
                )

        for k, v in explicit.items():
            if isinstance(k, float) and math.isnan(k):
                if mapping_has_nan:
                    for mk in [ek for ek in mapping if isinstance(ek, float) and math.isnan(ek)]:
                        del mapping[mk]
                mapping_has_nan = True
                mapping[k] = v
                continue
            if k in mapping:
                existing_key = next(mk for mk in mapping if mk == k)
                if type(existing_key) is not type(k):
                    raise yaml.constructor.ConstructorError(
                        "while constructing a mapping",
                        node.start_mark,
                        f"found colliding key {k!r} ({type(k).__name__}) conflicting with {existing_key!r} ({type(existing_key).__name__})",
                        node.start_mark,
                    )
            mapping[k] = v
        return mapping
    finally:
        visiting.discard(id(node))


_StrictSafeLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_strict_mapping)


def load_yaml_strict(text):
    return yaml.load(text, Loader=_StrictSafeLoader)


def _parse_steps(raw_steps) -> int | None:
    if isinstance(raw_steps, (bool, float)):
        return None
    if isinstance(raw_steps, int):
        return raw_steps if 1 <= raw_steps <= 999_999_999 else None
    if isinstance(raw_steps, str):
        s = raw_steps.strip()
        if len(s) <= 9 and re.fullmatch(r"[1-9][0-9]*", s):
            return int(s)
    return None


def load_yaml(path, required=True):
    if not path.exists():
        if required:
            sys.exit(f"missing {path}")
        return None
    try:
        data = load_yaml_strict(path.read_text())
    except yaml.YAMLError as exc:
        sys.exit(f"{path.name}: YAML error: {exc}")
    return {} if data is None else data


def tokens_css(tok):
    fams = {
        "display": f'"{tok["font"]["display"]}", Georgia, serif',
        "text": f'"{tok["font"]["text"]}", system-ui, sans-serif',
        "mono": f'"{tok["font"]["mono"]}", ui-monospace, monospace',
        "hand": f'"{tok["font"]["hand"]}", cursive',
    }
    groups = {"color": ("c", ""), "size": ("fs", "px"), "leading": ("lh", ""), "space": ("sp", "px"),
              "stroke": ("sw", "px"), "radius": ("r", "px"), "stage": ("stage", "px")}
    lines = []
    for g, vals in tok.items():
        if g.startswith("_") or not isinstance(vals, dict):
            continue
        for k, v in vals.items():
            if str(k).startswith("_"):
                continue
            name = str(k).replace("_", "-")
            if g == "font":
                lines.append(f"--font-{name}: {fams.get(k, v)};")
            elif g == "motion":
                if isinstance(v, (int, float)):
                    lines.append(f"--t-{name}: {v}ms;")
                else:
                    lines.append(f"--{name}: {v};")
            elif g in groups:
                pre, unit = groups[g]
                unit = unit if isinstance(v, (int, float)) else ""
                lines.append(f"--{pre}-{name}: {v}{unit};")
            else:
                lines.append(f"--{g}-{name}: {v};")
    return ":root {\n  " + "\n  ".join(lines) + "\n}\n"


def _has_nul_byte(raw_val) -> bool:
    s = str(raw_val or "")
    return "\x00" in s or "\x00" in urllib.parse.unquote(s)


def _normalize_url_relpath(rel: str, base_url_parts: tuple[str, ...] = ()) -> tuple[str, ...] | None:
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    s = rel.replace("\\", "/")
    if s.startswith("/") or s.endswith("/"):
        return None
    raw_parts = s.split("/")
    out_parts = list(base_url_parts)
    last_idx = len(raw_parts) - 1
    for idx, part in enumerate(raw_parts):
        low = part.lower()
        if low in (".", "%2e"):
            if idx == last_idx:
                return None
            continue
        if low in ("..", ".%2e", "%2e.", "%2e%2e"):
            if not out_parts or idx == last_idx:
                return None
            out_parts.pop()
            continue
        out_parts.append(part)
    return tuple(out_parts) if out_parts else None


def _resolve_deck_file(deck_dir: Path, *parts: str) -> Path | None:
    if not parts:
        return None
    for part in parts:
        if not isinstance(part, str) or not part or "\x00" in part or "/" in part or "\\" in part or part in (".", ".."):
            return None
    try:
        deck_root = deck_dir.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    raw_fs = os.path.join(str(deck_root), *parts)
    try:
        st = os.stat(raw_fs)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    try:
        resolved = Path(raw_fs).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if not resolved.is_relative_to(deck_root):
        return None
    return resolved


def _resolve_deck_asset_with_url(
    deck_dir: Path,
    rel: str,
    base_url_parts: tuple[str, ...] = (),
) -> tuple[Path, tuple[str, ...]] | None:
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    logical_parts = _normalize_url_relpath(rel, base_url_parts)
    if logical_parts is None:
        return None
    unquoted = urllib.parse.unquote("/".join(logical_parts))
    if not unquoted or "\x00" in unquoted or unquoted.startswith("/") or unquoted.endswith(("/", "/.", "/..")):
        return None
    try:
        deck_root = deck_dir.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    raw_fs = os.path.join(str(deck_root), unquoted)
    try:
        st = os.stat(raw_fs)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    try:
        resolved = Path(raw_fs).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if not resolved.is_relative_to(deck_root):
        return None
    return resolved, logical_parts


def _resolve_deck_asset(
    deck_dir: Path,
    rel: str,
    base_url_parts: tuple[str, ...] = (),
) -> Path | None:
    res = _resolve_deck_asset_with_url(deck_dir, rel, base_url_parts=base_url_parts)
    return res[0] if res is not None else None


def _skip_css_ws_and_comments(css_text: str, i: int) -> int:
    n = len(css_text)
    while i < n:
        if css_text[i].isspace():
            i += 1
        elif css_text[i] == "/" and i + 1 < n and css_text[i + 1] == "*":
            end = css_text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            break
    return i


def _is_css_escape_start(css_text: str, i: int) -> bool:
    return css_text[i] == "\\" and i + 1 < len(css_text) and css_text[i + 1] not in ("\n", "\r", "\f")


def _consume_css_escape(css_text: str, i: int) -> tuple[str, int]:
    n = len(css_text)
    if i + 1 >= n:
        return "\ufffd", n
    j = i + 1
    while j < n and j - (i + 1) < 6 and css_text[j] in "0123456789abcdefABCDEF":
        j += 1
    if j > i + 1:
        cp = int(css_text[i + 1 : j], 16)
        if j < n:
            if css_text[j : j + 2] == "\r\n":
                j += 2
            elif css_text[j] in (" ", "\t", "\n", "\r", "\f"):
                j += 1
        if cp == 0 or (0xD800 <= cp <= 0xDFFF) or cp > 0x10FFFF:
            return "\ufffd", j
        return chr(cp), j
    return css_text[i + 1], i + 2


def _read_css_string(css_text: str, i: int) -> tuple[str, int, bool]:
    q = css_text[i]
    i += 1
    n = len(css_text)
    buf: list[str] = []
    while i < n:
        c = css_text[i]
        if c == "\\":
            if i + 1 >= n:
                return "".join(buf), n, True
            if css_text[i + 1 : i + 3] == "\r\n":
                i += 3
                continue
            if css_text[i + 1] in ("\n", "\r", "\f"):
                i += 2
                continue
            ch, i = _consume_css_escape(css_text, i)
            buf.append(ch)
            continue
        if c in ("\n", "\r", "\f"):
            return "".join(buf), i, False
        if c == q:
            return "".join(buf), i + 1, True
        buf.append(c)
        i += 1
    return "".join(buf), n, True


def _read_css_ident(css_text: str, i: int) -> tuple[str, int]:
    n = len(css_text)
    buf: list[str] = []
    while i < n:
        if _is_css_escape_start(css_text, i):
            ch, i = _consume_css_escape(css_text, i)
            buf.append(ch)
        elif css_text[i].isalnum() or css_text[i] in ("_", "-") or ord(css_text[i]) > 127:
            buf.append(css_text[i])
            i += 1
        else:
            break
    return "".join(buf), i


def _skip_css_bad_url(css_text: str, i: int) -> int:
    n = len(css_text)
    while i < n:
        c = css_text[i]
        if c == ")":
            return i + 1
        if _is_css_escape_start(css_text, i):
            _, i = _consume_css_escape(css_text, i)
            continue
        i += 1
    return n


def _iter_css_url_spans(css_text: str) -> list[tuple[int, int, str, str]]:
    spans: list[tuple[int, int, str, str]] = []
    n = len(css_text)
    i = 0
    pending_import = False
    paren_stack: list[bool] = []
    while i < n:
        ch = css_text[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "/" and i + 1 < n and css_text[i + 1] == "*":
            end = css_text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        if ch in ('"', "'"):
            pending_import = False
            val, end, closed = _read_css_string(css_text, i)
            if closed and paren_stack and paren_stack[-1]:
                spans.append((i, end, "image_set_str", val))
            i = end
            continue
        if ch == "@":
            pending_import = False
            i += 1
            ident, next_i = _read_css_ident(css_text, i)
            if ident.lower() == "import":
                j = _skip_css_ws_and_comments(css_text, next_i)
                if j < n and css_text[j] in ('"', "'"):
                    val, str_end, closed = _read_css_string(css_text, j)
                    if closed:
                        spans.append((j, str_end, "import_str", val))
                    i = str_end
                    continue
                pending_import = True
                i = j
                continue
            i = next_i
            continue
        if ch.isalpha() or ch in ("_", "-") or ord(ch) > 127 or _is_css_escape_start(css_text, i):
            tok_start = i
            ident, next_i = _read_css_ident(css_text, i)
            is_func_start = (
                (tok_start == 0 or not css_text[tok_start - 1].isdigit())
                and next_i < n
                and css_text[next_i] == "("
            )
            if is_func_start and ident.lower() == "url":
                span_kind = "import_url" if pending_import else "url"
                pending_import = False
                k = next_i + 1
                qpos = _skip_css_ws_and_comments(css_text, k)
                if qpos < n and css_text[qpos] in ('"', "'"):
                    val, after_str, closed = _read_css_string(css_text, qpos)
                    after_ws = _skip_css_ws_and_comments(css_text, after_str)
                    if closed and after_ws < n and css_text[after_ws] == ")":
                        spans.append((tok_start, after_ws + 1, span_kind, val))
                        i = after_ws + 1
                        continue
                    paren_stack.append(False)
                    i = after_str
                    continue
                pos = k
                while pos < n and css_text[pos] in (" ", "\t", "\n", "\r", "\f"):
                    pos += 1
                buf: list[str] = []
                bad = False
                while pos < n:
                    c = css_text[pos]
                    if c == ")" or c in (" ", "\t", "\n", "\r", "\f"):
                        break
                    if c in ('"', "'", "("):
                        bad = True
                        break
                    if c == "\\":
                        if _is_css_escape_start(css_text, pos):
                            dec, pos = _consume_css_escape(css_text, pos)
                            buf.append(dec)
                            continue
                        bad = True
                        break
                    buf.append(c)
                    pos += 1
                if not bad:
                    while pos < n and css_text[pos] in (" ", "\t", "\n", "\r", "\f"):
                        pos += 1
                    if pos < n and css_text[pos] == ")":
                        raw = "".join(buf)
                        if raw:
                            spans.append((tok_start, pos + 1, span_kind, raw))
                        i = pos + 1
                        continue
                i = _skip_css_bad_url(css_text, pos)
                continue
            if is_func_start:
                pending_import = False
                paren_stack.append(ident.lower() in ("image-set", "-webkit-image-set"))
                i = next_i + 1
                continue
            pending_import = False
            i = next_i
            continue
        if ch == "(":
            pending_import = False
            paren_stack.append(False)
            i += 1
            continue
        if ch == ")":
            pending_import = False
            if paren_stack:
                paren_stack.pop()
            i += 1
            continue
        pending_import = False
        i += 1
    return spans


def _extract_css_urls(css_text: str) -> list[str]:
    return [val for _, _, _, val in _iter_css_url_spans(css_text)]


_ASCII_WS = " \t\n\r\f"
_HEX_DIGITS = "0123456789abcdefABCDEF"


def _is_css_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "-") or ord(ch) > 127


def _comment_separator(out: list[str], css_text: str, i: int, prev_was_escape: bool) -> str:
    if not out or i >= len(css_text):
        return ""
    prev_seg = out[-1]
    prev = prev_seg[-1]
    nxt = css_text[i]
    prev_is_unterminated_hex = (
        prev_was_escape
        and prev_seg.startswith("\\")
        and len(prev_seg) >= 2
        and prev_seg[1] in _HEX_DIGITS
        and prev_seg[-1] not in _ASCII_WS
    )
    if nxt in _ASCII_WS:
        return " " if prev_is_unterminated_hex else ""
    if not prev_was_escape and prev in _ASCII_WS:
        return ""
    prev2 = out[-2][-1] if len(prev_seg) == 1 and len(out) >= 2 else (prev_seg[-2] if len(prev_seg) >= 2 else "")
    tail2 = prev2 + prev
    nxt_ident_or_num = _is_css_ident_char(nxt) or _is_css_escape_start(css_text, i)
    nxt_dot_num = nxt == "." and i + 1 < len(css_text) and css_text[i + 1].isdigit()
    needs_space = False
    if prev_was_escape or _is_css_ident_char(prev):
        if nxt_ident_or_num or nxt == "(":
            needs_space = True
        elif not prev_was_escape and prev.isdigit() and (nxt == "%" or nxt_dot_num):
            needs_space = True
        elif not prev_was_escape and prev in ("e", "E") and nxt == "+" and i + 1 < len(css_text) and css_text[i + 1].isdigit():
            needs_space = True
        elif not prev_was_escape and tail2 == "--" and nxt == ">":
            needs_space = True
    elif prev in ("#", "@") and nxt_ident_or_num:
        needs_space = True
    elif prev in ("+", ".") and (nxt.isdigit() or (prev == "+" and nxt_dot_num)):
        needs_space = True
    elif prev == "|" and nxt in ("=", "|"):
        needs_space = True
    elif prev in ("~", "^", "$", "*") and nxt == "=":
        needs_space = True
    if not needs_space:
        if prev == "/" and nxt == "*":
            needs_space = True
        elif tail2 == "</" and (nxt.isalpha() or nxt in ("/", "!", "?")):
            needs_space = True
        elif prev == "<" and nxt in ("/", "!"):
            needs_space = True
        elif tail2 == "<!" and nxt == "-":
            needs_space = True
    if not needs_space:
        return ""
    if prev_is_unterminated_hex:
        return "  "
    return " "


def _strip_css_comments(css_text: str) -> str:
    out: list[str] = []
    n = len(css_text)
    i = 0
    prev_was_escape = False
    while i < n:
        ch = css_text[i]
        if ch == "/" and i + 1 < n and css_text[i + 1] == "*":
            while i + 1 < n and css_text[i] == "/" and css_text[i + 1] == "*":
                end = css_text.find("*/", i + 2)
                i = n if end == -1 else end + 2
            sep = _comment_separator(out, css_text, i, prev_was_escape)
            if sep:
                out.append(sep)
            prev_was_escape = False
            continue
        if ch in ('"', "'"):
            _, end, _ = _read_css_string(css_text, i)
            out.append(css_text[i:end])
            i = end
            prev_was_escape = False
            continue
        if _is_css_escape_start(css_text, i):
            _, end = _consume_css_escape(css_text, i)
            out.append(css_text[i:end])
            i = end
            prev_was_escape = True
            continue
        if (
            ch in ("u", "U")
            and css_text[i : i + 4].lower() == "url("
            and (not out or not (_is_css_ident_char(out[-1][-1]) or prev_was_escape))
        ):
            k = i + 4
            while k < n and css_text[k] in (" ", "\t", "\n", "\r", "\f"):
                k += 1
            if k < n and css_text[k] not in ('"', "'"):
                pos = k
                while pos < n:
                    c = css_text[pos]
                    if _is_css_escape_start(css_text, pos):
                        _, pos = _consume_css_escape(css_text, pos)
                        continue
                    pos += 1
                    if c == ")":
                        break
                out.append(css_text[i:pos])
                i = pos
                prev_was_escape = False
                continue
            out.append(css_text[i:k])
            i = k
            prev_was_escape = False
            continue
        out.append(ch)
        i += 1
        prev_was_escape = False
    return "".join(out)


def _scan_html_tag_attrs(raw_tag: str) -> list[tuple[str, int, int, str | None, str]]:
    attrs: list[tuple[str, int, int, str | None, str]] = []
    n = len(raw_tag)
    i = 1
    while i < n and not raw_tag[i].isspace() and raw_tag[i] not in (">", "/"):
        i += 1
    while i < n:
        while i < n and raw_tag[i].isspace():
            i += 1
        if i >= n or raw_tag[i] == ">":
            break
        if raw_tag[i] == "/":
            i += 1
            continue
        name_start = i
        while i < n and not raw_tag[i].isspace() and raw_tag[i] not in ("=", ">", "/"):
            i += 1
        attr_name = raw_tag[name_start:i].lower()
        j = i
        while j < n and raw_tag[j].isspace():
            j += 1
        if j < n and raw_tag[j] == "=":
            i = j + 1
            while i < n and raw_tag[i].isspace():
                i += 1
            if i < n and raw_tag[i] in ('"', "'"):
                q = raw_tag[i]
                vstart = i
                val_start = i + 1
                close = raw_tag.find(q, val_start)
                if close == -1:
                    vend = n - (1 if raw_tag.endswith(">") else 0)
                    val = raw_tag[val_start:vend]
                    i = vend
                else:
                    val = raw_tag[val_start:close]
                    vend = close + 1
                    i = close + 1
                attrs.append((attr_name, vstart, vend, q, val))
            else:
                vstart = i
                while i < n and not raw_tag[i].isspace() and raw_tag[i] != ">":
                    i += 1
                vend = i
                attrs.append((attr_name, vstart, vend, None, raw_tag[vstart:vend]))
        else:
            i = j
    return attrs


ASSET_LINK_RELS = frozenset({
    "stylesheet",
    "icon",
    "apple-touch-icon",
    "apple-touch-icon-precomposed",
    "preload",
    "prefetch",
    "modulepreload",
    "mask-icon",
    "manifest",
})
EMPTY_ALLOWED_EXTS = frozenset({".css", ".js", ".mjs"})
MAX_CSS_IMPORT_DEPTH = 16
MAX_CSS_IMPORT_NODES = 512
MAX_CSS_INLINE_BYTES = 16 * 1024 * 1024


def _is_asset_link_rel(rel_val: str | None) -> bool:
    if not rel_val:
        return False
    tokens = {t.lower() for t in re.split(r"[ \t\n\r\f]+", rel_val.strip()) if t}
    return bool(tokens & ASSET_LINK_RELS)


def _is_stylesheet_link_rel(rel_val: str | None) -> bool:
    if not rel_val:
        return False
    return "stylesheet" in {t.lower() for t in re.split(r"[ \t\n\r\f]+", rel_val.strip()) if t}


def _is_manifest_link_rel(rel_val: str | None) -> bool:
    if not rel_val:
        return False
    return "manifest" in {t.lower() for t in re.split(r"[ \t\n\r\f]+", rel_val.strip()) if t}


def _logical_url_ext(logical_parts: tuple[str, ...]) -> str:
    if not logical_parts:
        return ""
    return Path(urllib.parse.unquote(logical_parts[-1])).suffix.lower()


def _iter_html_srcset_urls(srcset: str) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    n = len(srcset)
    i = 0
    while i < n:
        while i < n and srcset[i] in _ASCII_WS + ",":
            i += 1
        if i >= n:
            break
        u_start = i
        while i < n and srcset[i] not in _ASCII_WS:
            i += 1
        u_end = i
        if srcset[u_end - 1] == ",":
            while u_end > u_start and srcset[u_end - 1] == ",":
                u_end -= 1
            if u_end > u_start:
                out.append((u_start, u_end, srcset[u_start:u_end]))
            continue
        out.append((u_start, u_end, srcset[u_start:u_end]))
        while i < n and srcset[i] in _ASCII_WS:
            i += 1
        paren_depth = 0
        while i < n:
            c = srcset[i]
            if c == "(":
                paren_depth += 1
            elif c == ")" and paren_depth > 0:
                paren_depth -= 1
            elif c == "," and paren_depth == 0:
                i += 1
                break
            i += 1
    return out


class _AssetNulChecker(HTMLParser):
    def __init__(self, sid: str):
        super().__init__(convert_charrefs=True)
        self.sid = sid
        self._in_script = 0
        self._in_style = 0
        self._style_buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if self._in_script > 0 or self._in_style > 0:
            return
        low_tag = tag.lower()
        if low_tag == "style":
            self._in_style += 1
            self._style_buf = []
            return
        rel_val = None
        if low_tag == "link":
            for k, v in attrs:
                if k and k.lower() == "rel":
                    rel_val = v
                    break
        link_is_asset = _is_asset_link_rel(rel_val)
        seen_names: set[str] = set()
        for k, v in attrs:
            if not k or v is None:
                continue
            lk = k.lower()
            if lk in seen_names:
                continue
            seen_names.add(lk)
            if (
                lk in ("src", "poster")
                or (lk == "data" and low_tag == "object")
                or (lk == "href" and ((low_tag == "link" and link_is_asset) or low_tag in ("image", "use")))
                or (lk == "xlink:href" and low_tag in ("image", "use"))
            ):
                if _has_nul_byte(v):
                    warn(f"{self.sid}: invalid asset path containing NUL byte: {v!r}")
            elif (lk == "srcset" and low_tag in ("img", "source")) or (
                lk == "imagesrcset" and low_tag == "link" and link_is_asset
            ):
                for _, _, cand in _iter_html_srcset_urls(v):
                    if _has_nul_byte(cand):
                        warn(f"{self.sid}: invalid srcset path containing NUL byte: {cand!r}")
            elif lk == "style":
                for raw_url in _extract_css_urls(v):
                    if _has_nul_byte(raw_url):
                        warn(f"{self.sid}: invalid CSS url containing NUL byte: {raw_url!r}")
        if low_tag == "script":
            self._in_script += 1

    def handle_data(self, data):
        if self._in_style > 0 and self._in_script == 0:
            self._style_buf.append(data)

    def handle_endtag(self, tag):
        low_tag = tag.lower()
        if low_tag == "script" and self._in_script > 0:
            self._in_script -= 1
        elif low_tag == "style" and self._in_style > 0:
            self._in_style -= 1
            if self._in_style == 0:
                for raw_url in _extract_css_urls("".join(self._style_buf)):
                    if _has_nul_byte(raw_url):
                        warn(f"{self.sid}: invalid CSS url containing NUL byte: {raw_url!r}")
                self._style_buf = []


def check_nul_asset_refs(sid: str, markup: str, css_text: str = "") -> None:
    if markup:
        parser = _AssetNulChecker(sid)
        parser.feed(markup)
        parser.close()
    if css_text:
        for raw_url in _extract_css_urls(css_text):
            if _has_nul_byte(raw_url):
                warn(f"{sid}: invalid CSS url containing NUL byte: {raw_url!r}")


ICON_CACHE = {}


def icon_svg(name, cls=""):
    if _has_nul_byte(name):
        warn(f"icon '{name}' contains NUL byte")
        return ""
    if name not in ICON_CACHE:
        try:
            icons_root = (ROOT / "assets" / "icons").resolve()
            p = (icons_root / f"{name}.svg").resolve()
        except (OSError, RuntimeError, ValueError):
            warn(f"icon '{name}' has invalid path")
            ICON_CACHE[name] = ""
            return ""
        if not p.is_relative_to(icons_root) or not p.is_file():
            warn(f"icon '{name}' not found in assets/icons/")
            ICON_CACHE[name] = ""
        else:
            s = p.read_text().strip()
            s = re.sub(r'\s(width|height)="[^"]*"', "", s, count=2)
            s = re.sub(r'stroke="#[0-9A-Fa-f]{3,6}"', 'stroke="currentColor"', s)
            s = re.sub(r'fill="#[0-9A-Fa-f]{3,6}"', 'fill="currentColor"', s)
            s = s.replace("<svg ", '<svg aria-hidden="true" focusable="false" ', 1)
            ICON_CACHE[name] = s
    s = ICON_CACHE[name]
    if not s:
        return ""
    return s.replace("<svg ", f'<svg class="icon icon-{esc(name)}{(" " + esc(cls)) if cls else ""}" ', 1)


def expand_icons(markup):
    def rep(m):
        attrs = m.group(1)
        name = re.search(r'data-icon="([^"]+)"', attrs).group(1)
        cls = re.search(r'class="([^"]*)"', attrs)
        extra = re.sub(r'\s*(data-icon|class)="[^"]*"', "", attrs).strip()
        svg = icon_svg(name, cls.group(1) if cls else "")
        if extra and svg:
            svg = svg.replace("<svg ", f"<svg {extra} ", 1)
        return svg
    return re.sub(r"<i\s+([^>]*data-icon=\"[^\"]+\"[^>]*)>\s*</i>", rep, markup)


STYLE_WHITELIST = {"--i", "--n", "--v", "--x", "--y", "--w", "--h", "--d", "--delay"}


def _split_css_decls(style_str):
    out, cur = [], []
    depth, quote = 0, None
    i, n = 0, len(style_str)
    while i < n:
        ch = style_str[i]
        if quote:
            cur.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                cur.append(style_str[i])
            elif ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch == "(":
            depth += 1
            cur.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == ";" and depth == 0:
            item = "".join(cur).strip()
            if item:
                out.append(item)
            cur = []
        else:
            cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        out.append(tail)
    return out


def check_inline_styles(sid, markup):
    for m in re.finditer(r'\bstyle=(["\'])(.*?)\1', markup, flags=re.S | re.I):
        for decl in _split_css_decls(html.unescape(m.group(2))):
            prop = decl.split(":", 1)[0].strip()
            if prop not in STYLE_WHITELIST:
                warn(f"{sid}: inline style '{decl}' is outside the whitelist")


def _top_level_split(sel):
    out, depth, cur = [], 0, ""
    for ch in sel:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return out + [cur]


def check_scoped_css(sid, css):
    body = _strip_css_comments(css)
    stack, prelude = [], []
    i, n = 0, len(body)
    while i < n:
        ch = body[i]
        if ch in ('"', "'"):
            _, end, _ = _read_css_string(body, i)
            prelude.append(body[i:end])
            i = end
            continue
        if ch == "{":
            p = "".join(prelude).strip()
            if p.startswith("@keyframes") or p.startswith("@-webkit-keyframes"):
                stack.append("kf")
            elif p.startswith("@"):
                stack.append("group")
            elif stack and stack[-1] == "kf":
                stack.append("frame")
            else:
                for one in (x.strip() for x in _top_level_split(p)):
                    if not one:
                        continue
                    scoped = False
                    if one.startswith("#"):
                        sel_id, _ = _read_css_ident(one, 1)
                        scoped = sel_id == sid
                    if not scoped:
                        warn(f"slides/{sid}.css: selector '{one}' is not scoped under #{sid}")
                stack.append("rule")
            prelude = []
        elif ch == "}":
            if stack:
                stack.pop()
            prelude = []
        elif ch == ";":
            prelude = []
        else:
            prelude.append(ch)
        i += 1


# ---------------------------------------------------------------- citations

def _parse_step_cite_key(raw_key, max_steps: int) -> int | None:
    if isinstance(raw_key, bool):
        return None
    if isinstance(raw_key, int):
        step_num = raw_key
    elif isinstance(raw_key, str):
        s = raw_key.strip()
        if len(s) > 9 or not re.fullmatch(r"[1-9][0-9]*", s):
            return None
        step_num = int(s)
    else:
        return None
    return step_num if 1 <= step_num <= max_steps else None


def cite_groups(spec_slides, notes, valid_keys):
    groups, index, used = [], {}, []
    for sl in spec_slides:
        if sl["kind"] in ("references",):
            continue
        sid = sl["id"]
        raw_n = notes.get(sid)
        n = raw_n if isinstance(raw_n, dict) else {}
        raw_cite = n.get("cite")
        if raw_cite is not None and (not isinstance(raw_cite, list) or any(not isinstance(k, str) or not k.strip() for k in raw_cite)):
            warn(f"{sid}: malformed cite list")
            base = []
        else:
            base = [k.strip() for k in (raw_cite or [])]
        per = {}
        raw_sc = n.get("step_cite")
        if raw_sc is not None:
            if not isinstance(raw_sc, dict):
                warn(f"{sid}: malformed step_cite mapping")
            else:
                for k, v in raw_sc.items():
                    step_num = _parse_step_cite_key(k, sl["steps"])
                    if step_num is None:
                        warn(f"{sid}: invalid step_cite key {k!r} (expected integer 1..{sl['steps']})")
                        continue
                    if step_num in per:
                        warn(f"{sid}: duplicate step_cite key for step {step_num}")
                        continue
                    if v is not None and (not isinstance(v, list) or any(not isinstance(ck, str) or not ck.strip() for ck in v)):
                        warn(f"{sid}: malformed step_cite[{k!r}]")
                        continue
                    per[step_num] = [ck.strip() for ck in (v or [])]
        for s in range(1, sl["steps"] + 1):
            keys = per.get(s, base)
            good = []
            for k in keys:
                if valid_keys is not None and k not in valid_keys:
                    warn(f"{sl['id']} step {s}: cite key '{k}' is not in references.bib; dropped")
                    continue
                good.append(k)
                if k not in used:
                    used.append(k)
            index[(sl["id"], s)] = len(groups)
            groups.append(good)
    return groups, index, used


def render_citations(groups, used):
    if not used:
        return [""] * len(groups), []
    try:
        import references
    except Exception as e:
        warn(f"cannot import tools/references.py ({e}); footers left empty")
        return [""] * len(groups), []
    if not references.BIB.exists():
        warn("references.bib is missing; footers and references slides left empty")
        return [""] * len(groups), []
    try:
        return references.render(groups)
    except (Exception, SystemExit) as e:
        warn(f"citation rendering failed: {e}")
        return [""] * len(groups), []


def bib_keys():
    try:
        import references
        return set(references.bib_keys()) if references.BIB.exists() else None
    except Exception as exc:
        warn(f"references.bib parse error: {exc}")
        return set()


# ---------------------------------------------------------------- photos

PHOTOS = DECK / "assets" / "photos"
PHOTO_EXT = (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff")
PHOTO_MAX = 2400
CREDITS = None


def _parse_credits_table(path: Path) -> dict:
    if not path.is_file():
        return {}
    rows, cols = {}, None
    for ln in path.read_text().splitlines():
        ln = ln.strip()
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if cols is None:
            cols = [c.lower() for c in cells]
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        row = dict(zip(cols, cells))
        credit_line = row.get("credit line") or row.get("credit") or row.get("attribution") or ""
        if credit_line:
            row["credit line"] = credit_line
        keys = set()
        file_val = row.get("file", "").strip("`\"' ")
        if file_val:
            keys.add(file_val)
            keys.add(Path(file_val).stem)
        for col in ("asset", "asset_id", "asset id", "id"):
            val = row.get(col, "").strip("`\"' ")
            if val:
                keys.add(val)
                keys.add(Path(val).stem)
        for k in keys:
            rows[k] = row
    return rows


def load_credits():
    rows = _parse_credits_table(PHOTOS / "CREDITS.md")
    rows.update(_parse_credits_table(ROOT / "CREDITS.md"))
    return rows


def fill_credits(sid, markup):
    global CREDITS
    if CREDITS is None:
        CREDITS = load_credits()

    def one(m):
        stem = m.group(1)
        row = CREDITS.get(stem) or CREDITS.get(Path(stem).stem)
        credit_line = (row.get("credit line") if row else "") or ""
        if not credit_line:
            warn(f"{sid}: photo '{stem}' has no credit line in CREDITS.md")
            return m.group(0)
        return f'<span class="photo-credit" data-cite data-credit="{esc(stem)}">{esc(credit_line)}</span>'
    return re.sub(r'<span data-credit="([^"]+)"></span>', one, markup)


def photo_copies():
    if not os.path.lexists(PHOTOS):
        return 0
    try:
        deck_resolved = DECK.resolve()
        photos_resolved = PHOTOS.resolve(strict=True)
    except (OSError, RuntimeError):
        warn("photo_copies: deck/assets/photos is broken or unreadable")
        return 0
    if not photos_resolved.is_relative_to(deck_resolved) or not photos_resolved.is_dir():
        warn("photo_copies: deck/assets/photos escapes deck root or is not a directory")
        return 0
    sources = [f for f in sorted(photos_resolved.iterdir(), key=lambda p: p.name) if f.suffix.lower() in PHOTO_EXT]
    if not sources:
        return 0
    try:
        from PIL import Image, ImageCms
    except ImportError:
        warn("Pillow is not installed; photo copies not refreshed")
        return 0
    out, n = photos_resolved / "web", 0
    if os.path.lexists(out):
        try:
            out_resolved = out.resolve(strict=True)
        except (OSError, RuntimeError):
            warn("photo_copies: deck/assets/photos/web is broken or unreadable")
            return 0
        if not out_resolved.is_relative_to(deck_resolved) or not out_resolved.is_dir():
            warn("photo_copies: deck/assets/photos/web escapes deck root or is not a directory")
            return 0
        try:
            if (stat.S_IMODE(out_resolved.stat().st_mode) & 0o555) != 0o555:
                os.chmod(out_resolved, 0o755)
        except OSError as exc:
            warn(f"photo_copies: cannot chmod deck/assets/photos/web: {exc}")
    for f in sorted(photos_resolved.iterdir(), key=lambda p: p.name):
        if f.suffix.lower() not in PHOTO_EXT:
            continue
        try:
            f_resolved = f.resolve(strict=True)
            f_stat = f_resolved.stat()
        except (OSError, RuntimeError):
            warn(f"photo_copies: deck/assets/photos/{f.name} is broken or unreadable")
            continue
        if not f_resolved.is_relative_to(deck_resolved):
            warn(f"photo_copies: deck/assets/photos/{f.name} escapes deck root")
            continue
        if not stat.S_ISREG(f_stat.st_mode):
            continue
        t = out / f"{f.stem}.jpg"
        if os.path.lexists(t):
            if t.is_symlink():
                try:
                    t_resolved = t.resolve(strict=True)
                except (OSError, RuntimeError):
                    t_resolved = None
                if t_resolved is None or not t_resolved.is_relative_to(deck_resolved):
                    warn(f"photo_copies: deck/assets/photos/web/{t.name} escapes deck root")
                    continue
            else:
                try:
                    t_stat = t.stat()
                except OSError:
                    t_stat = None
                if t_stat is None or not stat.S_ISREG(t_stat.st_mode):
                    warn(f"photo_copies: deck/assets/photos/web/{t.name} is not a regular file")
                    continue
                if t_stat.st_mtime >= f_stat.st_mtime:
                    if (stat.S_IMODE(t_stat.st_mode) & 0o444) != 0o444:
                        try:
                            os.chmod(t, 0o664)
                        except OSError as exc:
                            warn(f"photo_copies: cannot chmod deck/assets/photos/web/{t.name}: {exc}")
                    continue
        im = Image.open(f_resolved)
        icc = im.info.get("icc_profile")
        if icc:
            try:
                src = ImageCms.ImageCmsProfile(__import__("io").BytesIO(icc))
                im = ImageCms.profileToProfile(im, src, ImageCms.createProfile("sRGB"), outputMode="RGB")
            except Exception:
                im = im.convert("RGB")
        im = im.convert("RGB")
        if max(im.size) > PHOTO_MAX:
            k = PHOTO_MAX / max(im.size)
            im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
        out.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=f".{t.name}.", suffix=".tmp", dir=out)
        os.close(fd)
        tmp = Path(tmp_name)
        try:
            im.save(tmp, "JPEG", quality=88, optimize=True, progressive=True)
            os.chmod(tmp, 0o664)
            tmp.replace(t)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        n += 1
    return n


# ---------------------------------------------------------------- slide templates

class Ctx:
    pass


TOP_TAG = ""


def top_brand():
    """Top-right source tag: the paper's arXiv id in mono (no company branding on this deck)."""
    if not TOP_TAG:
        return ""
    return f'<div class="top-tag" aria-hidden="true">{esc(TOP_TAG)}</div>'


def head(eyebrow, title, with_brand=True):
    parts = ['<header class="head">']
    if eyebrow:
        parts.append(f'  <p class="eyebrow">{esc(eyebrow)}</p>')
    if title:
        parts.append(f'  <h2 class="title">{emph(title)}</h2>')
    parts.append("</header>")
    if with_brand:
        parts.append(top_brand())
    return "\n".join(parts)


def footer(ctx, sl, cites, keys=None):
    """4-zone night footer: Presenter · Session | CHAPTER Name k / N | Citation | Page."""
    keys = keys or [[] for _ in cites]
    runs = []
    for s, (c, k) in enumerate(zip(cites, keys), start=1):
        if runs and runs[-1][0] == c:
            runs[-1][2] = s
        else:
            runs.append([c, s, s, k])
    spans = []
    for c, a, b, k in runs:
        if not c:
            continue
        steps = " ".join(str(x) for x in range(a, b + 1))
        spans.append(f'<span class="cite" data-keys="{esc(" ".join(k))}" data-cite-steps="{steps}">{c}</span>')
    m = ctx.meta
    page = f"{ctx.number:02d} / {ctx.total:02d}"
    chap_html = ""
    if ctx.chapter_label and sl["kind"] not in ("cover", "references"):
        chap_html = (
            f'<span class="foot-chap">'
            f'<span class="foot-chap-tag">CHAPTER</span>'
            f'<span class="foot-chap-name">{esc(ctx.chapter_label)}</span>'
            f'<span class="foot-chap-pos">{ctx.chapter_pos} / {ctx.chapter_total}</span>'
            f'</span>'
        )
    return (
        '<footer class="foot footer">\n'
        f'  <span class="foot-who"><span class="foot-mark" aria-hidden="true"></span>'
        f'{esc(m["presenter"])}<span class="foot-sep">·</span>{esc(m.get("session") or m["org"])}</span>\n'
        f'  {chap_html}\n'
        f'  <span class="foot-cite">{"".join(spans)}</span>\n'
        f'  <span class="foot-page">{page}</span>\n'
        "</footer>"
    )


def section(sl, ctx, inner, extra_cls=""):
    cls = "slide" + (f" {extra_cls}" if extra_cls else "")
    return (f'<section class="{esc(cls)}" id="{esc(sl["id"])}" data-kind="{esc(sl["kind"])}" data-chapter="{esc(sl.get("chapter", 0))}" '
            f'data-steps="{esc(sl["steps"])}" aria-label="{esc(plain(ctx.title_plain))}">\n{inner}\n</section>')


def figure_markup(sl):
    raw_p = DECK / "slides" / f"{sl['id']}.html"
    markup = ""
    if os.path.lexists(raw_p):
        p = _resolve_deck_file(DECK, "slides", f"{sl['id']}.html")
        if p is None:
            warn(f"{sl['id']}: slides/{sl['id']}.html escapes deck root or is not a regular file")
        else:
            markup = p.read_text(encoding="utf-8", errors="replace")
    markup = re.sub(r"<!--.*?-->", "", markup, flags=re.S).strip()
    markup = expand_icons(markup)
    markup = fill_credits(sl["id"], markup)
    check_inline_styles(sl["id"], markup)
    return markup


def _resolve_clip_media(media: Path, raw_key):
    step_str = str(raw_key).strip()
    m = re.fullmatch(r"t?(\d+)", step_str)
    step_num = m.group(1) if m else step_str
    webm_candidates = [f"t{step_num}.webm", f"{step_num}.webm"]
    if f"{step_str}.webm" not in webm_candidates:
        webm_candidates.append(f"{step_str}.webm")
    webm = next((media / name for name in webm_candidates if (media / name).exists()), None)
    poster_candidates = [f"s{step_num}.png", f"{step_num}.png", f"t{step_num}.png"]
    poster = next((media / name for name in poster_candidates if (media / name).exists()), None)
    mp4_candidates = [f"t{step_num}.mp4", f"{step_num}.mp4"]
    mp4 = next((media / name for name in mp4_candidates if (media / name).exists()), None)
    return step_num, webm, poster, mp4


def clip_markup(sl, markup):
    sid = sl["id"]
    safe_sid = esc(sid)
    media = DECK / "media" / sid
    has_video = "data-clip" in markup

    if not has_video and sl.get("clips"):
        vids = []
        for k in sl["clips"]:
            step_num, webm_p, poster_p, mp4_p = _resolve_clip_media(media, k)
            if not webm_p:
                warn(f"{sid}: clip media/{sid}/t{step_num}.webm (or {step_num}.webm) not found; skipped")
                continue
            poster = f' poster="media/{safe_sid}/{esc(poster_p.name)}"' if poster_p else ""
            if not poster:
                warn(f"{sid}: last-frame media/{sid}/s{step_num}.png (or {step_num}.png) missing")
            mp4 = f'<source src="media/{safe_sid}/{esc(mp4_p.name)}" type="video/mp4">' if mp4_p else ""
            vids.append(f'<video class="clip" data-clip="{esc(step_num)}" muted playsinline preload="auto"{poster}>'
                        f'<source src="media/{safe_sid}/{esc(webm_p.name)}" type="video/webm">{mp4}</video>')
        if vids:
            markup = '<div class="clips">' + "".join(vids) + "</div>" + markup
    elif has_video:
        def fix(m):
            tag = m.group(0)
            k = re.search(r'data-clip=["\'](\d+)["\']', tag)
            attrs = _scan_html_tag_attrs(tag)
            src_attr = next((a for a in attrs if a[0] == "src"), None)
            if k and not any(a[0] == "poster" for a in attrs):
                _, _, poster_p, _ = _resolve_clip_media(media, k.group(1))
                if poster_p:
                    tag = tag.replace("<video", f'<video poster="media/{safe_sid}/{esc(poster_p.name)}"', 1)
            if src_attr:
                rel_src = html.unescape(src_attr[4]).strip()
                if _has_nul_byte(rel_src):
                    warn(f"{sid}: invalid media path containing NUL byte: {rel_src!r}")
                else:
                    path_src = re.split(r"[?#]", rel_src, maxsplit=1)[0].strip()
                    if _resolve_deck_asset(DECK, path_src) is None:
                        warn(f"{sid}: {rel_src} not found")
            return tag
        markup = re.sub(r"<video\b[^>]*>", fix, markup)
    return markup


def add_poster_images(markup):
    def add(m):
        tag = m.group(0)
        k = re.search(r'data-clip=["\'](\d+)["\']', tag)
        poster = re.search(r'poster=["\']([^"\']+)["\']', tag)
        if not k or not poster:
            return tag
        return tag + (
            f'<img class="clip clip-poster" data-poster-for="{esc(k.group(1))}" '
            f'src="{esc(html.unescape(poster.group(1)))}" alt="" aria-hidden="true">'
        )
    return re.sub(r"<video\b[^>]*\bclass=[\"'][^\"']*\bclip\b[^>]*>.*?</video>", add, markup, flags=re.S)


def build_frame(sl, ctx, cites):
    markup = add_poster_images(clip_markup(sl, figure_markup(sl)))
    empty = not markup.strip()
    fig = f'<div class="figure{" is-placeholder" if empty else ""}">\n{markup}\n</div>'
    inner = "\n".join([head(ctx.eyebrow, ctx.title, with_brand=True), fig, footer(ctx, sl, cites, ctx.cite_keys)])
    return section(sl, ctx, inner)


def build_full_canvas(sl, ctx, cites):
    """For cover, chapter dividers, and closing: full custom canvas above the footer."""
    markup = add_poster_images(clip_markup(sl, figure_markup(sl)))
    body = f'<div class="stage-body">\n{markup}\n</div>'
    inner = "\n".join([body, footer(ctx, sl, cites, ctx.cite_keys)])
    return section(sl, ctx, inner)


def _ref_html(h):
    h = re.sub(r"<a ", '<a target="_blank" rel="noopener" ', h)

    def wbr(m):
        url = m.group(2)
        url = re.sub(r"(?<!/)(/)(?!/)", r"\1<wbr>", url)
        url = re.sub(r"([\-_?=]|&amp;)", r"\1<wbr>", url)
        url = re.sub(r"(?<!^)(?<!<wbr>)\.(?=[^\s<])", r"<wbr>.", url)
        return m.group(1) + url + m.group(3)
    return re.sub(r"(<a [^>]*>)(https?://[^<]+)(</a>)", wbr, h)


def build_references(sl, ctx, cites):
    entries = ctx.ref_pages.get(sl["id"], [])
    lis = "".join(f'<li class="ref" id="ref-{esc(k)}">{_ref_html(h)}</li>' for k, h in entries)
    fig = f'<div class="figure refs">\n<ol class="ref-list">{lis}</ol>\n</div>'
    inner = "\n".join([head(None, ctx.title or "References", with_brand=True), fig, footer(ctx, sl, [""] * sl["steps"])])
    return section(sl, ctx, inner)


BUILDERS = {
    "cover": build_full_canvas,
    "divider": build_full_canvas,
    "thanks": build_full_canvas,
    "references": build_references,
}

REF = {"size": 28, "lh": 1.25, "gap": 10, "indent": 44, "col_gap": 64, "top": 176, "bottom": 984, "slack": 4}


def _entry_lines(h, font, col_w):
    text = html.unescape(re.sub(r"<[^>]+>", "", h))
    return wrap_lines(text, font, REF["size"], col_w - 2, col_w - REF["indent"] - 2)


def paginate_refs(refs, ref_ids, font, stage_w, margin):
    col_w = (stage_w - 2 * margin - REF["col_gap"]) / 2
    lh = REF["size"] * REF["lh"]
    col_h = REF["bottom"] - REF["top"] - REF["slack"]
    heights = [_entry_lines(h, font, col_w) * lh for _, h in refs]
    n = max(1, len(ref_ids))
    cap = 2 * col_h - lh
    pages, used = [[]], 0.0
    for e, hgt in zip(refs, heights):
        add = hgt + (REF["gap"] if pages[-1] else 0)
        if pages[-1] and used + add > cap:
            pages.append([])
            used, add = 0.0, hgt
        pages[-1].append(e)
        used += add
    overflow = 0.0
    if len(pages) > n:
        last = [e for p in pages[n - 1:] for e in p]
        overflow = sum(heights[refs.index(e)] + REF["gap"] for e in last) - cap
        pages = pages[:n - 1] + [last]
    out = {rid: (pages[i] if i < len(pages) else []) for i, rid in enumerate(ref_ids)}
    return out, overflow


PAGE = """<!doctype html>
<html lang="{lang}" data-brand-mode="{brand_mode}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="deck-source-sha256" content="{source_sha256}">
<title>{title}</title>
<link rel="stylesheet" href="deck.css">
<link rel="stylesheet" href="deck-v2-base.css">
<link rel="stylesheet" href="photo-modes.css">
<style id="tokens">
{tokens}</style>
<style id="slide-css">
{slide_css}</style>
</head>
<body>
<svg class="defs" aria-hidden="true" focusable="false"><defs>
  <marker id="arrow-ink" viewBox="0 0 24 24" refX="20" refY="12" markerWidth="24" markerHeight="24" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M6 4 L20 12 L6 20" class="arrow-ink"/></marker>
  <marker id="arrow-blue" viewBox="0 0 24 24" refX="20" refY="12" markerWidth="24" markerHeight="24" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M6 4 L20 12 L6 20" class="arrow-blue"/></marker>
  <marker id="arrow-purple" viewBox="0 0 24 24" refX="20" refY="12" markerWidth="24" markerHeight="24" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M6 4 L20 12 L6 20" class="arrow-purple"/></marker>
  <marker id="arrow-teal" viewBox="0 0 24 24" refX="20" refY="12" markerWidth="24" markerHeight="24" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M6 4 L20 12 L6 20" class="arrow-teal"/></marker>
</defs></svg>
<div id="stage">
<main id="deck">
{slides}
</main>
</div>
<script type="application/json" id="deck-data">{data}</script>
<script src="player.js"></script>
<script src="player-v2-addons.js"></script>
</body>
</html>
"""


def write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.chmod(tmp, 0o664)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write_references_md(keys):
    if not keys:
        return
    try:
        import references
        body = references.markdown(keys)
    except (Exception, SystemExit) as e:
        warn(f"facilitator/references.md not written: {e}")
        return
    header = "# References\n\nGenerated from `references.bib`.\n\n"
    write_atomic(ROOT / "facilitator" / "references.md", header + body.strip() + "\n")


def copy_assets():
    src = ROOT / "assets"
    dst = DECK / "assets"
    try:
        root_resolved = ROOT.resolve()
        deck_resolved = DECK.resolve()
    except (OSError, RuntimeError):
        warn("copy_assets: root or deck path is broken or unreadable")
        return 0
    n = 0
    if os.path.lexists(src):
        try:
            src_resolved = src.resolve(strict=True)
        except (OSError, RuntimeError):
            warn("copy_assets: assets directory is broken or unreadable")
            return 0
        if not src_resolved.is_relative_to(root_resolved) or not src_resolved.is_dir():
            warn("copy_assets: assets directory escapes project root or is not a directory")
            return 0
    if os.path.lexists(dst):
        try:
            dst_resolved = dst.resolve(strict=True)
        except (OSError, RuntimeError):
            warn("copy_assets: deck/assets directory is broken or unreadable")
            return 0
        if not dst_resolved.is_relative_to(deck_resolved) or not dst_resolved.is_dir():
            warn("copy_assets: deck/assets escapes deck root or is not a directory")
            return 0
        try:
            if (stat.S_IMODE(dst_resolved.stat().st_mode) & 0o555) != 0o555:
                os.chmod(dst_resolved, 0o755)
        except OSError as exc:
            warn(f"copy_assets: cannot chmod deck/assets: {exc}")
    for sub in ("fonts", "img", "icons", "logos", "studio", "generated"):
        sd = src / sub
        if not os.path.lexists(sd):
            continue
        try:
            sd_resolved = sd.resolve(strict=True)
        except (OSError, RuntimeError):
            warn(f"copy_assets: assets/{sub} is broken or unreadable")
            continue
        if not sd_resolved.is_relative_to(root_resolved) or not sd_resolved.is_dir():
            warn(f"copy_assets: assets/{sub} escapes project root or is not a directory")
            continue
        dst_sub = dst / sub
        if os.path.lexists(dst_sub):
            try:
                dst_sub_resolved = dst_sub.resolve(strict=True)
            except (OSError, RuntimeError):
                warn(f"copy_assets: deck/assets/{sub} is broken or unreadable")
                continue
            if not dst_sub_resolved.is_relative_to(deck_resolved) or not dst_sub_resolved.is_dir():
                warn(f"copy_assets: deck/assets/{sub} escapes deck root or is not a directory")
                continue
            try:
                if (stat.S_IMODE(dst_sub_resolved.stat().st_mode) & 0o555) != 0o555:
                    os.chmod(dst_sub_resolved, 0o755)
            except OSError as exc:
                warn(f"copy_assets: cannot chmod deck/assets/{sub}: {exc}")
        for f in sorted(sd_resolved.iterdir(), key=lambda p: p.name):
            if f.name.startswith("."):
                continue
            if f.suffix.lower() not in (".ttf", ".otf", ".woff", ".woff2", ".png", ".jpg", ".jpeg", ".svg", ".webp", ".css"):
                continue
            try:
                f_resolved = f.resolve(strict=True)
                f_stat = f_resolved.stat()
            except (OSError, RuntimeError):
                warn(f"copy_assets: assets/{sub}/{f.name} is broken or unreadable")
                continue
            if not f_resolved.is_relative_to(root_resolved) or not stat.S_ISREG(f_stat.st_mode):
                warn(f"copy_assets: assets/{sub}/{f.name} escapes project root or is not a regular file")
                continue
            t = dst_sub / f.name
            if os.path.lexists(t):
                if t.is_symlink():
                    try:
                        t_resolved = t.resolve(strict=True)
                    except (OSError, RuntimeError):
                        t_resolved = None
                    if t_resolved is None or not t_resolved.is_relative_to(deck_resolved):
                        warn(f"copy_assets: deck/assets/{sub}/{f.name} escapes deck root")
                        continue
                else:
                    try:
                        t_stat = t.stat()
                    except OSError:
                        t_stat = None
                    if t_stat is None or not stat.S_ISREG(t_stat.st_mode):
                        warn(f"copy_assets: deck/assets/{sub}/{f.name} is not a regular file")
                        continue
                    if t_stat.st_size == f_stat.st_size and t_stat.st_mtime >= f_stat.st_mtime:
                        if (stat.S_IMODE(t_stat.st_mode) & 0o444) != 0o444:
                            try:
                                os.chmod(t, 0o664)
                            except OSError as exc:
                                warn(f"copy_assets: cannot chmod deck/assets/{sub}/{f.name}: {exc}")
                        continue
            dst_sub.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=f".{t.name}.", suffix=".tmp", dir=dst_sub)
            os.close(fd)
            tmp_path = Path(tmp_name)
            try:
                shutil.copy2(f_resolved, tmp_path)
                os.chmod(tmp_path, 0o664)
                tmp_path.replace(t)
            except BaseException:
                tmp_path.unlink(missing_ok=True)
                raise
            n += 1
    return n


def resolve_font_path(candidates):
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def load_metric_font(candidates, avg_advance: float = 0.54):
    found = resolve_font_path(candidates)
    if found is not None:
        return Font(found)
    return FallbackFont(avg_advance=avg_advance)


def _hash_canonical(h, val) -> None:
    if isinstance(val, dict):
        h.update(b"D{")
        for k, v in sorted(val.items(), key=lambda kv: (type(kv[0]).__qualname__, repr(kv[0]))):
            _hash_canonical(h, k)
            h.update(b":")
            _hash_canonical(h, v)
            h.update(b",")
        h.update(b"}")
    elif isinstance(val, list):
        h.update(b"L[")
        for item in val:
            _hash_canonical(h, item)
            h.update(b",")
        h.update(b"]")
    else:
        h.update(f"V:{type(val).__qualname__}:{val!r}".encode("utf-8"))


def _active_slide_ids(root: Path) -> list[str]:
    spec_p = root / "deck" / "spec.yaml"
    if not spec_p.is_file():
        return []
    try:
        spec = load_yaml_strict(spec_p.read_text(encoding="utf-8", errors="replace"))
    except Exception:
        return []
    if not isinstance(spec, dict) or not isinstance(spec.get("slides"), list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for sl in spec["slides"]:
        if isinstance(sl, dict):
            sid = sl.get("id")
            if isinstance(sid, str) and re.fullmatch(r"[A-Za-z0-9_-]+", sid) and sid not in seen:
                seen.add(sid)
                out.append(sid)
    return out


class _SlideStylesheetExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.styles: list[str] = []
        self._in_script = 0
        self._in_style = 0
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        low = tag.lower()
        if low == "script" and self._in_style == 0:
            self._in_script += 1
            return
        if low == "style" and self._in_script == 0:
            if self._in_style == 0:
                self._buf = []
            self._in_style += 1
            return
        if self._in_script > 0 or self._in_style > 0:
            return
        if low == "link":
            amap = {k.lower(): v for k, v in attrs if k and v is not None}
            if _is_stylesheet_link_rel(amap.get("rel")) and amap.get("href"):
                self.links.append(amap["href"])

    def handle_data(self, data):
        if self._in_style > 0 and self._in_script == 0:
            self._buf.append(data)

    def handle_endtag(self, tag):
        low = tag.lower()
        if low == "script" and self._in_script > 0:
            self._in_script -= 1
        elif low == "style" and self._in_style > 0:
            self._in_style -= 1
            if self._in_style == 0:
                self.styles.append("".join(self._buf))
                self._buf = []


def _walk_css_imports(
    deck_dir: Path,
    css_text: str,
    base_url_parts: tuple[str, ...],
    imported: dict[Path, str],
    walked: set[tuple[Path, tuple[str, ...]]],
    depth: int,
    budget: list[int],
) -> None:
    if depth >= MAX_CSS_IMPORT_DEPTH or budget[0] <= 0:
        return
    try:
        deck_root = deck_dir.resolve()
    except (OSError, RuntimeError, ValueError):
        return
    for _, _, span_kind, raw_url in _iter_css_url_spans(css_text):
        if span_kind not in ("import_str", "import_url"):
            continue
        rel = _normalize_local_asset(raw_url, unescape=False)
        if not rel:
            continue
        res = _resolve_deck_asset_with_url(deck_dir, rel, base_url_parts=base_url_parts)
        if res is None:
            continue
        target_path, logical_parts = res
        child_base = logical_parts[:-1]
        state = (target_path, child_base)
        if state in walked:
            continue
        if budget[0] <= 0:
            return
        budget[0] -= 1
        walked.add(state)
        try:
            rel_key = target_path.relative_to(deck_root).as_posix()
        except ValueError:
            continue
        imported[target_path] = rel_key
        child_css = target_path.read_text(encoding="utf-8", errors="replace")
        _walk_css_imports(deck_dir, child_css, child_base, imported, walked, depth + 1, budget)


def compute_deck_source_sha256(root: Path) -> str:
    h = hashlib.sha256()
    deck_dir = root / "deck"
    css_fixed = (
        deck_dir / "deck.css",
        deck_dir / "deck-v2-base.css",
        deck_dir / "photo-modes.css",
    )
    fixed_files = (
        deck_dir / "spec.yaml",
        deck_dir / "tokens.json",
        *css_fixed,
        deck_dir / "player.js",
        deck_dir / "player-v2-addons.js",
        root / "references.bib",
        root / "CREDITS.md",
    )
    imported_css: dict[Path, str] = {}
    walked_css: set[tuple[Path, tuple[str, ...]]] = set()
    css_budget = [MAX_CSS_IMPORT_NODES]

    for p in fixed_files:
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            raw = p.read_bytes()
            h.update(b"file\0" + rel.encode("utf-8") + b"\0" + raw + b"\0")
            if p in css_fixed:
                _walk_css_imports(
                    deck_dir,
                    raw.decode("utf-8", errors="replace"),
                    (),
                    imported_css,
                    walked_css,
                    0,
                    css_budget,
                )

    notes_p = deck_dir / "notes.yaml"
    notes_dict: dict | None = None
    notes_raw: bytes | None = None
    if notes_p.is_file():
        notes_raw = notes_p.read_bytes()
        try:
            loaded = load_yaml_strict(notes_raw.decode("utf-8", errors="replace"))
            if isinstance(loaded, dict):
                notes_dict = loaded
        except Exception:
            notes_dict = None

    try:
        deck_root = deck_dir.resolve()
    except (OSError, RuntimeError, ValueError):
        deck_root = None

    for sid in _active_slide_ids(root):
        for ext in (".html", ".css"):
            sp = _resolve_deck_file(deck_dir, "slides", f"{sid}{ext}")
            if sp is not None:
                raw = sp.read_bytes()
                h.update(f"slide\0{sid}{ext}\0".encode("utf-8") + raw + b"\0")
                txt = raw.decode("utf-8", errors="replace")
                if ext == ".css":
                    _walk_css_imports(deck_dir, txt, (), imported_css, walked_css, 0, css_budget)
                elif deck_root is not None:
                    ext_parser = _SlideStylesheetExtractor()
                    ext_parser.feed(txt)
                    ext_parser.close()
                    for href in ext_parser.links:
                        rel = _normalize_local_asset(href, unescape=False)
                        if not rel:
                            continue
                        res = _resolve_deck_asset_with_url(deck_dir, rel, base_url_parts=())
                        if res is None:
                            continue
                        target_path, logical_parts = res
                        child_base = logical_parts[:-1]
                        state = (target_path, child_base)
                        if state in walked_css or css_budget[0] <= 0:
                            continue
                        css_budget[0] -= 1
                        walked_css.add(state)
                        try:
                            rel_key = target_path.relative_to(deck_root).as_posix()
                        except ValueError:
                            continue
                        imported_css[target_path] = rel_key
                        child_css = target_path.read_text(encoding="utf-8", errors="replace")
                        _walk_css_imports(deck_dir, child_css, child_base, imported_css, walked_css, 1, css_budget)
                    for style_txt in ext_parser.styles:
                        _walk_css_imports(deck_dir, style_txt, (), imported_css, walked_css, 0, css_budget)
        part_p = _resolve_deck_file(deck_dir, "notes_parts", f"{sid}.yaml")
        if part_p is not None:
            h.update(f"notes_part\0{sid}\0".encode("utf-8") + part_p.read_bytes() + b"\0")
        elif notes_dict is not None:
            if sid in notes_dict:
                h.update(f"notes_yaml\0{sid}\0".encode("utf-8"))
                _hash_canonical(h, notes_dict[sid])
                h.update(b"\0")
        elif notes_raw is not None:
            h.update(f"notes_yaml_raw\0{sid}\0".encode("utf-8") + notes_raw + b"\0")

    for target_path, rel_key in sorted(imported_css.items(), key=lambda kv: kv[1]):
        h.update(b"css_import\0" + rel_key.encode("utf-8") + b"\0" + target_path.read_bytes() + b"\0")

    return h.hexdigest()


def build(out_html=None):
    tok = load_yaml(DECK / "tokens.json")
    if not isinstance(tok, dict):
        sys.exit(f"deck/tokens.json: expected mapping, got {type(tok).__name__}")
    spec = load_yaml(DECK / "spec.yaml")
    if not isinstance(spec, dict) or not isinstance(spec.get("meta"), dict) or not isinstance(spec.get("slides"), list):
        sys.exit("deck/spec.yaml: expected mapping with 'meta' mapping and 'slides' list")
    raw_notes = load_yaml(DECK / "notes.yaml", required=False)
    if raw_notes is not None and not isinstance(raw_notes, dict):
        sys.exit(f"deck/notes.yaml: expected mapping, got {type(raw_notes).__name__}")
    notes = dict(raw_notes) if isinstance(raw_notes, dict) else {}
    for part in sorted((DECK / "notes_parts").glob("*.yaml")):
        try:
            d = load_yaml_strict(part.read_text())
        except yaml.YAMLError as e:
            warn(f"notes_parts/{part.name}: YAML error {e}")
            continue
        if d is None:
            d = {}
        elif isinstance(d, dict) and part.stem in d:
            inner = d[part.stem]
            if not isinstance(inner, dict):
                warn(f"notes_parts/{part.name}: '{part.stem}' must be a mapping, got {type(inner).__name__}")
                notes[part.stem] = {}
                continue
            d = inner
        if not isinstance(d, dict):
            warn(f"notes_parts/{part.name}: expected mapping, got {type(d).__name__}")
            notes[part.stem] = {}
        else:
            notes[part.stem] = d
    meta = spec["meta"]
    chapters = spec.get("chapters", {})
    if not isinstance(chapters, dict):
        chapters = {}
    slides = []
    for raw_sl in spec["slides"]:
        if not isinstance(raw_sl, dict) or not isinstance(raw_sl.get("id"), str) or not raw_sl["id"].strip():
            sys.exit("deck/spec.yaml: every slide must be a mapping with a non-empty string 'id'")
        sl = dict(raw_sl)
        raw_steps = sl.get("steps", 1)
        steps_int = _parse_steps(raw_steps)
        if steps_int is None:
            sys.exit(f"deck/spec.yaml: slide '{sl['id']}' has invalid steps {raw_steps!r} (expected integer >= 1)")
        sl["steps"] = steps_int
        slides.append(sl)
    ids = [s["id"] for s in slides]
    if len(set(ids)) != len(ids):
        sys.exit("duplicate slide ids in spec.yaml")

    for sl in slides:
        sid = sl["id"]
        raw_n = notes.get(sid)
        if raw_n is not None and not isinstance(raw_n, dict):
            warn(f"{sid}: malformed notes entry (expected mapping, got {type(raw_n).__name__})")
            notes[sid] = {}

    global TOP_TAG
    TOP_TAG = meta.get("tag", "")
    display = load_metric_font([
        ROOT / "assets/fonts/InstrumentSerif-Regular.ttf",
        Path("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"),
        Path("/System/Library/Fonts/Supplemental/Times New Roman.ttf"),
    ], avg_advance=0.46)
    text_reg = load_metric_font([
        ROOT / "assets/fonts/IBMPlexSans-Regular.ttf",
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ], avg_advance=0.52)
    text_semi = load_metric_font([
        ROOT / "assets/fonts/IBMPlexSans-SemiBold.ttf",
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ], avg_advance=0.55)
    st = tok["stage"]

    photos = photo_copies()
    if photos:
        print(f"photos: {photos} web copies written")

    groups, gindex, used = cite_groups(slides, notes, bib_keys())
    intext, refs = render_citations(groups, used)

    ref_ids = [s["id"] for s in slides if s["kind"] == "references"]
    ref_pages, overflow = paginate_refs(refs, ref_ids, text_reg, st["w"], st["margin_x"])
    if overflow > 0:
        warn(f"references overflow by ~{overflow:.0f} px (add another refs slide)")

    # Chapter position mapping (excluding cover and references)
    chap_members = {}
    for sl in slides:
        if sl["kind"] in ("cover", "references"):
            continue
        c = sl.get("chapter", 0)
        chap_members.setdefault(c, []).append(sl["id"])

    total = len(slides)
    out_slides, data_slides, css_parts = [], [], []
    for i, sl in enumerate(slides, start=1):
        sid = sl["id"]
        sl["steps"] = int(sl.get("steps", 1))
        raw_n = notes.get(sid)
        if raw_n is not None and not isinstance(raw_n, dict):
            warn(f"{sid}: malformed notes entry (expected mapping, got {type(raw_n).__name__})")
            n = {}
        else:
            n = raw_n or {}
        ctx = Ctx()
        ctx.meta, ctx.note, ctx.display = meta, n, display
        ctx.number, ctx.total, ctx.ref_pages = i, total, ref_pages
        ctx.eyebrow = n.get("eyebrow", sl.get("eyebrow"))
        ctx.title = n.get("title", sl.get("title"))
        ctx.title_plain = plain(ctx.title or meta["title"])

        ch = sl.get("chapter", 0)
        ctx.chapter_label = (chapters.get(ch) or {}).get("label", "")
        members = chap_members.get(ch, [])
        ctx.chapter_pos = (members.index(sid) + 1) if sid in members else 0
        ctx.chapter_total = len(members)

        if ctx.title and sl["kind"] not in ("cover", "references", "divider", "thanks"):
            if words(ctx.title) > 7:
                warn(f"{sid}: title has {words(ctx.title)} words (aim <= 6)")
            w = text_semi.width(plain(ctx.title), tok["size"]["l"], -0.01)
            if w > st["w"] - 2 * st["margin_x"] - 260:
                warn(f"{sid}: title is {w:.0f}px wide; may crowd top-right brand mark")

        raw_nl = n.get("notes")
        if raw_nl is not None and not isinstance(raw_nl, list):
            warn(f"{sid}: malformed notes (expected list, got {type(raw_nl).__name__})")
            nl = []
        else:
            nl = list(raw_nl or [])
        if len(nl) != sl["steps"]:
            if nl:
                warn(f"{sid}: {len(nl)} notes for {sl['steps']} steps")
            nl = (nl + [[f"▸ {sid} step {k}"] for k in range(len(nl) + 1, sl["steps"] + 1)])[:sl["steps"]]

        cites = [intext[gindex[(sid, s)]] if (sid, s) in gindex else "" for s in range(1, sl["steps"] + 1)]
        ctx.cite_keys = [groups[gindex[(sid, s)]] if (sid, s) in gindex else [] for s in range(1, sl["steps"] + 1)]

        builder = BUILDERS.get(sl["kind"], build_frame)
        rendered_slide = builder(sl, ctx, cites)
        out_slides.append(rendered_slide)

        css_text = ""
        raw_css_p = DECK / "slides" / f"{sid}.css"
        if os.path.lexists(raw_css_p):
            css_p = _resolve_deck_file(DECK, "slides", f"{sid}.css")
            if css_p is None:
                warn(f"{sid}: slides/{sid}.css escapes deck root or is not a regular file")
            else:
                css_text = css_p.read_text(encoding="utf-8", errors="replace")
                check_scoped_css(sid, css_text)
                css = _strip_css_comments(css_text)
                css = re.sub(r"\n[ \t\r\f]*\n(?:[ \t\r\f]*\n)+", "\n\n", css).strip()
                if "</style" in css.lower():
                    warn(f"{sid}: slides/{sid}.css contains '</style'; cannot inline into <style>")
                else:
                    css_parts.append(f"{css}\n")
        check_nul_asset_refs(sid, rendered_slide, css_text)

        data_slides.append({"id": sid, "kind": sl["kind"], "title": plain(ctx.title or meta["title"]),
                            "steps": sl["steps"], "notes": nl})

    write_references_md(used if refs else [])
    copied = copy_assets()
    data = (
        json.dumps({"title": meta["title"], "presenter": meta["presenter"], "org": meta["org"],
                    "slides": data_slides}, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    page = PAGE.format(lang=esc(meta.get("lang", "en")), brand_mode=esc(meta.get("brand_mode", tok.get("brand_mode", "editorial-light"))),
                       source_sha256=compute_deck_source_sha256(ROOT),
                       title=esc(f'{meta["title"]} | {meta["subtitle"]}'),
                       tokens=tokens_css(tok), slide_css="\n".join(css_parts),
                       slides="\n\n".join(out_slides), data=data)
    write_atomic(out_html or (DECK / "index.html"), page)
    steps = sum(s["steps"] for s in slides)
    print(f"deck/index.html: {total} slides, {steps} steps, {len(refs)} references, {copied} assets copied, {len(WARNINGS)} warnings")
    return page


MIME = {
    ".ttf": "font/ttf",
    ".otf": "font/otf",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".webm": "video/webm",
    ".mp4": "video/mp4",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".avif": "image/avif",
    ".css": "text/css",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
}


def _split_local_asset(raw_url: str, unescape: bool = True) -> tuple[str, str] | None:
    s = (html.unescape(raw_url) if unescape else str(raw_url)).strip()
    if not s or s.startswith("#") or s.startswith("//"):
        return None
    if re.match(r"^[a-z][a-z0-9+.-]*:", s, re.I):
        return None
    if "#" in s:
        before_hash, frag_body = s.split("#", 1)
        fragment = "#" + frag_body
    else:
        before_hash, fragment = s, ""
    path_only = before_hash.split("?", 1)[0].strip()
    norm = path_only.replace("\\", "/")
    while norm.startswith("./") and len(norm) > 2:
        norm = norm[2:]
    return (norm, fragment) if norm else None


def _normalize_local_asset(raw_url: str, unescape: bool = True) -> str | None:
    res = _split_local_asset(raw_url, unescape=unescape)
    return res[0] if res else None


def _quote_html_attr(val: str) -> str:
    escaped = val.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    return f'"{escaped}"'


def _escape_css_string(val: str) -> str:
    return (
        val.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("<", "\\3c ")
        .replace("\n", "\\a ")
        .replace("\r", "\\d ")
        .replace("\f", "\\c ")
    )


def _format_css_url(uri: str, unquoted: bool = False) -> str:
    if unquoted and not any(c in uri for c in ('"', "'", "(", ")", "<", "\\", " ", "\t", "\n", "\r", "\f")):
        return f"url({uri})"
    return f'url("{_escape_css_string(uri)}")'


_MANIFEST_TOP_URL_FIELDS = ("start_url", "scope", "id")
_MANIFEST_OBJ_URL_FIELDS = (
    ("serviceworker", ("src", "scope")),
    ("share_target", ("action",)),
    ("note_taking", ("new_note_url",)),
    ("lock_screen", ("start_url",)),
    ("side_panel", ("default_path",)),
)
_MANIFEST_LIST_URL_FIELDS = (
    ("icons", ("src",), ()),
    ("screenshots", ("src",), ()),
    ("shortcuts", ("url",), (("icons", ("src",)),)),
    ("protocol_handlers", ("url",), ()),
    ("file_handlers", ("action",), (("icons", ("src",)),)),
    ("related_applications", ("url",), ()),
    ("scope_extensions", ("origin",), ()),
    ("widgets", ("ms_ac_template", "data"), (("icons", ("src",)), ("screenshots", ("src",)))),
)
_MANIFEST_LOCALIZED_LIST_FIELDS = (
    ("icons_localized", ("src",), ()),
    ("screenshots_localized", ("src",), ()),
    ("shortcuts_localized", ("url",), (("icons", ("src",)),)),
)


_DNS_LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
_WHATWG_FORBIDDEN_HOST_CHARS = frozenset(' #/:<>?@[\\]^|%"')


def _reject_json_constant(token: str):
    raise ValueError(f"invalid JSON constant {token!r}")


def _is_valid_whatwg_http_host(host_part: str) -> bool:
    if not host_part:
        return False
    if any(ord(c) <= 0x1F or ord(c) == 0x7F or c.isspace() for c in host_part):
        return False
    if host_part.startswith("[") or host_part.endswith("]"):
        if not (host_part.startswith("[") and host_part.endswith("]")):
            return False
        inner = host_part[1:-1]
        if not inner or "%" in inner or any(c not in "0123456789abcdefABCDEF:." for c in inner):
            return False
        try:
            ipaddress.IPv6Address(inner)
        except ValueError:
            return False
        return True
    if any(c in _WHATWG_FORBIDDEN_HOST_CHARS for c in host_part):
        return False
    stripped = host_part[:-1] if host_part.endswith(".") else host_part
    if not stripped or stripped.startswith(".") or ".." in stripped:
        return False
    labels = stripped.split(".")
    last = labels[-1]
    if last.isascii() and (
        last.isdigit()
        or (len(last) >= 2 and last[:2].lower() == "0x" and all(c in "0123456789abcdefABCDEF" for c in last[2:]))
    ):
        try:
            ipaddress.IPv4Address(stripped)
        except ValueError:
            return False
        return True
    check_labels = labels[1:] if (labels[0] == "*" and len(labels) >= 2) else labels
    ascii_labels: list[str] = []
    for label in check_labels:
        if not label:
            return False
        if label.isascii():
            alabel = label
        else:
            try:
                alabel = label.encode("idna").decode("ascii")
            except UnicodeError:
                return False
        if not _DNS_LABEL_RE.fullmatch(alabel):
            return False
        ascii_labels.append(alabel)
    return len(".".join(ascii_labels)) <= 253


def _is_allowed_manifest_url(raw: str) -> bool:
    if not isinstance(raw, str):
        return False
    s = raw.strip(_ASCII_WS)
    if not s or any(ord(c) < 0x20 or ord(c) == 0x7F for c in s):
        return False
    low = s.lower()
    if low.startswith("data:"):
        return "," in s[5:].split("#", 1)[0]
    if not (low.startswith("http://") or low.startswith("https://")):
        return False
    try:
        parsed = urllib.parse.urlsplit(s)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False
    if any(c.isspace() or c == "\\" or ord(c) <= 0x1F or ord(c) == 0x7F for c in parsed.netloc):
        return False
    hostport = parsed.netloc.rsplit("@", 1)[-1]
    if not hostport:
        return False
    if hostport.startswith("["):
        close_idx = hostport.find("]")
        if close_idx == -1:
            return False
        host_part = hostport[: close_idx + 1]
        rest = hostport[close_idx + 1 :]
        if rest:
            if not rest.startswith(":"):
                return False
            port_str = rest[1:]
        else:
            port_str = ""
    else:
        if ":" in hostport:
            host_part, port_str = hostport.split(":", 1)
            if ":" in port_str:
                return False
        else:
            host_part, port_str = hostport, ""
    if port_str:
        if not (port_str.isascii() and port_str.isdigit()):
            return False
        sig_port = port_str.lstrip("0") or "0"
        if len(sig_port) > 5 or int(sig_port) > 65535:
            return False
    return _is_valid_whatwg_http_host(host_part)


def _validate_manifest_url_value(field_path: str, val, errors: list[str]) -> None:
    if not isinstance(val, str):
        errors.append(f"manifest field '{field_path}' has non-string URL {val!r}")
    elif not _is_allowed_manifest_url(val):
        errors.append(f"manifest field '{field_path}' has unsupported relative or invalid URL {val!r}")


def _validate_manifest_obj_list(
    field_path: str,
    items,
    url_keys: tuple[str, ...],
    nested_lists: tuple[tuple[str, tuple[str, ...]], ...],
    errors: list[str],
) -> None:
    if not isinstance(items, list):
        errors.append(f"manifest field '{field_path}' must be a JSON array, got {type(items).__name__}")
        return
    for idx, item in enumerate(items):
        item_path = f"{field_path}[{idx}]"
        if not isinstance(item, dict):
            errors.append(f"manifest field '{item_path}' must be a JSON object, got {type(item).__name__}")
            continue
        for k in url_keys:
            if k in item:
                _validate_manifest_url_value(f"{item_path}.{k}", item[k], errors)
        for nk, nkeys in nested_lists:
            if nk in item:
                _validate_manifest_obj_list(f"{item_path}.{nk}", item[nk], nkeys, (), errors)


def _validate_manifest_bytes(raw_bytes: bytes) -> list[str]:
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return [f"invalid UTF-8 ({exc.reason})"]
    try:
        data = json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError, RecursionError) as exc:
        return [f"invalid JSON ({exc})"]
    if not isinstance(data, dict):
        return [f"manifest root must be a JSON object, got {type(data).__name__}"]
    errors: list[str] = []
    for key in _MANIFEST_TOP_URL_FIELDS:
        if key in data:
            _validate_manifest_url_value(key, data[key], errors)
    for obj_key, sub_keys in _MANIFEST_OBJ_URL_FIELDS:
        if obj_key in data:
            obj = data[obj_key]
            if not isinstance(obj, dict):
                errors.append(f"manifest field '{obj_key}' must be a JSON object, got {type(obj).__name__}")
            else:
                for sub in sub_keys:
                    if sub in obj:
                        _validate_manifest_url_value(f"{obj_key}.{sub}", obj[sub], errors)
    if "tab_strip" in data:
        ts = data["tab_strip"]
        if not isinstance(ts, dict):
            errors.append(f"manifest field 'tab_strip' must be a JSON object, got {type(ts).__name__}")
        else:
            for tab_key, nested_lists in (("home_tab", (("icons", ("src",)),)), ("new_tab_button", ())):
                if tab_key in ts:
                    tv = ts[tab_key]
                    if isinstance(tv, dict):
                        if "url" in tv:
                            _validate_manifest_url_value(f"tab_strip.{tab_key}.url", tv["url"], errors)
                        for nk, nkeys in nested_lists:
                            if nk in tv:
                                _validate_manifest_obj_list(f"tab_strip.{tab_key}.{nk}", tv[nk], nkeys, (), errors)
                    elif tv != "auto":
                        errors.append(
                            f"manifest field 'tab_strip.{tab_key}' must be a JSON object or 'auto', got {type(tv).__name__}"
                        )
    for list_key, url_keys, nested_lists in _MANIFEST_LIST_URL_FIELDS:
        if list_key in data:
            _validate_manifest_obj_list(list_key, data[list_key], url_keys, nested_lists, errors)
    for loc_key, url_keys, nested_lists in _MANIFEST_LOCALIZED_LIST_FIELDS:
        if loc_key in data:
            loc_map = data[loc_key]
            if not isinstance(loc_map, dict):
                errors.append(f"manifest field '{loc_key}' must be a JSON object, got {type(loc_map).__name__}")
            else:
                for locale, loc_val in loc_map.items():
                    _validate_manifest_obj_list(f"{loc_key}.{locale}", loc_val, url_keys, nested_lists, errors)
    return errors


def _resolve_data_uri(
    rel: str,
    base_url_parts: tuple[str, ...] = (),
    seen: frozenset[tuple[str, ...]] = frozenset(),
    default_mime: str = "application/octet-stream",
    is_stylesheet: bool = False,
    is_script: bool = False,
    is_manifest: bool = False,
    memo: dict[tuple[tuple[str, ...], Path], tuple[str, int]] | None = None,
    budget: list[int] | None = None,
    abort_flag: list[bool] | None = None,
) -> tuple[str | None, str | None, int | None]:
    res = _resolve_deck_asset_with_url(DECK, rel, base_url_parts=base_url_parts)
    if res is None:
        return None, "missing", None
    f, logical_parts = res
    logical_ext = _logical_url_ext(logical_parts)
    is_css = (is_stylesheet or (logical_ext == ".css")) and not is_manifest
    allow_empty = is_css or is_script or ((logical_ext in EMPTY_ALLOWED_EXTS) and not is_manifest)
    if f.stat().st_size == 0 and not allow_empty:
        return None, "empty asset", None
    if is_manifest:
        raw_bytes = f.read_bytes()
        manifest_errors = _validate_manifest_bytes(raw_bytes)
        if manifest_errors:
            for msg in manifest_errors[:10]:
                warn(f"export: {rel} {msg}")
            return None, "already_warned", None
        return "data:application/manifest+json;base64," + base64.b64encode(raw_bytes).decode(), None, None
    if is_css:
        if abort_flag is None:
            abort_flag = [False]
        cycle_key = tuple(urllib.parse.unquote(p) for p in logical_parts)
        if cycle_key in seen:
            warn(f"export: cyclic CSS @import '{rel}'")
            return None, "already_warned", None
        if len(seen) >= MAX_CSS_IMPORT_DEPTH:
            warn(f"export: CSS @import depth limit exceeded '{rel}'")
            abort_flag[0] = True
            return None, "already_warned", None
        if memo is None:
            memo = {}
        if budget is None:
            budget = [MAX_CSS_IMPORT_NODES]
        cache_key = (cycle_key, f)
        if cache_key in memo:
            cached_uri, cached_depth = memo[cache_key]
            if len(seen) + cached_depth >= MAX_CSS_IMPORT_DEPTH:
                warn(f"export: CSS @import depth limit exceeded '{rel}'")
                abort_flag[0] = True
                return None, "already_warned", None
            return cached_uri, None, cached_depth
        if budget[0] <= 0:
            warn(f"export: CSS @import expansion limit exceeded '{rel}'")
            abort_flag[0] = True
            return None, "already_warned", None
        budget[0] -= 1
        warn_before = len(WARNINGS)
        css_inlined, max_child_depth = _inline_css_urls_with_depth(
            f.read_text(encoding="utf-8", errors="replace"),
            base_url_parts=logical_parts[:-1],
            seen=seen | {cycle_key},
            memo=memo,
            budget=budget,
            abort_flag=abort_flag,
        )
        if abort_flag[0]:
            return None, "already_warned", None
        css_bytes = css_inlined.encode("utf-8")
        if len(css_bytes) > MAX_CSS_INLINE_BYTES:
            warn(f"export: CSS @import size limit exceeded '{rel}'")
            abort_flag[0] = True
            return None, "already_warned", None
        uri = "data:text/css;base64," + base64.b64encode(css_bytes).decode()
        subtree_depth = max_child_depth + 1
        if len(WARNINGS) == warn_before:
            memo[cache_key] = (uri, subtree_depth)
        return uri, None, subtree_depth
    mime = MIME.get(logical_ext, "text/javascript" if is_script else default_mime)
    return f"data:{mime};base64," + base64.b64encode(f.read_bytes()).decode(), None, None


def data_uri(
    rel: str,
    base_url_parts: tuple[str, ...] = (),
    seen: frozenset[tuple[str, ...]] = frozenset(),
    default_mime: str = "application/octet-stream",
    is_stylesheet: bool = False,
    is_script: bool = False,
    is_manifest: bool = False,
) -> str | None:
    uri, _err, _depth = _resolve_data_uri(
        rel,
        base_url_parts=base_url_parts,
        seen=seen,
        default_mime=default_mime,
        is_stylesheet=is_stylesheet,
        is_script=is_script,
        is_manifest=is_manifest,
    )
    return uri


def _inline_css_urls_with_depth(
    css_text: str,
    unquoted: bool = False,
    base_url_parts: tuple[str, ...] = (),
    seen: frozenset[tuple[str, ...]] = frozenset(),
    memo: dict[tuple[tuple[str, ...], Path], tuple[str, int]] | None = None,
    budget: list[int] | None = None,
    abort_flag: list[bool] | None = None,
) -> tuple[str, int]:
    spans = _iter_css_url_spans(css_text)
    if not spans:
        return css_text, -1
    if memo is None:
        memo = {}
    if budget is None:
        budget = [MAX_CSS_IMPORT_NODES]
    if abort_flag is None:
        abort_flag = [False]
    out: list[str] = []
    out_chars = 0
    last = 0
    max_child_depth = -1

    def _push(seg: str) -> bool:
        nonlocal out_chars
        out.append(seg)
        out_chars += len(seg)
        if out_chars > MAX_CSS_INLINE_BYTES:
            warn("export: CSS @import size limit exceeded")
            abort_flag[0] = True
            return False
        return True

    for start, end, kind, raw_url in spans:
        if not _push(css_text[last:start]):
            return css_text, max_child_depth
        split_res = _split_local_asset(raw_url, unescape=False)
        if not split_res:
            if not _push(css_text[start:end]):
                return css_text, max_child_depth
        elif _has_nul_byte(raw_url):
            warn(f"export: {split_res[0]} contains NUL byte")
            if not _push(css_text[start:end]):
                return css_text, max_child_depth
        else:
            rel, frag = split_res
            uri, err, child_depth = _resolve_data_uri(
                rel,
                base_url_parts=base_url_parts,
                seen=seen,
                is_stylesheet=(kind in ("import_str", "import_url")),
                memo=memo,
                budget=budget,
                abort_flag=abort_flag,
            )
            if abort_flag[0]:
                return css_text, max_child_depth
            if child_depth is not None and child_depth > max_child_depth:
                max_child_depth = child_depth
            if not uri:
                if err != "already_warned":
                    warn(f"export: {rel} {err}")
                if not _push(css_text[start:end]):
                    return css_text, max_child_depth
            elif kind in ("import_str", "image_set_str"):
                if not _push(f'"{_escape_css_string(uri + frag)}"'):
                    return css_text, max_child_depth
            else:
                if not _push(_format_css_url(uri + frag, unquoted=unquoted)):
                    return css_text, max_child_depth
        last = end
    if not _push(css_text[last:]):
        return css_text, max_child_depth
    return "".join(out), max_child_depth


def _inline_css_urls(
    css_text: str,
    unquoted: bool = False,
    base_url_parts: tuple[str, ...] = (),
    seen: frozenset[tuple[str, ...]] = frozenset(),
    memo: dict[tuple[tuple[str, ...], Path], tuple[str, int]] | None = None,
    budget: list[int] | None = None,
    abort_flag: list[bool] | None = None,
) -> str:
    inlined, _ = _inline_css_urls_with_depth(
        css_text,
        unquoted=unquoted,
        base_url_parts=base_url_parts,
        seen=seen,
        memo=memo,
        budget=budget,
        abort_flag=abort_flag,
    )
    return inlined


def _rewrite_srcset(
    decoded: str,
    memo: dict[tuple[tuple[str, ...], Path], tuple[str, int]] | None = None,
    budget: list[int] | None = None,
) -> tuple[str, bool]:
    spans = _iter_html_srcset_urls(decoded)
    if not spans:
        return decoded, False
    edits: list[tuple[int, int, str]] = []
    for u_start, u_end, raw_url in spans:
        split_res = _split_local_asset(raw_url, unescape=False)
        if not split_res:
            continue
        rel, frag = split_res
        if _has_nul_byte(raw_url):
            warn(f"export: {rel} contains NUL byte")
            continue
        uri, err, _depth = _resolve_data_uri(rel, memo=memo, budget=budget)
        if not uri:
            if err != "already_warned":
                warn(f"export: {rel} {err}")
            continue
        edits.append((u_start, u_end, uri + frag))
    if not edits:
        return decoded, False
    return _apply_text_edits(decoded, edits), True


def _build_line_offsets(text: str) -> list[int]:
    offs = [0]
    i = 0
    while True:
        j = text.find("\n", i)
        if j == -1:
            break
        offs.append(j + 1)
        i = j + 1
    return offs


def _apply_text_edits(text: str, edits: list[tuple[int, int, str]]) -> str:
    if not edits:
        return text
    out: list[str] = []
    last = 0
    for start, end, repl in sorted(edits, key=lambda e: e[0]):
        out.append(text[last:start])
        out.append(repl)
        last = end
    out.append(text[last:])
    return "".join(out)


class _ExportHtmlRewriter(HTMLParser):
    def __init__(self, src: str):
        super().__init__(convert_charrefs=True)
        self.src = src
        self.offs = _build_line_offsets(src)
        self.edits: list[tuple[int, int, str]] = []
        self._in_script = 0
        self._style_start: int | None = None
        self._css_memo: dict[tuple[tuple[str, ...], Path], tuple[str, int]] = {}
        self._css_budget: list[int] = [MAX_CSS_IMPORT_NODES]

    def _off(self) -> int:
        ln, col = self.getpos()
        return self.offs[ln - 1] + col

    def handle_starttag(self, tag, attrs):
        if self._in_script > 0 or self._style_start is not None:
            return
        low_tag = tag.lower()
        tag_start = self._off()
        raw_tag = self.get_starttag_text() or ""
        tag_end = tag_start + len(raw_tag)
        if low_tag == "style":
            self._style_start = tag_end
            return
        if not raw_tag:
            if low_tag == "script":
                self._in_script += 1
            return
        parsed_attrs = _scan_html_tag_attrs(raw_tag)
        if not parsed_attrs:
            if low_tag == "script":
                self._in_script += 1
            return

        rel_val = None
        if low_tag == "link":
            for name, _vs, _ve, _q, raw_val in parsed_attrs:
                if name == "rel":
                    rel_val = html.unescape(raw_val)
                    break
        link_is_asset = _is_asset_link_rel(rel_val)
        link_is_stylesheet = _is_stylesheet_link_rel(rel_val)
        link_is_manifest = _is_manifest_link_rel(rel_val)

        seen_names: set[str] = set()
        intra_edits: list[tuple[int, int, str]] = []
        for name, vstart, vend, q, raw_val in parsed_attrs:
            if name in seen_names:
                continue
            seen_names.add(name)
            if low_tag == "source" and name == "src":
                decoded = html.unescape(raw_val)
                split_res = _split_local_asset(decoded, unescape=False)
                if split_res:
                    rel, frag = split_res
                    if _has_nul_byte(decoded):
                        warn(f"export: {rel} contains NUL byte; source dropped")
                        self.edits.append((tag_start, tag_end, ""))
                        return
                    uri, err, _depth = _resolve_data_uri(rel, memo=self._css_memo, budget=self._css_budget)
                    if not uri:
                        if err != "already_warned":
                            warn(f"export: {rel} {err or 'missing or empty'}; source dropped")
                        self.edits.append((tag_start, tag_end, ""))
                        return
                    intra_edits.append((vstart, vend, _quote_html_attr(uri + frag)))
            elif low_tag == "iframe" and name == "src":
                decoded = html.unescape(raw_val)
                split_res = _split_local_asset(decoded, unescape=False)
                if split_res:
                    rel, _frag = split_res
                    if _has_nul_byte(decoded):
                        warn(f"export: {rel} contains NUL byte")
                    else:
                        warn(f'export: local <iframe src="{rel}"> subdocuments are unsupported in single-file offline export')
                continue
            elif low_tag == "use" and name in ("href", "xlink:href"):
                decoded = html.unescape(raw_val)
                stripped = decoded.strip()
                if stripped and not stripped.startswith("#"):
                    if _has_nul_byte(decoded):
                        warn(f"export: {stripped} contains NUL byte")
                    else:
                        warn(f'export: external SVG <use {name}="{stripped}"> is unsupported in single-file offline export')
                continue
            elif (
                name in ("src", "poster")
                or (name == "data" and low_tag == "object")
                or (name == "href" and ((low_tag == "link" and link_is_asset) or low_tag == "image"))
                or (name == "xlink:href" and low_tag == "image")
            ):
                decoded = html.unescape(raw_val)
                split_res = _split_local_asset(decoded, unescape=False)
                if split_res:
                    rel, frag = split_res
                    if _has_nul_byte(decoded):
                        warn(f"export: {rel} contains NUL byte")
                        continue
                    uri, err, _depth = _resolve_data_uri(
                        rel,
                        default_mime="text/javascript" if (low_tag == "script" and name == "src") else "application/octet-stream",
                        is_stylesheet=(low_tag == "link" and name == "href" and link_is_stylesheet),
                        is_script=(low_tag == "script" and name == "src"),
                        is_manifest=(low_tag == "link" and name == "href" and link_is_manifest),
                        memo=self._css_memo,
                        budget=self._css_budget,
                    )
                    if not uri:
                        if err != "already_warned":
                            warn(f"export: {rel} {err}")
                        continue
                    intra_edits.append((vstart, vend, _quote_html_attr(uri + frag)))
            elif (name == "srcset" and low_tag in ("img", "source")) or (
                name == "imagesrcset" and low_tag == "link" and link_is_asset
            ):
                decoded = html.unescape(raw_val)
                rewritten, changed = _rewrite_srcset(decoded, memo=self._css_memo, budget=self._css_budget)
                if changed:
                    intra_edits.append((vstart, vend, _quote_html_attr(rewritten)))
            elif name == "style":
                decoded = html.unescape(raw_val)
                inlined = _inline_css_urls(decoded, unquoted=True, memo=self._css_memo, budget=self._css_budget)
                if inlined != decoded:
                    out_q = q if q in ('"', "'") else '"'
                    escaped = inlined.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    if out_q == '"':
                        escaped = escaped.replace('"', "&quot;")
                    else:
                        escaped = escaped.replace("'", "&#39;")
                    intra_edits.append((vstart, vend, out_q + escaped + out_q))
        if intra_edits:
            self.edits.append((tag_start, tag_end, _apply_text_edits(raw_tag, intra_edits)))
        if low_tag == "script":
            self._in_script += 1

    def handle_endtag(self, tag):
        low_tag = tag.lower()
        if low_tag == "script" and self._in_script > 0:
            self._in_script -= 1
        elif low_tag == "style" and self._style_start is not None:
            end_off = self._off()
            if end_off >= self._style_start:
                raw_css = self.src[self._style_start:end_off]
                inlined_css = _inline_css_urls(raw_css, memo=self._css_memo, budget=self._css_budget)
                if inlined_css != raw_css:
                    self.edits.append((self._style_start, end_off, inlined_css))
            self._style_start = None


class _ExportLeftoverChecker(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.leftovers: list[str] = []
        self._in_script = 0
        self._in_style = 0
        self._style_buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if self._in_script > 0 or self._in_style > 0:
            return
        low_tag = tag.lower()
        if low_tag == "style":
            self._in_style += 1
            self._style_buf = []
            return
        rel_val = None
        if low_tag == "link":
            for k, v in attrs:
                if k and k.lower() == "rel":
                    rel_val = v
                    break
        link_is_asset = _is_asset_link_rel(rel_val)
        seen_names: set[str] = set()
        for k, v in attrs:
            if not k or v is None:
                continue
            lk = k.lower()
            if lk in seen_names:
                continue
            seen_names.add(lk)
            if (
                lk in ("src", "poster")
                or (lk == "data" and low_tag == "object")
                or (lk == "href" and ((low_tag == "link" and link_is_asset) or low_tag in ("image", "use")))
                or (lk == "xlink:href" and low_tag in ("image", "use"))
            ):
                rel = _normalize_local_asset(v, unescape=False)
                if rel:
                    self.leftovers.append(rel)
            elif (lk == "srcset" and low_tag in ("img", "source")) or (
                lk == "imagesrcset" and low_tag == "link" and link_is_asset
            ):
                for _, _, cand in _iter_html_srcset_urls(v):
                    rel = _normalize_local_asset(cand, unescape=False)
                    if rel:
                        self.leftovers.append(rel)
            elif lk == "style":
                for raw_url in _extract_css_urls(v):
                    rel = _normalize_local_asset(raw_url, unescape=False)
                    if rel:
                        self.leftovers.append(rel)
        if low_tag == "script":
            self._in_script += 1

    def handle_data(self, data):
        if self._in_style > 0 and self._in_script == 0:
            self._style_buf.append(data)

    def handle_endtag(self, tag):
        low_tag = tag.lower()
        if low_tag == "script" and self._in_script > 0:
            self._in_script -= 1
        elif low_tag == "style" and self._in_style > 0:
            self._in_style -= 1
            if self._in_style == 0:
                for raw_url in _extract_css_urls("".join(self._style_buf)):
                    rel = _normalize_local_asset(raw_url, unescape=False)
                    if rel:
                        self.leftovers.append(rel)
                self._style_buf = []


def _resolve_default_export_dir(root: Path, *parts: str) -> Path:
    root_real = root.resolve()
    cur = root_real
    for part in parts:
        cand = cur / part
        resolved = cand.resolve(strict=False)
        if resolved == root_real or not resolved.is_relative_to(root_real):
            raise ValueError(f"default export directory '{cand}' escapes deck root '{root_real}'")
        if os.path.lexists(cand):
            if cand.is_symlink():
                if not cand.exists():
                    raise ValueError(f"default export directory '{cand}' is a broken or cyclic symlink")
                resolved_strict = cand.resolve(strict=True)
                if resolved_strict == root_real or not resolved_strict.is_relative_to(root_real):
                    raise ValueError(f"default export directory '{cand}' escapes deck root '{root_real}'")
                resolved = resolved_strict
            if not resolved.is_dir():
                raise ValueError(f"default export directory '{cand}' is not a directory")
        cur = resolved
    return cur


def _safe_unlink(path: Path, allowed_root: Path | None = None) -> None:
    try:
        parent_raw = path.parent
        if not os.path.lexists(parent_raw):
            return
        parent_real = parent_raw.resolve(strict=True)
        if not parent_real.is_dir():
            return
        bound = parent_real
        if allowed_root is not None:
            root_real = allowed_root.resolve(strict=True)
            if not parent_real.is_relative_to(root_real):
                return
            bound = root_real
            rel_parent = None
            for base in (allowed_root, root_real):
                try:
                    rel_parent = parent_raw.relative_to(base)
                    break
                except ValueError:
                    continue
            if rel_parent is not None:
                cur = root_real
                for part in rel_parent.parts:
                    cur = cur / part
                    step_real = cur.resolve(strict=True)
                    if not step_real.is_relative_to(root_real):
                        return
                    cur = step_real
        elif parent_raw.is_symlink():
            return
        target = parent_real / path.name
        if not os.path.lexists(target):
            return
        if target.is_symlink():
            link_target = os.readlink(target)
            cand = Path(link_target) if os.path.isabs(link_target) else (parent_real / link_target)
            if not cand.resolve(strict=False).is_relative_to(bound):
                return
        target.unlink(missing_ok=True)
    except (OSError, RuntimeError, ValueError):
        pass


def _split_export_shell(page: str) -> tuple[str, str, str]:
    head_idx = page.find('<style id="tokens">')
    if head_idx == -1:
        head_idx = page.find("</head>")
    head_end = head_idx if head_idx != -1 else 0
    tail_idx = page.rfind('<script type="application/json" id="deck-data">')
    if tail_idx == -1 or tail_idx < head_end:
        tail_idx = page.rfind("</main>")
    tail_start = tail_idx if (tail_idx != -1 and tail_idx >= head_end) else len(page)
    return page[:head_end], page[head_end:tail_start], page[tail_start:]


def export_single(page, out, strict=False, allowed_root=None):
    out_path = Path(out)
    unlink_bound = allowed_root
    head_part, body_part, tail_part = _split_export_shell(page)
    for css_name, req in (("deck.css", True), ("deck-v2-base.css", False), ("photo-modes.css", False)):
        raw_p = DECK / css_name
        cp = _resolve_deck_file(DECK, css_name)
        if cp is None:
            if os.path.lexists(raw_p):
                warn(f"export: {css_name} escapes deck root or is not a regular file")
            elif req:
                warn(f"export: missing {css_name}")
            continue
        css_raw = cp.read_text(encoding="utf-8", errors="replace")
        if "</style" in css_raw.lower():
            warn(f"export: {css_name} contains '</style'; cannot inline it")
            continue
        head_part = head_part.replace(f'<link rel="stylesheet" href="{css_name}">', f"<style>\n{css_raw}</style>", 1)

    for js_name, req in (("player.js", True), ("player-v2-addons.js", False)):
        raw_p = DECK / js_name
        jp = _resolve_deck_file(DECK, js_name)
        if jp is None:
            if os.path.lexists(raw_p):
                warn(f"export: {js_name} escapes deck root or is not a regular file")
            elif req:
                warn(f"export: missing {js_name}")
            continue
        js_raw = jp.read_text(encoding="utf-8", errors="replace")
        if "</script" in js_raw.lower():
            warn(f"export: {js_name} contains '</script'; cannot inline it")
            continue
        tail_part = tail_part.replace(f'<script src="{js_name}"></script>', f"<script>\n{js_raw}</script>", 1)

    html_out = head_part + body_part + tail_part

    rewriter = _ExportHtmlRewriter(html_out)
    rewriter.feed(html_out)
    rewriter.close()
    html_out = _apply_text_edits(html_out, rewriter.edits)

    checker = _ExportLeftoverChecker()
    checker.feed(html_out)
    checker.close()
    if checker.leftovers:
        warn(f"export: {len(checker.leftovers)} local references left: {checker.leftovers[:5]}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{out_path.name}.", dir=out_path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(html_out)
        os.chmod(tmp_path, 0o664)
        if strict and WARNINGS:
            _safe_unlink(tmp_path, allowed_root=unlink_bound)
            _safe_unlink(out_path, allowed_root=unlink_bound)
            return None
        os.replace(tmp_path, out_path)
    except BaseException:
        _safe_unlink(tmp_path, allowed_root=unlink_bound)
        raise
    return out_path


def export_pdf(src, out):
    import subprocess
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    extra = [p for p in ("/opt/deck-node/node_modules", str(ROOT / "node_modules")) if Path(p).is_dir()]
    if extra:
        cur = env.get("NODE_PATH", "")
        env["NODE_PATH"] = os.pathsep.join([*extra, *([cur] if cur else [])])
    r = subprocess.run(["node", str(DECK / "export_pdf.js"), str(src), str(out)], env=env)
    if r.returncode:
        warn(f"export: PDF step failed (exit {r.returncode})")
    elif not Path(out).is_file() or Path(out).stat().st_size == 0:
        warn(f"export: PDF output missing or empty ({out})")


def export(page, out_dir, src_html=None, strict=False, allowed_root=None, html_only=False):
    import time
    t = time.time()
    raw_out_dir = Path(out_dir)
    root_real = ROOT.resolve()
    if allowed_root is not None:
        bound = Path(allowed_root).resolve()
        out_dir_real = raw_out_dir.resolve(strict=False)
        if not out_dir_real.is_relative_to(bound):
            raise ValueError(f"export directory '{raw_out_dir}' escapes allowed root '{bound}'")
        if os.path.lexists(raw_out_dir):
            if raw_out_dir.is_symlink() and not raw_out_dir.exists():
                raise ValueError(f"export directory '{raw_out_dir}' is a broken or cyclic symlink")
            if not out_dir_real.is_dir():
                raise ValueError(f"export directory '{raw_out_dir}' is not a directory")
        out_dir = out_dir_real
    else:
        rel_default = None
        for base in (ROOT, root_real):
            try:
                rel_default = raw_out_dir.relative_to(base)
                break
            except ValueError:
                continue
        if rel_default is not None and rel_default.parts in (("build",), ("build", "export-test")):
            out_dir = _resolve_default_export_dir(ROOT, *rel_default.parts)
            bound = root_real
        else:
            out_dir = raw_out_dir.resolve(strict=False)
            bound = out_dir
    html_out_path = out_dir / "deck.html"
    pdf_out_path = out_dir / "deck.pdf"
    if strict:
        out_dir.mkdir(parents=True, exist_ok=True)
        fd, staged_name = tempfile.mkstemp(prefix=".deck.html.stage.", dir=out_dir)
        os.close(fd)
        staged_html = Path(staged_name)
        try:
            single = export_single(page, staged_html, strict=True, allowed_root=bound)
            if single is None or WARNINGS:
                _safe_unlink(staged_html, allowed_root=bound)
                _safe_unlink(html_out_path, allowed_root=bound)
                if not html_only:
                    _safe_unlink(pdf_out_path, allowed_root=bound)
                return
            if not html_only:
                _safe_unlink(pdf_out_path, allowed_root=bound)
                export_pdf(src_html or (DECK / "index.html"), pdf_out_path)
            if WARNINGS:
                _safe_unlink(staged_html, allowed_root=bound)
                _safe_unlink(html_out_path, allowed_root=bound)
                if not html_only:
                    _safe_unlink(pdf_out_path, allowed_root=bound)
                return
            os.replace(staged_html, html_out_path)
        except BaseException:
            _safe_unlink(staged_html, allowed_root=bound)
            _safe_unlink(html_out_path, allowed_root=bound)
            if not html_only:
                _safe_unlink(pdf_out_path, allowed_root=bound)
            raise
        try:
            disp = html_out_path.relative_to(ROOT)
        except ValueError:
            disp = html_out_path
        print(f"{disp}: {html_out_path.stat().st_size / 1e6:.1f} MB, {time.time() - t:.1f} s")
        return

    single = export_single(page, html_out_path, strict=False, allowed_root=bound)
    try:
        disp = single.relative_to(ROOT)
    except ValueError:
        disp = single
    print(f"{disp}: {single.stat().st_size / 1e6:.1f} MB, {time.time() - t:.1f} s")
    if not html_only:
        _safe_unlink(pdf_out_path, allowed_root=bound)
        export_pdf(src_html or (DECK / "index.html"), pdf_out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--html-only", action="store_true")
    ap.add_argument("--final", action="store_true")
    ap.add_argument("--export-dir", type=Path)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--out", type=Path, help="write the page here instead of deck/index.html (must sit in deck/)")
    a = ap.parse_args()
    root_real = ROOT.resolve()
    try:
        if a.export:
            if a.export_dir is not None:
                if a.export_dir.is_symlink() and not a.export_dir.exists():
                    raise ValueError(f"export directory '{a.export_dir}' is a broken or cyclic symlink")
                export_dir = a.export_dir.resolve(strict=False)
                if os.path.lexists(export_dir) and not export_dir.is_dir():
                    raise ValueError(f"export directory '{export_dir}' is not a directory")
                cleanup_bound = export_dir
            else:
                export_dir = (
                    _resolve_default_export_dir(ROOT, "build")
                    if a.final
                    else _resolve_default_export_dir(ROOT, "build", "export-test")
                )
                cleanup_bound = root_real
            target_export_dir = export_dir
        elif a.final:
            export_dir = None
            target_export_dir = _resolve_default_export_dir(ROOT, "build")
            cleanup_bound = root_real
        else:
            export_dir = None
            target_export_dir = None
            cleanup_bound = None
    except (OSError, RuntimeError, ValueError) as exc:
        sys.exit(f"invalid output path: {exc}")

    strict_cleanup = []
    if a.strict and target_export_dir is not None:
        if a.export:
            strict_cleanup.append(target_export_dir / "deck.html")
            if not a.html_only:
                strict_cleanup.append(target_export_dir / "deck.pdf")
        elif a.final:
            strict_cleanup.extend([target_export_dir / "deck.html", target_export_dir / "deck.pdf"])
    try:
        out_html = a.out.resolve() if a.out else (DECK / "index.html")
    except (OSError, RuntimeError) as exc:
        if a.strict:
            for p in strict_cleanup:
                _safe_unlink(p, allowed_root=cleanup_bound)
        sys.exit(f"invalid output path: {exc}")

    try:
        page = build(out_html)
        if a.strict and WARNINGS:
            for p in strict_cleanup:
                _safe_unlink(p, allowed_root=cleanup_bound)
            sys.exit(1)
        if a.export and export_dir is not None:
            export(page, export_dir, src_html=out_html, strict=a.strict, allowed_root=cleanup_bound, html_only=a.html_only)
        elif a.final:
            final_dir = target_export_dir
            pdf_out = final_dir / "deck.pdf"
            _safe_unlink(final_dir / "deck.html", allowed_root=cleanup_bound)
            _safe_unlink(pdf_out, allowed_root=cleanup_bound)
            export_pdf(out_html, pdf_out)
            if a.strict and WARNINGS:
                _safe_unlink(pdf_out, allowed_root=cleanup_bound)
        if a.strict and WARNINGS:
            for p in strict_cleanup:
                _safe_unlink(p, allowed_root=cleanup_bound)
            sys.exit(1)
    except BaseException:
        if a.strict:
            for p in strict_cleanup:
                _safe_unlink(p, allowed_root=cleanup_bound)
        raise


if __name__ == "__main__":
    main()
