#!/usr/bin/env python3
"""Pure-Python EXIF / XMP / PNG chunk / JPEG APP13 IPTC-IIM rights scanner for curated photographs."""
import argparse
import html
import json
import re
import struct
import sys
import unicodedata
import zlib
from pathlib import Path
from PIL import Image, ExifTags

DASH_TRANSLATE = str.maketrans({
    "\u058a": "-",
    "\u1806": "-",
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2212": "-",
    "\u2e17": "-",
    "\u2e3a": "-",
    "\u2e3b": "-",
    "\u301c": "-",
    "\ufe31": "-",
    "\ufe32": "-",
    "\ufe58": "-",
    "\ufe63": "-",
    "\uff0d": "-",
    "\u2044": "/",
    "\u2215": "/",
    "\u29f8": "/",
    "\uff0f": "/",
    "\u02b9": "'",
    "\u02bc": "'",
    "\u2018": "'",
    "\u2019": "'",
    "\u2032": "'",
    "\uff07": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\uff02": '"',
})

_EXTRA_INVISIBLE = frozenset(("\u115f", "\u1160", "\u17b4", "\u17b5", "\u180e", "\u3164", "\uffa0"))
_INTERPUNCT_CHARS = frozenset(("\u00b7", "\u2022", "\u2219", "\u2027", "\u30fb", "\u0387", "\u22c5", "\u2e31", "\uff65", "\u2024", "\u2218"))
_RIGHTS_KEYWORDS = frozenset((
    "editorial", "editorialonly", "editorialuseonly", "only", "commercial", "commercially",
    "non", "noncommercial", "all", "rights", "allrightsreserved", "reserved", "retained", "managed",
    "no", "not", "never", "free", "nonfree", "without", "given", "credit", "attribution",
    "cc", "cc0", "sa", "ccby", "ccbync", "ccbynd", "ccbyncnd", "ccbyncsa",
    "bync", "bynd", "byncnd", "byncsa", "ncsa", "ncnd", "nconly", "ndonly",
    "creative", "commons", "public", "domain", "personal", "private", "educational",
    "academic", "profit", "nonprofit", "internal", "research", "home",
    "manipulation", "manipulating", "manipulated", "manipulate", "nomanipulation",
    "cropping", "cropped", "crop", "nocropping", "nocrop",
    "derivatives", "derivative", "derivs", "noderivatives", "noderivative", "noderivs", "works", "work",
    "modifications", "modification", "modifying", "modified", "modify", "nomodifications",
    "alterations", "alteration", "altering", "altered", "alter", "noalterations",
    "editing", "edited", "edits", "edit", "noediting",
    "adaptations", "adaptation", "adapting", "adapted", "adapt",
    "retouching", "retouched", "retouch", "resizing", "resized", "resize",
    "recoloring", "recolouring", "recolor", "recolour", "unaltered", "unmodified", "uncropped",
    "changes", "change", "prohibited", "forbidden", "banned", "disallowed", "restricted",
    "restrictions", "restriction", "allowed", "permitted", "authorized", "authorised",
    "licensed", "available", "cleared", "granted", "requires", "require", "required",
    "requiring", "needs", "need", "needed", "necessary", "obtain", "obtained",
    "request", "seek", "secure", "acquire", "prior", "advance", "express", "explicit",
    "written", "separate", "additional", "extended", "standard", "enterprise", "paid",
    "special", "formal", "signed", "model", "property", "permission", "consent",
    "authorization", "authorisation", "approval", "clearance", "license", "licence",
    "licensing", "agreement", "agreements", "release", "releases", "fee", "fees",
    "payment", "payments", "royalty", "royalties", "purchase", "purchased", "purchasing",
    "buy", "subscription", "subscriptions", "charge", "charges", "charged", "compensation",
    "waiver", "waivers", "exemption", "exemptions", "exception", "exceptions",
    "apply", "applies", "applicable", "payable", "due", "subject", "contingent",
    "conditioned", "depends", "depending", "if", "provided", "unless", "except",
    "use", "uses", "usage", "purpose", "purposes", "reproduction", "publication",
    "publishing", "distribution", "redistribution", "reuse", "exploitation", "display",
    "applications", "application", "projects", "project", "resale", "sale", "merchandising",
    "advertising", "marketing", "promotion", "promotional", "content", "coverage", "media",
    "digital", "digitally", "photo", "photographic", "photograph", "image", "visual",
    "pixel", "electronic", "electronically", "strictly", "expressly", "explicitly",
    "absolutely", "completely", "totally", "further", "for", "in", "from", "with",
    "upon", "by", "to", "of", "before", "any", "and", "or", "as", "a", "an", "the",
    "our", "this", "be", "is", "are", "do", "may", "must", "shall", "should", "can",
    "could", "will", "cannot", "cant", "can't", "dont", "don't", "mustnt", "mustn't",
    "shouldnt", "shouldn't", "couldn't", "couldnt", "won't", "wont",
    "used", "reproduced", "published", "distributed", "exploited", "displayed", "sold",
    "copied", "shared", "make", "create", "produce",
    "getty", "images", "gettyimages", "shutterstock", "alamy", "istockphoto", "istock",
    "corbis", "associated", "press", "reuters", "afp", "adobe", "adobestock", "stock",
    "dreamstime", "depositphotos", "123rf", "vecteezy", "agefotostock", "bridgeman",
    "magnum", "nurphoto", "zuma",
))
_MAX_KW_LEN = max(len(k) for k in _RIGHTS_KEYWORDS)
_MAX_DP_SEGS = 4096
_EXCESSIVE_OBFUSCATION_SENTINEL = "\x02excessive_invisible_obfuscation\x02"

SEP = r"[\s\-_/]+"
COLON_SEP = rf"(?:{SEP}|:\s*)"
INTENSIFIER = r"(?:strictly|expressly|explicitly|absolutely|express|completely|totally)"
PROHIBITED_VERB = (
    rf"(?:prohibited|forbidden|banned|disallowed|restricted|"
    rf"not{SEP}(?:allowed|permitted|authori[sz]ed|licensed|available|cleared|granted))"
)
PROHIBITED_TAIL = rf"(?:(?:is|are){SEP})?(?:{INTENSIFIER}{SEP})?{PROHIBITED_VERB}"

NEG_MODAL = rf"(?:(?:may|must|shall|should|can|could|will){SEP}not|cannot|can't|cant|mustn't|mustnt|shouldn't|shouldnt|couldn't|couldnt|won't|wont|not{SEP}to)"
NEG_DO = rf"(?:do{SEP}not|don't|dont|cannot|can't|cant|must{SEP}not|mustn't|mustnt|may{SEP}not|shall{SEP}not|should{SEP}not|shouldn't|shouldnt|never)"
PERM_MOD = rf"(?:(?:a|an|our|the|prior|advance|express|explicit|written|separate|additional|extended|standard|enterprise|paid|special|specific|formal|direct|commercial|signed|model|property){SEP})*"
PERM_ONLY_NOUN = r"(?:permission|consent|authori[sz]ation|approval|clearance|releases?)"
FEE_NOUN = r"(?:fees?|payments?|royalt(?:y|ies)|purchase|subscriptions?|charges?|compensation)"
PERM_NOUN = (
    rf"(?:{PERM_ONLY_NOUN}|"
    rf"licen[cs]e(?:{SEP}(?:fees?|agreements?|terms|purchase))?|"
    rf"agreements?|{FEE_NOUN})"
)
FEE_QUALIFIER = rf"(?:(?:a|an|the|our|separate|additional|paid|commercial|licen[cs]e|licensing|usage|reproduction|publication|monthly|annual){SEP})*{FEE_NOUN}"
REQUIRES_PERM_TAIL = (
    rf"(?:(?:is|are){SEP})?(?:"
    rf"(?:requires?|needs?|subject{SEP}to|contingent{SEP}(?:on|upon)|conditioned{SEP}(?:on|upon)|depend(?:s|ing)?{SEP}(?:on|upon)|upon){SEP}{PERM_MOD}{PERM_NOUN}|"
    rf"(?:only{SEP})?(?:permitted|allowed|authori[sz]ed|available|licensed|granted){SEP}(?:only{SEP})?(?:with|upon|by){SEP}{PERM_MOD}{PERM_NOUN}|"
    rf"(?:(?:permitted|allowed|authori[sz]ed|available|licensed|granted){SEP})?for{SEP}{FEE_QUALIFIER}|"
    rf"with{SEP}(?:(?:a|an|the|our|prior|advance|express|explicit|written|separate|additional|paid|special|formal|signed){SEP})*(?:{PERM_ONLY_NOUN}|agreements?|{FEE_NOUN})|"
    rf"with{SEP}(?:(?:a|an|the|our){SEP})?(?:prior|advance|express|explicit|written|separate|additional|extended|standard|paid|special|formal|signed|commercial|royalty{SEP}free){SEP}licen[cs]e"
    rf")"
)

MANIP_PREFIX = rf"(?:(?:digital|photo(?:graphic)?|image|visual|pixel|electronic|ai|computer|further|unauthori[sz]ed){SEP})*"
MANIP_NOUN = (
    rf"(?:manipulation|manipulating|cropping|crop|"
    rf"derivatives?(?:{SEP}works?)?|derivs?|modifications?|modifying|"
    rf"alterations?|altering|editing|edits?|adaptations?|adapting|retouching|resizing|recolou?ring)"
)
MANIP_LIST = rf"{MANIP_PREFIX}{MANIP_NOUN}(?:{SEP}(?:or|and|&){SEP}{MANIP_PREFIX}{MANIP_NOUN})*"
MANIP_VERB = r"(?:modify|alter|crop|manipulate|edit|retouch|adapt|resize|recolou?r|composite|airbrush|photoshop|distort)"
MANIP_PAST = r"(?:modified|altered|cropped|manipulated|adapted|edited|retouched|resized|recolou?red|composited|airbrushed|photoshopped|distorted)"

CC_ND_CLAUSE = (
    rf"cc(?:{SEP}(?:by|sa|nc|nd|\d+(?:\.\d+)*))*{SEP}nd(?:{SEP}(?:sa|nc))*|"
    rf"(?:creative{SEP}commons(?:{SEP}attribution)?|attribution|by)(?:{SEP}(?:sa|sharealike|nc|non{SEP}commercial|noncommercial|nd|\d+(?:\.\d+)*))*{SEP}nd(?:{SEP}(?:sa|nc))*|"
    rf"nc{SEP}nd|nd{SEP}(?:nc|sa|only|licen[cs]e|restricted|restriction|clause|terms)|"
    rf"ccbyncnd|ccbynd|byncnd|bynd|ndonly|ncnd|nd"
)

HARD_NO_MANIP_CLAUSE = (
    rf"no{SEP}{MANIP_PREFIX}{MANIP_NOUN}|"
    rf"no{SEP}changes?{SEP}(?:allowed|permitted|authori[sz]ed|to)|"
    rf"noderivatives?(?:{SEP}works?)?|noderivs?|nocropping|nocrop|nomodifications?|noalterations?|nomanipulation|noediting|"
    rf"{NEG_DO}{SEP}(?:digitally{SEP}|electronically{SEP}|further{SEP})?{MANIP_VERB}(?:{SEP}(?:or|and|&){SEP}(?:digitally{SEP}|electronically{SEP}|further{SEP})?{MANIP_VERB})*|"
    rf"{NEG_DO}{SEP}(?:make|create|produce|prepare|generate|distribute|publish){SEP}(?:any{SEP})?{MANIP_PREFIX}{MANIP_NOUN}|"
    rf"{MANIP_LIST}{COLON_SEP}(?:{PROHIBITED_TAIL}|{REQUIRES_PERM_TAIL})|"
    rf"{NEG_MODAL}{SEP}be{SEP}(?:digitally{SEP}|electronically{SEP}|further{SEP})?{MANIP_PAST}(?:{SEP}(?:or|and|&){SEP}(?:digitally{SEP}|electronically{SEP}|further{SEP})?{MANIP_PAST})*|"
    rf"(?:prohibited|forbidden|banned|disallowed|restricted){SEP}(?:from|for){SEP}(?:any{SEP})?{MANIP_LIST}|"
    rf"not{SEP}(?:allowed|permitted|authori[sz]ed|licensed|available|cleared){SEP}(?:for|to){SEP}(?:any{SEP})?(?:{MANIP_LIST}|{MANIP_VERB})|"
    rf"(?:must{SEP}be{SEP}used|use{SEP}only|publish{SEP}only|reproduce{SEP}only){SEP}(?:as{SEP}is|unaltered|unmodified|uncropped|without{SEP}(?:any{SEP})?{MANIP_NOUN})|"
    rf"(?:as{SEP}is|unaltered|unmodified|uncropped){SEP}only|"
    + CC_ND_CLAUSE
)

PERM_NO_MANIP_CLAUSE = (
    rf"{PERM_MOD}{PERM_NOUN}{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary){SEP}(?:for|before|to){SEP}(?:any{SEP})?(?:{MANIP_LIST}|{MANIP_VERB})"
)

NO_MANIP_CLAUSE = HARD_NO_MANIP_CLAUSE + "|" + PERM_NO_MANIP_CLAUSE

USE_NOUN = (
    r"(?:use|uses|usage|purposes?|reproduction|publication|publishing|"
    r"distribution|redistribution|reuse|exploitation|display|licensing|applications?|"
    r"projects?|resale|sale|merchandising|advertising|marketing|promotion|promotional|"
    r"moneti[sz]ation|broadcast|syndication|sublicensing|print|printing|packaging|endorsement)"
)
DOMAIN_KIND = r"(?:commercial|editorial)"
DOMAIN_PHRASE = (
    rf"{DOMAIN_KIND}(?:{SEP}{USE_NOUN})?"
    rf"(?:{SEP}(?:and|or|&){SEP}{DOMAIN_KIND})?"
    rf"{SEP}{USE_NOUN}"
    rf"(?:{SEP}(?:and|or|&){SEP}{USE_NOUN})*"
)
DUAL_USE_PAIR_PATTERN = (
    rf"(?:(?:both{SEP})?commercial{SEP}(?:and/or|and|&|or|/){SEP}non[\s\-_/]*commercial|"
    rf"non[\s\-_/]*commercial{SEP}(?:and/or|and|&|or|/){SEP}commercial){SEP}{USE_NOUN}"
)
COMM_ACTION_VERB = r"(?:used|reproduced|published|distributed|exploited|displayed|sold|licensed|copied|shared|printed)"
ACTION_VERB_BASE = r"(?:use|reproduce|publish|distribute|copy|share|display|sell|repost|reprint|broadcast|transmit|exploit|print|adapt|modify|alter|crop|edit)"

CC_NC_CLAUSE = (
    rf"cc(?:{SEP}(?:by|sa|nc|nd|\d+(?:\.\d+)*))*{SEP}nc(?:{SEP}(?:sa|nd))*|"
    rf"(?:creative{SEP}commons(?:{SEP}attribution)?|attribution|by)(?:{SEP}(?:sa|sharealike|nd|no{SEP}derivatives?|noderivatives?|noderivs?|nc|\d+(?:\.\d+)*))*{SEP}nc(?:{SEP}(?:sa|nd))*|"
    rf"nc{SEP}(?:sa|nd|only|licen[cs]e|restricted|restriction|clause|terms)|"
    rf"ccbyncnd|ccbyncsa|ccbync|byncnd|byncsa|bync|nconly|ncsa|ncnd|nc"
)

HARD_RESTRICTIVE_CLAUSE = (
    HARD_NO_MANIP_CLAUSE
    + r"|"
    rf"(?:for{SEP}(?:use{SEP}in{SEP})?)?editorial(?:{SEP}(?:use|usage|purposes?|content|coverage|media|licen[cs]e))?{SEP}only|"
    rf"for{SEP}(?:use{SEP}in{SEP})?editorial{SEP}(?:use|usage|purposes?|content|coverage|media)|"
    rf"editorial{SEP}(?:use|usage|purposes?|content|licen[cs]e|restricted|restrictions?)|"
    rf"editorialonly|editorialuseonly|"
    rf"non[\s\-_/]*commercial(?:{SEP}{USE_NOUN})?(?:{SEP}only)?|"
    rf"non[\s\-_/]*commercially|"
    rf"(?:for{SEP})?(?:personal|private|educational|academic|non[\s\-_/]*profit|nonprofit|internal|research|home){SEP}(?:{USE_NOUN}{SEP})?only|"
    + CC_NC_CLAUSE
    + r"|"
    rf"not{SEP}(?:(?:allowed|permitted|authori[sz]ed|licensed|available|cleared|free|open|intended|meant){SEP})?for{SEP}(?:any{SEP})?{DOMAIN_KIND}(?:{SEP}{USE_NOUN})?|"
    rf"not{SEP}for{SEP}(?:resale|sale|redistribution|reproduction|publication|advertising|marketing)|"
    rf"(?:never|no{SEP}longer){SEP}(?:free|open|available|cleared|permitted|allowed|authori[sz]ed|licensed){SEP}for{SEP}(?:any{SEP})?{DOMAIN_KIND}(?:{SEP}{USE_NOUN})?|"
    rf"(?:prohibited|forbidden|banned|disallowed|restricted){SEP}(?:from|for){SEP}(?:any{SEP})?{DOMAIN_KIND}(?:{SEP}{USE_NOUN})?|"
    rf"no{SEP}{DOMAIN_PHRASE}|"
    rf"{DOMAIN_PHRASE}{COLON_SEP}{PROHIBITED_TAIL}|"
    rf"(?:{DUAL_USE_PAIR_PATTERN}|{DOMAIN_PHRASE})(?:{COLON_SEP}|,\s*){REQUIRES_PERM_TAIL}|"
    rf"{NEG_MODAL}{SEP}be{SEP}(?:{COMM_ACTION_VERB}{SEP}commercially|commercially{SEP}{COMM_ACTION_VERB}|{COMM_ACTION_VERB}{SEP}(?:for|in){SEP}(?:any{SEP})?{DOMAIN_KIND}(?:{SEP}{USE_NOUN})?)|"
    rf"{NEG_DO}{SEP}{ACTION_VERB_BASE}{SEP}(?:this{SEP}(?:image|photo|photograph|picture|file|work){SEP})?(?:commercially|for{SEP}(?:any{SEP})?{DOMAIN_KIND}(?:{SEP}{USE_NOUN})?)|"
    rf"commercial{SEP}(?:{USE_NOUN}{SEP})?(?:is|are){SEP}not{SEP}free|"
    rf"commercial{SEP}rights{SEP}(?:reserved|retained|excluded|prohibited|restricted|not{SEP}(?:granted|included|permitted|allowed))|"
    rf"(?:not|no){SEP}(?:in{SEP}the{SEP})?(?:public{SEP}domain|cc0|cc{SEP}by|creative{SEP}commons)|non[\s\-_/]*free|"
    rf"(?:requires?|needs?|requiring){SEP}{PERM_MOD}(?:{PERM_ONLY_NOUN}|(?:paid|commercial|separate|additional|extended|standard|enterprise|royalty{SEP}free){SEP}licen[cs]e|a{SEP}licen[cs]e|licen[cs]ing|agreements?|{FEE_NOUN})|"
    rf"{NEG_DO}{SEP}{ACTION_VERB_BASE}(?:{SEP}[a-z]+){{0,3}}{SEP}without{SEP}{PERM_MOD}{PERM_NOUN}|"
    rf"{NEG_MODAL}{SEP}be{SEP}{COMM_ACTION_VERB}(?:{SEP}[a-z]+){{0,3}}{SEP}without{SEP}{PERM_MOD}{PERM_NOUN}|"
    rf"(?:use|usage|reproduction|publication|distribution|copying|display|reuse|sharing){SEP}without{SEP}{PERM_MOD}{PERM_NOUN}{COLON_SEP}{PROHIBITED_TAIL}|"
    rf"(?:only{SEP})?(?:permitted|allowed|authori[sz]ed|granted|available){SEP}(?:only{SEP})?(?:with|by|upon){SEP}{PERM_MOD}{PERM_NOUN}|"
    rf"(?:by|with){SEP}{PERM_MOD}{PERM_ONLY_NOUN}{SEP}only|"
    rf"(?:must|need{SEP}to|have{SEP}to){SEP}(?:obtain|get|request|seek|secure|acquire|have|purchase|buy){SEP}{PERM_MOD}{PERM_NOUN}|"
    rf"(?:subject{SEP}to|contingent{SEP}(?:on|upon)|conditioned{SEP}(?:on|upon)){SEP}{PERM_MOD}(?:{PERM_ONLY_NOUN}|(?:paid|commercial|separate|additional|extended|standard|royalty{SEP}free){SEP}licen[cs]e|agreements?|{FEE_NOUN})|"
    rf"(?:contact|inquire|ask|email|write){SEP}(?:(?:us|me|the{SEP})?(?:author|owner|photographer|publisher|agency|licensor|copyright{SEP}holder){SEP})?for{SEP}(?:{PERM_MOD}(?:{PERM_ONLY_NOUN}|licen[cs]ing)|(?:a{SEP})?(?:commercial{SEP}|paid{SEP})?licen[cs]e)|"
    rf"no{SEP}{PERM_MOD}{PERM_ONLY_NOUN}(?:,\s*{PERM_MOD}{PERM_ONLY_NOUN})*(?:(?:,\s*|{SEP})(?:or|nor|and|&){SEP}{PERM_MOD}{PERM_ONLY_NOUN})?{SEP}(?:(?:is|are){SEP})?(?:granted|given|implied)|{PERM_MOD}{PERM_ONLY_NOUN}{COLON_SEP}(?:(?:is|are){SEP})?not{SEP}(?:granted|given|implied)|"
    rf"no{SEP}(?:model|property){SEP}releases?|"
    rf"no{SEP}(?:{FEE_NOUN}|{PERM_ONLY_NOUN}|licen[cs]e){SEP}(?:waivers?|exemptions?|exceptions?)|"
    rf"no{SEP}commercial{SEP}licen[cs]e{SEP}(?:available|granted|included|permitted|allowed)|"
    rf"rights[\s\-_/]*managed|rm{SEP}licen[cs]e|"
    rf"(?:paid|separate|additional|extended|enterprise){SEP}licen[cs]e(?:{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary|fees?|purchase|only|applies))?|"
    rf"commercial{SEP}licen[cs]e(?:{SEP}(?:fees?|purchase|only|applies))|"
    rf"(?:standard|editorial|royalty{SEP}free){SEP}licen[cs]e{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary|fees?|purchase|only|must{SEP}be{SEP}(?:purchased|obtained|bought|acquired))|"
    rf"(?:purchase|buy|pay{SEP}for|obtain|acquire){SEP}(?:a{SEP}|an{SEP})?(?:paid{SEP}|commercial{SEP}|royalty{SEP}free{SEP}|extended{SEP}|standard{SEP}|separate{SEP})?licen[cs]e|"
    rf"licen[cs]e{SEP}purchase|available{SEP}for{SEP}purchase|sold{SEP}under{SEP}licen[cs]e|paid{SEP}(?:subscription|use{SEP}only)|"
    rf"upon{SEP}payment(?:{SEP}of{SEP}{FEE_QUALIFIER})?|"
    rf"all[\s\-_/]*rights[\s\-_/]*reserved|allrightsreserved|copyright{SEP}reserved|"
    rf"getty[\s\-_/]*images|gettyimages|shutterstock|alamy|istockphoto|istock|corbis|"
    rf"associated{SEP}press|reuters|afp|adobe{SEP}stock|adobestock|dreamstime|"
    rf"depositphotos|123rf|vecteezy|agefotostock|bridgeman{SEP}images|magnum{SEP}photos|zuma{SEP}press|nurphoto"
)

REQUIREMENT_CLAUSE = (
    rf"{PERM_MOD}{PERM_NOUN}{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary){SEP}(?:for|before|to){SEP}(?:any{SEP})?{DOMAIN_PHRASE}|"
    rf"{PERM_MOD}{PERM_ONLY_NOUN}{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary|must{SEP}be{SEP}(?:obtained|requested|secured|acquired|granted))|"
    rf"(?:prior|advance|express|explicit|written){SEP}(?:(?:written|express|explicit){SEP})?{PERM_ONLY_NOUN}(?:{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary))?|"
    rf"(?:(?:a|an|the|our|separate|additional|paid|commercial|royalty{SEP}free|extended|standard|written|prior){SEP})*licen[cs]e{COLON_SEP}(?:(?:is|are){SEP})?(?:required|needed|necessary|must{SEP}be{SEP}(?:obtained|purchased|bought|acquired))|"
    rf"commercial{SEP}licen[cs]e|"
    rf"licen[cs]ing{COLON_SEP}(?:is{SEP})?(?:required|needed|necessary)|"
    rf"(?:licen[cs]e|licensing|usage|reproduction|publication|commercial|royalty){SEP}fees?(?:{COLON_SEP}(?:(?:is|are|may{SEP}be){SEP})?(?:appl(?:y|ies|icable)|required|needed|necessary|payable|charged|due))?|"
    rf"{FEE_QUALIFIER}{COLON_SEP}(?:(?:is|are|may{SEP}be){SEP})?(?:appl(?:y|ies|icable)|required|needed|necessary|payable|charged|due)|"
    rf"{FEE_QUALIFIER}{SEP}for{SEP}(?:any{SEP})?{DOMAIN_PHRASE}|"
    rf"for{SEP}(?:a{SEP}|an{SEP})?(?:paid{SEP}|commercial{SEP}|licen[cs]e{SEP})?(?:fee|fees|payment|charge|purchase|subscription|royalty|royalties)"
)

HARD_RESTRICTIVE_RE = re.compile(r"\b(?:" + HARD_RESTRICTIVE_CLAUSE + r")\b", re.I)
REQUIREMENT_RE = re.compile(r"\b(?:" + REQUIREMENT_CLAUSE + r")\b", re.I)
HARD_NO_MANIP_RE = re.compile(r"\b(?:" + HARD_NO_MANIP_CLAUSE + r")\b", re.I)
PERM_NO_MANIP_RE = re.compile(r"\b(?:" + PERM_NO_MANIP_CLAUSE + r")\b", re.I)
RESTRICTIVE_RE = re.compile(
    r"\b(?:" + HARD_RESTRICTIVE_CLAUSE + "|" + PERM_NO_MANIP_CLAUSE + "|" + REQUIREMENT_CLAUSE + r")\b",
    re.I,
)
NO_MANIP_RE = re.compile(r"\b(?:" + NO_MANIP_CLAUSE + r")\b", re.I)


def _is_invisible_or_mark(ch: str) -> bool:
    return unicodedata.category(ch) in ("Cf", "Mn", "Me") or ch in _EXTRA_INVISIBLE


def _is_obfuscator(ch: str) -> bool:
    return _is_invisible_or_mark(ch) or ch in _INTERPUNCT_CHARS


def _unescape_entities(text: str) -> str:
    return html.unescape(text) if "&" in text else text


def _collapse_ws_keep_newlines(text: str) -> str:
    s = text.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[^\S\n]+", " ", s)
    return re.sub(r" *\n *", "\n", s).strip()


def _nfkc_preserve_raw_obfuscators(text: str) -> str:
    return "".join(ch if _is_obfuscator(ch) else unicodedata.normalize("NFKC", ch) for ch in text)


def _fold_diacritics(text: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKD", text) if unicodedata.category(ch) not in ("Mn", "Me"))


def _dp_split_sentinel_tokens(sentinel: str, flag_excessive: bool) -> str:
    def _split_tok(match: re.Match) -> str:
        tok = match.group(0)
        if "\x01" not in tok:
            return tok
        segs = [seg for seg in tok.split("\x01") if seg]
        if len(segs) <= 1:
            return "".join(segs)
        if len(segs) > _MAX_DP_SEGS:
            merged = "".join(segs)
            return f"{merged} {_EXCESSIVE_OBFUSCATION_SENTINEL}" if flag_excessive else merged
        m = len(segs)
        dp_score = [0] * (m + 1)
        dp_neg_words = [0] * (m + 1)
        dp_next = [m] * (m + 1)
        for i in range(m - 1, -1, -1):
            best_score = -1
            best_neg = 0
            best_j = i + 1
            word = ""
            for j in range(i + 1, m + 1):
                seg = segs[j - 1]
                if j > i + 1 and len(word) + len(seg) > _MAX_KW_LEN:
                    break
                word += seg
                kw_score = len(word) if word.lower() in _RIGHTS_KEYWORDS else 0
                cand_score = kw_score + dp_score[j]
                cand_neg = dp_neg_words[j] - 1
                if cand_score > best_score or (cand_score == best_score and cand_neg > best_neg):
                    best_score = cand_score
                    best_neg = cand_neg
                    best_j = j
            dp_score[i] = best_score
            dp_neg_words[i] = best_neg
            dp_next[i] = best_j
        words: list[str] = []
        idx = 0
        while idx < m:
            nxt = dp_next[idx]
            words.append("".join(segs[idx:nxt]))
            idx = nxt
        return " ".join(words)

    resolved = re.sub(r"[A-Za-z0-9'\x01]+", _split_tok, sentinel).replace("\x01", " ")
    return _collapse_ws_keep_newlines(resolved)


def _deobfuscate_invisible_tokens(raw_text: str) -> str:
    nfkc = _nfkc_preserve_raw_obfuscators(_unescape_entities(raw_text)).replace("\x01", " ").replace("\x02", " ")
    sentinel = "".join("\x01" if _is_obfuscator(ch) else ch for ch in nfkc)
    if "\x01" not in sentinel:
        return _collapse_ws_keep_newlines(_fold_diacritics(sentinel).translate(DASH_TRANSLATE))
    folded = _fold_diacritics(sentinel).translate(DASH_TRANSLATE)
    return _dp_split_sentinel_tokens(folded, flag_excessive=True)


def _deobfuscate_separator_tokens(norm_text: str) -> str:
    cleaned = norm_text.replace(_EXCESSIVE_OBFUSCATION_SENTINEL, " ").replace("\x01", " ")
    sentinel = re.sub(r"(?<=[A-Za-z0-9])[._\-/+*~|\\]+(?=[A-Za-z0-9])", "\x01", cleaned)
    if "\x01" not in sentinel:
        return _collapse_ws_keep_newlines(sentinel)
    return _dp_split_sentinel_tokens(sentinel, flag_excessive=False)


def normalize_rights_text(text: str, cf_mode: str = "strip") -> str:
    s = _nfkc_preserve_raw_obfuscators(_unescape_entities(text))
    if cf_mode == "space":
        s = unicodedata.normalize("NFC", s)
        s = "".join(" " if _is_obfuscator(ch) else ch for ch in s)
    elif cf_mode == "zwsp_space":
        s = unicodedata.normalize("NFC", s)
        s = "".join(" " if (ch in ("\u200b", "\u200c", "\u200d") or ch in _INTERPUNCT_CHARS) else ch for ch in s)
        s = "".join(ch for ch in s if not _is_invisible_or_mark(ch))
    else:
        s = "".join(ch for ch in s if not _is_obfuscator(ch))
    s = _fold_diacritics(s).translate(DASH_TRANSLATE)
    return _collapse_ws_keep_newlines(s)


def extract_rights_corpora(raw_text: str) -> tuple[str, ...]:
    v_strip = normalize_rights_text(raw_text, "strip")
    v_space = normalize_rights_text(raw_text, "space")
    v_dp = _deobfuscate_invisible_tokens(raw_text)
    variants = [v_strip, v_space, v_dp]
    for base in (v_strip, v_space, v_dp):
        variants.append(_deobfuscate_separator_tokens(base))
    nfc_raw = unicodedata.normalize("NFC", _nfkc_preserve_raw_obfuscators(_unescape_entities(raw_text)))
    distinct_obf = sorted({ch for ch in nfc_raw if _is_obfuscator(ch)})
    if 1 < len(distinct_obf) <= 4:
        for mask in range(1, (1 << len(distinct_obf)) - 1):
            space_chars = {distinct_obf[bit] for bit in range(len(distinct_obf)) if mask & (1 << bit)}
            mapped = "".join(
                " " if ch in space_chars else ("" if _is_obfuscator(ch) else ch)
                for ch in nfc_raw
            )
            mapped = _fold_diacritics(mapped).translate(DASH_TRANSLATE)
            variants.append(_collapse_ws_keep_newlines(mapped))
    return tuple(dict.fromkeys(variants))


_REQ_PREDICATE_RE = re.compile(
    rf"\b(?:required|needed|necessary|appl(?:y|ies|icable)|payable|charged|due)"
    rf"(?:$|{SEP}(?:for|before|to)\b)",
    re.I,
)
_NEG_AFTER_BLOCK_RE = re.compile(
    rf"^{SEP}(?:(?:is|are|be|been){SEP})?(?:waivers?|waived|exemptions?|exempt(?:ed)?|exceptions?|granted|given|implied)\b",
    re.I,
)
_WAIVER_QUALIFIER_RE = re.compile(
    rf"\b(?:"
    rf"except(?:ing|ed)?|unless|exclud(?:e|es|ed|ing)|barring|"
    rf"other{SEP}than|save{SEP}(?:for|as|where|when|that)|apart{SEP}from|"
    rf"but|however|although|though|whereas|notwithstanding|"
    rf"provid(?:ed|ing)|subject{SEP}to|contingent{SEP}(?:on|upon)|"
    rf"condition(?:ed|al){SEP}(?:on|upon)|on{SEP}condition|"
    rf"(?:as|so){SEP}long{SEP}as|"
    rf"only|if|when|where|while|whilst|until|"
    rf"outside|beyond|limited{SEP}to|restricted{SEP}to|"
    rf"with{SEP}the{SEP}exception"
    rf")\b",
    re.I,
)
_NEXT_SENTENCE_QUALIFIER_RE = re.compile(
    rf"^(?:except(?:ing|ed)?|unless|exclud(?:e|es|ed|ing)|"
    rf"other{SEP}than|save{SEP}for|apart{SEP}from|"
    rf"but|however|provid(?:ed|ing)|subject{SEP}to|only{SEP}(?:if|for|when))\b",
    re.I,
)
_COORD_CONJ = r"(?:or|nor|and|&)"
_COORD_NEG_ITEM = (
    rf"(?:{PERM_MOD}{PERM_NOUN}|{FEE_QUALIFIER}|"
    rf"(?:(?:prior|advance|express|explicit|written|separate|additional|paid|commercial|licen[cs]e|licensing|usage|reproduction|publication|monthly|annual){SEP})*"
    rf"(?:attribution|credit|registration|membership|notice|paperwork|formalit(?:y|ies)))"
)
_COORD_NEG_TAIL = rf"(?:{_COORD_NEG_ITEM}(?:,\s*{_COORD_NEG_ITEM})*(?:,\s*{_COORD_CONJ}{SEP}|{SEP}{_COORD_CONJ}{SEP}))?"
_COORD_MID_TAIL = rf"{_COORD_NEG_ITEM}(?:,\s*{_COORD_NEG_ITEM})*,\s*"
_NEG_PREFIX_RE = re.compile(
    rf"(?:\b(?:no|zero|free{SEP}of){SEP}{_COORD_NEG_TAIL}|\bneither{SEP}{_COORD_NEG_ITEM}(?:,\s*{_COORD_NEG_ITEM})*(?:,\s*nor{SEP}|{SEP}nor{SEP}))$",
    re.I,
)
_NEG_MID_PREFIX_RE = re.compile(
    rf"\b(?:no|zero|free{SEP}of|neither){SEP}{_COORD_MID_TAIL}$",
    re.I,
)
_WITHOUT_PREFIX_RE = re.compile(
    rf"\bwithout(?:{SEP}(?:a|an|any))?{SEP}{_COORD_NEG_TAIL}$",
    re.I,
)
_WITHOUT_MID_PREFIX_RE = re.compile(
    rf"\bwithout(?:{SEP}(?:a|an|any))?{SEP}{_COORD_MID_TAIL}$",
    re.I,
)
_COORD_LIST_AFTER_RE = re.compile(
    rf"^(?:,\s*{_COORD_NEG_ITEM})*(?:,\s*{_COORD_CONJ}{SEP}|{SEP}{_COORD_CONJ}{SEP}){_COORD_NEG_ITEM}\b",
    re.I,
)
_COORD_PREDICATE_AFTER_RE = re.compile(
    rf"^(?:,\s*{_COORD_NEG_ITEM})*(?:,\s*{_COORD_CONJ}{SEP}|{SEP}{_COORD_CONJ}{SEP}){_COORD_NEG_ITEM}"
    rf"{COLON_SEP}(?:(?:is|are|may{SEP}be){SEP})?(?:required|needed|necessary|appl(?:y|ies|icable)|payable|charged|due)\b",
    re.I,
)


def _is_locally_negated_requirement(text: str, match: re.Match) -> bool:
    matched = match.group(0).strip().lower()
    after = text[match.end() :]
    if _NEG_AFTER_BLOCK_RE.match(after):
        return False
    clause_before = re.split(r'[.;:!?\n\x00<>]|(?<=")(?=\s+[A-Za-z_][\w:.-]*=)|(?<=[\w:.-]=")', text[: match.start()])[-1]
    after_parts = re.split(r'[.;!?\n\x00<>]|(?="\s+[A-Za-z_][\w:.-]*=)', after, maxsplit=1)
    clause_after = after_parts[0]
    if _WAIVER_QUALIFIER_RE.search(clause_before) or _WAIVER_QUALIFIER_RE.search(clause_after):
        return False
    if len(after_parts) > 1 and _NEXT_SENTENCE_QUALIFIER_RE.match(after_parts[1].lstrip()):
        return False
    before_tail = clause_before[-240:]
    after_head = clause_after[:240]
    has_coord_after = bool(_COORD_PREDICATE_AFTER_RE.match(after_head))
    is_req_pred = bool(_REQ_PREDICATE_RE.search(matched)) or has_coord_after
    is_fee_only = bool(
        re.search(r"\b(?:fees?|royalt(?:y|ies)|charges?|payments?|subscriptions?|compensation)\b", matched)
    ) and not re.search(r"\b(?:permission|consent|authori[sz]ation|approval|clearance|releases?)\b", matched)
    if (is_req_pred or is_fee_only) and _NEG_PREFIX_RE.search(before_tail):
        return True
    if has_coord_after and _NEG_MID_PREFIX_RE.search(before_tail):
        return True
    if is_fee_only and (
        _WITHOUT_PREFIX_RE.search(before_tail)
        or (bool(_COORD_LIST_AFTER_RE.match(after_head)) and _WITHOUT_MID_PREFIX_RE.search(before_tail))
    ):
        return True
    return False


def extract_restrictive_flags(corpora: str | tuple[str, ...]) -> list[str]:
    texts = (corpora,) if isinstance(corpora, str) else corpora
    flags: set[str] = set()
    for corpus in texts:
        if _EXCESSIVE_OBFUSCATION_SENTINEL in corpus:
            flags.add("excessive invisible obfuscation")
            corpus = corpus.replace(_EXCESSIVE_OBFUSCATION_SENTINEL, " ")
        for m in HARD_RESTRICTIVE_RE.finditer(corpus):
            flags.add(re.sub(rf"{SEP}|:\s*", " ", m.group(0).strip().lower()))
        for m in REQUIREMENT_RE.finditer(corpus):
            if not _is_locally_negated_requirement(corpus, m):
                flags.add(re.sub(rf"{SEP}|:\s*", " ", m.group(0).strip().lower()))
        for m in PERM_NO_MANIP_RE.finditer(corpus):
            if not _is_locally_negated_requirement(corpus, m):
                flags.add(re.sub(rf"{SEP}|:\s*", " ", m.group(0).strip().lower()))
    return sorted(flags)


def has_no_manipulation(corpora: str | tuple[str, ...]) -> bool:
    texts = (corpora,) if isinstance(corpora, str) else corpora
    for corpus in texts:
        clean = corpus.replace(_EXCESSIVE_OBFUSCATION_SENTINEL, " ")
        if HARD_NO_MANIP_RE.search(clean):
            return True
        for m in PERM_NO_MANIP_RE.finditer(clean):
            if not _is_locally_negated_requirement(clean, m):
                return True
    return False


def _decode_text_bytes(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin1", errors="replace")


def _is_printable_latin_byte(b: int) -> bool:
    return 0x20 <= b <= 0x7E or b >= 0xA0 or b in (0x09, 0x0A, 0x0D)


def _is_ascii_alpha_byte(b: int) -> bool:
    return 0x41 <= b <= 0x5A or 0x61 <= b <= 0x7A


def _decode_exif_unicode_payload(raw: bytes, byte_order: str | None = None) -> str:
    if not raw:
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            decoded = raw.decode("utf-16").rstrip("\x00")
            if decoded:
                return decoded
        except UnicodeDecodeError:
            pass
    if len(raw) >= 2 and len(raw) % 2 == 0:
        non_nul = 0
        le_latin = 0
        le_alpha = 0
        be_latin = 0
        be_alpha = 0
        for i in range(0, len(raw), 2):
            b0, b1 = raw[i], raw[i + 1]
            if b0 == 0 and b1 == 0:
                continue
            non_nul += 1
            if b1 == 0 and _is_printable_latin_byte(b0):
                le_latin += 1
                if _is_ascii_alpha_byte(b0):
                    le_alpha += 1
            elif b0 == 0 and _is_printable_latin_byte(b1):
                be_latin += 1
                if _is_ascii_alpha_byte(b1):
                    be_alpha += 1
        if byte_order == "MM":
            if non_nul > 0 and be_latin == 0 and le_alpha >= 2 and le_latin * 4 >= non_nul * 3:
                order = ("utf-16-le", "utf-16-be", "utf-8")
            else:
                order = ("utf-16-be", "utf-16-le", "utf-8")
        elif byte_order == "II":
            if non_nul > 0 and le_latin == 0 and be_alpha >= 2 and be_latin * 4 >= non_nul * 3:
                order = ("utf-16-be", "utf-16-le", "utf-8")
            else:
                order = ("utf-16-le", "utf-16-be", "utf-8")
        else:
            le_nulls = raw[1::2].count(0)
            be_nulls = raw[0::2].count(0)
            if le_latin > be_latin or (le_latin == be_latin and le_nulls > be_nulls):
                order = ("utf-16-le", "utf-16-be", "utf-8")
            else:
                order = ("utf-16-be", "utf-16-le", "utf-8")
    else:
        order = ("utf-8",)
    for enc in order:
        try:
            decoded = raw.decode(enc).rstrip("\x00")
            if decoded:
                return decoded
        except UnicodeDecodeError:
            continue
    return _decode_text_bytes(raw.replace(b"\x00", b" "))


def _decode_exif_value(val: object, byte_order: str | None = None) -> str:
    if isinstance(val, bytes):
        if val.startswith(b"ASCII\x00\x00\x00"):
            return _decode_text_bytes(val[8:].rstrip(b"\x00"))
        if val.startswith(b"UNICODE\x00"):
            return _decode_exif_unicode_payload(val[8:], byte_order=byte_order)
        if val.startswith(b"JIS\x00\x00\x00\x00\x00"):
            return _decode_text_bytes(val[8:].rstrip(b"\x00"))
        if len(val) >= 4 and len(val) % 2 == 0:
            le_nulls = val[1::2].count(0)
            be_nulls = val[0::2].count(0)
            if le_nulls > len(val) // 4 and le_nulls > be_nulls:
                try:
                    return val.decode("utf-16-le").rstrip("\x00")
                except UnicodeDecodeError:
                    pass
            elif be_nulls > len(val) // 4 and be_nulls > le_nulls:
                try:
                    return val.decode("utf-16-be").rstrip("\x00")
                except UnicodeDecodeError:
                    pass
        return _decode_text_bytes(val.replace(b"\x00", b" "))
    return str(val)


def extract_png_text_chunks(data: bytes) -> list[str]:
    """Decode tEXt, zTXt, and compressed/uncompressed iTXt chunks from PNG bytes."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return []
    out = []
    pos = 8
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        chunk_end = pos + 8 + length
        if chunk_end + 4 > len(data):
            break
        payload = data[pos + 8 : chunk_end]
        pos = chunk_end + 4
        if ctype == b"tEXt":
            nul = payload.find(b"\x00")
            if nul != -1:
                key = _decode_text_bytes(payload[:nul])
                txt = _decode_text_bytes(payload[nul + 1 :])
                if key:
                    out.append(key)
                if txt:
                    out.append(txt)
            elif payload:
                out.append(_decode_text_bytes(payload))
        elif ctype == b"zTXt":
            nul = payload.find(b"\x00")
            if nul != -1 and nul + 2 <= len(payload):
                key = payload[:nul].decode("latin1", errors="replace")
                comp_method = payload[nul + 1]
                comp_data = payload[nul + 2 :]
                if comp_method == 0:
                    try:
                        txt = _decode_text_bytes(zlib.decompress(comp_data))
                        if key:
                            out.append(key)
                        if txt:
                            out.append(txt)
                    except zlib.error:
                        pass
        elif ctype == b"iTXt":
            parts = payload.split(b"\x00", 1)
            if len(parts) == 2 and len(parts[1]) >= 2:
                key = _decode_text_bytes(parts[0])
                rest = parts[1]
                comp_flag, comp_method = rest[0], rest[1]
                after_flags = rest[2:]
                sub = after_flags.split(b"\x00", 2)
                if len(sub) == 3:
                    text_bytes = sub[2]
                    if comp_flag == 1 and comp_method == 0:
                        try:
                            text_bytes = zlib.decompress(text_bytes)
                        except zlib.error:
                            text_bytes = b""
                    if key:
                        out.append(key)
                    if text_bytes:
                        out.append(_decode_text_bytes(text_bytes))
        elif ctype == b"IEND":
            break
    return out


def _extract_xmp_packets(data: bytes, extra_texts: list[str] | None = None) -> list[str]:
    hits = [m.group(0).decode("utf-8", errors="ignore") for m in re.finditer(rb"<x:xmpmeta.*?</x:xmpmeta>", data, re.S)]
    for txt in extra_texts or []:
        hits.extend(m.group(0) for m in re.finditer(r"<x:xmpmeta.*?</x:xmpmeta>", txt, re.S))
    return hits


def extract_xmp_bytes(data: bytes, extra_texts: list[str] | None = None) -> str:
    return "\n".join(_extract_xmp_packets(data, extra_texts))


def _extract_jpeg_app13_photoshop_bodies(data: bytes) -> list[bytes]:
    if not data.startswith(b"\xff\xd8"):
        return []
    bodies: list[bytes] = []
    pos = 2
    n = len(data)
    while pos < n:
        if data[pos] != 0xFF:
            break
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            break
        marker = data[pos]
        pos += 1
        if marker in (0x00, 0x01, 0xD8) or 0xD0 <= marker <= 0xD7:
            continue
        if marker in (0xD9, 0xDA):
            break
        if pos + 2 > n:
            break
        seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
        if seg_len < 2 or pos + seg_len > n:
            break
        payload = data[pos + 2 : pos + seg_len]
        pos += seg_len
        if marker == 0xED and payload.startswith(b"Photoshop 3.0\x00"):
            bodies.append(payload[14:])
    return bodies


def _parse_iptc_iim_datasets(buf: bytes, out: list[str], seen: set[str]) -> None:
    pos = 0
    n = len(buf)
    while pos + 5 <= n:
        marker = buf.find(b"\x1c\x02", pos)
        if marker == -1 or marker + 5 > n:
            break
        dataset_id = buf[marker + 2]
        raw_size = struct.unpack(">H", buf[marker + 3 : marker + 5])[0]
        data_start = marker + 5
        if raw_size & 0x8000:
            len_len = raw_size & 0x7FFF
            if len_len == 0 or len_len > 4 or data_start + len_len > n:
                pos = marker + 2
                continue
            size = int.from_bytes(buf[data_start : data_start + len_len], "big")
            data_start += len_len
        else:
            size = raw_size
        if size > 0 and data_start + size <= n:
            val = buf[data_start : data_start + size].rstrip(b"\x00")
            if val and all(b >= 0x20 or b in (0x09, 0x0A, 0x0D) for b in val):
                txt = _decode_text_bytes(val).strip()
                if dataset_id == 95 and txt.upper() in ("NC", "ND"):
                    txt = ""
                if txt and txt not in seen:
                    seen.add(txt)
                    out.append(txt)
            pos = data_start + size
        else:
            pos = marker + 2


def _extract_iptc_from_irb_stream(stream: bytes, out: list[str], seen: set[str]) -> bool:
    pos = 0
    n = len(stream)
    parsed_any = False
    while pos + 12 <= n:
        sig = stream[pos : pos + 4]
        if sig not in (b"8BIM", b"8BPS", b"PHUT", b"DCSR"):
            break
        res_id = struct.unpack(">H", stream[pos + 4 : pos + 6])[0]
        name_len = stream[pos + 6]
        name_field_len = ((name_len + 2) // 2) * 2
        size_off = pos + 6 + name_field_len
        if size_off + 4 > n:
            break
        res_size = struct.unpack(">I", stream[size_off : size_off + 4])[0]
        data_start = size_off + 4
        data_end = data_start + res_size
        if data_end > n:
            break
        parsed_any = True
        res_data = stream[data_start:data_end]
        if res_id == 0x0404:
            _parse_iptc_iim_datasets(res_data, out, seen)
        else:
            for s in re.findall(rb"(?:[\x20-\x7e]|[\xc2-\xf4][\x80-\xbf]+){6,}", res_data):
                txt = _decode_text_bytes(s).strip()
                if txt and txt not in seen:
                    seen.add(txt)
                    out.append(txt)
        pos = data_end + (res_size % 2)
        if pos > n and data_end == n:
            pos = n
    return parsed_any and pos == n


def extract_iptc_strings(data: bytes) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    if data.startswith(b"\xff\xd8"):
        bodies = _extract_jpeg_app13_photoshop_bodies(data)
        if not bodies:
            return out
        combined = b"".join(bodies)
        if not _extract_iptc_from_irb_stream(combined, out, seen):
            for body in bodies:
                if not _extract_iptc_from_irb_stream(body, out, seen):
                    _parse_iptc_iim_datasets(body, out, seen)
                    for s in re.findall(rb"(?:[\x20-\x7e]|[\xc2-\xf4][\x80-\xbf]+){6,}", body):
                        txt = _decode_text_bytes(s).strip()
                        if txt and txt not in seen:
                            seen.add(txt)
                            out.append(txt)
        return out
    pos = 0
    sig = b"Photoshop 3.0\x00"
    while True:
        idx = data.find(sig, pos)
        if idx == -1:
            break
        tail = data[idx + len(sig) :]
        if not _extract_iptc_from_irb_stream(tail, out, seen):
            _parse_iptc_iim_datasets(tail, out, seen)
        pos = idx + len(sig)
    return out


def inspect_file(path: Path) -> dict:
    raw_bytes = path.read_bytes()
    exif_map = {}
    exif_full_texts = []
    with Image.open(path) as im:
        w, h = im.size
        mode = im.mode
        raw_exif = im.info.get("exif")
        exif_byte_order = None
        if isinstance(raw_exif, bytes):
            if raw_exif.startswith((b"Exif\x00\x00II", b"II")):
                exif_byte_order = "II"
            elif raw_exif.startswith((b"Exif\x00\x00MM", b"MM")):
                exif_byte_order = "MM"
        if exif_byte_order is None:
            if raw_bytes.startswith((b"II\x2a\x00", b"II\x2b\x00")):
                exif_byte_order = "II"
            elif raw_bytes.startswith((b"MM\x00\x2a", b"MM\x00\x2b")):
                exif_byte_order = "MM"
        try:
            exif = im.getexif()
            for k, v in exif.items():
                name = ExifTags.TAGS.get(k, str(k))
                if name in ("Copyright", "Artist", "ImageDescription", "Software"):
                    exif_map[name] = str(v)[:300]
                if isinstance(v, (str, bytes)):
                    decoded = _decode_exif_value(v, byte_order=exif_byte_order)
                    if decoded:
                        exif_full_texts.append(decoded)
                elif name in ("Copyright", "Artist", "ImageDescription", "Software"):
                    exif_full_texts.append(str(v))
            try:
                exif_ifd = exif.get_ifd(0x8769)
                for v in exif_ifd.values():
                    if isinstance(v, (str, bytes)):
                        decoded = _decode_exif_value(v, byte_order=exif_byte_order)
                        if decoded:
                            exif_full_texts.append(decoded)
            except Exception:
                pass
        except Exception:
            pass
        info_texts = []
        for k, v in im.info.items():
            if k == "icc_profile" or not isinstance(v, (str, bytes)):
                continue
            if k == "exif" and isinstance(v, bytes):
                for run in re.findall(rb"(?:[\x20-\x7e]|[\xc2-\xf4][\x80-\xbf]+){6,}", v):
                    info_texts.append(_decode_text_bytes(run))
            else:
                if k:
                    info_texts.append(str(k))
                val_txt = _decode_text_bytes(v) if isinstance(v, bytes) else v
                if val_txt:
                    info_texts.append(val_txt)
    png_texts = extract_png_text_chunks(raw_bytes)
    xmp_packets = _extract_xmp_packets(raw_bytes, png_texts)
    iptc = extract_iptc_strings(raw_bytes)
    fields = dict.fromkeys(
        f for f in (*exif_full_texts, *xmp_packets, *png_texts, *iptc, *info_texts) if f and f.strip()
    )
    flag_set: set[str] = set()
    no_manip = False
    for field in fields:
        corpora = extract_rights_corpora(field)
        flag_set.update(extract_restrictive_flags(corpora))
        if not no_manip and has_no_manipulation(corpora):
            no_manip = True
    flags = sorted(flag_set)
    return {
        "path": str(path),
        "width": w,
        "height": h,
        "mode": mode,
        "exif": exif_map,
        "has_xmp": bool(xmp_packets),
        "iptc_strings_count": len(iptc),
        "restrictive_flags": flags,
        "iptc_no_manipulation": no_manip,
        "rights_escalation_required": bool(flags),
        "ok_for_p1_p4": not flags,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", type=Path)
    a = ap.parse_args()
    res = inspect_file(a.image)
    print(json.dumps(res, indent=2))
    sys.exit(0)


if __name__ == "__main__":
    main()
