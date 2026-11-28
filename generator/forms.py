"""C5 statement forms: normalisers (surface text -> catalog value) and the text matcher used by the plan check and the row builder.

A planned fact = (value, form, surface, basis[]). The validator checks that a normalised surface really normalises to the value; the plan
check checks that the surface (and every basis part) is in the rendered text."""
from __future__ import annotations

import re
from typing import Optional

FORMS = ("literal", "normalised", "option_synonym", "code_defined", "composed", "implied", "group", "parent_population", "exception",
         "superseded", "negation", "alias_term", "cross_system_term", "abbreviation")
ALIAS_FORMS = ("alias_term", "cross_system_term", "abbreviation")      # 27 Nov (user decision): need a reviewed lexicon entry (lexicon.py)
REF_STYLES = ("code", "name", "alias", "description")                   # how a cross-record reference is stated
DISTANCES = ("row", "section", "other_section", "other_source", "lookup")
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
ORD = {w: i for i, w in enumerate(["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh",
                                     "twelfth", "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth", "eighteenth", "nineteenth",
                                     "twentieth", "twenty-first", "twenty-second", "twenty-third", "twenty-fourth", "twenty-fifth", "twenty-sixth",
                                     "twenty-seventh", "twenty-eighth", "twenty-ninth", "thirtieth", "thirty-first"], 1)}


def fold(s: str) -> str:
    """Case, whitespace, dash, quote and non-breaking-space folding for presence tests."""
    s = str(s or "").replace(" ", " ").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[‐-―−]", "-", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def present(surface: str, text_folded: str) -> bool:
    f = fold(surface)
    if not f:
        return False
    if len(f) <= 3:
        return re.search(r"(?<![a-z0-9])" + re.escape(f) + r"(?![a-z0-9])", text_folded) is not None
    return f in text_folded


def number(s: str) -> Optional[str]:
    """'22,00,000' -> '2200000'; '1.080.000' -> '1080000'; '1 080 000,50' -> '1080000.5'; '98,500.00' -> '98500'; '37.5 hours' -> '37.5'."""
    t = fold(s)
    m = re.search(r"-?\d[\d.,' ]*", t)
    if not m:
        return None
    x = m.group(0).strip().replace(" ", "").replace("'", "")
    if "," in x and "." in x:
        dec = "," if x.rfind(",") > x.rfind(".") else "."
        x = x.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif x.count(".") > 1:
        x = x.replace(".", "")
    elif x.count(",") >= 1:
        last = x.split(",")[-1]
        x = x.replace(",", "") if len(last) == 3 or x.count(",") > 1 else x.replace(",", ".")
    elif x.count(".") == 1 and len(x.split(".")[-1]) == 3 and len(x.split(".")[0]) <= 3 and re.fullmatch(r"\d{1,3}\.\d{3}", x):
        x = x.replace(".", "")                                     # '1.080' as thousands (European); planner must avoid ambiguity
    if "." in x:
        x = x.rstrip("0").rstrip(".")
    return x


def date(s: str, dayfirst: bool = True) -> Optional[str]:
    t = fold(s).replace(",", " ")
    t = re.sub(r"\s+", " ", t)
    m = re.fullmatch(r"(?:the )?([a-z-]+|\d{1,2})(?:st|nd|rd|th)?(?: day)?(?: of)? ([a-z]+) (\d{4})", t)
    if m and m.group(2) in MONTHS:
        d = ORD.get(m.group(1)) or (int(m.group(1)) if m.group(1).isdigit() else None)
        if d:
            return f"{int(m.group(3)):04d}-{MONTHS.index(m.group(2)) + 1:02d}-{d:02d}"
    m = re.fullmatch(r"([a-z]+) (\d{1,2})(?:st|nd|rd|th)? (\d{4})", t)
    if m and m.group(1)[:3] in [x[:3] for x in MONTHS]:
        return f"{int(m.group(3)):04d}-{[x[:3] for x in MONTHS].index(m.group(1)[:3]) + 1:02d}-{int(m.group(2)):02d}"
    m = re.fullmatch(r"(\d{1,2})[- ]([a-z]{3})[a-z]*[- ](\d{2,4})", t)
    if m and m.group(2) in [x[:3] for x in MONTHS]:
        y = int(m.group(3)); y = y + 2000 if y < 100 else y
        return f"{y:04d}-{[x[:3] for x in MONTHS].index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        d, mo = (a, b) if dayfirst else (b, a)
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{int(m.group(3)):04d}-{mo:02d}-{d:02d}"
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        return f"{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


def time_(s: str) -> Optional[str]:
    t = fold(s).replace(" ", "")
    m = re.fullmatch(r"(\d{1,2})(?:[:.h](\d{2}))?(am|pm|a\.m\.|p\.m\.)?(?:hrs|hours|h)?", t)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59 or (not ap and m.group(2) is None):
        return None
    return f"{h:02d}:{mi:02d}"


def normalises_to(surface: str, value: str, dayfirst: bool = True) -> bool:
    """True when the surface is the value in another written form (dates, times, numbers) or the same text after folding."""
    if fold(surface) == fold(value):
        return True
    v = str(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return date(surface, dayfirst) == v
    if re.fullmatch(r"\d{2}:\d{2}", v):
        return time_(surface) == v
    if re.fullmatch(r"-?\d+(?:\.\d+)?", v):
        n = number(surface)
        return n is not None and n == (v.rstrip("0").rstrip(".") if "." in v else v)
    return False
