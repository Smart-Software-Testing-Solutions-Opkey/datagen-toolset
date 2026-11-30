"""Held-out protection (plan §12): the kit ships SALTED HASHES of the banned names, codes and held-out industry words - never the plain
list. The hub keeps the plain list and is authoritative (hub accept re-checks client and industry against it); this check is a
contributor-side convenience that catches the same tokens the batch-1 validator caught.

Matching: names and earlier-banned items by folded token (and 2-3 word runs for multi-word items); codes by exact upper-case token;
industries by any held-out industry word (>4 letters) appearing as a word of the plan's industry (batch 1 matched substrings)."""
from __future__ import annotations

import hashlib
import json
import os
import re
from functools import lru_cache
from typing import Iterable, List, Set

import kitpaths as _KP

PATH = os.path.join(_KP.CONFIG, "banned_hashed.json")


def h(salt: str, s: str) -> str:
    return hashlib.sha256((salt + "\x1f" + s).encode("utf-8")).hexdigest()[:24]


def fold(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


@lru_cache(maxsize=1)
def load() -> dict:
    d = json.load(open(PATH))
    return {k: (set(v) if isinstance(v, list) else v) for k, v in d.items()}


def name_hit(token: str) -> bool:
    d = load(); return h(d["salt"], fold(token)) in d["names"]


def code_hit(token: str) -> bool:
    d = load(); return h(d["salt"], token.strip()) in d["codes"]


def industry_hits(industry: str) -> List[str]:
    d = load()
    return [w for w in re.split(r"[^a-z]+", fold(industry)) if len(w) > 4 and h(d["salt"], w) in d["industry_words"]]


def text_hits(text: str) -> List[str]:
    """Earlier-banned names (1-3 words) and short upper-case codes found as words in a text (provenance.leakage_banned)."""
    d = load(); out: Set[str] = set()
    words = re.findall(r"[A-Za-z0-9&'.-]+", text or "")
    for n in (1, 2, 3):
        for i in range(len(words) - n + 1):
            g = " ".join(words[i:i + n])
            if (len(g) > 3 and h(d["salt"], fold(g)) in d["earlier"]) or (n == 1 and g.isupper() and 2 <= len(g) <= 5 and h(d["salt"], g) in d["earlier_codes"]):
                out.add(g)
    return sorted(out)


def build(plain: dict, salt: str) -> dict:
    """Hub-only: the hashed file from the plain banned.json."""
    ind_words = {w for x in plain["heldout_industries"] for w in re.split(r"[^a-z]+", x.lower()) if len(w) > 4}
    return {"about": __doc__.split("\n")[0], "salt": salt, "algo": "sha256(salt + 0x1f + folded token)[:24]",
            "names": sorted({h(salt, fold(x)) for x in list(plain["names"]) + list(plain["earlier_banned"])}),
            "codes": sorted({h(salt, x) for x in list(plain["codes"]) + [c for c in plain["earlier_banned"] if c.isupper()]}),
            "industry_words": sorted({h(salt, re.sub(r"[^a-z]", "", w)) for w in ind_words}),
            "earlier": sorted({h(salt, fold(x)) for x in plain["earlier_banned"] if len(x) > 3}),
            "earlier_codes": sorted({h(salt, x) for x in plain["earlier_banned"] if x.isupper() and 2 <= len(x) <= 5}),
            "seeds_used": sorted(plain["seeds_used"]),
            "counts": {k: len(plain[k]) for k in ("names", "codes", "heldout_industries", "earlier_banned")}}


def earlier_in_text(text: str) -> List[str]:
    """Earlier-corpus names as the hub checks them (hub accept step 11: a capitalised whole word, case-sensitive) - so a plain 'global' in
    prose passes and 'Global' as a name part does not. Added 27 Nov after the M4 dry run's hand-in was rejected for an earlier-batch client name."""
    return sorted({g for g in text_hits(text) if g[:1].isupper() and not (" " not in g and is_common(g))})


def compound_in_text(text: str) -> List[tuple]:
    """Reviewer ruling 27 Nov (files 103/116): a banned, non-common, distinctive name token of 4+ characters glued into a LONGER word
    ('Kestrelline', 'kestrelkop' in an e-mail domain) - the whole-word screens miss it. Each alphabetic run of 7+ characters (camelCase
    parts too) is split once at every point; a part of 4+ characters that is an earlier-corpus or held-out name token, not a common English
    word and not a generic code, is a hit; a word that is itself a common English word never is. Held-out tokens count only from 6 characters and when no common word contains them. Returns sorted (word, stem, 'earlier' | 'heldout')."""
    d = load(); out = set(); com = _common(); gen = generic_codes(); places = real_places()
    words = set()
    # reviewer ruling 27 Nov (h): only NAME uses count - Titlecase, CamelCase or ALL-CAPS tokens, and any token inside an e-mail address,
    # domain or URL ('kestrelline.example'); a stem inside an ordinary lowercase word ('reformatting') is not a name use
    addr = {m.group(0) for m in re.finditer(r"[\w.+-]+@[\w.-]+|https?://\S+|\b(?:[a-z0-9-]+\.)+(?:example|com|org|net|co|io|za|uk|ie|sg|ke|ng|ae|in|au|nz|ca|us|hk|my|ph|sa|mx|nl|be)\b", text or "", re.I)}
    in_addr = {run for a in addr for run in re.findall(r"[A-Za-z]{7,}", a)}
    for run in re.findall(r"[A-Za-z]{7,}", text or ""):
        if not (run[:1].isupper() or run in in_addr):
            continue
        words.add(run)
        words.update(p for p in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", run) if len(p) >= 7)
    for w in words:
        if w.lower() in com:                               # a common English word that happens to contain a stem ('distance') is a word
            continue
        for i in range(4, len(w) - 2):
            for part in (w[:i], w[i:]):
                if len(part) < 4 or part.lower() in com or part.upper() in gen or part.lower() in places:
                    continue                               # a catalog real place glued by the extract to the next word is a place (29 Nov)
                f = fold(part)
                kind = "earlier" if h(d["salt"], f) in d["earlier"] else None
                # held-out tokens too (reviewer ruling 27 Nov), skipping a token under 6 characters or one that occurs inside a
                # common English word (US + UK list): that removes short and word-internal fragments mechanically
                if kind is None and len(f) >= 6 and h(d["salt"], f) in d["names"] and not _in_common_word(f):
                    kind = "heldout"
                if kind and fold(w) != f:
                    out.add((w, part[:1].upper() + part[1:].lower(), kind))
    return sorted(out)


@lru_cache(maxsize=1)
def real_places() -> frozenset:
    """Reviewer ruling 29 Nov (R1 withdrawn, 324): words of the catalog's Country options are real places, never banned stems - the same
    exemption plan validate uses (planner._real_places). Empty where no catalog is reachable, which keeps the screen strict there."""
    try:
        import planner as _PL
        return frozenset(_PL._real_places())
    except (ImportError, OSError, KeyError, RuntimeError, ValueError):
        return frozenset()


def heldout_tokens_in_text(text: str) -> List[str]:
    """Reviewer ruling 29 Nov (c): held-out name tokens used as names (Titlecase / CamelCase / ALL-CAPS word, whole or after a
    case-boundary split) anywhere in a text. Real places, common English words and generic codes are exempt. A FLAG for the hub report,
    never a FAIL: the held-out list holds many ordinary words, so a human reads the flags."""
    d = load(); com = _common(); gen = generic_codes(); places = real_places(); out = set()
    for m in re.finditer(r"[A-Za-z][A-Za-z'-]*", text or ""):
        w = m.group(0).strip("'-")
        if not w[:1].isupper():
            continue
        for p in {w} | set(re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", w)) | set(w.split("-")):
            f = fold(p)
            if len(p) < 4 or f in com or f in places or p.upper() in gen:
                continue
            if h(d["salt"], f) in d["names"]:
                out.add(p[:1].upper() + p[1:].lower())
    return sorted(out)


def client_stem(name: str):
    """Reviewer ruling 27 Nov (j): a client name's distinctive stem = its first Titlecase token (3+ letters, not ALL-CAPS) that is not a
    common English word. 'Mwangaza Logistics Group' -> 'mwangaza'."""
    for t in re.findall(r"[A-Za-z][A-Za-z'-]+", name or ""):
        if t[:1].isupper() and len(t) >= 3 and t.upper() != t and not is_common(t):
            return t.lower()
    return None


def stem_owners(stem: str) -> List[str]:
    """Files that already hold this client stem (config/client_stems.json: salted hashes -> file ids, built by the hub)."""
    p = os.path.join(_KP.CONFIG, "client_stems.json")
    if not stem or not os.path.exists(p):
        return []
    d = json.load(open(p))
    return d.get("stems", {}).get(h(d["salt"], stem), [])


@lru_cache(maxsize=4096)
def _in_common_word(token: str) -> bool:
    t = token.lower()
    return any(t in w for w in _common())


@lru_cache(maxsize=1)
def _common() -> Set[str]:
    p = os.path.join(_KP.CONFIG, "common_words.txt")
    base = {l.strip() for l in open(p) if l.strip() and not l.startswith("#")} if os.path.exists(p) else set()
    m = os.path.join(_KP.CONFIG, "us_uk_spelling.json")          # British variants of list words, from a fixed map (27 Nov)
    rules = [(re.compile(a), b) for a, b in json.load(open(m))["rules"]] if os.path.exists(m) else []
    uk = {rx.sub(rep, w) for w in base for rx, rep in rules if rx.match(w)}
    return base | uk


def is_common(token: str) -> bool:
    """Reviewer rule 27 Nov: a banned token that is a common English word (config/common_words.txt, a fixed list) never fails ON ITS OWN -
    only inside a longer banned name (text_hits returns 2-3 word grams). Titlecase only: camelCase, ALL-CAPS codes and brand names stay
    distinctive."""
    return token[:1].isupper() and token[1:].islower() and token.lower() in _common()


@lru_cache(maxsize=1)
def generic_codes() -> Set[str]:
    """Codes the held-out CODE screen never refuses (reviewer ruling 27 Nov): config/generic_codes.txt = ISO 4217, ISO 3166-1 alpha-2/3,
    legal-form suffixes, POS. Statutory-body acronyms are not in it."""
    p = os.path.join(_KP.CONFIG, "generic_codes.txt")
    return {l.split("#")[0].strip() for l in open(p) if l.split("#")[0].strip()} if os.path.exists(p) else set()
