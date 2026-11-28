"""Chunk-link step (reviewer ruling 27 Nov): after the RAG upload, every key value gets the chunk that holds its char span.
Offline, on a chunk dump (one JSONL per document: doc, order, text, page_number, sheet_name, cell_range, ...); chunk_id is None in the
service, so a chunk is keyed by (doc, order) + sha1 of its text.

  rag_chunk      "<doc>#<order>:<sha8>" of the chunk whose aligned span holds the value's char_start
  rag_page       its page_number (pdf / docx / pptx = slide)
  rag_sheet      its sheet_name (xlsx)
  rag_cell_range its cell_range (xlsx)

Alignment: the chunk text minus the service's title line is tokenised and anchored in document.txt by its first and last 6-token windows
(sliding inwards when a window is not found: the RAG text can drop characters)."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Tuple

COLS = ["rag_chunk", "rag_page", "rag_sheet", "rag_cell_range", "chunk_link_flag"]
_W = re.compile(r"[A-Za-z0-9]+")
K = 6


def _toks(s: str) -> List[Tuple[str, int, int]]:
    return [(m.group(0).lower(), m.start(), m.end()) for m in _W.finditer(s or "")]


def _body(text: str, doc_text: str) -> str:
    lines = (text or "").split("\n")
    if lines and " · " in lines[0] and lines[0].strip() not in doc_text:      # the service's title / breadcrumb line
        lines = lines[1:]
    return "\n".join(l[2:] if l.startswith("# ") else l for l in lines)


def _index(doc_toks) -> Dict[tuple, List[int]]:
    idx: Dict[tuple, List[int]] = {}
    for i in range(len(doc_toks) - K + 1):
        idx.setdefault(tuple(t[0] for t in doc_toks[i:i + K]), []).append(i)
    return idx


def align(chunks: List[Dict[str, Any]], doc_text: str) -> List[Dict[str, Any]]:
    dt = _toks(doc_text); idx = _index(dt)
    out = []
    for c in chunks:
        ct = [t[0] for t in _toks(_body(c.get("text") or "", doc_text))]
        start = end = None
        for a in range(0, max(1, len(ct) - K + 1)):
            hits = idx.get(tuple(ct[a:a + K]))
            if hits:
                start = dt[hits[0]][1]; s_i = hits[0]; a0 = a; break
        if start is not None:
            for b in range(len(ct) - K, -1, -1):
                hits = [h for h in idx.get(tuple(ct[b:b + K]), []) if h >= s_i]
                if hits:                                   # repeated rows: the occurrence nearest the chunk's own length (023 tables)
                    want = s_i + (b - a0)
                    h = min(hits, key=lambda x: abs(x - want))
                    end = dt[h + K - 1][2]; break
        sha = hashlib.sha1((c.get("text") or "").encode()).hexdigest()[:8]
        out.append(dict(c, span=(start, end) if start is not None and end is not None else None, key=f"{c.get('doc')}#{c.get('order')}:{sha}"))
    return out


def chunk_at(aligned: List[Dict[str, Any]], pos: int) -> Optional[Dict[str, Any]]:
    """The chunk whose span holds pos (the shortest one when neighbours overlap)."""
    hold = [c for c in aligned if c["span"] and c["span"][0] <= pos < c["span"][1]]
    return min(hold, key=lambda c: c["span"][1] - c["span"][0]) if hold else None


def _cell_rc(ref: str):
    m = re.match(r"^([A-Z]+)(\d+)$", ref or "")
    if not m:
        return None
    col = 0
    for ch in m.group(1):
        col = col * 26 + ord(ch) - 64
    return int(m.group(2)), col


def in_ranges(cell: str, ranges: str) -> bool:
    """xlsx: is A1-style `cell` inside one of the chunk's cell_range blocks ('A1:A1;A9:B16;...')?"""
    rc = _cell_rc(cell)
    if not rc or not ranges:
        return False
    for blk in ranges.split(";"):
        a, _, b = blk.partition(":")
        ra, rb = _cell_rc(a), _cell_rc(b or a)
        if ra and rb and ra[0] <= rc[0] <= rb[0] and ra[1] <= rc[1] <= rb[1]:
            return True
    return False


def chunk_for_cell(aligned, sheet: str, cell: str):
    hold = [c for c in aligned if (c.get("sheet_name") or "") == sheet and in_ranges(cell, c.get("cell_range") or "")]
    return hold[0] if hold else None


def link(sidecar_path: str, aligned: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = list(csv.DictReader(open(sidecar_path)))
    cols = list(rows[0].keys()) + [c for c in COLS if c not in rows[0]]
    n = got = 0; kinds, linked_by = {}, {}
    for r in rows:
        for c in COLS:
            r[c] = ""
        # where the value sits: its literal span, else an implied value's basis span, else a composed value's first part (reviewer 27 Nov)
        pos, how = None, ""
        if r.get("char_start"):
            pos, how = int(r["char_start"]), "literal"
        elif r.get("basis_start"):
            pos, how = int(r["basis_start"]), "basis"
        elif r.get("part_spans"):
            pos, how = int(r["part_spans"].split(";")[0].split(":")[0]), "parts"
        if pos is None:
            continue
        n += 1; kinds[how] = kinds.get(how, 0) + 1
        ch = chunk_for_cell(aligned, r.get("sheet") or "", r.get("cell") or "") if r.get("cell") else None   # xlsx: sheet + cell range
        ch = ch or chunk_at(aligned, pos)
        if not ch:
            r["chunk_link_flag"] = "no aligned chunk holds this span (left unlinked; see chunklink notes)"
        if ch:
            got += 1; linked_by[how] = linked_by.get(how, 0) + 1
            r["rag_chunk"] = ch["key"]
            r["rag_page"] = "" if ch.get("page_number") in (None, "") else str(ch["page_number"])
            r["rag_sheet"] = ch.get("sheet_name") or ""
            r["rag_cell_range"] = ch.get("cell_range") or ""
    with open(sidecar_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(rows)
    return {"rows_with_span": n, "linked": got, "chunks": len(aligned), "chunks_aligned": sum(1 for c in aligned if c["span"]),
            "by_kind": {k: f"{linked_by.get(k, 0)}/{v}" for k, v in kinds.items()}}


def load_dump(path: str) -> List[Dict[str, Any]]:
    return sorted((json.loads(l) for l in open(path) if l.strip()), key=lambda c: c.get("order") or 0)
