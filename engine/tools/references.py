#!/usr/bin/env python3
"""Self-contained pure-Python BibTeX parser and APA-style citation renderer for Open Deck Engine."""
import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIB = ROOT / "references.bib"


class BibTeXError(ValueError):
    pass


def _skip_ws(text: str, pos: int) -> int:
    n = len(text)
    while pos < n and text[pos] in " \t\r\n":
        pos += 1
    return pos


def _parse_braced(text: str, pos: int, cite_key: str, field_key: str) -> tuple[str, int]:
    depth = 1
    start = pos
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    raise BibTeXError(f"unterminated '{{' in field '{field_key}' of '{cite_key}'")


def _parse_quoted(text: str, pos: int, cite_key: str, field_key: str) -> tuple[str, int]:
    depth = 0
    start = pos
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            if depth == 0:
                raise BibTeXError(f"unmatched '}}' in quoted field '{field_key}' of '{cite_key}'")
            depth -= 1
        elif ch == '"' and depth == 0:
            return text[start:i], i + 1
        i += 1
    raise BibTeXError(f"unterminated quote in field '{field_key}' of '{cite_key}'")


def _parse_value_expr(text: str, pos: int, macros: dict[str, str], cite_key: str, field_key: str) -> tuple[str, int]:
    parts: list[str] = []
    n = len(text)
    while True:
        i = _skip_ws(text, pos)
        if i >= n:
            raise BibTeXError(f"unterminated value for field '{field_key}' in '{cite_key}'")
        if text[i] == "{":
            chunk, i = _parse_braced(text, i + 1, cite_key, field_key)
            parts.append(chunk)
        elif text[i] == '"':
            chunk, i = _parse_quoted(text, i + 1, cite_key, field_key)
            parts.append(chunk)
        else:
            m_bare = re.match(r"[A-Za-z0-9_.:/-]+", text[i:])
            if not m_bare:
                raise BibTeXError(f"unexpected character {text[i]!r} in field '{field_key}' of '{cite_key}'")
            tok = m_bare.group(0)
            parts.append(macros.get(tok.lower(), tok))
            i += len(tok)
        i = _skip_ws(text, i)
        if i < n and text[i] == "#":
            pos = i + 1
            continue
        return "".join(parts), i


def _skip_comment_entry(text: str, pos: int, open_ch: str, close_ch: str) -> int:
    brace_depth = 1 if open_ch == "{" else 0
    paren_depth = 1 if open_ch == "(" else 0
    in_quotes = False
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if open_ch == "(" and ch == '"' and brace_depth == 0:
            in_quotes = not in_quotes
        elif ch == "{" and not in_quotes:
            brace_depth += 1
        elif ch == "}" and not in_quotes:
            if brace_depth > 0:
                brace_depth -= 1
                if open_ch == "{" and brace_depth == 0:
                    return i + 1
        elif open_ch == "(" and not in_quotes and brace_depth == 0:
            if ch == "(":
                paren_depth += 1
            elif ch == ")":
                paren_depth -= 1
                if paren_depth == 0:
                    return i + 1
        i += 1
    raise BibTeXError("unterminated @comment entry")


def _clean_bib_value(val: str) -> str:
    s = val.replace("\\&", "&").replace('\\"', '"').replace("~", " ").replace("\\,", " ")
    s = re.sub(r"[{}]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def parse_bib(text: str) -> list[tuple[str, str, dict[str, str]]]:
    entries: list[tuple[str, str, dict[str, str]]] = []
    seen_keys: dict[str, str] = {}
    dup_keys: list[str] = []
    macros: dict[str, str] = {}
    i, n = 0, len(text)
    while i < n:
        at = text.find("@", i)
        if at == -1:
            break
        line_start = text.rfind("\n", 0, at) + 1
        if "%" in text[line_start:at]:
            nl = text.find("\n", at)
            i = n if nl == -1 else nl + 1
            continue
        if at > 0 and re.match(r"[A-Za-z0-9._+-]", text[at - 1]):
            i = at + 1
            continue
        m_type = re.match(r"@([A-Za-z]+)", text[at:])
        if not m_type:
            raise BibTeXError(f"invalid '@' directive near offset {at}")
        etype = m_type.group(1).lower()
        j = _skip_ws(text, at + len(m_type.group(0)))
        if j >= n or text[j] not in "{(":
            raise BibTeXError(f"expected '{{' or '(' after @{etype}")
        open_ch = text[j]
        close_ch = "}" if open_ch == "{" else ")"
        i = j + 1

        if etype == "comment":
            i = _skip_comment_entry(text, i, open_ch, close_ch)
            continue
        if etype == "preamble":
            _, i = _parse_value_expr(text, i, macros, "@preamble", "preamble")
            i = _skip_ws(text, i)
            if i >= n or text[i] != close_ch:
                raise BibTeXError(f"unterminated @preamble entry (expected '{close_ch}')")
            i += 1
            continue
        if etype == "string":
            i = _skip_ws(text, i)
            m_k = re.match(r"[A-Za-z0-9_:-]+", text[i:])
            if not m_k:
                raise BibTeXError("expected macro name in @string")
            m_key = m_k.group(0).lower()
            i = _skip_ws(text, i + len(m_k.group(0)))
            if i >= n or text[i] != "=":
                raise BibTeXError(f"expected '=' in @string '{m_key}'")
            val, i = _parse_value_expr(text, i + 1, macros, "@string", m_key)
            macros[m_key] = val.strip()
            i = _skip_ws(text, i)
            if i < n and text[i] == ",":
                i = _skip_ws(text, i + 1)
            if i >= n or text[i] != close_ch:
                raise BibTeXError(f"unterminated @string '{m_key}' (expected '{close_ch}')")
            i += 1
            continue

        i = _skip_ws(text, i)
        key_start = i
        while i < n and text[i] not in ", \t\r\n{}()=\"'#%":
            i += 1
        cite_key = text[key_start:i].strip()
        if not cite_key:
            raise BibTeXError(f"missing citation key in @{etype} entry")
        norm_key = cite_key.lower()
        if norm_key in seen_keys:
            dup_keys.append(cite_key)
        else:
            seen_keys[norm_key] = cite_key
        i = _skip_ws(text, i)
        if i >= n:
            raise BibTeXError(f"unterminated @{etype} entry '{cite_key}' (expected ',' or '{close_ch}')")
        if text[i] == close_ch:
            i += 1
            entries.append((cite_key, etype, {}))
            continue
        if text[i] != ",":
            raise BibTeXError(f"expected ',' after citation key '{cite_key}', got {text[i]!r}")
        i += 1

        fields: dict[str, str] = {}
        while True:
            i = _skip_ws(text, i)
            if i >= n:
                raise BibTeXError(f"unterminated @{etype} entry '{cite_key}' (expected '{close_ch}')")
            if text[i] == close_ch:
                i += 1
                break
            m_f = re.match(r"[A-Za-z0-9_:-]+", text[i:])
            if not m_f:
                raise BibTeXError(f"expected field name or '{close_ch}' in '{cite_key}', got {text[i]!r}")
            field_key = m_f.group(0).lower()
            i = _skip_ws(text, i + len(m_f.group(0)))
            if i >= n or text[i] != "=":
                raise BibTeXError(f"expected '=' after field '{field_key}' in '{cite_key}'")
            val, i = _parse_value_expr(text, i + 1, macros, cite_key, field_key)
            fields[field_key] = val.strip()
            i = _skip_ws(text, i)
            if i >= n:
                raise BibTeXError(f"unterminated @{etype} entry '{cite_key}' after field '{field_key}'")
            if text[i] == ",":
                i += 1
                continue
            if text[i] == close_ch:
                i += 1
                break
            raise BibTeXError(f"expected ',' or '{close_ch}' after field '{field_key}' in '{cite_key}', got {text[i]!r}")

        entries.append((cite_key, etype, fields))
    if dup_keys:
        raise BibTeXError(f"duplicate BibTeX key(s): {sorted(set(dup_keys))}")
    return entries


def bib_keys(bib_path: Path | None = None) -> list[str]:
    target = bib_path if bib_path is not None else BIB
    if not target.is_file():
        return []
    return [k for k, _, _ in parse_bib(target.read_text(errors="replace"))]


def _split_authors(raw: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    buf: list[str] = []
    tokens = re.split(r"(\s+and\s+)", raw, flags=re.I)
    for tok in tokens:
        if re.fullmatch(r"\s+and\s+", tok, flags=re.I) and depth == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
            continue
        depth += tok.count("{") - tok.count("}")
        buf.append(tok)
    last = "".join(buf).strip()
    if last:
        parts.append(last)
    return parts


def _format_one_author(raw_name: str) -> tuple[str, str, str]:
    s = raw_name.strip()
    if s.startswith("{") and s.endswith("}") and "," not in s:
        corp = _clean_bib_value(s)
        return corp, corp, corp.lower()
    if "," in s:
        last_part, first_part = [p.strip() for p in s.split(",", 1)]
        family = _clean_bib_value(last_part)
        given = _clean_bib_value(first_part)
    else:
        cleaned = _clean_bib_value(s)
        words = cleaned.split()
        if len(words) <= 1:
            return cleaned, cleaned, cleaned.lower()
        family = words[-1]
        given = " ".join(words[:-1])
    initials = " ".join(f"{w[0].upper()}." for w in given.split() if w and w[0].isalnum())
    bib_fmt = f"{family}, {initials}" if initials else family
    return family, bib_fmt, f"{family.lower()} {initials.lower()}".strip()


def _extract_year(fields: dict[str, str]) -> str:
    raw = _clean_bib_value(fields.get("year") or fields.get("date") or "")
    m = re.search(r"\b(\d{4}[a-z]?)\b", raw)
    return m.group(1) if m else (raw or "n.d.")


def _format_entry(key: str, fields: dict[str, str]) -> dict[str, str]:
    raw_auth = fields.get("author") or fields.get("editor") or fields.get("organization") or ""
    authors = [_format_one_author(a) for a in _split_authors(raw_auth)] if raw_auth else []
    year = _extract_year(fields)
    title = _clean_bib_value(fields.get("title") or key)
    venue = _clean_bib_value(
        fields.get("booktitle")
        or fields.get("journal")
        or fields.get("publisher")
        or fields.get("institution")
        or fields.get("school")
        or fields.get("howpublished")
        or ""
    )
    volume = _clean_bib_value(fields.get("volume") or "")
    number = _clean_bib_value(fields.get("number") or "")
    pages = _clean_bib_value(fields.get("pages") or "").replace("--", "-")
    url = _clean_bib_value(fields.get("url") or "")
    doi = _clean_bib_value(fields.get("doi") or "")
    link = ""
    if re.match(r"^https?://", url, re.I):
        link = url
    elif doi:
        doi_clean = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi, flags=re.I)
        link = f"https://doi.org/{doi_clean}"

    if not authors:
        intext_who = title[:36]
        bib_who = f"{title}."
        sort_who = title.lower()
    elif len(authors) == 1:
        intext_who = authors[0][0]
        bib_who = authors[0][1]
        sort_who = authors[0][2]
    elif len(authors) == 2:
        intext_who = f"{authors[0][0]} & {authors[1][0]}"
        bib_who = f"{authors[0][1]}, & {authors[1][1]}"
        sort_who = authors[0][2]
    else:
        intext_who = f"{authors[0][0]} et al."
        bib_list = [a[1] for a in authors]
        if len(bib_list) <= 20:
            bib_who = ", ".join(bib_list[:-1]) + ", & " + bib_list[-1]
        else:
            bib_who = ", ".join(bib_list[:19]) + ", ... " + bib_list[-1]
        sort_who = authors[0][2]

    intext_plain = f"{intext_who}, {year}"
    meta_parts: list[tuple[str, str]] = []
    if venue:
        v_html = f"<i>{html.escape(venue)}</i>"
        v_md = f"*{venue}*"
        if volume:
            vol_s = f"{volume}({number})" if number else volume
            v_html += f", {html.escape(vol_s)}"
            v_md += f", {vol_s}"
        if pages:
            v_html += f", {html.escape(pages)}"
            v_md += f", {pages}"
        meta_parts.append((v_html, v_md))

    bib_prefix = f"{bib_who} ({year}). {title}." if authors else f"({year}). {title}."
    html_parts = [html.escape(bib_prefix)]
    md_parts = [bib_prefix]
    for vh, vm in meta_parts:
        html_parts.append(vh + ".")
        md_parts.append(vm + ".")
    if link:
        esc_link = html.escape(link, quote=True)
        html_parts.append(f'<a href="{esc_link}">{html.escape(link)}</a>')
        md_parts.append(link)

    return {
        "intext": intext_plain,
        "html": " ".join(html_parts),
        "md": " ".join(md_parts),
        "sort_key": f"{sort_who}|{year}|{title.lower()}|{key}",
    }


def _load_formatted() -> dict[str, dict[str, str]]:
    if not BIB.is_file():
        return {}
    out: dict[str, dict[str, str]] = {}
    seen_lower: set[str] = set()
    for key, _, fields in parse_bib(BIB.read_text(errors="replace")):
        low = key.lower()
        if key in out or low in seen_lower:
            raise BibTeXError(f"duplicate BibTeX key: {key}")
        seen_lower.add(low)
        out[key] = _format_entry(key, fields)
    return out


def render(groups: list[list[str]]) -> tuple[list[str], list[tuple[str, str]]]:
    """Render in-text citation HTML strings per group and sorted (key, html) reference entries."""
    entries = _load_formatted()
    clean_groups = [[k for k in g if k] for g in groups]
    missing = sorted({k for g in clean_groups for k in g if k not in entries})
    if missing:
        raise SystemExit(f"citation keys missing from {BIB.name}: {missing}")

    intext: list[str] = []
    used_keys: set[str] = set()
    for g in clean_groups:
        if not g:
            intext.append("")
            continue
        seen_in_group: list[str] = []
        for k in g:
            if k not in seen_in_group:
                seen_in_group.append(k)
            used_keys.add(k)
        cites = "; ".join(html.escape(entries[k]["intext"]) for k in seen_in_group)
        intext.append(f"({cites})")

    refs = sorted(
        [(k, entries[k]["html"]) for k in used_keys],
        key=lambda item: entries[item[0]]["sort_key"],
    )
    return intext, refs


def markdown(keys: list[str] | None = None) -> str:
    entries = _load_formatted()
    target_keys = list(dict.fromkeys(keys or list(entries.keys())))
    missing = sorted(k for k in target_keys if k not in entries)
    if missing:
        raise SystemExit(f"citation keys missing from {BIB.name}: {missing}")
    ordered = sorted(target_keys, key=lambda k: entries[k]["sort_key"])
    return "\n\n".join(entries[k]["md"] for k in ordered)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--markdown", nargs="*")
    a = ap.parse_args()
    if not BIB.is_file():
        sys.exit(f"missing {BIB}")
    try:
        if a.check:
            keys = bib_keys()
            dup = sorted({k for k in keys if keys.count(k) > 1})
            if dup:
                sys.exit(f"duplicate keys: {dup}")
            intext, refs = render([[k] for k in keys])
            empty = [k for k, t in zip(keys, intext) if not t]
            if empty or len(refs) != len(keys):
                sys.exit(f"entries that do not render: {empty or sorted(set(keys) - {k for k, _ in refs})}")
            print(f"{len(keys)} entries render")
        elif a.markdown is not None:
            print(markdown(a.markdown or None))
        else:
            ap.print_help()
    except BibTeXError as exc:
        sys.exit(f"BibTeX error: {exc}")


if __name__ == "__main__":
    main()
