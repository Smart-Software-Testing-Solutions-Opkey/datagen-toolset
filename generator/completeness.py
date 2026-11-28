"""Reviewer ruling 25 Nov: plan-completeness pass. A separate agent (P_complete, blind to pass 2) lists catalog facts the file states that
the plan does not hold; they join the checked plan as writer_added facts (with surface and quote) BEFORE reconciliation, so agreement stays
two independent readings (plan + completeness vs pass 2)."""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import json
import os
import re
from typing import Any, Dict, List, Tuple

import forms as F
import plancheck as PC
import planner as PL

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK


def plan_facts(pc: Dict[str, Any]) -> Dict[str, Any]:
    recs = {r["rid"]: r for r in pc["records"]}
    return {"records": [{"task": r["task"], "record": r["key"], "names": [r["key"]] + list(r.get("identity_variants") or [])} for r in pc["records"]],
            "facts": [{"task": recs[f["rid"]]["task"], "record": recs[f["rid"]]["key"], "section": f["catalog_section"], "row": f.get("row", 0),
                       "field": f["field"], "value": f["value"]} for f in list(pc.get("facts") or []) + list(pc.get("facts_writer_dropped") or [])]}


def _ambiguous_link(plan, rec, f):
    """True when f's field is a link copy whose source column holds more than one planned value in this record."""
    tdef = [t for t in PL.cat().c.tasks.values() if t["name"].strip() == rec["task"].strip()]
    if not tdef:
        return False
    x = (tdef[0]["files"].get(f["catalog_section"]) or {}).get("fields", {}).get(f["field"]) or {}
    for m in x.get("mappingColumnDetails") or []:
        vals = {g["value"] for g in plan.get("facts", []) if g["rid"] == rec["rid"] and g["catalog_section"] == m["fileID"] and g["field"] == m["columnName"]}
        if len(vals) > 1:
            return True
    return False


def merge(pc: Dict[str, Any], added: List[Dict[str, Any]], blocks_doc: Dict[str, Any], text: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The checked plan with writer_added facts. Items failing catalog validity, naming a link field, absent from the text, or conflicting
    with a planned value are not merged (conflicts are logged: the reconciler sees the plan value against pass 2 as before)."""
    out = json.loads(json.dumps(pc))
    by_key = {(r["task"], F.fold(n)): r for r in out["records"] for n in [r["key"]] + list(r.get("identity_variants") or [])}
    planned = {(r["task"], r["key"], f["catalog_section"], int(f.get("row", 0)), f["field"]) for r in out["records"]
               for f in out.get("facts", []) + out.get("facts_writer_dropped", []) if f["rid"] == r["rid"]}
    tf = F.fold(text)
    cells = lambda x: re.sub(r"\s+", " ", re.sub(r"\s*\|\s*", " ", F.fold(x)))       # quotes match whatever the table cell separator
    tcell = cells(text)
    log = {"merged": 0, "skipped": [], "new_records": 0}
    n_rec = sum(1 for r in out["records"] if r["rid"].startswith("WR"))
    for i, a in enumerate(added):
        if a.get("conflict_with") not in (None, ""):
            log["skipped"].append((i, "conflict with a planned value (left to reconciliation)")); continue
        if cells(a.get("quote") or "") not in tcell or not F.present(a.get("surface") or a.get("value") or "", tf):
            log["skipped"].append((i, "quote or surface not in the text")); continue
        rec = by_key.get((a["task"], F.fold(a["record"])))
        if rec is None:
            for nm in a.get("record_names") or []:
                rec = by_key.get((a["task"], F.fold(nm)))
                if rec:
                    break
        if rec is None:
            n_rec += 1
            rec = {"rid": f"WR{n_rec:03d}", "task": a["task"], "key": a["record"], "identity_variants": [x for x in a.get("record_names") or [] if x != a["record"]],
                   "appearance": "writer_added", "writer_added": True}
            out["records"].append(rec)
            for nm in [rec["key"]] + rec["identity_variants"]:
                by_key[(a["task"], F.fold(nm))] = rec
            log["new_records"] += 1
        k = (rec["task"], rec["key"], a["section"], int(a.get("row") or 0), a["field"])
        if k in planned:
            log["skipped"].append((i, "slot already planned")); continue
        f = {"fid": f"WA{i:04d}", "rid": rec["rid"], "catalog_section": a["section"], "row": int(a.get("row") or 0), "field": a["field"],
             "value": str(a["value"]), "form": a.get("form") or "literal", "surface": a.get("surface") or str(a["value"]),
             "basis": list(a.get("basis") or []), "code": a.get("code"), "quote": a.get("quote"), "section": None, "distance": "row",
             "writer_added": True}
        if f["form"] not in F.FORMS:
            f["form"] = "literal"
        probe = {"seed": "x", "client": {}, "file": out.get("file", {}), "sections": [{"id": None}], "records": [rec], "facts": [f], "negatives": []}
        errs = [e for e in PL.validate(probe) if "unknown plan section" not in e and "banned" not in e and "held-out industry" not in e
                and "seed" not in e and "literal surface" not in e]
        if errs and _ambiguous_link(out, rec, f):          # a link copy the library cannot infer (its source holds several values): the row's
            errs = [e for e in errs if "is a link field" not in e]   # stated choice is a fact of its own (022 ladder Step Rate Values, 25 Nov)
        if errs:
            log["skipped"].append((i, "; ".join(errs)[:200])); continue
        anchors = [rec["key"]] + list(rec.get("identity_variants") or [])
        f["measured_distance"] = PC.measure(f, anchors, PC.units(blocks_doc, out))
        f["surface_form"] = PC.surface_form(f, out.get("file", {}).get("dayfirst", True))
        out.setdefault("facts", []).append(f)
        planned.add(k)
        log["merged"] += 1
    return out, log
