"""Citation columns on the final sidecar (reviewer ruling 27 Nov). Mechanical, no model.

For every key value the sidecar gets
  evidence_quote  text found verbatim in document.txt (whitespace-normalised), taken from reading B (pass 2's evidence_quote) first, then
                  the value's existing quote, then reading A (the writer-added quote, then the document line that holds the planned
                  surface); empty + citation_flag when none is verbatim
  location        pass 2's human-readable location where it has one, else the plan section's source and title
  unit_id         the plan section id (S#) of the writer block that holds the quote
  char_start/end  the span of the value's surface (else the value) inside document.txt, first occurrence inside the quote
  citation_flag   "" or the reason no verbatim quote was found
After the RAG upload the row builder adds chunk ids from the same span."""
from __future__ import annotations

import csv
import glob
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import forms as F

import locate as LO
import kitpaths as _KPM  # noqa: E402  (module, 27 Nov)

COLS = ["evidence_quote", "location", "unit_id", "char_start", "char_end", "citation_flag", "reading_surface", "basis_start", "basis_end",
        "part_spans"] + LO.COLS


def _norm(s: str) -> str:
    return " ".join(str(s or "").split())


def _span(needle: str, text: str, lo: int = 0, hi: Optional[int] = None) -> Optional[Tuple[int, int]]:
    """(start, end) of needle in text[lo:hi], whitespace-flexible and case-insensitive."""
    toks = str(needle or "").split()
    if not toks:
        return None
    pat = r"\s+".join(re.escape(t) for t in toks); hi = len(text) if hi is None else hi
    m = re.compile(pat).search(text, lo, hi) or re.compile(pat, re.I).search(text, lo, hi)     # exact case first (audit 117 A018)
    return (m.start(), m.end()) if m else None


def _span_tok(needle: str, text: str, lo: int = 0, hi: Optional[int] = None) -> Optional[Tuple[int, int]]:
    """_span, but never inside a longer word or number ('10' is not found in '100')."""
    toks = str(needle or "").split()
    if not toks:
        return None
    pat = r"(?<![A-Za-z0-9_])" + r"\s+".join(re.escape(t) for t in toks) + r"(?![A-Za-z0-9_])"; hi = len(text) if hi is None else hi
    m = re.compile(pat).search(text, lo, hi) or re.compile(pat, re.I).search(text, lo, hi)
    return (m.start(), m.end()) if m else None


ADDRESS_PART = re.compile(r"address line|^city$|^town$|postal code|post ?code|^county$|^region$|^state$|^province$|building|floor", re.I)
IDENTITY = re.compile(r"^(name|code|short code|set code|checklist code|record identifier)$|\bname$", re.I)


def is_address_part(field: str, section: str = "") -> bool:
    """Address parts; Country only inside an address / location section (a legal entity's Country is not an address part)."""
    f = str(field or "").strip()
    return bool(ADDRESS_PART.search(f)) or (f.lower() == "country" and bool(re.search(r"address|location", str(section or ""), re.I)))


def fld_is_not_identity(field: str) -> bool:
    return not IDENTITY.search(str(field or "").strip())


def _all_spans(needle: str, text: str, lo: int, hi: int) -> List[Tuple[int, int]]:
    toks = str(needle or "").split()
    if not toks:
        return []
    return [(m.start(), m.end()) for m in re.finditer(r"\s+".join(re.escape(t) for t in toks), text[:hi], re.I) if m.start() >= lo]


def _all_spans_tok(needle: str, text: str, lo: int, hi: int) -> List[Tuple[int, int]]:
    """Every whole-token occurrence in text[lo:hi], exact case first."""
    toks = str(needle or "").split()
    if not toks:
        return []
    pat = r"(?<![A-Za-z0-9_])" + r"\s+".join(re.escape(t) for t in toks) + r"(?![A-Za-z0-9_])"
    ex = [(m.start(), m.end()) for m in re.compile(pat).finditer(text[:hi]) if m.start() >= lo]
    return ex or [(m.start(), m.end()) for m in re.compile(pat, re.I).finditer(text[:hi]) if m.start() >= lo]


def _line_with(surface: str, text: str) -> str:
    """The shortest document line holding the surface (reading A's evidence, verbatim by construction)."""
    if len(_norm(surface)) < 3:
        return ""
    hits = [l for l in text.splitlines() if _span(surface, l)]
    return min(hits, key=len).strip()[:400] if hits else ""


def _lines_span(text: str, sp: Tuple[int, int]) -> str:
    """The whole document lines covering a span (a surface wrapped over two lines stays verbatim, whitespace-normalised)."""
    a = text.rfind("\n", 0, sp[0]) + 1; b = text.find("\n", sp[1]); b = len(text) if b < 0 else b
    return _norm(text[a:b])[:500]


def _multiline_with(surface: str, text: str) -> str:
    if len(_norm(surface)) < 3:
        return ""
    sp = _span(surface, text)
    return _lines_span(text, sp) if sp else ""


_TOK = re.compile(r"[A-Za-z0-9]+")


def _wrapped_with(surface: str, text: str, rows: List[List[str]]) -> str:
    """A table cell the renderer wrapped (its words in order, only the same row's other cells between): the contiguous document text from
    its first to its last word, whole lines (reviewer cell-wrap rule, 27 Nov)."""
    sw = [w.lower() for w in _TOK.findall(surface)]
    if len(sw) < 2:
        return ""
    toks = [(m.group(0).lower(), m.start(), m.end()) for m in _TOK.finditer(text)]
    for row in rows:
        own = [i for i, c in enumerate(row) if _span(surface, str(c))]
        if not own:
            continue
        other = {w.lower() for j, c in enumerate(row) if j not in own for w in _TOK.findall(str(c))}
        for i0, (t0, s0, _e0) in enumerate(toks):
            if t0 != sw[0]:
                continue
            k, i, end = 1, i0 + 1, None
            while k < len(sw) and i < len(toks):
                if toks[i][0] == sw[k]:
                    k += 1; end = toks[i][2]
                elif toks[i][0] not in other:
                    break
                i += 1
            if k == len(sw) and end:
                return _lines_span(text, (s0, end))
    return ""


def _row_line(record: str, value: str, text: str) -> str:
    """A short value (a sequence number, a flag, a delimiter): the shortest line holding the record's name and the value as a token."""
    v = _norm(value)
    if not v or not record:
        return ""
    rx = re.compile(r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])")
    hits = [l for l in text.splitlines() if rx.search(l) and _span(record, l)]
    return min(hits, key=len).strip()[:400] if hits else ""


def _block_row(names: List[str], others: List[str], value: str, text: str) -> str:
    """Reviewer ruling 27 Nov: a table value whose row does not name the record may cite that whole row line IF the row sits inside the
    record's own table block - from the record's identity (heading or row) to the next record's identity of the same task or the end of
    the table. The value must occur in exactly one row of the block (as a whole token); never a row outside the block."""
    v = _norm(value)
    if not v or not names:
        return ""
    rx = re.compile(r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])")
    lines = text.splitlines()
    names_rx = [n for n in names if len(_norm(n)) >= 3]
    other_rx = [o for o in others if len(_norm(o)) >= 3 and o not in names_rx]
    hits = set()
    for i, l in enumerate(lines):
        if not any(_span(n, l) for n in names_rx):
            continue
        seen_table = False
        for j in range(i, min(len(lines), i + 200)):
            lj = lines[j]
            if j > i and any(_span(o, lj) for o in other_rx):
                break
            is_table = " | " in lj
            if seen_table and not is_table:
                break
            seen_table = seen_table or is_table
            if is_table and rx.search(lj):
                hits.add(lj.strip())
    return next(iter(hits))[:400] if len(hits) == 1 else ""


class Sources:
    """Reading B (pass 2 sidecar), reading A (plan_checked facts + writer_added), the plan sections and the writer blocks of one file."""

    def __init__(self, work: str, nnn: str):
        self.work, self.nnn = work, nnn
        self.text = open(os.path.join(work, "checks", nnn, "extract.txt")).read()
        self.B: Dict[tuple, Tuple[str, str]] = {}
        self.Bv: Dict[tuple, set] = {}                       # (task, section, field, value) -> B's evidence, for record-name mismatches
        import lib
        names = {tid: t["name"].strip() for tid, t in lib.catalog(_KPM.MODULE).tasks.items()}
        for p in glob.glob(os.path.join(work, "pass2", nnn, f"*__{_KPM.SUFFIX}_sidecar.csv")):
            for x in csv.DictReader(open(p)):
                if x.get("row_type") not in (None, "", "value"):
                    continue
                t = names.get(x.get("task_id"), x.get("task_id"))
                r = int(x.get("row_no") or 1) - 1
                k = (t, x.get("record_key"), x.get("section"), r, x.get("field"))
                self.B.setdefault(k, (x.get("evidence_quote") or "", x.get("location") or ""))
                self.Bv.setdefault((t, x.get("section"), x.get("field"), _norm(x.get("value")).lower()), set()).add(
                    (x.get("evidence_quote") or "", x.get("location") or ""))
                self.B.setdefault(k[:3] + (None, k[4]), (x.get("evidence_quote") or "", x.get("location") or ""))
        pc = os.path.join(work, "plans", f"{nnn}.plan_checked.json")
        plan = json.load(open(pc)) if os.path.exists(pc) else {"records": [], "facts": [], "sections": []}
        self.dayfirst = bool((plan.get("file") or {}).get("dayfirst", True))
        recs = {r["rid"]: r for r in plan.get("records") or []}
        self.A: Dict[tuple, Dict[str, Any]] = {}
        for f in plan.get("facts") or []:
            r = recs.get(f.get("rid"), {})
            self.A.setdefault((r.get("task"), r.get("key"), f.get("catalog_section"), int(f.get("row") or 0), f.get("field")), f)
        wa = os.path.join(work, "checks", nnn, "writer_added.json")
        for x in (json.load(open(wa)) if os.path.exists(wa) else []):
            self.A.setdefault((x.get("task"), x.get("record"), x.get("section"), int(x.get("row") or 0), x.get("field")), x)
        docs = glob.glob(os.path.join(work, "docs", f"{nnn}_*"))
        self.loc = LO.Locator(docs[0], self.text) if docs else None
        self.sections = {s["id"]: s for s in plan.get("sections") or []}
        self.plan_records = plan.get("records") or []
        self.own_ids: Dict[tuple, str] = {}                 # filled by add(): a record's own Name / Code values in the key
        self.task_records: Dict[str, List[str]] = {}
        self.record_vals: Dict[tuple, List[str]] = {}
        self.units: List[tuple] = []; self.rows: List[List[str]] = []
        bp = os.path.join(work, "written", nnn, "blocks.json")
        if os.path.exists(bp):
            import plancheck as PC
            blocks = json.load(open(bp))
            self.units = PC.units(blocks, plan); self.rows = PC.table_rows(blocks)

    def names_of(self, task, rk):
        """The record's names in the document: its key, the plan's identity variants, and its own Name / Code values in the key."""
        out = [rk] if rk else []
        for r in self.plan_records:
            if r.get("task") == task and r.get("key") == rk:
                out += [x for x in r.get("identity_variants") or [] if x]
        out += [v for (t, k, fld), v in self.own_ids.items() if t == task and k == rk]
        return [x for i, x in enumerate(out) if x and len(str(x)) >= 2 and x not in out[:i]]

    def b_lookup(self, task, names, fid, ri, f, value=""):
        for nm in names:
            hit = self.B.get((task, nm, fid, ri, f)) or self.B.get((task, nm, fid, None, f))
            if hit and hit[0]:
                return hit
        same = {q for q in self.Bv.get((task, fid, f, _norm(value).lower()), set()) if q[0]}
        return next(iter(same)) if len(same) == 1 else ("", "")      # B named the record differently: one unique quote for this value

    def unit_of(self, quote: str) -> str:
        probe = F.fold(_norm(quote)[:60])
        for _src, sid, _i, txt in self.units:
            if probe and probe in txt:
                return sid or ""
        return ""


def wrap_span(surface, text, rows, lo=0, hi=None):
    """Reviewer ruling 27 Nov (127 A005): the plan check's cell-wrap match as a SPAN. A table cell the PDF renderer wraps reads with the
    row's other cells between its words; when the surface sits in one cell of a writer table row and its words appear in order in the
    text with intervening words only from that row's OTHER cells, the span runs from the first word to the last."""
    W = re.compile(r"[a-z0-9]+")
    sw = W.findall(F.fold(surface))
    if len(sw) < 2:
        return None
    hi = len(text) if hi is None else hi
    toks = [(m.group(0).lower(), m.start(), m.end()) for m in re.finditer(r"[A-Za-z0-9]+", text[lo:hi])]
    for row in rows:
        own = [i for i, c in enumerate(row) if F.present(surface, F.fold(c))]
        if not own:
            continue
        other = {w for j, c in enumerate(row) if j not in own for w in W.findall(F.fold(c))}
        for st in (i for i, t in enumerate(toks) if t[0] == sw[0]):
            k, i, gap = 1, st + 1, False
            while k < len(sw) and i < len(toks):
                if toks[i][0] == sw[k]:
                    k += 1
                elif toks[i][0] in other:
                    gap = True
                else:
                    break
                i += 1
            if k == len(sw):                  # 27 Nov (126): words in order; between them only the row's other cells or non-word filler ('[ ] ____')
                return (lo + toks[st][1], lo + toks[i - 1][2])
    return None


def narrow_row_span(span, text, val, alts=(), dayfirst=True):
    """Reviewer ruling 27 Nov (file 123): a span covering a whole table row ('a | b | c') is narrowed to the VALUE's own cell - an exact
    cell match first, then a token-bounded occurrence of the value inside the row. None when the value is not a cell of the row."""
    a, b = span
    seg = text[a:b]
    if " | " not in seg:
        return span
    v = _norm(val).lower()
    cells, pos = [], a
    for cell in seg.split(" | "):
        lead = len(cell) - len(cell.lstrip())
        cells.append((pos + lead, pos + len(cell.rstrip()), _norm(cell)))
        pos += len(cell) + 3
    alt = [_norm(x).lower() for x in alts if x and " | " not in x and _norm(x)]
    for test in (lambda c: c.lower() == v and v,                                    # the value's own cell
                 lambda c: c.lower() in alt,                                         # a reading's surface for it (e.g. 'Permanent')
                 lambda c: c and F.normalises_to(c, val, dayfirst)):                 # the written form of a normalised value (dates)
        for c0, c1, c in cells:
            if test(c):
                return (c0, c1)
    for nd in [val] + list(alts):
        inside = _span_tok(nd, text, a, b) if nd and " | " not in nd else None
        if inside:
            return inside
    return None


def cite(row: Dict[str, str], S: Sources) -> Dict[str, str]:
    t, rk, fid, f = row.get("task"), row.get("record_key"), row.get("file_id"), row.get("field")
    try:
        ri = int(row.get("row") or 0)
    except ValueError:
        ri = 0
    names = S.names_of(t, rk)
    b = S.b_lookup(t, names, fid, ri, f, row.get("value") or "")
    a = S.A.get((t, rk, fid, ri, f)) or {}
    surf = row.get("surface") or a.get("surface") or ""
    val = row.get("value") or ""
    # reviewer audit 27 Nov (103): a quote must be ABOUT this value - the readings' own evidence first (B, the value's quote, the writer-added
    # quote, the plan's exact basis), then a document line only when it names the record or the surface is a distinctive sentence
    joined = [b[0]] + [q for q in str(row.get("quote") or "").split(" || ")] + [a.get("quote") or ""] + list(a.get("basis") or [])
    # a reader's quote that joins two lines (' ; ', ' || ', ' ... ', ' / '): its PART that holds the value comes first (verbatim by itself)
    parts = [p.strip() for q in joined for p in re.split(r" ; | \|\| | \.\.\. | / ", q or "") if p.strip()]
    holds = [p for p in parts if (_span_tok(val, p) if val else None) or (surf and _span(surf, p))]
    cands = holds + joined
    if len(_norm(surf)) >= 25:
        cands += [_line_with(surf, S.text), _multiline_with(surf, S.text)]
    for nm in names:
        cands += [_row_line(nm, surf, S.text), _row_line(nm, val, S.text)]
    cands += [_wrapped_with(surf, S.text, S.rows)] if len(surf.split()) >= 3 else []
    cands += [_block_row(names, S.task_records.get(t, []), val, S.text)]
    out = {c: "" for c in COLS}
    b_parts = {_norm(p) for p in re.split(r" ; | \|\| | \.\.\. | / ", b[0] or "")} | {_norm(b[0])}
    for q in cands:
        q = _norm(q)
        if len(q) >= 3 and _span(q, S.text):
            out["evidence_quote"] = q; break
    from_b = out["evidence_quote"] in b_parts                   # B's location label only describes B's own quote (audit 121)
    if not out["evidence_quote"]:
        out["citation_flag"] = "no verbatim quote in document.txt"
        return out
    sp = _span(out["evidence_quote"], S.text)
    # the span is the VALUE's wording: the value itself when it stands in the quote, else the surface (reviewer check 27 Nov)
    rs = row.get("reading_surface") or a.get("surface") or surf     # the reading's own wording, kept across re-runs
    out["reading_surface"] = rs
    order = (rs, val) if rs and _norm(rs).lower() != _norm(val).lower() else (val, rs)   # the phrase that proves the value first
    if (row.get("value_kind") or a.get("form") or "") == "implied":
        order = (val,)                                   # an implied value has only a literal span or none; its basis is recorded apart
    # v5 (reviewer 27 Nov, 119 City 'Naas'): never place a value inside the record's own NAME when another mention exists; an address
    # part must sit outside the name (else the span stays empty and is flagged)
    # a record named by its own address ('Straitsbridge House, 62 Pandan Loop, ...') is not a NAME run: its parts are the address
    others = [v for v in S.record_vals.get((t, rk), []) if _norm(v).lower() != _norm(val).lower() and len(_norm(v)) > len(_norm(val))]
    avoid = [nm for nm in names if "," not in nm and _norm(nm).lower() != _norm(val).lower()] + others   # the generic guard
    name_runs = [m for nm in avoid if _norm(nm) and fld_is_not_identity(f) for m in _all_spans(nm, S.text, sp[0], sp[1])]
    inside = lambda x: any(a <= x[0] and x[1] <= b for a, b in name_runs)
    inner = None
    for needle in order:
        if not (needle and len(_norm(needle)) >= 1):
            continue
        occ = _all_spans_tok(needle, S.text, sp[0], sp[1])
        free = [o for o in occ if not inside(o)]
        if is_address_part(f, fid):                      # an address part sits in the comma-separated address run (reviewer rule)
            comma = lambda o: "," in S.text[max(0, o[0] - 2):o[0]] or "," in S.text[o[1]:o[1] + 2]
            free = sorted(free, key=lambda o: not comma(o))
        if free:
            inner = free[0]; break
        if occ and not is_address_part(f, fid):
            inner = occ[0]; break
    if inner is None and S.loc is not None and getattr(S.loc, "ext", "") == "pdf" and S.rows:
        ws = wrap_span(val, S.text, S.rows)                  # a PDF table cell wrapped across lines (ruling 27 Nov, 127 A005)
        if ws:
            inner = ws
            out["citation_flag"] = "pdf table cell wrapped across lines: span covers the cell's words with the row's other cells between"
    if inner is None and (row.get("value_kind") or a.get("form") or "") == "composed":
        # a composed value ('Human Resource Specialist - Ovra River'): every part's span inside the quote (reviewer 27 Nov)
        parts = [p for p in re.split(r"\s+[-–]\s+|,\s+|\s*/\s*", val) if _norm(p)]
        ps = [_span_tok(p, S.text, sp[0], sp[1]) for p in parts]
        if parts and all(ps):
            out["part_spans"] = ";".join(f"{a_}:{b_}" for a_, b_ in ps)
    implied = (row.get("value_kind") or a.get("form") or "") == "implied"
    seen_any = any(_all_spans_tok(nd, S.text, sp[0], sp[1]) for nd in order if nd)
    if inner is None and implied:
        # the value is implied (a state, province or legal suffix as basis): record the BASIS span (reviewer 27 Nov, file 107)
        basis = a.get("surface") or ""
        bs = _span(basis, S.text, sp[0], sp[1]) if basis else None
        if bs:
            out["basis_start"], out["basis_end"] = str(bs[0]), str(bs[1])
            out["citation_flag"] = f"implied from {S.text[bs[0]:bs[1]]!r}: no literal span"
        else:
            out["citation_flag"] = "implied value: no literal span"
    elif inner is None and is_address_part(f, fid):
        out["citation_flag"] = ("address value only inside a name in the quote: no span" if seen_any
                                else "value not literally in the quote: no span")
    if inner and " | " in S.text[inner[0]:inner[1]] and " | " not in val:
        nr = narrow_row_span(inner, S.text, val, [x for x in order if x and x != val], S.dayfirst)
        if nr:
            inner = nr                                       # the value's own cell; the row stays in evidence_quote
    for _once in [0]:
        if inner:
            out["char_start"], out["char_end"] = str(inner[0]), str(inner[1])
            out["surface"] = S.text[inner[0]:inner[1]]              # surface := document_text[char_start:char_end]
            break
    if S.loc is not None:                                       # page / slide / sheet + cell / email_no (user request, 27 Nov)
        st = int(out["char_start"]) if out["char_start"] else sp[0]
        out.update(S.loc.at(st, S.text[int(out["char_start"]):int(out["char_end"])] if out["char_start"] else (surf or val), val))
    sid = S.unit_of(out["evidence_quote"]) or str(a.get("section") or "")
    out["unit_id"] = sid
    sec = S.sections.get(sid) or {}
    out["location"] = (b[1] if from_b else "") or " - ".join(x for x in (sec.get("source"), sec.get("title")) if x)
    return out


def add(sidecar_path: str, S: Sources) -> Dict[str, Any]:
    rows = list(csv.DictReader(open(sidecar_path)))
    if not rows:
        return {"rows": 0}
    cols = list(rows[0].keys()) + [c for c in COLS if c not in rows[0]]
    for r in rows:
        if r.get("field") in ("Code", "Name", "Short Code", "Set Code", "Checklist Code") and r.get("value"):
            S.own_ids[(r["task"], r["record_key"], r["field"])] = r["value"]
    for r in rows:                                           # every value of a record (the span guard avoids its other values)
        if r.get("value"):
            S.record_vals.setdefault((r["task"], r["record_key"]), []).append(r["value"])
    for r in rows:                                           # every record identity of a task (to bound a record's table block)
        S.task_records.setdefault(r["task"], [])
        for nm in [r["record_key"]] + [v for (t, k, _f), v in S.own_ids.items() if t == r["task"] and k == r["record_key"]]:
            if nm not in S.task_records[r["task"]]:
                S.task_records[r["task"]].append(nm)
    for r in rows:
        r.update(cite(r, S))
    with open(sidecar_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
    fr = fill_rate(rows)
    if S.loc is not None and getattr(S.loc, "render_info", None):          # docx page render (27 Nov): LibreOffice version etc. -> datacard
        fr["docx_render"] = S.loc.render_info
    return fr


def fill_rate(rows: List[Dict[str, str]]) -> Dict[str, Any]:
    """Quote / span / location fill over the non-composed, non-link-copy values."""
    target = [r for r in rows if (r.get("value_kind") or r.get("plan_form") or "") != "composed" and str(r.get("key_copy") or "").lower() not in ("y", "yes", "true", "1")]
    have = sum(1 for r in target if r.get("evidence_quote"))
    return {"rows": len(rows), "target_rows": len(target), "with_quote": have, "fill_rate": round(have / len(target), 4) if target else None,
            "with_span": sum(1 for r in target if r.get("char_start")),
            **{f"with_{c}": sum(1 for r in target if r.get(c)) for c in LO.COLS}}
