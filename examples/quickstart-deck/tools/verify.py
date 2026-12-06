#!/usr/bin/env python3
"""Self-contained quality gate for Open Deck Engine decks. Exit 0 = all rules pass."""
import argparse
import datetime
import hashlib
import html
import ipaddress
import json
import math
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import references

CUE = "▸ "
MIN_BULLETS, MAX_BULLETS = 2, 5
WARN_BULLET_WORDS = 16
MAX_BULLET_WORDS = 25
WARN_FK_GRADE = 9.0
MAX_FK_GRADE = 14.0
MAX_SOURCE_AGE_YEARS = 10
MAX_CONCEPT_TITLE_WORDS = 8
MAX_SLIDE_VISIBLE_WORDS = 180
RHYTHM_MONOTONE_MAX_RATIO = 0.35
SAFE_SLIDE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
VALID_SLIDE_KINDS = frozenset({
    "cover", "divider", "concept", "thanks", "closing", "references",
    "title", "section", "content", "summary", "demo", "appendix",
})
REQUIRED_TOKEN_FONTS = ("display", "text", "mono", "hand")
REQUIRED_TOKEN_SIZES = ("l", "m", "s")
REQUIRED_TOKEN_COLORS = ("paper", "ink", "ink_2", "muted", "focus", "focus_tint", "good", "bad", "gold")
CSS_COLOR_RE = re.compile(
    r"^(?:#[0-9a-fA-F]{3,8}|(?:rgb|rgba|hsl|hsla|oklch|oklab|color-mix)\([^)]+\)|var\(--[a-zA-Z0-9_-]+(?:,\s*[^)]+)?\)|[a-zA-Z]+)$"
)
HARDCODED_DECK_FONT_RE = re.compile(
    r"font-family\s*:[^;{}]*(?:IBM Plex Sans|IBM Plex Mono|Instrument Serif|Caveat)", re.I
)
QR_NAME_RE = re.compile(r"(?:^|[_\-/])qr(?:[_\-./]|code)", re.I)
QR_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".svg"})
QR_PLACEHOLDER_HOSTS = frozenset({"example.com", "example.org", "example.net", "localhost", "invalid", "test"})
AI_SLOP_PATTERNS = [
    ("em-dash", re.compile(r"—")),
    ("en-dash", re.compile(r"–")),
    ("double-hyphen", re.compile(r"\s--\s")),
    ("neg-parallel", re.compile(r"\b(?:not just|not merely|not only|it'?s not about|rather than)\b", re.I)),
    ("copula-avoidance", re.compile(r"\b(?:serves|stands|functions|operates)\s+as\b", re.I)),
    ("ai-buzzword", re.compile(r"\b(?:delve|tapestry|testament|pivotal|crucial|underscore[sd]?|foster[sd]?|showcase[sd]?|seamlessly|breathtaking|groundbreaking|escape hatch|game[- ]changer|evolving landscape)\b", re.I)),
    ("scripted-filler", re.compile(r"\b(?:makes or breaks|changes everything)\b", re.I)),
    ("patronizing", re.compile(r"\b(?:no coding background needed|in simple terms|for non[- ]technical folks)\b", re.I)),
    ("placeholder", re.compile(r"\b(?:TODO|TBD|FIXME|LOREM IPSUM)\b")),
]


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


def load_yaml_strict(text: str):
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


def _normalize_local_ref(raw_val: str) -> str | None:
    s = str(raw_val or "").strip()
    if not s or s.startswith("#") or s.startswith("//"):
        return None
    if re.match(r"^[a-z][a-z0-9+.-]*:", s, re.I):
        return None
    path_only = re.split(r"[?#]", s, maxsplit=1)[0].strip().replace("\\", "/")
    while path_only.startswith("./") and len(path_only) > 2:
        path_only = path_only[2:]
    return path_only or None


class LocalAssetParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs: list[str] = []
        self.entries: list[tuple[str, str]] = []
        self._in_script = 0
        self._in_style = 0
        self._style_buf: list[str] = []

    def _add(self, rel: str | None, kind: str = "asset") -> None:
        if rel:
            self.refs.append(rel)
            self.entries.append((rel, kind))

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
        link_is_stylesheet = _is_stylesheet_link_rel(rel_val)
        link_is_manifest = _is_manifest_link_rel(rel_val)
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
                kind = "asset"
                if low_tag == "link" and lk == "href" and link_is_manifest:
                    kind = "manifest"
                elif low_tag == "link" and lk == "href" and link_is_stylesheet:
                    kind = "stylesheet"
                elif low_tag == "script" and lk == "src":
                    kind = "script"
                self._add(_normalize_local_ref(v), kind)
            elif (lk == "srcset" and low_tag in ("img", "source")) or (
                lk == "imagesrcset" and low_tag == "link" and link_is_asset
            ):
                for _, _, cand in _iter_html_srcset_urls(v):
                    self._add(_normalize_local_ref(cand), "asset")
            elif lk == "style":
                for _, _, span_kind, raw_url in _iter_css_url_spans(v):
                    self._add(
                        _normalize_local_ref(raw_url),
                        "stylesheet" if span_kind in ("import_str", "import_url") else "asset",
                    )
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
                for _, _, span_kind, raw_url in _iter_css_url_spans("".join(self._style_buf)):
                    self._add(
                        _normalize_local_ref(raw_url),
                        "stylesheet" if span_kind in ("import_str", "import_url") else "asset",
                    )
                self._style_buf = []


def extract_local_asset_refs(html_txt: str) -> list[str]:
    parser = LocalAssetParser()
    parser.feed(html_txt)
    parser.close()
    return parser.refs


def extract_local_asset_entries(html_txt: str) -> list[tuple[str, str]]:
    parser = LocalAssetParser()
    parser.feed(html_txt)
    parser.close()
    return parser.entries


def asset_exists(deck_dir: Path, rel: str) -> bool:
    return _resolve_deck_asset(deck_dir, rel) is not None


def _validate_css_asset_refs(
    deck_dir: Path,
    css_text: str,
    base_url_parts: tuple[str, ...],
    seen: frozenset[tuple[str, ...]],
    errors: list[str],
    validated_ok: dict[tuple[tuple[str, ...], Path], int],
    budget: list[int] | None = None,
) -> int:
    max_child_depth = -1
    for _, _, span_kind, raw_url in _iter_css_url_spans(css_text):
        rel = _normalize_local_ref(raw_url)
        if not rel:
            continue
        child_depth = _validate_single_asset_ref(
            deck_dir,
            rel,
            base_url_parts,
            seen,
            errors,
            validated_ok,
            is_stylesheet=(span_kind in ("import_str", "import_url")),
            budget=budget,
        )
        if child_depth is not None and child_depth > max_child_depth:
            max_child_depth = child_depth
    return max_child_depth


def _validate_single_asset_ref(
    deck_dir: Path,
    rel: str,
    base_url_parts: tuple[str, ...],
    seen: frozenset[tuple[str, ...]],
    errors: list[str],
    validated_ok: dict[tuple[tuple[str, ...], Path], int],
    is_stylesheet: bool = False,
    is_script: bool = False,
    is_manifest: bool = False,
    budget: list[int] | None = None,
) -> int | None:
    res = _resolve_deck_asset_with_url(deck_dir, rel, base_url_parts=base_url_parts)
    disp = f"{'/'.join(base_url_parts)}/{rel}" if base_url_parts else rel
    if res is None:
        errors.append(f"missing asset: deck/{disp}")
        return None
    f, logical_parts = res
    logical_ext = _logical_url_ext(logical_parts)
    is_css = (is_stylesheet or (logical_ext == ".css")) and not is_manifest
    allow_empty = is_css or is_script or ((logical_ext in EMPTY_ALLOWED_EXTS) and not is_manifest)
    if f.stat().st_size == 0 and not allow_empty:
        errors.append(f"empty asset: deck/{disp}")
        return None
    if is_manifest:
        manifest_errors = _validate_manifest_bytes(f.read_bytes())
        for msg in manifest_errors[:10]:
            errors.append(f"invalid manifest deck/{disp}: {msg}")
        return None
    if is_css:
        cycle_key = tuple(urllib.parse.unquote(p) for p in logical_parts)
        if cycle_key in seen:
            errors.append(f"cyclic CSS @import: {rel}")
            return None
        if len(seen) >= MAX_CSS_IMPORT_DEPTH:
            errors.append(f"CSS @import depth limit exceeded: {rel}")
            return None
        cache_key = (cycle_key, f)
        if cache_key in validated_ok:
            cached_depth = validated_ok[cache_key]
            if len(seen) + cached_depth >= MAX_CSS_IMPORT_DEPTH:
                errors.append(f"CSS @import depth limit exceeded: {rel}")
                return None
            return cached_depth
        if budget is not None:
            if budget[0] <= 0:
                errors.append(f"CSS @import expansion limit exceeded: {rel}")
                return None
            budget[0] -= 1
        before = len(errors)
        max_child_depth = _validate_css_asset_refs(
            deck_dir,
            f.read_text(encoding="utf-8", errors="replace"),
            logical_parts[:-1],
            seen | {cycle_key},
            errors,
            validated_ok,
            budget=budget,
        )
        subtree_depth = max_child_depth + 1
        if len(errors) == before:
            validated_ok[cache_key] = subtree_depth
        return subtree_depth
    return None


def validate_css_asset_refs(deck_dir: Path, css_text: str) -> list[str]:
    errors: list[str] = []
    validated_ok: dict[tuple[tuple[str, ...], Path], int] = {}
    budget = [MAX_CSS_IMPORT_NODES]
    _validate_css_asset_refs(deck_dir, css_text, (), frozenset(), errors, validated_ok, budget=budget)
    return errors


def validate_local_asset_refs(deck_dir: Path, html_txt: str) -> list[str]:
    errors: list[str] = []
    validated_ok: dict[tuple[tuple[str, ...], Path], int] = {}
    budget = [MAX_CSS_IMPORT_NODES]
    for rel, kind in extract_local_asset_entries(html_txt):
        _validate_single_asset_ref(
            deck_dir,
            rel,
            (),
            frozenset(),
            errors,
            validated_ok,
            is_stylesheet=(kind == "stylesheet"),
            is_script=(kind == "script"),
            is_manifest=(kind == "manifest"),
            budget=budget,
        )
    return errors


class DeckSectionParser(HTMLParser):
    """Extract static <section.slide> IDs/steps and #deck-data JSON slide entries."""

    def __init__(self):
        super().__init__()
        self.sections: list[tuple[str, int | None]] = []
        self.deck_data_slides: list[tuple[str, int | None]] | None = None
        self._in_deck_data = False
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        low_tag = tag.lower()
        if low_tag == "section":
            classes = set((attr_map.get("class") or "").split())
            if "slide" in classes:
                sid = (attr_map.get("id") or "").strip()
                raw_steps = attr_map.get("data-steps")
                steps = _parse_steps(raw_steps) if raw_steps is not None else None
                self.sections.append((sid, steps))
        elif low_tag == "script" and attr_map.get("id") == "deck-data":
            self._in_deck_data = True
            self._buf = []

    def handle_data(self, data):
        if self._in_deck_data:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._in_deck_data:
            self._in_deck_data = False
            try:
                parsed = json.loads("".join(self._buf))
            except Exception:
                return
            if isinstance(parsed, dict) and isinstance(parsed.get("slides"), list):
                out = []
                for item in parsed["slides"]:
                    if isinstance(item, dict):
                        sid = str(item.get("id") or "").strip()
                        raw_steps = item.get("steps")
                        st = _parse_steps(raw_steps) if raw_steps is not None else None
                        out.append((sid, st))
                self.deck_data_slides = out


def extract_html_structure(html_txt: str) -> tuple[list[tuple[str, int | None]], list[tuple[str, int | None]] | None]:
    parser = DeckSectionParser()
    parser.feed(html_txt)
    parser.close()
    return parser.sections, parser.deck_data_slides


def reconcile_slides(
    expected: list[tuple[str, int]],
    actual: list[tuple[str, int | None]] | None,
    label: str,
    out_errors: list[str],
) -> None:
    if actual is None:
        out_errors.append(f"{label}: missing slide metadata")
        return
    actual_ids = [sid for sid, _ in actual]
    if any(not sid for sid in actual_ids):
        out_errors.append(f"{label}: contains slide with empty id")
    dup_ids = sorted({sid for sid in actual_ids if sid and actual_ids.count(sid) > 1})
    if dup_ids:
        out_errors.append(f"{label}: duplicate slide id(s): {dup_ids}")
    expected_map = dict(expected)
    actual_map = {}
    for sid, st in actual:
        if sid and sid not in actual_map:
            actual_map[sid] = st
    missing = [sid for sid, _ in expected if sid not in actual_map]
    extra = [sid for sid, _ in actual if sid and sid not in expected_map]
    if missing:
        out_errors.append(f"{label}: missing spec slide(s): {missing}")
    if extra:
        out_errors.append(f"{label}: extra/stale slide(s) absent from spec.yaml: {extra}")
    if not missing and not extra and not dup_ids and [sid for sid, _ in expected] != actual_ids:
        out_errors.append(f"{label}: slide order {actual_ids} != spec.yaml {[sid for sid, _ in expected]}")
    for sid, exp_steps in expected:
        if sid in actual_map and actual_map[sid] != exp_steps:
            out_errors.append(f"{label}: slide '{sid}' has steps={actual_map[sid]}, expected {exp_steps} from spec.yaml")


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


def _count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:es|ed|(?<!l)e)$", "", w)
    groups = re.findall(r"[aeiouy]+", w)
    return max(1, len(groups))


def flesch_kincaid_grade(text: str) -> float:
    cleaned = re.sub(r"[*_`▸]+", "", text).strip()
    words = re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?", cleaned)
    if len(words) < 4:
        return 0.0
    sents = [s for s in re.split(r"[.!?]+", cleaned) if re.search(r"[A-Za-z]", s)]
    sent_count = max(1, len(sents))
    syl_count = sum(_count_syllables(w) for w in words)
    return round(0.39 * (len(words) / sent_count) + 11.8 * (syl_count / len(words)) - 15.59, 1)


def validate_notes_entry(
    sid: str,
    sl: dict,
    n: object,
    cited: set[str],
    fails: dict[str, list[str]],
    warns: dict[str, list[str]] | None = None,
) -> None:
    if n is None or n == {}:
        fails["notes"].append(f"{sid}: missing notes")
        return
    if not isinstance(n, dict):
        fails["notes"].append(f"{sid}: malformed notes (expected mapping, got {type(n).__name__})")
        return
    raw_steps = sl.get("steps", 1)
    expected_steps = _parse_steps(raw_steps)
    if expected_steps is None:
        fails["spec"].append(f"{sid}: invalid steps {raw_steps!r} (expected integer >= 1)")
        return
    cite_list = n.get("cite")
    if cite_list is not None:
        if not isinstance(cite_list, list) or any(not isinstance(k, str) or not k.strip() for k in cite_list):
            fails["notes"].append(f"{sid}: malformed cite list")
        else:
            for k in cite_list:
                cited.add(k.strip())
    step_cite = n.get("step_cite")
    if step_cite is not None:
        if not isinstance(step_cite, dict):
            fails["notes"].append(f"{sid}: malformed step_cite mapping")
        else:
            seen_steps: set[int] = set()
            for step_k, v_list in step_cite.items():
                step_num = _parse_step_cite_key(step_k, expected_steps)
                if step_num is None:
                    fails["notes"].append(f"{sid}: invalid step_cite key {step_k!r} (expected integer 1..{expected_steps})")
                    continue
                if step_num in seen_steps:
                    fails["notes"].append(f"{sid}: duplicate step_cite key for step {step_num}")
                    continue
                seen_steps.add(step_num)
                if v_list is None:
                    continue
                if not isinstance(v_list, list) or any(not isinstance(ck, str) or not ck.strip() for ck in v_list):
                    fails["notes"].append(f"{sid}: malformed step_cite[{step_k!r}]")
                else:
                    for ck in v_list:
                        cited.add(ck.strip())
    nl = n.get("notes")
    if nl is None or nl == []:
        fails["notes"].append(f"{sid}: missing notes")
        return
    if not isinstance(nl, list):
        fails["notes"].append(f"{sid}: malformed notes (expected list of bullet lists, got {type(nl).__name__})")
        return
    if len(nl) != expected_steps:
        fails["notes"].append(f"{sid}: {len(nl)} note entries for {expected_steps} steps")
    for s_idx, entry in enumerate(nl, 1):
        if not isinstance(entry, list):
            fails["bullets"].append(f"{sid} step {s_idx}: note is not a bullet list")
            continue
        if not (MIN_BULLETS <= len(entry) <= MAX_BULLETS):
            fails["bullets"].append(f"{sid} step {s_idx}: has {len(entry)} bullets (want {MIN_BULLETS}-{MAX_BULLETS})")
        for b_idx, b in enumerate(entry):
            if not isinstance(b, str) or not b.strip():
                fails["bullets"].append(f"{sid} step {s_idx}: bullet {b_idx+1} must be a non-empty string")
                continue
            s = b.strip()
            if b_idx == 0 and not s.startswith(CUE):
                fails["bullets"].append(f"{sid} step {s_idx}: first bullet missing '{CUE}' cue prefix")
            if b_idx > 0 and s.startswith(CUE):
                fails["bullets"].append(f"{sid} step {s_idx}: bullet {b_idx+1} should not start with '{CUE}'")
            body_text = s[len(CUE):].strip() if s.startswith(CUE) else s
            wc = len(re.findall(r"[A-Za-z0-9$%][\w'’.,$%-]*", body_text))
            if wc > MAX_BULLET_WORDS:
                fails["bullets"].append(f"{sid} step {s_idx} b{b_idx+1}: {wc} words exceeds {MAX_BULLET_WORDS}-word bullet budget")
            elif warns is not None and wc > WARN_BULLET_WORDS:
                warns["bullets"].append(f"{sid} step {s_idx} b{b_idx+1}: {wc} words (target <= {WARN_BULLET_WORDS})")
            if b_idx > 0:
                fk = flesch_kincaid_grade(body_text)
                if fk > MAX_FK_GRADE:
                    fails["grade"].append(f"{sid} step {s_idx} b{b_idx+1}: FK grade {fk} exceeds max {MAX_FK_GRADE}")
                elif warns is not None and fk > WARN_FK_GRADE:
                    warns["grade"].append(f"{sid} step {s_idx} b{b_idx+1}: FK grade {fk} (target <= {WARN_FK_GRADE})")
            for pname, pat in AI_SLOP_PATTERNS:
                if pat.search(s):
                    fails["ai-slop"].append(f"{sid} step {s_idx} b{b_idx+1}: {pname} in note")


def check_notes_rhythm(slides: list[dict], effective_notes: dict, fails: dict[str, list[str]]) -> None:
    total_steps = 0
    monotone_steps = 0
    for sl in slides:
        if sl.get("kind") == "references":
            continue
        sid = sl.get("id", "")
        entry = effective_notes.get(sid)
        if not isinstance(entry, dict) or not isinstance(entry.get("notes"), list):
            continue
        for step_bullets in entry["notes"]:
            if not isinstance(step_bullets, list) or len(step_bullets) < 2:
                continue
            counts = []
            for b in step_bullets:
                if not isinstance(b, str):
                    continue
                s = b.strip()
                if s.startswith(CUE):
                    s = s[len(CUE):].strip()
                counts.append(len(re.findall(r"[A-Za-z0-9$%][\w'’.,$%-]*", s)))
            if len(counts) < 2:
                continue
            total_steps += 1
            if all(8 <= c <= 15 for c in counts) and (max(counts) - min(counts)) < 3:
                monotone_steps += 1
    if total_steps >= 4 and (monotone_steps / total_steps) > RHYTHM_MONOTONE_MAX_RATIO:
        pct = round(monotone_steps / total_steps * 100)
        fails["rhythm"].append(
            f"monotone spoken notes: {monotone_steps}/{total_steps} steps ({pct}%) have uniform 8-15 word bullets (max 35%)"
        )


def _strip_css_comments(css_text: str) -> str:
    return re.sub(r"/\*.*?\*/", "", css_text, flags=re.S)


def _extract_css_custom_props(css_text: str) -> set[str]:
    clean = _strip_css_comments(css_text)
    return set(re.findall(r"(--[a-zA-Z0-9_-]+)\s*:", clean))


def _iter_brand_mode_blocks(css_text: str) -> list[tuple[str, str]]:
    clean = _strip_css_comments(css_text)
    blocks: list[tuple[str, str]] = []
    for m in re.finditer(r'\[data-brand-mode\s*=\s*["\']([^"\']+)["\']\]\s*\{([^}]*)\}', clean, flags=re.S):
        blocks.append((m.group(1), m.group(2)))
    return blocks


def validate_tokens_and_themes(root: Path, spec: dict, fails: dict[str, list[str]]) -> None:
    tok_p = root / "deck" / "tokens.json"
    defined_props: set[str] = set()
    tok_brand_mode: str | None = None
    if not tok_p.is_file():
        fails["tokens"].append("missing deck/tokens.json")
    else:
        try:
            tok = json.loads(tok_p.read_text(encoding="utf-8"), parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            fails["tokens"].append(f"invalid deck/tokens.json: {exc}")
            tok = None
        if tok is not None:
            if not isinstance(tok, dict):
                fails["tokens"].append("deck/tokens.json root must be a JSON object")
            else:
                bm = tok.get("brand_mode")
                if not isinstance(bm, str) or not bm.strip():
                    fails["tokens"].append("deck/tokens.json missing non-empty 'brand_mode'")
                else:
                    tok_brand_mode = bm.strip()
                font_m = tok.get("font")
                if not isinstance(font_m, dict):
                    fails["tokens"].append("deck/tokens.json missing 'font' object")
                else:
                    for fk in REQUIRED_TOKEN_FONTS:
                        val = font_m.get(fk)
                        if not isinstance(val, str) or not val.strip():
                            fails["tokens"].append(f"deck/tokens.json missing font.{fk}")
                        else:
                            defined_props.add(f"--font-{fk.replace('_', '-')}")
                stage_m = tok.get("stage")
                if not isinstance(stage_m, dict):
                    fails["tokens"].append("deck/tokens.json missing 'stage' object")
                else:
                    for sk in ("w", "h", "margin_x"):
                        sv = stage_m.get(sk)
                        if not isinstance(sv, (int, float)) or isinstance(sv, bool) or sv <= 0:
                            fails["tokens"].append(f"deck/tokens.json invalid stage.{sk}: {sv!r}")
                        else:
                            defined_props.add(f"--stage-{sk.replace('_', '-')}")
                size_m = tok.get("size")
                if not isinstance(size_m, dict):
                    fails["tokens"].append("deck/tokens.json missing 'size' object")
                else:
                    for sz in REQUIRED_TOKEN_SIZES:
                        sv = size_m.get(sz)
                        if not isinstance(sv, (int, float)) or isinstance(sv, bool) or sv <= 0:
                            fails["tokens"].append(f"deck/tokens.json invalid size.{sz}: {sv!r}")
                        else:
                            defined_props.add(f"--fs-{sz}")
                color_m = tok.get("color")
                if not isinstance(color_m, dict):
                    fails["tokens"].append("deck/tokens.json missing 'color' object")
                else:
                    for ck in REQUIRED_TOKEN_COLORS:
                        cv = color_m.get(ck)
                        if not isinstance(cv, str) or not CSS_COLOR_RE.fullmatch(cv.strip()):
                            fails["tokens"].append(f"deck/tokens.json invalid color.{ck}: {cv!r}")
                        else:
                            defined_props.add(f"--c-{ck.replace('_', '-')}")
                    for ck, cv in color_m.items():
                        if isinstance(cv, str) and cv.strip():
                            defined_props.add(f"--c-{str(ck).replace('_', '-')}")

    theme_modes: set[str] = {"editorial-light"}
    global_props = set(defined_props)
    css_texts: list[tuple[str, str]] = []
    brand_block_re = re.compile(r'\[data-brand-mode\s*=\s*["\'][^"\']+["\']\]\s*\{[^}]*\}', flags=re.S)
    for rel in ("deck/deck.css", "deck/deck-v2-base.css", "deck/photo-modes.css"):
        cp = root / rel
        if cp.is_file():
            txt = cp.read_text(encoding="utf-8", errors="replace")
            css_texts.append((rel, txt))
            defined_props |= _extract_css_custom_props(txt)
            global_props |= _extract_css_custom_props(brand_block_re.sub("", _strip_css_comments(txt)))
            for mode_name, body in _iter_brand_mode_blocks(txt):
                theme_modes.add(mode_name)
                for decl in body.split(";"):
                    decl = decl.strip()
                    if not decl or ":" not in decl:
                        continue
                    prop, val = [x.strip() for x in decl.split(":", 1)]
                    if prop.startswith("--c-") and not CSS_COLOR_RE.fullmatch(val):
                        fails["tokens"].append(f"{rel} [data-brand-mode='{mode_name}']: invalid color token {prop}: {val!r}")

    meta = spec.get("meta") if isinstance(spec, dict) else None
    spec_mode = meta.get("brand_mode").strip() if isinstance(meta, dict) and isinstance(meta.get("brand_mode"), str) else None
    if spec_mode and tok_brand_mode and spec_mode != tok_brand_mode:
        fails["tokens"].append(f"brand_mode mismatch: spec.yaml={spec_mode!r} vs tokens.json={tok_brand_mode!r}")

    slides_dir = root / "deck" / "slides"
    if slides_dir.is_dir():
        for sp in sorted(slides_dir.glob("*.css")):
            txt = sp.read_text(encoding="utf-8", errors="replace")
            css_texts.append((f"deck/slides/{sp.name}", txt))
            defined_props |= _extract_css_custom_props(txt)
            global_props |= _extract_css_custom_props(brand_block_re.sub("", _strip_css_comments(txt)))

    var_no_fallback_re = re.compile(r"var\(\s*(--c-[a-zA-Z0-9_-]+)\s*\)")
    for label, txt in css_texts:
        clean = _strip_css_comments(txt)
        global_clean = brand_block_re.sub("", clean)
        for m in var_no_fallback_re.finditer(global_clean):
            prop = m.group(1)
            if prop not in global_props:
                if prop in defined_props:
                    fails["tokens"].append(f"{label}: theme-scoped color token {prop} used globally without :root definition or fallback")
                else:
                    fails["tokens"].append(f"{label}: undefined color token {prop} without fallback")


def validate_deck_schemas(root: Path, spec: dict, slides: list[dict], fails: dict[str, list[str]]) -> None:
    meta = spec.get("meta")
    if meta is not None and not isinstance(meta, dict):
        fails["schema"].append("deck/spec.yaml 'meta' must be a mapping")
    elif isinstance(meta, dict):
        title = meta.get("title")
        if not isinstance(title, str) or not title.strip():
            fails["schema"].append("deck/spec.yaml meta.title must be a non-empty string")
    for sl in slides:
        sid = sl.get("id", "")
        if not SAFE_SLIDE_ID_RE.fullmatch(sid):
            fails["schema"].append(f"deck/spec.yaml slide id {sid!r} must match {SAFE_SLIDE_ID_RE.pattern}")
        kind = sl.get("kind", "concept")
        if not isinstance(kind, str) or kind not in VALID_SLIDE_KINDS:
            fails["schema"].append(f"deck/spec.yaml slide {sid!r} has unknown kind {kind!r}")
        if kind == "concept":
            title = sl.get("title") or ""
            tw = len(re.findall(r"[A-Za-z0-9$%][\w'’.,$%-]*", str(title)))
            if tw > MAX_CONCEPT_TITLE_WORDS:
                fails["density"].append(f"{sid}: concept slide title has {tw} words (max {MAX_CONCEPT_TITLE_WORDS})")

    manifest_p = root / "assets" / "manifest.json"
    if manifest_p.is_file():
        try:
            mf = json.loads(manifest_p.read_text(encoding="utf-8"), parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            fails["schema"].append(f"invalid assets/manifest.json: {exc}")
        else:
            if not isinstance(mf, dict):
                fails["schema"].append("assets/manifest.json root must be a JSON object")
            else:
                assets = mf.get("assets")
                if assets is not None and not isinstance(assets, dict):
                    fails["schema"].append("assets/manifest.json 'assets' must be a JSON object")
                elif isinstance(assets, dict):
                    root_real = root.resolve()
                    for aid, rec in assets.items():
                        if not isinstance(rec, dict):
                            fails["schema"].append(f"assets/manifest.json asset {aid!r} must be an object")
                            continue
                        rel = str(rec.get("path") or "").strip()
                        if not rel:
                            fails["schema"].append(f"assets/manifest.json asset {aid!r} missing 'path'")
                            continue
                        ap = (root_real / rel).resolve()
                        if not ap.is_relative_to(root_real):
                            fails["schema"].append(f"assets/manifest.json asset {aid!r} path escapes deck root: {rel}")
                        elif not ap.is_file():
                            fails["schema"].append(f"assets/manifest.json asset {aid!r} file missing: {rel}")
                        else:
                            exp_sha = str(rec.get("sha256") or "").strip().lower()
                            if exp_sha:
                                actual_sha = hashlib.sha256(ap.read_bytes()).hexdigest()
                                if actual_sha != exp_sha:
                                    fails["schema"].append(f"assets/manifest.json asset {aid!r} sha256 mismatch")

    deck_json_p = root / "deck.json"
    if deck_json_p.is_file():
        try:
            dj = json.loads(deck_json_p.read_text(encoding="utf-8"), parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            fails["schema"].append(f"invalid deck.json: {exc}")
        else:
            if not isinstance(dj, dict) or not isinstance(dj.get("title"), str) or not dj["title"].strip():
                fails["schema"].append("deck.json must be an object with non-empty 'title'")
            if not isinstance(dj, dict) or not isinstance(dj.get("slides"), list):
                fails["schema"].append("deck.json must contain a 'slides' list")


def _parse_credits_rows(credits_text: str) -> dict[str, dict[str, str]]:
    rows: dict[str, dict[str, str]] = {}
    lines = credits_text.splitlines()
    for i, ln in enumerate(lines):
        st = ln.strip()
        if not (st.startswith("|") and st.endswith("|")):
            continue
        cells = [c.strip().strip("`") for c in st.strip("|").split("|")]
        if len(cells) < 5:
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        if i + 1 < len(lines) and lines[i + 1].strip().startswith("|"):
            nxt = [c.strip() for c in lines[i + 1].strip().strip("|").split("|")]
            if all(set(c) <= set("-: ") for c in nxt):
                continue
        asset_id, file_col, author, lic, credit_line = cells[:5]
        rec = {"asset": asset_id, "file": file_col, "author": author, "license": lic, "credit": credit_line}
        for key in (asset_id, file_col, file_col.lstrip("./"), Path(file_col).name if file_col else "", Path(file_col).stem if file_col else ""):
            if key:
                rows[key] = rec
    return rows


def validate_credits_parity(root: Path, fails: dict[str, list[str]]) -> None:
    credits_p = root / "CREDITS.md"
    rows = _parse_credits_rows(credits_p.read_text(encoding="utf-8", errors="replace")) if credits_p.is_file() else {}
    required_photos: list[tuple[str, str]] = []
    manifest_p = root / "assets" / "manifest.json"
    if manifest_p.is_file():
        try:
            mf = json.loads(manifest_p.read_text(encoding="utf-8"))
        except Exception:
            mf = {}
        if isinstance(mf, dict) and isinstance(mf.get("assets"), dict):
            for aid, rec in mf["assets"].items():
                if isinstance(rec, dict) and rec.get("modality") == "M1_photo" and not rec.get("credit_exempt"):
                    required_photos.append((aid, str(rec.get("path") or "").lstrip("./")))
    photos_dir = root / "deck" / "assets" / "photos"
    if photos_dir.is_dir():
        for p in sorted(photos_dir.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if "/raw/" in f"/{rel}/" or "/web/" in f"/{rel}/":
                continue
            if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                required_photos.append((p.stem, rel))
    seen: set[str] = set()
    for aid, rel in required_photos:
        key = rel or aid
        if key in seen:
            continue
        seen.add(key)
        row = rows.get(aid) or rows.get(rel) or rows.get(Path(rel).name) or rows.get(Path(rel).stem)
        if not row:
            fails["credits"].append(f"photo '{rel or aid}' missing entry in CREDITS.md")
        else:
            for col in ("author", "license", "credit"):
                if not row.get(col):
                    fails["credits"].append(f"CREDITS.md entry for '{rel or aid}' has empty {col}")


class _SlideSemanticsParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.markers: set[str] = set()
        self.slides: list[dict] = []
        self._cur: dict | None = None
        self._sec_depth = 0
        self._skip_text = 0
        self._in_heading: str | None = None
        self._heading_buf: list[str] = []
        self._ledger_stack: list[dict] = []

    def handle_starttag(self, tag, attrs):
        low = tag.lower()
        amap = {k.lower(): v for k, v in attrs if k}
        if low == "marker" and amap.get("id"):
            self.markers.add(amap["id"])
        if low == "section":
            if self._cur is None and "slide" in (amap.get("class") or "").split():
                self._cur = {
                    "id": (amap.get("id") or "").strip(),
                    "kind": (amap.get("data-kind") or "concept").strip(),
                    "steps": _parse_steps(amap.get("data-steps")) or 1,
                    "ids": set(),
                    "anchors": [],
                    "marker_refs": [],
                    "reveals": [],
                    "headings": [],
                    "ledger_tables": [],
                    "words": 0,
                }
                self._sec_depth = 1
                return
            if self._cur is not None:
                self._sec_depth += 1
        if self._cur is None:
            return
        if low in ("script", "style", "footer"):
            self._skip_text += 1
        if low in ("h1", "h2") and self._skip_text == 0:
            self._in_heading = low
            self._heading_buf = []
        if low == "table" and "ledger" in (amap.get("class") or "").split():
            self._ledger_stack.append({"in_thead": False, "has_thead_th": False})
        elif self._ledger_stack:
            if low == "thead":
                self._ledger_stack[-1]["in_thead"] = True
            elif low == "th" and self._ledger_stack[-1]["in_thead"]:
                self._ledger_stack[-1]["has_thead_th"] = True
        if amap.get("id"):
            self._cur["ids"].add(amap["id"])
        for a in ("data-from", "data-to"):
            if amap.get(a):
                self._cur["anchors"].append((a, amap[a]))
        for m_attr in ("marker-end", "marker-start"):
            raw = amap.get(m_attr) or ""
            m = re.search(r"url\(\s*['\"]?#([^)'\"]+)['\"]?\s*\)", raw, re.I)
            if m:
                self._cur["marker_refs"].append((m_attr, m.group(1)))
        in_v = amap.get("data-in")
        out_v = amap.get("data-out")
        only_v = amap.get("data-only")
        focus_v = amap.get("data-focus")
        if in_v is not None or out_v is not None or only_v is not None or focus_v is not None:
            self._cur["reveals"].append((in_v, out_v, only_v, focus_v))

    def handle_data(self, data):
        if self._cur is not None and self._skip_text == 0:
            self._cur["words"] += len(re.findall(r"[A-Za-z0-9$%][\w'’.,$%-]*", data))
            if self._in_heading is not None:
                self._heading_buf.append(data)

    def handle_endtag(self, tag):
        low = tag.lower()
        if self._cur is None:
            return
        if low == self._in_heading:
            norm = re.sub(r"\s+", " ", "".join(self._heading_buf)).strip()
            if norm:
                self._cur["headings"].append(norm)
            self._in_heading = None
            self._heading_buf = []
        if self._ledger_stack:
            if low == "thead":
                self._ledger_stack[-1]["in_thead"] = False
            elif low == "table":
                self._cur["ledger_tables"].append(self._ledger_stack.pop())
        if low in ("script", "style", "footer") and self._skip_text > 0:
            self._skip_text -= 1
        if low == "section":
            self._sec_depth -= 1
            if self._sec_depth == 0:
                self.slides.append(self._cur)
                self._cur = None


def _parse_step_tokens(raw: str) -> list[int] | None:
    parts = [p for p in re.split(r"[\s,]+", raw.strip()) if p]
    if not parts:
        return None
    out = []
    for p in parts:
        if not re.fullmatch(r"[1-9][0-9]*", p):
            return None
        out.append(int(p))
    return out


def _split_top_level_commas(sel: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    paren = 0
    bracket = 0
    quote: str | None = None
    i = 0
    n = len(sel)
    while i < n:
        ch = sel[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < n:
                i += 1
                buf.append(sel[i])
            elif ch == quote:
                quote = None
        elif ch in ('"', "'"):
            quote = ch
            buf.append(ch)
        elif ch == "(":
            paren += 1
            buf.append(ch)
        elif ch == ")":
            paren = max(0, paren - 1)
            buf.append(ch)
        elif ch == "[":
            bracket += 1
            buf.append(ch)
        elif ch == "]":
            bracket = max(0, bracket - 1)
            buf.append(ch)
        elif ch == "," and paren == 0 and bracket == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _iter_css_rule_selectors(css_text: str) -> list[str]:
    clean = _strip_css_comments(css_text)
    clean = re.sub(r"@keyframes\s+[^{]+\{(?:[^{}]|\{[^{}]*\})*\}", "", clean, flags=re.S)
    selectors: list[str] = []
    n = len(clean)
    i = 0
    depth = 0
    start = 0
    quote: str | None = None
    while i < n:
        ch = clean[i]
        if quote:
            if ch == "\\" and i + 1 < n:
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('"', "'"):
            quote = ch
        elif ch == "{":
            header = clean[start:i].strip()
            if header.startswith("@"):
                depth += 1
                start = i + 1
            else:
                if header:
                    selectors.append(header)
                brace = 1
                i += 1
                while i < n and brace > 0:
                    c2 = clean[i]
                    if quote:
                        if c2 == "\\" and i + 1 < n:
                            i += 2
                            continue
                        if c2 == quote:
                            quote = None
                    elif c2 in ('"', "'"):
                        quote = c2
                    elif c2 == "{":
                        brace += 1
                    elif c2 == "}":
                        brace -= 1
                    i += 1
                start = i
                continue
        elif ch == "}":
            depth = max(0, depth - 1)
            start = i + 1
        elif ch == ";" and depth == 0:
            start = i + 1
        i += 1
    return selectors


def validate_slide_html_and_css(
    root: Path,
    slides: list[dict],
    html_txt: str,
    fails: dict[str, list[str]],
    only_slide_ids: set[str] | None = None,
) -> None:
    parser = _SlideSemanticsParser()
    parser.feed(html_txt)
    parser.close()
    for sl_info in parser.slides:
        sid = sl_info["id"]
        if only_slide_ids is not None and sid not in only_slide_ids:
            continue
        max_steps = sl_info["steps"]
        if sl_info["kind"] != "references" and sl_info["words"] > MAX_SLIDE_VISIBLE_WORDS:
            fails["density"].append(f"{sid}: {sl_info['words']} visible words exceeds {MAX_SLIDE_VISIBLE_WORDS}-word slide budget")
        seen_headings: set[str] = set()
        for htxt in sl_info["headings"]:
            hkey = htxt.lower()
            if hkey in seen_headings:
                fails["html"].append(f"{sid}: duplicate slide heading {htxt!r} rendered twice (remove redundant <h1>/<h2> in slide body)")
            seen_headings.add(hkey)
        for tbl in sl_info["ledger_tables"]:
            if not tbl.get("has_thead_th"):
                fails["html"].append(f"{sid}: table.ledger missing <thead> with <th> headers")
        for attr, ref_id in sl_info["marker_refs"]:
            if ref_id not in parser.markers:
                fails["arrows"].append(f"{sid}: {attr} references missing <marker id='{ref_id}'>")
        for attr, anchor_id in sl_info["anchors"]:
            if anchor_id not in sl_info["ids"]:
                fails["arrows"].append(f"{sid}: {attr}='{anchor_id}' anchor id not found in slide")
        for in_v, out_v, only_v, focus_v in sl_info["reveals"]:
            in_num = None
            out_num = None
            if in_v is not None:
                toks = _parse_step_tokens(in_v)
                if not toks or len(toks) != 1 or toks[0] > max_steps:
                    fails["steps"].append(f"{sid}: invalid data-in={in_v!r} for steps={max_steps}")
                else:
                    in_num = toks[0]
            if out_v is not None:
                toks = _parse_step_tokens(out_v)
                if not toks or len(toks) != 1 or toks[0] > max_steps:
                    fails["steps"].append(f"{sid}: invalid data-out={out_v!r} for steps={max_steps}")
                else:
                    out_num = toks[0]
            if in_num is not None and out_num is not None and in_num >= out_num:
                fails["steps"].append(f"{sid}: impossible reveal window data-in={in_num} >= data-out={out_num}")
            if only_v is not None:
                toks = _parse_step_tokens(only_v)
                if not toks or any(t > max_steps for t in toks):
                    fails["steps"].append(f"{sid}: invalid data-only={only_v!r} for steps={max_steps}")
            if focus_v is not None and focus_v.strip() != "":
                toks = _parse_step_tokens(focus_v)
                if not toks or any(t > max_steps for t in toks):
                    fails["steps"].append(f"{sid}: invalid data-focus={focus_v!r} for steps={max_steps}")

    for sl in slides:
        sid = sl.get("id", "")
        if not SAFE_SLIDE_ID_RE.fullmatch(sid):
            continue
        css_p = root / "deck" / "slides" / f"{sid}.css"
        if css_p.is_file():
            css_txt = css_p.read_text(encoding="utf-8", errors="replace")
            fails["assets"].extend(validate_css_asset_refs(root / "deck", css_txt))
            clean_css = _strip_css_comments(css_txt)
            if HARDCODED_DECK_FONT_RE.search(clean_css):
                fails["tokens"].append(f"deck/slides/{sid}.css: hard-coded deck font family (use var(--font-text/--font-mono/--font-display/--font-hand))")
            for sel_group in _iter_css_rule_selectors(css_txt):
                for one in _split_top_level_commas(sel_group):
                    if not re.match(rf"^#{re.escape(sid)}(?:$|[\s.:>+~\[])", one):
                        fails["css"].append(f"deck/slides/{sid}.css: selector {one!r} must be scoped under #{sid}")
        html_p = root / "deck" / "slides" / f"{sid}.html"
        if html_p.is_file():
            src = html_p.read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r'\bstyle\s*=\s*(["\'])(.*?)\1', src, flags=re.I | re.S):
                decls = [d.strip() for d in m.group(2).split(";") if d.strip()]
                for d in decls:
                    prop = d.split(":", 1)[0].strip()
                    if not prop.startswith("--"):
                        fails["css"].append(f"deck/slides/{sid}.html: inline style {d!r} not allowed (move to deck/slides/{sid}.css)")


def check_citations_exist(
    root: Path,
    cited: set[str],
    fails: dict[str, list[str]],
    spec: dict | None = None,
) -> None:
    bib_p = root / "references.bib"
    if not bib_p.is_file():
        if cited:
            fails["cites"].append(f"references.bib missing for cited keys: {sorted(cited)}")
        return
    try:
        entries = references.parse_bib(bib_p.read_text(errors="replace"))
    except references.BibTeXError as exc:
        fails["cites"].append(f"invalid references.bib: {exc}")
        return
    keys = [k for k, _, _ in entries]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        fails["cites"].append(f"duplicate keys in references.bib: {dup}")
    if cited:
        missing = sorted(cited - set(keys))
        if missing:
            fails["cites"].append(f"cited keys missing from references.bib: {missing}")

    meta = spec.get("meta") if isinstance(spec, dict) else None
    max_age = MAX_SOURCE_AGE_YEARS
    historical_keys: set[str] = set()
    if isinstance(meta, dict):
        if isinstance(meta.get("max_source_age_years"), int) and meta["max_source_age_years"] > 0:
            max_age = meta["max_source_age_years"]
        for hk in meta.get("historical_citations") or []:
            if isinstance(hk, str) and hk.strip():
                historical_keys.add(hk.strip())
    if isinstance(spec, dict) and isinstance(spec.get("slides"), list):
        for sl in spec["slides"]:
            if isinstance(sl, dict):
                for hk in sl.get("historical_citations") or []:
                    if isinstance(hk, str) and hk.strip():
                        historical_keys.add(hk.strip())

    cur_year = datetime.date.today().year
    hist_marker_re = re.compile(r"\b(?:historical|classic|seminal|foundational)\b", re.I)
    for k, _, fields in entries:
        if cited and k not in cited:
            continue
        if k in historical_keys:
            continue
        hist_val = str(fields.get("historical") or "").strip().lower()
        if hist_val in ("1", "true", "yes"):
            continue
        if hist_marker_re.search(str(fields.get("keywords") or "")) or hist_marker_re.search(str(fields.get("note") or "")):
            continue
        year_m = re.search(r"\b(1[89]\d{2}|20\d{2})\b", str(fields.get("year") or ""))
        if year_m:
            pub_year = int(year_m.group(1))
            age = cur_year - pub_year
            if age > max_age:
                fails["freshness"].append(
                    f"citation '{k}' ({pub_year}) is {age} years old (>{max_age}y); update source or mark historical in references.bib/spec.yaml"
                )


def _validate_qr_url(raw: str) -> tuple[bool, str]:
    s = (raw or "").strip()
    if not s:
        return False, "empty destination URL"
    if any(c.isspace() for c in s):
        return False, "URL contains whitespace"
    parsed = urllib.parse.urlsplit(s)
    if parsed.scheme.lower() not in ("http", "https"):
        return False, f"unsupported scheme {parsed.scheme!r}"
    host = (parsed.hostname or "").lower().rstrip(".")
    if not host:
        return False, "missing hostname"
    if host in QR_PLACEHOLDER_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        return False, f"placeholder or local-only host {host!r}"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False, f"non-public IP {host!r}"
    except ValueError:
        if "." not in host:
            return False, f"hostname missing TLD {host!r}"
    return True, "ok"


def _check_live_qr_url(url: str, timeout: float = 8.0) -> tuple[bool, str]:
    headers = {"User-Agent": "open-deck-engine-qr-check/1.0"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code = getattr(resp, "status", 200)
                if 200 <= code < 400:
                    return True, f"HTTP {code}"
                return False, f"HTTP {code}"
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405):
                continue
            return False, f"HTTP {exc.code}"
        except Exception as exc:
            return False, str(exc)
    return False, "unreachable"


def _find_chromium_executable() -> str | None:
    if "CHROME_PATH" in os.environ or "CHROMIUM_PATH" in os.environ:
        for env_key in ("CHROME_PATH", "CHROMIUM_PATH"):
            p = (os.environ.get(env_key) or "").strip()
            if p and os.path.isfile(p) and os.access(p, os.X_OK):
                return p
        return None
    fixed = [
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        shutil.which("google-chrome"),
        "/usr/local/bin/chromium",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/usr/bin/google-chrome",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ]
    for p in fixed:
        if p and os.path.isfile(p) and os.access(p, os.X_OK):
            return p
    if "PLAYWRIGHT_BROWSERS_PATH" in os.environ:
        roots = [os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or ""]
    else:
        roots = [
            str(Path.home() / ".cache" / "ms-playwright"),
            str(Path.home() / "Library" / "Caches" / "ms-playwright"),
        ]
    for raw_root in roots:
        if not raw_root:
            continue
        rp = Path(raw_root)
        if not rp.is_dir():
            continue
        try:
            dirs = sorted((d for d in rp.iterdir() if d.is_dir() and d.name.startswith("chromium")), reverse=True)
        except OSError:
            continue
        for d in dirs:
            for rel in ("chrome-linux64/chrome", "chrome-linux/chrome", "chrome-mac/Chromium.app/Contents/MacOS/Chromium"):
                cand = d / rel
                if cand.is_file() and os.access(cand, os.X_OK):
                    return str(cand)
    return None


def _rasterize_svg_with_chromium(svg_path: Path, out_png: Path) -> bool:
    chrome = _find_chromium_executable()
    if not chrome:
        return False
    wrap_html = out_png.parent / "qr-wrap.html"
    profile_dir = out_png.parent / "chrome-profile"
    svg_uri = html.escape(svg_path.resolve().as_uri(), quote=True)
    wrap_html.write_text(
        "<!doctype html><html><head><meta charset=\"utf-8\"><style>"
        "html,body{margin:0;padding:0;width:480px;height:480px;background:#ffffff;overflow:hidden;}"
        "body{display:flex;align-items:center;justify-content:center;}"
        "img{width:448px;height:448px;object-fit:contain;display:block;}"
        f"</style></head><body><img src=\"{svg_uri}\" alt=\"\"></body></html>",
        encoding="utf-8",
    )
    cmd = [
        chrome,
        "--headless",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu",
        "--no-first-run",
        "--disable-extensions",
        "--disable-background-networking",
        "--hide-scrollbars",
        "--force-device-scale-factor=1",
        "--window-size=480,480",
        f"--user-data-dir={profile_dir}",
        f"--screenshot={out_png}",
        wrap_html.resolve().as_uri(),
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=25)
    except Exception:
        return False
    return r.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 0


def _rasterize_svg_to_png(svg_path: Path, out_png: Path) -> tuple[bool, str]:
    mode = os.environ.get("DECK_QR_SVG_RENDERER", "auto").strip().lower() or "auto"
    if mode == "none":
        return False, "no standard SVG renderer available"
    if mode in ("auto", "rsvg") and shutil.which("rsvg-convert"):
        r = subprocess.run(
            ["rsvg-convert", "-b", "white", "-w", "480", "-o", str(out_png), str(svg_path)],
            capture_output=True,
            timeout=20,
        )
        if r.returncode == 0 and out_png.is_file():
            return True, "rsvg-convert"
    if mode in ("auto", "resvg") and shutil.which("resvg"):
        r = subprocess.run(
            ["resvg", "--background", "white", "--width", "480", str(svg_path), str(out_png)],
            capture_output=True,
            timeout=20,
        )
        if r.returncode == 0 and out_png.is_file():
            return True, "resvg"
    if mode in ("auto", "cairosvg"):
        try:
            import cairosvg
            cairosvg.svg2png(
                url=str(svg_path),
                write_to=str(out_png),
                output_width=480,
                background_color="white",
            )
            if out_png.is_file():
                return True, "cairosvg"
        except Exception:
            pass
    if mode in ("auto", "magick", "convert"):
        for tool in ("magick", "convert"):
            if mode in ("auto", tool) and shutil.which(tool):
                r = subprocess.run(
                    [tool, "-background", "white", str(svg_path), "-alpha", "remove", "-alpha", "off", str(out_png)],
                    capture_output=True,
                    timeout=20,
                )
                if r.returncode == 0 and out_png.is_file():
                    return True, tool
    if mode in ("auto", "chromium"):
        if _rasterize_svg_with_chromium(svg_path, out_png):
            return True, "chromium"
    if mode != "auto":
        return False, f"requested SVG renderer {mode!r} unavailable"
    return False, "no standard SVG renderer available"


def _extract_svg_expected_url(img_path: Path) -> str:
    if img_path.suffix.lower() != ".svg" or not img_path.is_file():
        return ""
    txt = img_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'data-qr-url\s*=\s*["\']([^"\']+)["\']', txt, re.I)
    if m:
        return m.group(1).strip()
    m2 = re.search(r"<desc[^>]*>\s*(https?://[^<\s]+)\s*</desc>", txt, re.I)
    if m2:
        return m2.group(1).strip()
    return ""


def _decode_qr_with_node(img_path: Path, tmp_dir: Path | None = None) -> tuple[list[str] | None, str]:
    node_bin = shutil.which("node")
    helper = TOOLS / "decode_qr.mjs"
    if not node_bin or not helper.is_file():
        return None, "node-helper-unavailable"
    png_target = img_path
    local_tmp: tempfile.TemporaryDirectory | None = None
    try:
        if img_path.suffix.lower() != ".png":
            try:
                from PIL import Image
            except ImportError:
                return None, "non-png-requires-pillow-or-zbar"
            if tmp_dir is None:
                local_tmp = tempfile.TemporaryDirectory(prefix="ode-qr-png-")
                png_target = Path(local_tmp.name) / "qr.png"
            else:
                png_target = tmp_dir / "qr-converted.png"
            with Image.open(img_path) as im:
                im.convert("RGBA").save(png_target, format="PNG")
        res = subprocess.run(
            [node_bin, str(helper), str(png_target)],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if res.returncode == 2:
            return None, "jsqr-pngjs-not-installed"
        if res.returncode != 0:
            return None, f"decode_qr.mjs exit {res.returncode}"
        parsed = json.loads(res.stdout)
        if not parsed.get("ok"):
            return None, str(parsed.get("error") or "decode_qr-error")
        payloads = [str(p).strip() for p in parsed.get("payloads") or [] if str(p).strip()]
        return payloads, "jsqr"
    except Exception:
        return None, "decode_qr-error"
    finally:
        if local_tmp is not None:
            local_tmp.cleanup()


def _decode_qr_image(img_path: Path, decoder_cmd: str | None = None) -> tuple[list[str] | None, str]:
    if not img_path.is_file():
        return None, f"missing file {img_path}"

    cmd_str = (decoder_cmd or os.environ.get("DECK_QR_DECODER_CMD", "")).strip()
    if cmd_str:
        res = subprocess.run(shlex.split(cmd_str) + [str(img_path)], capture_output=True, text=True, timeout=20)
        if res.returncode != 0:
            return [], f"decoder-cmd exit {res.returncode}"
        return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()], "decoder-cmd"

    is_svg = img_path.suffix.lower() == ".svg"
    tmp_dir: tempfile.TemporaryDirectory | None = None
    raster_path = img_path
    raster_tag = ""
    if is_svg:
        tmp_dir = tempfile.TemporaryDirectory(prefix="ode-qr-")
        cand_png = Path(tmp_dir.name) / "qr.png"
        ok_rast, rast_info = _rasterize_svg_to_png(img_path, cand_png)
        if ok_rast:
            raster_path = cand_png
            raster_tag = f" ({rast_info})"
        else:
            tmp_dir.cleanup()
            return None, rast_info

    try:
        if shutil.which("zbarimg"):
            res = subprocess.run(["zbarimg", "--quiet", "--raw", str(raster_path)], capture_output=True, text=True, timeout=20)
            return ([ln.strip() for ln in res.stdout.splitlines() if ln.strip()] if res.returncode == 0 else []), f"zbarimg{raster_tag}"
        try:
            import cv2
            img = cv2.imread(str(raster_path))
            if img is not None:
                val, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
                return ([val.strip()] if val and val.strip() else []), f"cv2{raster_tag}"
        except ImportError:
            pass
        try:
            from PIL import Image
            from pyzbar.pyzbar import decode as zbar_decode
            res = zbar_decode(Image.open(raster_path))
            return [r.data.decode("utf-8", errors="replace").strip() for r in res if r.data], f"pyzbar{raster_tag}"
        except ImportError:
            pass
        try:
            from PIL import Image
            import zxingcpp
            res = zxingcpp.read_barcodes(Image.open(raster_path))
            return [r.text.strip() for r in res if r.text], f"zxingcpp{raster_tag}"
        except ImportError:
            pass

        node_payloads, node_tag = _decode_qr_with_node(raster_path, Path(tmp_dir.name) if tmp_dir else None)
        if node_payloads is not None:
            return node_payloads, f"{node_tag}{raster_tag}"
        return None, f"no standard QR decoder available{raster_tag}"
    finally:
        if tmp_dir is not None:
            tmp_dir.cleanup()


_HTML_VOID_TAGS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})


class _QrRefParser(HTMLParser):
    def __init__(self, default_source: str = ""):
        super().__init__(convert_charrefs=True)
        self.default_source = default_source
        self.items: list[dict] = []
        self._stack: list[tuple[str, str, str, str]] = []
        self._in_script_or_style = 0

    def _current_slide(self) -> str:
        for tag, sid, _decl, _href in reversed(self._stack):
            if tag == "section" and sid:
                return sid
        return self.default_source

    def _ancestor_urls(self) -> list[str]:
        urls: list[str] = []
        for _tag, _sid, decl, href in self._stack:
            if decl and decl not in urls:
                urls.append(decl)
            if href and href not in urls:
                urls.append(href)
        return urls

    def handle_starttag(self, tag, attrs, self_closing: bool = False):
        low = tag.lower()
        if low in ("script", "style"):
            if not self_closing:
                self._in_script_or_style += 1
            return
        if self._in_script_or_style > 0:
            return
        amap = {k.lower(): (v or "") for k, v in attrs if k}
        cls = amap.get("class", "")
        raw_src = (amap.get("src") or amap.get("href") or amap.get("xlink:href") or "").strip()
        decl = amap.get("data-qr-url", "").strip()
        a_href = ""
        if low == "a":
            href = amap.get("href", "").strip()
            if re.match(r"^https?://", href, re.I):
                a_href = href

        is_img_like = low in ("img", "image")
        is_qr = (
            "data-qr" in amap
            or bool(decl)
            or bool(re.search(r"\bqr(?:[-_]|$)", cls, re.I))
            or (is_img_like and bool(QR_NAME_RE.search(raw_src)))
        )
        anc_urls = self._ancestor_urls()
        if is_img_like and not is_qr and any(d for _t, _s, d, _h in self._stack):
            is_qr = True

        if is_qr:
            declared_urls: list[str] = []
            if decl:
                declared_urls.append(decl)
            if is_img_like:
                for u in anc_urls:
                    if u not in declared_urls:
                        declared_urls.append(u)
            img_src = ""
            if is_img_like:
                img_src = raw_src
            elif raw_src and not re.match(r"^[a-z]+:", raw_src, re.I):
                clean = raw_src.split("?", 1)[0].split("#", 1)[0]
                if Path(clean).suffix.lower() in QR_IMAGE_EXTS:
                    img_src = raw_src
            self.items.append({
                "source": self._current_slide(),
                "tag": low,
                "src": img_src,
                "declared_url": decl,
                "declared_urls": declared_urls,
            })

        if not self_closing and low not in _HTML_VOID_TAGS:
            sid = amap.get("id", "").strip() if low == "section" else ""
            self._stack.append((low, sid, decl, a_href))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs, self_closing=True)

    def handle_endtag(self, tag):
        low = tag.lower()
        if low in ("script", "style"):
            if self._in_script_or_style > 0:
                self._in_script_or_style -= 1
            return
        if self._in_script_or_style > 0 or low in _HTML_VOID_TAGS:
            return
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == low:
                del self._stack[i:]
                break


def scan_qr_sources(
    deck_root: Path | None,
    html_sources: list[tuple[str, str]],
    extra_files: list[Path] | None = None,
    check_urls: bool = False,
    decoder_cmd: str | None = None,
    timeout: float = 8.0,
) -> dict:
    findings: list[dict] = []
    fails: list[str] = []
    warns: list[str] = []
    resolved_root = deck_root.resolve() if deck_root is not None else None

    html_items: list[dict] = []
    for src_label, html_txt in html_sources:
        parser = _QrRefParser(default_source=src_label)
        parser.feed(html_txt)
        parser.close()
        html_items.extend(parser.items)

    occurrences: list[dict] = []
    referenced_files: set[Path] = set()
    attr_only_items: list[dict] = []

    for idx, it in enumerate(html_items, 1):
        src = it["src"]
        if src and not re.match(r"^[a-z]+:", src, re.I) and resolved_root is not None:
            clean_src = src.split("?", 1)[0].split("#", 1)[0]
            cand = (resolved_root / "deck" / clean_src.lstrip("./")).resolve()
            if cand.is_relative_to(resolved_root) and cand.is_file():
                referenced_files.add(cand)
                occurrences.append({
                    "source": it["source"] or f"occurrence#{idx}",
                    "occurrence": idx,
                    "file": cand,
                    "declared_urls": list(it["declared_urls"]),
                })
            else:
                ctx = it["source"] or f"occurrence#{idx}"
                fails.append(f"{ctx}: QR image file missing or outside deck root ({src})")
        elif it["declared_urls"]:
            attr_only_items.append(it)

    if resolved_root is not None:
        assets_dir = resolved_root / "deck" / "assets"
        if assets_dir.is_dir():
            for p in sorted(assets_dir.rglob("*")):
                if p.is_file() and p.suffix.lower() in QR_IMAGE_EXTS and QR_NAME_RE.search(p.as_posix()):
                    rp = p.resolve()
                    if rp not in referenced_files:
                        referenced_files.add(rp)
                        occurrences.append({
                            "source": "assets",
                            "occurrence": 0,
                            "file": rp,
                            "declared_urls": [],
                        })

    for ef in extra_files or []:
        rp = ef.resolve()
        occurrences.append({
            "source": rp.name,
            "occurrence": 0,
            "file": rp,
            "declared_urls": [],
        })

    live_cache: dict[str, tuple[bool, str]] = {}

    def check_live_cached(url: str) -> tuple[bool, str]:
        if url not in live_cache:
            live_cache[url] = _check_live_qr_url(url, timeout=timeout)
        return live_cache[url]

    for it in attr_only_items:
        src_label = it["source"] or "html"
        for decl in it["declared_urls"]:
            ok_u, reason = _validate_qr_url(decl)
            rec = {"source": src_label, "kind": "html-attr", "url": decl, "syntax_ok": ok_u, "reason": reason}
            if not ok_u:
                fails.append(f"{src_label}: invalid data-qr-url {decl!r} ({reason})")
            elif check_urls:
                live_ok, live_msg = check_live_cached(decl)
                rec["live_ok"] = live_ok
                rec["live_status"] = live_msg
                if not live_ok:
                    fails.append(f"{src_label}: QR URL unreachable {decl!r} ({live_msg})")
            findings.append(rec)

    decode_cache: dict[Path, tuple[list[str] | None, str]] = {}
    svg_expected_cache: dict[Path, str] = {}

    for occ in occurrences:
        fp: Path = occ["file"]
        src_label: str = occ["source"]
        ctx = f"{src_label} ({fp.name})" if src_label and src_label != fp.name else fp.name
        declared_urls: list[str] = occ["declared_urls"]

        if fp not in svg_expected_cache:
            svg_expected_cache[fp] = _extract_svg_expected_url(fp)
        svg_expected = svg_expected_cache[fp]

        expected_urls: list[str] = []
        for decl in declared_urls:
            if decl not in expected_urls:
                expected_urls.append(decl)
            ok_u, reason = _validate_qr_url(decl)
            if not ok_u:
                fails.append(f"{ctx}: invalid declared QR URL {decl!r} ({reason})")
            elif check_urls:
                live_ok, live_msg = check_live_cached(decl)
                if not live_ok:
                    fails.append(f"{ctx}: QR URL unreachable {decl!r} ({live_msg})")

        if len(expected_urls) > 1:
            fails.append(f"{ctx}: conflicting declared QR URLs on occurrence ({expected_urls!r})")

        if svg_expected:
            ok_u, reason = _validate_qr_url(svg_expected)
            if not ok_u:
                fails.append(f"{ctx}: invalid expected SVG QR URL {svg_expected!r} ({reason})")
            elif check_urls:
                live_ok, live_msg = check_live_cached(svg_expected)
                if not live_ok:
                    fails.append(f"{ctx}: QR URL unreachable {svg_expected!r} ({live_msg})")
            for decl in declared_urls:
                if svg_expected != decl:
                    fails.append(f"{ctx}: SVG expected URL {svg_expected!r} != HTML declared URL {decl!r}")
            if svg_expected not in expected_urls:
                expected_urls.append(svg_expected)

        was_cached = fp in decode_cache
        if not was_cached:
            decode_cache[fp] = _decode_qr_image(fp, decoder_cmd=decoder_cmd)
        decoded, backend = decode_cache[fp]

        if decoded is None:
            fails.append(
                f"{ctx}: QR image could not be decoded ({backend}; install rsvg-convert/resvg/cairosvg/ImageMagick/Chromium and zbarimg/pyzbar/cv2 or run npm ci for jsqr+pngjs, or pass --skip-qr)"
            )
            findings.append({
                "source": src_label,
                "file": str(fp),
                "backend": backend,
                "cached_decode": was_cached,
                "decoded": None,
                "expected_urls": expected_urls,
            })
            continue
        if not decoded:
            fails.append(f"{ctx}: QR image failed to decode ({backend})")
            findings.append({
                "source": src_label,
                "file": str(fp),
                "backend": backend,
                "cached_decode": was_cached,
                "decoded": [],
                "expected_urls": expected_urls,
            })
            continue
        for payload in decoded:
            ok_u, reason = _validate_qr_url(payload)
            rec = {
                "source": src_label,
                "file": str(fp),
                "backend": backend,
                "cached_decode": was_cached,
                "payload": payload,
                "syntax_ok": ok_u,
                "reason": reason,
            }
            if expected_urls:
                rec["expected_urls"] = expected_urls
            for exp in expected_urls:
                if payload != exp:
                    fails.append(f"{ctx}: decoded QR payload {payload!r} != expected URL {exp!r}")
            if not ok_u:
                fails.append(f"{ctx}: invalid decoded QR URL {payload!r} ({reason})")
            elif check_urls:
                live_ok, live_msg = check_live_cached(payload)
                rec["live_ok"] = live_ok
                rec["live_status"] = live_msg
                if not live_ok:
                    fails.append(f"{ctx}: QR URL unreachable {payload!r} ({live_msg})")
            findings.append(rec)

    return {
        "ok": len(fails) == 0,
        "checked_count": len(findings),
        "has_qr": bool(html_items or occurrences),
        "fails": fails,
        "warns": warns,
        "findings": findings,
    }


def check_qr_codes(
    root: Path,
    html_txt: str,
    fails: dict[str, list[str]],
    warns: dict[str, list[str]],
    check_urls: bool = False,
    skip_qr: bool = False,
    extra_html_sources: list[tuple[str, str]] | None = None,
) -> None:
    sources = [("deck", html_txt)] + list(extra_html_sources or [])
    if skip_qr:
        has_refs = False
        for _, src_txt in sources:
            parser = _QrRefParser()
            parser.feed(src_txt)
            parser.close()
            if parser.items:
                has_refs = True
                break
        assets_dir = root.resolve() / "deck" / "assets"
        has_assets = bool(
            assets_dir.is_dir()
            and any(
                p.is_file() and p.suffix.lower() in QR_IMAGE_EXTS and QR_NAME_RE.search(p.as_posix())
                for p in assets_dir.rglob("*")
            )
        )
        if has_refs or has_assets:
            warns["qr"].append("skipped QR verification (--skip-qr)")
        return

    res = scan_qr_sources(root, sources, check_urls=check_urls)
    fails["qr"].extend(res["fails"])
    warns["qr"].extend(res["warns"])


def find_ai_slop_in_html(html_txt: str, out_errors: list[str], strip_footer: bool = False) -> None:
    vis = re.sub(r"<(script|style)\b.*?</\1(?:\s[^>]*)?>", "", html_txt, flags=re.S | re.I)
    vis = re.sub(r'<section[^>]*data-kind="references".*?</section>', "", vis, flags=re.S)
    if strip_footer:
        vis = re.sub(r"<footer\b.*?</footer>", "", vis, flags=re.S)
    vis_txt = re.sub(r"<[^>]+>", " ", vis)
    for pname, pat in AI_SLOP_PATTERNS:
        if pat.search(vis_txt):
            out_errors.append(f"HTML {pname}")


class BrowserUnavailableError(RuntimeError):
    pass


def run_browser_probe(
    deck_html: Path,
    out_json: Path,
    viewports: list[tuple[int, int]] | None = None,
    slides_filter: list[str] | None = None,
) -> dict:
    vp_list = viewports if viewports is not None else [(1440, 900), (1280, 720), (390, 844)]
    vp_arg = ",".join(f"{w}x{h}" for w, h in vp_list) if vp_list else "none"
    cmd = [
        "node",
        str(TOOLS / "measure.js"),
        "--deck", str(deck_html),
        "--out", str(out_json),
        "--viewports", vp_arg,
    ]
    if slides_filter:
        cmd.extend(["--slides", ",".join(slides_filter)])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        msg = (r.stderr or r.stdout or f"measure.js exit {r.returncode}").strip()
        if re.search(r"Cannot locate playwright|Executable doesn't exist|Failed to launch|cannot open shared object", msg, re.I):
            raise BrowserUnavailableError(msg.splitlines()[0])
        raise RuntimeError(msg)
    return json.loads(out_json.read_text())


def apply_measure_results(data: dict, fails: dict[str, list[str]]) -> None:
    for err in data.get("errors", []):
        fails["runtime"].append(err)
    for sl_m in data.get("slides", []):
        sid = sl_m.get("id", "?")
        kind = sl_m.get("kind", "")
        for err in sl_m.get("errors", []):
            fails["runtime"].append(f"{sid}: {err}")
        for st in sl_m.get("steps", []):
            k = st.get("step", 1)
            if kind != "references" and (st.get("words") or 0) > MAX_SLIDE_VISIBLE_WORDS:
                fails["density"].append(f"{sid} step {k}: {st['words']} rendered body words exceeds {MAX_SLIDE_VISIBLE_WORDS}")
            for sm in st.get("small", []):
                fails["font"].append(f"{sid} step {k}: body text {sm['px']}px < 28px in {sm['desc']}")
            for o in st.get("outside", []):
                fails["stage"].append(f"{sid} step {k}: off-stage ({o['by']}) in {o['desc']}")
            for f_ov in st.get("overFooter", []):
                fails["footer"].append(f"{sid} step {k}: overlaps footer by {f_ov['depth']}px in {f_ov['desc']}")
            for cl in st.get("clipped", []):
                fails["stage"].append(f"{sid} step {k}: clipped overflow in {cl['desc']} ({cl['scroll']} > {cl['client']})")
            for sv in st.get("svgOverflow", []):
                fails["stage"].append(f"{sid} step {k}: {sv}")


_SOURCE_SHA_RE = re.compile(r'<meta\s+name="deck-source-sha256"\s+content="([0-9a-f]{64})"', re.I)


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
        rel = _normalize_local_ref(raw_url)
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
                        rel = _normalize_local_ref(href)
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


def _extract_deck_source_sha256(html_txt: str) -> str | None:
    m = _SOURCE_SHA_RE.search(html_txt)
    return m.group(1).lower() if m else None


def _run_verify(a, stage_root: Path | None, fails: dict[str, list[str]], warns: dict[str, list[str]]) -> None:
    staged_index: Path | None = None
    staged_dist_html: Path | None = None
    if stage_root is not None:
        staged_index = stage_root / "index.html"
        staged_export_dir = stage_root / "dist"
        staged_dist_html = staged_export_dir / "deck.html"
        build_cmd = [
            sys.executable,
            str(ROOT / "deck" / "build.py"),
            "--out",
            str(staged_index),
            "--export",
            "--html-only",
            "--export-dir",
            str(staged_export_dir),
            "--strict",
        ]
        r = subprocess.run(build_cmd, capture_output=True, text=True)
        if r.returncode != 0:
            fails["build"].append(r.stderr.strip() or r.stdout.strip())

    spec_p = ROOT / "deck" / "spec.yaml"
    notes_p = ROOT / "deck" / "notes.yaml"
    if not spec_p.is_file():
        fails["spec"].append("missing deck/spec.yaml")
        spec = {}
    else:
        try:
            loaded_spec = load_yaml_strict(spec_p.read_text())
            if loaded_spec is None:
                spec = {}
            elif not isinstance(loaded_spec, dict):
                fails["spec"].append("malformed deck/spec.yaml (expected mapping)")
                spec = {}
            else:
                spec = loaded_spec
        except yaml.YAMLError as exc:
            fails["spec"].append(f"YAML error in deck/spec.yaml: {exc}")
            spec = {}

    if not notes_p.is_file():
        fails["notes"].append("missing deck/notes.yaml (run tools/merge_notes.py)")
        notes = {}
    else:
        try:
            loaded_notes = load_yaml_strict(notes_p.read_text())
            if loaded_notes is None:
                notes = {}
            elif not isinstance(loaded_notes, dict):
                fails["notes"].append("malformed deck/notes.yaml (expected mapping)")
                notes = {}
            else:
                notes = loaded_notes
        except yaml.YAMLError as exc:
            fails["notes"].append(f"YAML error in deck/notes.yaml: {exc}")
            notes = {}

    raw_slides = spec.get("slides")
    slides = []
    if raw_slides is None or raw_slides == []:
        fails["spec"].append("deck/spec.yaml contains 0 slides")
    elif not isinstance(raw_slides, list):
        fails["spec"].append(f"malformed deck/spec.yaml 'slides' (expected list, got {type(raw_slides).__name__})")
    else:
        for idx_s, raw_sl in enumerate(raw_slides, 1):
            if not isinstance(raw_sl, dict):
                fails["spec"].append(f"deck/spec.yaml slide #{idx_s} must be a mapping")
                continue
            sid = raw_sl.get("id")
            if not isinstance(sid, str) or not sid.strip():
                fails["spec"].append(f"deck/spec.yaml slide #{idx_s} has empty or non-string id")
                continue
            raw_steps = raw_sl.get("steps", 1)
            steps_int = _parse_steps(raw_steps)
            if steps_int is None:
                fails["spec"].append(f"deck/spec.yaml slide {sid!r} has invalid steps {raw_steps!r} (expected integer >= 1)")
                continue
            sl_copy = dict(raw_sl)
            sl_copy["steps"] = steps_int
            slides.append(sl_copy)

    if slides:
        ids = [s.get("id") for s in slides]
        if any(not isinstance(sid, str) or not sid.strip() for sid in ids) or len(set(ids)) != len(ids):
            fails["spec"].append("deck/spec.yaml has empty or duplicate slide ids")

    validate_deck_schemas(ROOT, spec, slides, fails)
    validate_tokens_and_themes(ROOT, spec, fails)
    validate_credits_parity(ROOT, fails)

    effective_notes = dict(notes)
    overlay_failed: set[str] = set()
    parts_dir = ROOT / "deck" / "notes_parts"
    if parts_dir.is_dir():
        for part in sorted(parts_dir.glob("*.yaml")):
            part_sid = part.stem
            try:
                raw_part = load_yaml_strict(part.read_text())
            except yaml.YAMLError as exc:
                fails["notes"].append(f"{part_sid}: YAML error in notes_parts/{part.name}: {exc}")
                overlay_failed.add(part_sid)
                continue
            if raw_part is None:
                effective_notes[part_sid] = {}
            elif not isinstance(raw_part, dict):
                fails["notes"].append(f"{part_sid}: malformed notes_parts/{part.name} (expected mapping, got {type(raw_part).__name__})")
                overlay_failed.add(part_sid)
            elif part_sid in raw_part:
                if not isinstance(raw_part[part_sid], dict):
                    fails["notes"].append(
                        f"{part_sid}: malformed notes_parts/{part.name} ('{part_sid}' expected mapping, got {type(raw_part[part_sid]).__name__})"
                    )
                    overlay_failed.add(part_sid)
                else:
                    effective_notes[part_sid] = raw_part[part_sid]
            else:
                effective_notes[part_sid] = raw_part

    expected_slides = [(sl.get("id", ""), sl["steps"]) for sl in slides]
    cited = set()
    for sl in slides:
        sid = sl.get("id", "")
        if sl.get("kind") == "references":
            continue
        if sid not in overlay_failed:
            validate_notes_entry(sid, sl, effective_notes.get(sid), cited, fails, warns)

    check_notes_rhythm(slides, effective_notes, fails)
    check_citations_exist(ROOT, cited, fails, spec=spec)

    current_sha = compute_deck_source_sha256(ROOT)
    idx = ROOT / "deck" / "index.html"
    dist_html = ROOT / "dist" / "deck.html"
    asset_base: Path | None = None
    allow_browser = True
    if a.html is not None:
        target_html = a.html.resolve()
        if not target_html.is_file():
            fails["build"].append(f"missing built HTML: {a.html}")
        else:
            built_sha = _extract_deck_source_sha256(target_html.read_text(encoding="utf-8", errors="replace"))
            if built_sha != current_sha:
                fails["build"].append(
                    f"stale built HTML ({a.html}): deck sources changed since build; rebuild before verifying"
                )
    elif stage_root is not None:
        if staged_dist_html is not None and staged_dist_html.is_file():
            target_html = staged_dist_html
        elif staged_index is not None and staged_index.is_file():
            target_html = staged_index
            asset_base = ROOT / "deck"
            allow_browser = False
        else:
            target_html = staged_dist_html or dist_html
            if not fails["build"]:
                fails["build"].append("staged build did not produce deck HTML")
    elif dist_html.is_file():
        target_html = dist_html
        dist_sha = _extract_deck_source_sha256(dist_html.read_text(encoding="utf-8", errors="replace"))
        if dist_sha != current_sha:
            fails["build"].append(
                "stale dist/deck.html: deck sources changed since last build; rebuild before verifying or pass --html <path>"
            )
    elif idx.is_file():
        target_html = idx
        idx_sha = _extract_deck_source_sha256(idx.read_text(encoding="utf-8", errors="replace"))
        if idx_sha != current_sha:
            fails["build"].append(
                "stale deck/index.html: deck sources changed since last build; rebuild before verifying or pass --html <path>"
            )
    else:
        target_html = dist_html
        fails["build"].append("missing built HTML (expected dist/deck.html or deck/index.html)")

    if target_html.is_file():
        html_txt = target_html.read_text(encoding="utf-8", errors="replace")
        effective_base = asset_base or target_html.parent
        fails["assets"].extend(validate_local_asset_refs(effective_base, html_txt))
        find_ai_slop_in_html(html_txt, fails["ai-slop"])
        validate_slide_html_and_css(ROOT, slides, html_txt, fails)
        extra_qr_sources = None
        if effective_base.resolve() != (ROOT / "deck").resolve():
            extra_qr_sources = []
            for sl in slides:
                sid = sl.get("id", "")
                if not SAFE_SLIDE_ID_RE.fullmatch(sid):
                    continue
                hp = _resolve_deck_file(ROOT / "deck", "slides", f"{sid}.html")
                if hp is not None:
                    extra_qr_sources.append((hp.name, hp.read_text(encoding="utf-8", errors="replace")))
        check_qr_codes(
            ROOT,
            html_txt,
            fails,
            warns,
            check_urls=a.check_urls,
            skip_qr=a.skip_qr,
            extra_html_sources=extra_qr_sources,
        )
        if slides:
            sec_slides, data_slides = extract_html_structure(html_txt)
            reconcile_slides(expected_slides, sec_slides, "HTML <section.slide>", fails["build"])
            reconcile_slides(expected_slides, data_slides, "HTML #deck-data", fails["build"])

    if not a.skip_browser and allow_browser and target_html.is_file():
        mjson = a.out_dir / "measure.json"
        try:
            data = run_browser_probe(target_html, mjson)
            if slides:
                stat_slides = [(s.get("id") or "", _parse_steps(s.get("steps"))) for s in data.get("static_slides") or []]
                dyn_slides = [(s.get("id") or "", _parse_steps(s.get("steps"))) for s in data.get("deck_slides") or []]
                reconcile_slides(expected_slides, stat_slides, "browser DOM <section.slide>", fails["runtime"])
                reconcile_slides(expected_slides, dyn_slides, "browser window.deck", fails["runtime"])
            apply_measure_results(data, fails)
        except BrowserUnavailableError as exc:
            if a.require_browser:
                fails["measure"].append(str(exc))
            else:
                warns["browser"].append(f"skipped browser geometry checks ({exc})")
        except Exception as exc:
            fails["measure"].append(str(exc))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--skip-browser", action="store_true")
    ap.add_argument("--require-browser", action="store_true")
    ap.add_argument("--check-urls", action="store_true")
    ap.add_argument("--skip-qr", action="store_true")
    ap.add_argument("--html", type=Path, default=None, help="verify a specific built HTML file instead of dist/deck.html (or deck/index.html)")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "build" / "qa")
    a = ap.parse_args()

    fails = defaultdict(list)
    warns = defaultdict(list)

    if not a.no_build and a.html is None:
        with tempfile.TemporaryDirectory(prefix="verify-stage-") as stage_tmp:
            _run_verify(a, Path(stage_tmp), fails, warns)
    else:
        _run_verify(a, None, fails, warns)

    for rule, items in fails.items():
        for it in items:
            print(f"FAIL [{rule}] {it}")
    for rule, items in warns.items():
        for it in items:
            print(f"WARN [{rule}] {it}")
    nf = sum(len(v) for v in fails.values())
    nw = sum(len(v) for v in warns.values())
    print("-" * 60)
    print(f"verify: {'FAILED, ' + str(nf) + ' violation(s)' if nf else 'ALL CHECKS PASSED'}, {nw} warning(s)")
    sys.exit(1 if nf else 0)


if __name__ == "__main__":
    main()
