"""C11 overlap checks.

content(): 8-word shingle containment of a new file's text in the held-out, selection and shadow texts (and in the other new files).
layout():  a layout signature per file - skeletons of repeated page header/footer lines, caption-like lines and heading numbering - and
           the share of a new file's signature found in the held-out set's signatures. Skeletons keep punctuation and template words
           ('Table', 'Page', 'Confidential'...), and replace other words with W and numbers with N, so two files share a skeleton when
           they come from one template, whatever the client.
"""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import collections
import os
import re
from typing import Dict, Iterable, List, Set, Tuple

TEMPLATE_WORDS = {"table", "tab", "figure", "fig", "exhibit", "schedule", "appendix", "annex", "page", "pg", "of", "section", "part",
                  "confidential", "internal", "restricted", "draft", "version", "v", "rev", "printed", "issued", "ref", "doc", "document",
                  "classification", "use", "only", "chapter", "slide", "sheet", "continued", "cont", "and", "the"}
CAPTION_RX = re.compile(r"^\s*(table|tab\.|figure|fig\.|exhibit|schedule|appendix|annex)\b", re.I)
HEADNUM_RX = re.compile(r"^\s*((\d+(\.\d+){0,3})\.?|[A-Z]\.(\d+(\.\d+)*)?|[IVXL]+\.?(\d+(\.\d+)*)?|section \d+[:.]?)\s+\S", re.I)


def shingles(text: str, n: int = 8) -> Set[int]:
    toks = re.findall(r"[a-z0-9]+", text.lower())
    return {hash(" ".join(toks[i:i + n])) for i in range(len(toks) - n + 1)}


# reviewer ruling 27 Nov (teammate kit, G10): a HASHED shingle bank of the accepted texts ships with each kit snapshot, so a teammate's
# check step catches 8-gram overlap before spend. Python's hash() is salted per process, so the bank uses a fixed 6-byte blake2b digest.
BANK = "accepted_shingles.json"


def stable_shingles(text: str, n: int = 8) -> Set[bytes]:
    import hashlib
    toks = re.findall(r"[a-z0-9]+", text.lower())
    return {hashlib.blake2b(" ".join(toks[i:i + n]).encode(), digest_size=6, person=b"prefill-kit").digest() for i in range(len(toks) - n + 1)}


def build_bank(texts: Dict[str, str], n: int = 8) -> Dict[str, str]:
    """28 Nov: hex, not base64 - base64's '+' and '/' cut the digest run into short letter groups that a word grep reads as names/codes."""
    return {k: b"".join(sorted(stable_shingles(t, n))).hex() for k, t in sorted(texts.items())}


def load_bank(path: str) -> Dict[str, Set[bytes]]:
    import base64, json as _j
    if not os.path.exists(path):
        return {}
    out = {}
    j = _j.load(open(path)); enc = j.get("encoding", "hex")              # 28 Nov: hex (build_bank); "base64" only when a bank says so
    for k, b in (j.get("docs") or {}).items():
        raw = bytes.fromhex(b) if enc == "hex" else base64.b64decode(b)
        out[k] = {raw[i:i + 6] for i in range(0, len(raw), 6)}
    return out


def content_vs_bank(new_text: str, bank: Dict[str, Set[bytes]], n: int = 8) -> Dict[str, float]:
    s = stable_shingles(new_text, n)
    return {k: round(len(s & o) / len(s), 4) for k, o in bank.items()} if s else {}


def content(new_text: str, others: Dict[str, str], n: int = 8) -> Dict[str, float]:
    s = shingles(new_text, n)
    if not s:
        return {}
    out = {}
    for k, t in others.items():
        o = shingles(t, n)
        out[k] = round(len(s & o) / len(s), 4) if o else 0.0
    return out


def skeleton(line: str) -> str:
    out = []
    for tok in re.findall(r"[A-Za-z]+|\d+|[^\sA-Za-z\d]", line.strip()):
        if tok.isdigit():
            out.append("N")
        elif tok.isalpha():
            out.append(tok.lower() if tok.lower() in TEMPLATE_WORDS else "W")
        else:
            out.append(tok)
    s = " ".join(out)
    return re.sub(r"(W )+W", "W+", s)


def pages(path: str) -> Tuple[List[str], List[str]]:
    """(page texts, explicit header/footer lines)."""
    ext = path.rsplit(".", 1)[-1].lower()
    hf: List[str] = []
    if ext == "pdf":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return [(p.extract_text() or "") for p in pdf.pages], hf
    if ext == "docx":
        from docx import Document
        d = Document(path)
        for s in d.sections:
            hf += [p.text for p in s.header.paragraphs if p.text.strip()] + [p.text for p in s.footer.paragraphs if p.text.strip()]
            for t in s.header.tables:
                hf += [" | ".join(c.text for c in r.cells) for r in t.rows]
        body = "\n".join(p.text for p in d.paragraphs)
        return [body], hf
    if ext == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True)
        out = []
        for ws in wb.worksheets:
            hf.append("sheet:" + skeleton(ws.title))
            rows = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i > 40:
                    break
                rows.append(" | ".join("" if v is None else str(v) for v in row))
            out.append("\n".join(rows))
        return out, hf
    if ext == "pptx":
        from pptx import Presentation
        out = []
        for s in Presentation(path).slides:
            out.append("\n".join(p.text for sh in s.shapes if sh.has_text_frame for p in sh.text_frame.paragraphs))
        return out, hf
    return [open(path, encoding="utf-8", errors="replace").read()], hf


# Reviewer ruling 27 Nov (145/146/125): a bare "Appendix A - <title>" caption is too common to ban. The held-out mark is the appendix
# caption IN ITS STRUCTURE: (a) it follows an action/decision-log row ('A-18 | ... | OPEN'); (b) the file runs 2+ lettered appendix captions;
# (c) the next line is a provenance note ('Source: ...', 'Pasted as received', 'exported from ...', '(Appendix B ... belongs to ...)').
# An appendix caption counts as a mark only when 2+ of the three hold.
APPX_RX = re.compile(r"^\s*appendix\s+[A-Z]\s+-\s", re.I)
LOGROW_RX = re.compile(r"^[A-Z]{1,4}-\d{1,3}\b.*\|")
PROV_RX = re.compile(r"^\s*(source\s*:|pasted|\(appendix|as received|extract(ed)? (as received|from)|this is the .{0,80}(export|extract))", re.I)


def appendix_context(prev: str, nxt: str, n_appx: int) -> int:
    return int(bool(LOGROW_RX.match(prev or ""))) + int(n_appx >= 2) + int(bool(PROV_RX.match(nxt or "")))


def signature(path: str) -> Set[Tuple[str, str]]:
    ps, hf = pages(path)
    sig: Set[Tuple[str, str]] = set()
    for x in hf:
        sig.add(("hf", x if x.startswith("sheet:") else skeleton(x)))
    if len(ps) >= 2:                                      # lines repeated on at least half of the pages: running header/footer
        cnt = collections.Counter()
        for p in ps:
            lines = [l for l in p.split("\n") if l.strip()]
            for l in set(lines[:3] + lines[-3:]):
                cnt[skeleton(l)] += 1
        for sk, n in cnt.items():
            if n >= max(2, len(ps) // 2):
                sig.add(("hf", sk))
    flat = [l.strip() for p in ps for l in p.split("\n") if l.strip()]
    n_appx = sum(1 for l in flat if APPX_RX.match(l) and len(l.split()) <= 14)
    for i, l in enumerate(flat):
        if len(l.split()) > 14:
            continue
        if CAPTION_RX.match(l):
            if APPX_RX.match(l) and appendix_context(flat[i - 1] if i else "", flat[i + 1] if i + 1 < len(flat) else "", n_appx) < 2:
                continue
            sig.add(("cap", skeleton(l)))
    for p in ps:
        for l in p.split("\n"):
            l = l.strip()
            if not l or len(l.split()) > 14:
                continue
            m = HEADNUM_RX.match(l)
            if m:
                sig.add(("num", skeleton(m.group(1))))
    return sig


def layout_share(new: Set[Tuple[str, str]], ref: Iterable[Set[Tuple[str, str]]]) -> Dict[str, float]:
    """Share of the new file's hf / cap signature found in the reference set (numbering alone is too generic to count)."""
    allref = set().union(*ref) if ref else set()
    out = {}
    for kind in ("hf", "cap", "num"):
        mine = {x for x in new if x[0] == kind}
        out[kind] = round(len(mine & allref) / len(mine), 3) if mine else 0.0
    keyd = {x for x in new if x[0] in ("hf", "cap")}
    out["template"] = round(len(keyd & allref) / len(keyd), 3) if keyd else 0.0
    return out


def distinctive(ref_sigs: Iterable[Set[Tuple[str, str]]], background: Iterable[Set[Tuple[str, str]]]) -> Set[Tuple[str, str]]:
    """Held-out skeletons that no background generator produces: the held-out template's own marks (generic forms such as
    'page N of N' occur everywhere and say nothing about a shared template)."""
    bg = set().union(*background) if background else set()
    return {x for s in ref_sigs for x in s if x[0] in ("hf", "cap") and x not in bg}


GENERIC_SHEET = re.compile(r"^sheet:W [^\sA-Za-z\d] W$")


def template_hits(new: Set[Tuple[str, str]], dist: Set[Tuple[str, str]]) -> List[Tuple[str, str]]:
    """Reviewer ruling 27 Nov (file 104): a sheet name of the pure form Word_Word ('sheet:W _ W') is too generic to be a held-out mark."""
    return sorted(x for x in new & dist if not (x[0] == "hf" and GENERIC_SHEET.match(x[1])))


def layout_verdict(hits: List[Tuple[str, str]]) -> str:
    """Calibrated 24 Nov (checks/layout_calibration.json): a file from the held-out set's writers shares distinctive caption
    skeletons; other generators share none, or one generic footer. fail = any caption hit or 2+ hits; review = one header/footer hit."""
    caps = [h for h in hits if h[0] == "cap"]
    if caps or len(hits) >= 2:
        return "fail"
    return "review" if hits else "pass"


def reference_skeletons(root: str) -> Set[Tuple[str, str]]:
    import json
    d = json.load(open(os.path.join(_KP.CONFIG, "layout_calibration.json")))
    return {tuple(x) for x in d["_final_reference"]}


def plan_skeleton_hits(plan) -> List[Tuple[str, str]]:
    """Reviewer ruling 27 Nov: the PLAN must not carry held-out skeleton marks (caught before writing). Every plan string is cut into lines
    and screened with the layout step's own caption rule (CAPTION_RX + skeleton) against the same reference set (layout_calibration.json)."""
    def strings(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)
        elif isinstance(x, str):
            yield x
    sig = set()
    secs = plan.get("sections") or []
    titles = [str(s.get("title") or "") for s in secs]
    n_appx = sum(1 for t in titles if APPX_RX.match(t))
    appx_ok = set()
    for i, t in enumerate(titles):                     # the plan's form of the same structure: the section before, the section's own notes
        if APPX_RX.match(t):
            prev = secs[i - 1] if i else {}
            prev_s = "A-1 | log" if re.search(r"(?i)action|decision|open items|\blog\b", " ".join(str(prev.get(k) or "") for k in ("title", "genre", "notes"))) else ""
            own = " ".join(str(secs[i].get(k) or "") for k in ("notes", "source")) + " " + " ".join(str(v) for v in (secs[i].get("verbatim_sentences") or [])[:1])
            nxt = "Pasted" if re.search(r"(?i)pasted|as received|exported from|extract from|source\s*:", own) else ""
            if appendix_context(prev_s, nxt, n_appx) >= 2:
                appx_ok.add(t.strip())
    for s_ in strings(plan):
        for l in s_.split("\n"):
            l = l.strip()
            if l and len(l.split()) <= 14 and CAPTION_RX.match(l):
                if APPX_RX.match(l) and l not in appx_ok:
                    continue
                sig.add(("cap", skeleton(l)))
    return template_hits(sig, reference_skeletons(""))
