"""C5 plan check: is every planned fact (and its basis) in the rendered file, and how far is it really from its record?

Inputs: plan JSON, the writer's block JSON (every block, sheet, slide or message carries the plan section id "sid"), and the text extracted
from the rendered file. Outputs per fact: present, basis_present, measured distance, measured surface form (literal / normalised / other);
facts the writer dropped are removed from the plan (and logged), never kept as labels."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

import forms as F

Unit = Tuple[str, str, int, str]          # (source, sid, unit index, folded text)


def units(blocks_doc: Dict[str, Any], plan: Dict[str, Any]) -> List[Unit]:
    """Flatten the writer's output into the smallest units a fact can share with its record: a table row, a list item, a kv pair,
    a sentence."""
    src_of = {s["id"]: s.get("source", s["id"]) for s in plan.get("sections") or []}
    out: List[Unit] = []

    def add(sid, text):
        out.append((src_of.get(sid, sid), sid, len(out), F.fold(text)))

    def walk(bs, sid):
        for b in bs or []:
            s = b.get("sid", sid)
            k = b.get("t")
            if k in ("para", "quote", "heading"):
                for sent in re.split(r"(?<=[.;!?])\s+(?=[A-Z0-9\"(])", str(b.get("text") or "")):
                    add(s, sent)
            elif k == "list":
                for it in b.get("items") or []:
                    add(s, str(it))
            elif k == "table":
                if b.get("caption"):
                    add(s, b["caption"])
                hd = b.get("headers") or []
                for r in b.get("rows") or []:
                    add(s, " | ".join(f"{h}={c}" if h else str(c) for h, c in zip(hd + [""] * len(r), r)))
            elif k == "kv":
                for a, v in b.get("pairs") or []:
                    add(s, f"{a}: {v}")
            elif k == "email":
                add(b.get("sid", s), " ".join(str(b.get(x) or "") for x in ("from", "to", "subject", "date")))
                walk(b.get("blocks"), b.get("sid", s))
    walk(blocks_doc.get("blocks"), None)
    for sh in blocks_doc.get("sheets") or []:
        walk(sh.get("blocks"), sh.get("sid"))
    for sl in blocks_doc.get("slides") or []:
        if sl.get("title"):
            add(sl.get("sid"), sl["title"])
        walk(sl.get("blocks"), sl.get("sid"))
        if sl.get("notes"):                                   # speaker notes are their own plan section when the writer says so
            for sent in re.split(r"(?<=[.;!?])\s+(?=[A-Z0-9\"(])", str(sl["notes"])):
                add(sl.get("notes_sid") or sl.get("sid"), sent)
    for m in blocks_doc.get("messages") or []:
        add(m.get("sid"), " ".join(str(m.get(x) or "") for x in ("from", "to", "subject", "date")))
        walk(m.get("blocks"), m.get("sid"))
    t = blocks_doc.get("table")
    if t:
        hd = t.get("headers") or []
        for r in t.get("rows") or []:
            add(t.get("sid"), " | ".join(f"{h}={c}" for h, c in zip(hd, r)))
    return out


def table_rows(blocks_doc: Dict[str, Any]) -> List[List[str]]:
    """Every table row of the writer's output, as its list of cell texts (sheets, slides, messages and nested e-mails included)."""
    out: List[List[str]] = []

    def walk(bs):
        for b in bs or []:
            if b.get("t") == "table":
                out.extend([[str(c) for c in r] for r in b.get("rows") or []])
            walk(b.get("blocks"))
    walk(blocks_doc.get("blocks"))
    for k in ("sheets", "slides", "messages"):
        for x in blocks_doc.get(k) or []:
            walk(x.get("blocks"))
    t = blocks_doc.get("table")
    if t:
        out.extend([[str(c) for c in r] for r in t.get("rows") or []])
    return out


_W = re.compile(r"[a-z0-9]+")


def wrap_present(surface: str, text: str, rows: List[List[str]]) -> bool:
    """Reviewer ruling 27 Nov (files 106/107/114): a table cell the renderer WRAPS reads in the extracted text with the row's other cells
    between its words ('upload proof of right to work | new starter (worker) | 3 days | in hong kong'). The surface matches when it sits
    in one cell of a table row and its words appear in order in the text, with intervening words only from that row's OTHER cells."""
    sw = _W.findall(F.fold(surface))
    if len(sw) < 2:
        return False
    toks = _W.findall(F.fold(text))
    for row in rows:
        own = [i for i, c in enumerate(row) if F.present(surface, F.fold(c))]
        if not own:
            continue
        other = {w for j, c in enumerate(row) if j not in own for w in _W.findall(F.fold(c))}
        for start in (i for i, t in enumerate(toks) if t == sw[0]):
            k, i, gap = 1, start + 1, False
            while k < len(sw) and i < len(toks):
                if toks[i] == sw[k]:
                    k += 1
                elif toks[i] in other:
                    gap = True
                else:
                    break
                i += 1
            if k == len(sw):                  # 27 Nov (126): words in order; between them only the row's other cells or non-word filler ('[ ] ____')
                return True
    return False


def _hits(surface: str, us: List[Unit]) -> List[Unit]:
    return [u for u in us if F.present(surface, u[3])]


def measure(fact: Dict[str, Any], anchors: List[str], us: List[Unit]) -> str:
    """Closest distance between a unit stating the value and a unit naming its record."""
    vals = _hits(fact["surface"], us)
    if not vals:
        return "absent"
    if fact.get("form") == "code_defined" and fact.get("code"):
        code_units = _hits(fact["code"], us)
        rec_code = [u for u in code_units if any(F.present(a, u[3]) for a in anchors)]
        defs = [u for u in vals if F.present(fact["code"], u[3])]
        if rec_code and defs and not {u[2] for u in rec_code} & {u[2] for u in defs}:
            return "lookup"
    anc = [u for u in us if any(F.present(a, u[3]) for a in anchors)]
    if not anc:
        return "no_anchor"
    rank = {"row": 0, "section": 1, "other_section": 2, "other_source": 3}
    best = "other_source"
    for v in vals:
        for a in anc:
            d = "row" if v[2] == a[2] else "section" if v[1] == a[1] else "other_section" if v[0] == a[0] else "other_source"
            if rank[d] < rank[best]:
                best = d
    return best


def surface_form(fact: Dict[str, Any], dayfirst: bool) -> str:
    if F.fold(fact["surface"]) == F.fold(fact["value"]):
        return "literal"
    if F.normalises_to(fact["surface"], fact["value"], dayfirst):
        return "normalised"
    return "other"                                           # option synonym, code, implied, group ... (judged against pass 2's kind)


def running_lines_removed(text: str, min_repeats: int = 3) -> str:
    """27 Nov (138): a sentence that crosses a PDF page break reads in the extracted text with the page's running footer and the next
    page's header between its halves. A line repeated at least min_repeats times (running header / footer) is dropped for this test."""
    from collections import Counter
    lines = text.splitlines()
    rep = {ln for ln, k in Counter(x.strip() for x in lines if x.strip()).items() if k >= min_repeats}
    return "\n".join(x for x in lines if x.strip() not in rep)


def check(plan: Dict[str, Any], blocks_doc: Dict[str, Any], text: str, dayfirst: bool = True) -> Dict[str, Any]:
    tf = F.fold(text)
    tf_body = F.fold(running_lines_removed(text))
    us = units(blocks_doc, plan)
    rows = table_rows(blocks_doc)
    joined = [F.fold(" | ".join(str(c) for c in r)) for r in rows]
    cell_here = lambda c: F.present(c, tf) or wrap_present(c, text, rows)      # 27 Nov (138): a cell of a joined row may itself be wrapped
    here = lambda s: F.present(s, tf) or F.present(s, tf_body) or wrap_present(s, text, rows) or (
        " | " in s and any(F.fold(s) in j for j in joined) and all(cell_here(c.strip()) for c in s.split(" | ") if c.strip()))
    recs = {r["rid"]: r for r in plan.get("records") or []}
    kept, dropped = [], []
    for f in plan.get("facts") or []:
        r = recs.get(f["rid"], {})
        anchors = [x for x in [r.get("key")] + list(r.get("identity_variants") or []) if x]
        res = dict(fid=f["fid"], planned_form=f.get("form"), planned_distance=f.get("distance"))
        res["present"] = F.present(f["surface"], tf)
        if not res["present"] and " | " in f["surface"]:     # 27 Nov (147): a cell-joined surface; the PDF text joins the cells with spaces
            res["present"] = F.present(" ".join(x.strip() for x in f["surface"].split(" | ")), tf) or here(f["surface"])
            if res["present"]:
                res["cell_joined"] = True
        if not res["present"] and wrap_present(f["surface"], text, rows):
            res["present"] = True; res["wrapped_cell"] = True
        if f.get("form") == "code_defined" and f.get("code"):
            # the definition: the code and its meaning on one unit (a register row, a legend line); the planner's basis text is a description
            defined = any(F.present(f["code"], u[3]) and F.present(f["surface"], u[3]) for u in us)
            if not defined and not re.search(r"[A-Za-z0-9]", f["code"]):     # a symbol code ('*'): folding drops it, so match the raw line (27 Nov, 126)
                defined = any(f["code"] in ln and F.present(f["surface"], F.fold(ln)) for ln in text.splitlines())
            res["basis_missing"] = [] if defined else [f"definition line with {f['code']!r} and {f['surface']!r}"]
        else:
            res["basis_missing"] = [b for b in f.get("basis") or [] if not here(b)]
        res["measured_distance"] = measure(f, anchors, us) if res["present"] else "absent"
        res["surface_form"] = surface_form(f, dayfirst)
        (kept if res["present"] and not res["basis_missing"] else dropped).append(res)
    negs = [dict(nid=n["nid"], kind=n.get("kind"), present=F.present(n["surface"], tf)) for n in plan.get("negatives") or []]
    absent_facts = [a for a in plan.get("catalog_absent") or [] if a.get("text")]
    absent_chars = sum(len(a["text"]) for a in absent_facts if F.present(a["text"][:60], tf))
    return {"facts_kept": kept, "facts_dropped": dropped, "negatives": negs,
            "summary": {"facts": len(kept) + len(dropped), "kept": len(kept), "dropped": len(dropped),
                        "negatives_present": sum(n["present"] for n in negs), "negatives": len(negs),
                        "distance_match": sum(1 for k in kept if k["measured_distance"] == k["planned_distance"]),
                        "chars": len(text), "catalog_absent_chars": absent_chars}}


def apply(plan: Dict[str, Any], result: Dict[str, Any]) -> Dict[str, Any]:
    """The plan after the check: dropped facts removed (they are logged in the result), measured values attached."""
    keep = {k["fid"]: k for k in result["facts_kept"]}
    out = dict(plan)
    out["facts"] = [dict(f, measured_distance=keep[f["fid"]]["measured_distance"], surface_form=keep[f["fid"]]["surface_form"])
                    for f in plan.get("facts") or [] if f["fid"] in keep]
    # reviewer item 4: a fact the check could not find is NOT deleted - it goes to blind review as a plan-only value
    out["facts_writer_dropped"] = [f for f in plan.get("facts") or [] if f["fid"] not in keep]
    out["dropped_by_writer"] = [d["fid"] for d in result["facts_dropped"]]
    return out
