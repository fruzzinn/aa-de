#!/usr/bin/env python3
"""Multi-source licensed photo curation (Wikimedia Commons + Openverse CC v1) for Open Deck Engine."""
import argparse
import hashlib
import io
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw

UA = "OpenDeckCurator/1.0 (https://example.org/open-deck-engine)"
BLOCKED_DOMAINS = ("shutterstock", "gettyimages", "istockphoto", "alamy", "dreamstime", "123rf", "depositphotos", "vecteezy")
BLOCKED_WIKI_CATS = re.compile(r"(watermarked|non-free|ai-generated|midjourney|stable diffusion|dall-e)", re.I)
NON_DERIV_RE = re.compile(r"\b(?:nd|nc|sa|no[\s-]*deriv\w*|non[\s-]*commercial|share[\s-]*alike|all[\s-]*rights[\s-]*reserved)\b", re.I)
NEGATION_RE = re.compile(r"\b(?:not|non|no|never|without|except|outside|isn't|aren't)\b", re.I)
EDITABLE_LIC_RE = re.compile(
    r"^(?:"
    r"cc0(?:\s+\d+(?:\.\d+)*)?(?:\s+universal)?(?:\s+public\s+domain(?:\s+dedication)?)?|"
    r"pdm(?:\s+\d+(?:\.\d+)*)?|"
    r"cc\s+pd\s+mark(?:\s+\d+(?:\.\d+)*)?|"
    r"public\s+domain(?:\s+(?:mark|dedication))?(?:\s+\d+(?:\.\d+)*)?|"
    r"(?:cc\s+|creative\s+commons\s+attribution\s+|creative\s+commons\s+by\s+)?by(?:\s+\d+(?:\.\d+)*)?(?:\s+(?:unported|generic|international|[a-z]{2}))?|"
    r"creative\s+commons\s+attribution(?:\s+\d+(?:\.\d+)*)?(?:\s+(?:unported|generic|international|[a-z]{2}))?"
    r")$",
    re.I,
)


def is_editable_license(lic: str) -> bool:
    """Return True only for derivative-permissive licenses (CC0, PDM, Public Domain, CC-BY without ND/NC/SA)."""
    norm = re.sub(r"[\s_/-]+", " ", (lic or "").strip().lower())
    if not norm or NON_DERIV_RE.search(norm) or NEGATION_RE.search(norm):
        return False
    return bool(EDITABLE_LIC_RE.fullmatch(norm))


def validate_http_url(url: str) -> str:
    clean = (url or "").strip()
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"invalid URL scheme (strictly http/https required): {url}")
    return clean


def http_get_json(url: str, timeout: int = 12) -> dict:
    clean_url = validate_http_url(url)
    req = urllib.request.Request(clean_url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def http_get_bytes(url: str, timeout: int = 20) -> bytes:
    clean_url = validate_http_url(url)
    req = urllib.request.Request(clean_url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def dhash(im: Image.Image) -> int:
    g = im.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (1 if px[r * 9 + c] > px[r * 9 + c + 1] else 0)
    return bits


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def search_openverse(query: str, editable: bool, limit: int = 12) -> list[dict]:
    lic = "cc0,pdm,by" if editable else "cc0,pdm,by,by-sa"
    qs = urllib.parse.urlencode({
        "q": query, "license": lic, "size": "large", "mature": "false",
        "filter_dead": "true", "page_size": str(min(limit, 20)),
    })
    data = http_get_json(f"https://api.openverse.org/v1/images/?{qs}")
    out = []
    for it in data.get("results") or []:
        url = str(it.get("url") or "")
        if any(b in url.lower() for b in BLOCKED_DOMAINS):
            continue
        spdx = str(it.get("license") or "").upper()
        if editable and not is_editable_license(spdx):
            continue
        w, h = int(it.get("width") or 0), int(it.get("height") or 0)
        out.append({
            "source": "openverse",
            "title": str(it.get("title") or "Untitled")[:160],
            "creator": str(it.get("creator") or "Unknown")[:120],
            "creator_url": str(it.get("creator_url") or ""),
            "license_spdx": spdx,
            "license_url": str(it.get("license_url") or ""),
            "foreign_landing_url": str(it.get("foreign_landing_url") or url),
            "raw_url": url,
            "thumb_url": str(it.get("thumbnail") or url),
            "width": w,
            "height": h,
        })
    return out


def search_wikimedia(query: str, editable: bool, limit: int = 12) -> list[dict]:
    qs = urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrnamespace": "6",
        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": str(min(limit, 20)),
        "prop": "imageinfo|categories", "iiprop": "url|size|mime|sha1|extmetadata",
        "iiurlwidth": "640", "format": "json",
    })
    data = http_get_json(f"https://commons.wikimedia.org/w/api.php?{qs}")
    pages = (data.get("query") or {}).get("pages") or {}
    out = []
    for p in pages.values():
        cats = " ".join(c.get("title", "") for c in (p.get("categories") or []))
        if BLOCKED_WIKI_CATS.search(cats):
            continue
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = re.sub(r"<[^>]+>", "", str((meta.get("LicenseShortName") or {}).get("value") or "")).strip()
        if editable and not is_editable_license(lic):
            continue
        artist = re.sub(r"<[^>]+>", "", str((meta.get("Artist") or {}).get("value") or "Unknown")).strip()
        out.append({
            "source": "wikimedia",
            "title": str(p.get("title") or "").replace("File:", "")[:160],
            "creator": artist[:120],
            "creator_url": "",
            "license_spdx": lic or "Wikimedia",
            "license_url": str((meta.get("LicenseUrl") or {}).get("value") or ""),
            "foreign_landing_url": str(ii.get("descriptionurl") or ii.get("url") or ""),
            "raw_url": str(ii.get("url") or ""),
            "thumb_url": str(ii.get("thumburl") or ii.get("url") or ""),
            "width": int(ii.get("width") or 0),
            "height": int(ii.get("height") or 0),
            "sha1": str(ii.get("sha1") or ""),
        })
    return out


def make_contact_sheet(cands: list[dict], out_path: Path):
    cols, rows = 4, 3
    cw, ch = 640, 640
    sheet = Image.new("RGB", (cols * cw, rows * ch), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    kept = []
    seen_hashes = []
    for c in cands:
        if len(kept) >= cols * rows:
            break
        try:
            im = Image.open(io.BytesIO(http_get_bytes(c["thumb_url"], timeout=10))).convert("RGB")
        except Exception:
            continue
        h = dhash(im)
        if any(hamming(h, sh) <= 6 for sh in seen_hashes):
            continue
        seen_hashes.append(h)
        idx = len(kept)
        c["cid"] = f"C{idx+1:02d}"
        kept.append(c)
        im.thumbnail((cw - 24, ch - 84), Image.Resampling.LANCZOS)
        x0, y0 = (idx % cols) * cw, (idx // cols) * ch
        sheet.paste(im, (x0 + (cw - im.width) // 2, y0 + 16))
        label = f"{c['cid']} | {c['source']} | {c['width']}x{c['height']} | {c['license_spdx'][:18]}"
        draw.text((x0 + 14, y0 + ch - 56), label, fill=(7, 27, 51))
        draw.text((x0 + 14, y0 + ch - 34), c["title"][:48], fill=(86, 109, 133))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return kept


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("--query", required=True)
    s.add_argument("--editable", action="store_true", help="Restrict to derivative-permissive CC0/PDM/CC-BY")
    s.add_argument("--min-long", type=int, default=1600)
    s.add_argument("--min-width", type=int, default=1200)
    s.add_argument("--out-dir", type=Path, required=True)

    d = sub.add_parser("download")
    d.add_argument("--url", required=True)
    d.add_argument("--out", type=Path, required=True)

    a = ap.parse_args()
    if a.cmd == "search":
        cands = []
        for fn in (search_wikimedia, search_openverse):
            try:
                cands.extend(fn(a.query, a.editable))
            except Exception as e:
                sys.stderr.write(f"warn {fn.__name__}: {e}\n")
        filtered = [
            c for c in cands
            if max(c["width"], c["height"]) >= a.min_long and c["width"] >= a.min_width and c["raw_url"]
        ]
        a.out_dir.mkdir(parents=True, exist_ok=True)
        kept = make_contact_sheet(filtered, a.out_dir / "contact_sheet.png")
        (a.out_dir / "candidates.json").write_text(json.dumps(kept, indent=2))
        print(json.dumps({"ok": True, "found": len(cands), "filtered": len(filtered), "kept": len(kept), "out_dir": str(a.out_dir)}))
    else:
        try:
            raw = http_get_bytes(a.url, timeout=30)
        except Exception as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
            sys.exit(1)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_bytes(raw)
        im = Image.open(a.out)
        print(json.dumps({
            "ok": True, "path": str(a.out), "sha256": hashlib.sha256(raw).hexdigest(),
            "width": im.width, "height": im.height, "bytes": len(raw),
        }))


if __name__ == "__main__":
    main()
