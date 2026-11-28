"""Catalog views names_only / mix (user decision 26 Nov; reviewer-approved design): reconcile two UNEQUAL blind catalog readings.

  reading A  (step pass2a)  the pass-2 reader + the writer's intent plan as a reading aid + the intent map (P_intent_map.md)
  reading B  (step pass2)   the pass-2 reader, unchanged: text + catalog only, never the plan. B is the authority on catalog validity and
                            option choice (reviewer addition 2).
There is no catalog-shaped plan to reconcile B against, so reading A's key BECOMES the plan side: synth_plan() writes
plans/NNN.plan_checked.json in the checked-plan schema (records + facts from A's key, link copies left to lib's finalize exactly as for
a real plan; negatives = the intent plan's, mapped to catalog slots through A's intent map). Then the batch-1 code runs unchanged:
pairs -> pair review -> reconcile (cls "plan" = reading A, "pass2" = reading B) -> blind review -> emit -> negcheck -> sweep -> judge.

Added on top (this module):
- intent_map_problems(): the pass2a schema check - every intent fact and negative accounted for, every "cell" target present in A's key.
  A problem re-opens pass2a (3 attempts, then HALT): the recall guard that the plan-vs-key reconcile gave the full arm.
- conflict_notes(): a conflict where A's value is the intent plan's own value and B's differs goes to review with a note naming B's
  candidate as the catalog authority (reviewer addition 2).
- third_witness() (mix only): for the mix tasks the planner had full definitions for, its catalog facts are a third witness. A value both
  readings agree on but the plan states differently becomes a conflict (plan vs readings, blind A/B/mask); a planned catalog value that
  neither reading has becomes a plan_only item (blind keep/drop/mask) - today's recall guard for planned facts."""
from __future__ import annotations

import collections
import csv
import glob
import json
import os
from typing import Any, Dict, List, Tuple

import kitpaths as _KP
import reconcile as RC

ROOT = _KP.WORK
MAP_TO = {"cell", "no_field", "not_in_text", "not_a_target"}


def P(*a):
    return os.path.join(ROOT, *a)


def _key(nnn, folder):
    ks = glob.glob(P(folder, nnn, f"*__{_KP.SUFFIX}.json"))
    if len(ks) != 1:
        raise SystemExit(f"expected one key in {folder}/{nnn}/, found {ks}")
    return ks[0], json.load(open(ks[0]))


def _side(kp):
    p = kp[:-5] + "_sidecar.csv"
    return [r for r in csv.DictReader(open(p)) if r.get("row_type") in (None, "", "value")] if os.path.exists(p) else []


def task_names(key) -> Dict[str, str]:
    """27 Nov (Absence 406): an intent map may name a task by TaskName (the contract) or by its TaskID; both resolve to the TaskName."""
    out = {}
    for c in key["categories"]:
        for t in c.get("tasks") or []:
            out[t["TaskName"].strip()] = t["TaskName"].strip()
            out[str(t.get("TaskID", "")).strip()] = t["TaskName"].strip()
    out.pop("", None)
    return out


def key_cells(key) -> Dict[Tuple[str, str, str, int, str], str]:
    out = {}
    for c in key["categories"]:
        for t in c.get("tasks") or []:
            for r in t["records"]:
                for fid, rows in (r.get("files") or {}).items():
                    for i, row in enumerate(rows):
                        for f, v in row.items():
                            if str(v).strip():
                                out[(t["TaskName"].strip(), r["record_key"], fid, i, f)] = str(v)
    return out


# ------------------------------------------------------------------------------------------------ pass2a schema
def intent_map_problems(nnn: str) -> List[str]:
    probs = []
    mp = P("pass2a", nnn, "intent_map.json")
    if not os.path.exists(mp):
        return [f"missing pass2a/{nnn}/intent_map.json"]
    try:
        m = json.load(open(mp))
    except ValueError as e:
        return [f"intent_map.json: not JSON ({e})"]
    plan = json.load(open(P("plans", f"{nnn}.plan.json")))
    try:
        _, key = _key(nnn, "pass2a")
    except SystemExit as e:
        return [str(e)]
    cells = key_cells(key); tn = task_names(key)
    fm, nm = m.get("facts") or {}, m.get("negatives") or {}
    for f in plan.get("facts") or []:
        e = fm.get(f["fid"])
        if not isinstance(e, dict) or e.get("to") not in MAP_TO:
            probs.append(f"intent fact {f['fid']} not accounted for (to: one of {sorted(MAP_TO)})"); continue
        if e["to"] == "cell":
            t = str(e.get("task", "")).strip(); k = (tn.get(t, t), e.get("record"), e.get("section"), int(e.get("row") or 0), e.get("field"))
            if k not in cells:
                probs.append(f"intent fact {f['fid']}: mapped to {k}, which is not a value in reading A's key")
        elif not str(e.get("reason") or "").strip():
            probs.append(f"intent fact {f['fid']}: '{e['to']}' needs a reason")
    for n in plan.get("negatives") or []:
        e = nm.get(n["nid"])
        if not isinstance(e, dict) or e.get("to") not in ("slot", "none"):
            probs.append(f"intent negative {n['nid']} not accounted for (to: slot | none)")
    return probs


# ------------------------------------------------------------------------------------------------ A -> the plan side
def synth_plan(nnn: str) -> Dict[str, Any]:
    """plans/NNN.plan_checked.json from reading A (+ the intent plan's meta, negatives and identity variants)."""
    ic = json.load(open(P("plans", f"{nnn}.intent_checked.json")))
    m = json.load(open(P("pass2a", nnn, "intent_map.json")))
    kp, key = _key(nnn, "pass2a")
    side = {(r["task_id"], r["record_key"], r["section"], int(r["row_no"]) - 1, r["field"]): r for r in _side(kp)}
    names = {}
    for c in key["categories"]:
        for t in c.get("tasks") or []:
            names[t["TaskName"].strip()] = t["TaskID"]
    ifacts = {f["fid"]: f for f in (ic.get("facts") or []) + (ic.get("facts_writer_dropped") or [])}
    irecs = {r["rid"]: r for r in ic.get("records") or []}
    by_cell = {}
    variants = collections.defaultdict(set)
    irec_of = {}                                       # 27 Nov: the intent record behind each A record carries appearance + kind_hint
    for fid, e in (m.get("facts") or {}).items():
        if isinstance(e, dict) and e.get("to") == "cell" and fid in ifacts:
            t = str(e["task"]).strip(); k = (task_names(key).get(t, t), e["record"], e["section"], int(e.get("row") or 0), e["field"])
            by_cell[k] = ifacts[fid]
            ir = irecs.get(ifacts[fid]["rid"]) or {}
            variants[(k[0], k[1])] |= {x for x in [ir.get("key")] + list(ir.get("identity_variants") or []) if x}
            irec_of.setdefault((k[0], k[1]), ir)
    records, facts, rid_of = [], [], {}
    for (task, rk, fid, row, field), v in key_cells(key).items():
        s = side.get((names.get(task), rk, fid, row, field)) or {}
        if s.get("key_copy") == "Y":
            continue                                           # link copies: lib's finalize re-creates them, as for a real plan
        if (task, rk) not in rid_of:
            rid_of[(task, rk)] = f"A{len(rid_of):03d}"
            records.append({"rid": rid_of[(task, rk)], "task": task, "key": rk,
                            "identity_variants": sorted(x for x in variants[(task, rk)] if x != rk),
                            "appearance": (irec_of.get((task, rk)) or {}).get("appearance", ""),
                            "kind_hint": (irec_of.get((task, rk)) or {}).get("kind_hint", "")})
        it = by_cell.get((task, rk, fid, row, field)) or {}
        facts.append({"fid": f"AF{len(facts):04d}", "rid": rid_of[(task, rk)], "catalog_section": fid, "row": row, "field": field,
                      "value": v, "form": it.get("form", ""), "surface": s.get("evidence_quote") or v, "basis": [], "code": it.get("code", ""),
                      "section": it.get("section", ""), "distance": it.get("distance", ""), "measured_distance": it.get("measured_distance", ""),
                      "surface_form": it.get("surface_form", ""), "intent_fid": it.get("fid", ""), "intent_value": it.get("value", "")})
    negs = []
    for n in ic.get("negatives") or []:
        e = (m.get("negatives") or {}).get(n["nid"]) or {}
        slot = e.get("to") == "slot"
        tt = str(e.get("task")).strip()
        negs.append(dict(n, task=(task_names(key).get(tt, tt) if slot else n.get("task", "")), field=e.get("field", "") if slot else "",
                         section_slot=e.get("section", "") if slot else ""))
    out = {k: ic.get(k) for k in ("file_no", "seed", "client", "file", "sections", "catalog_absent", "lookalikes", "noise")}
    out.update(catalog_view=_KP.view(nnn), synth_from="reading_A", records=records, facts=facts, negatives=negs,
               facts_writer_dropped=[], dropped_by_writer=[],
               intent_map_counts=dict(collections.Counter(e.get("to") for e in (m.get("facts") or {}).values() if isinstance(e, dict))))
    json.dump(out, open(P("plans", f"{nnn}.plan_checked.json"), "w"), indent=1, ensure_ascii=False)
    return {"records": len(records), "facts": len(facts), "negatives_mapped": sum(1 for n in negs if n["field"]),
            "negatives": len(negs), "intent_map": out["intent_map_counts"]}


# ------------------------------------------------------------------------------------------------ review notes (addition 2)
def conflict_notes(rec: Dict[str, Any], synth: Dict[str, Any], queue: List[Dict[str, Any]], priv: Dict[str, Dict[str, str]]) -> int:
    """A conflict where reading A holds the intent plan's own value and B differs: the note names B's candidate (the catalog authority)."""
    pf = {(f["rid"], f["catalog_section"], int(f["row"]), f["field"]): f for f in synth.get("facts") or []}
    items = {it["id"]: it for it in rec["items"]}
    n = 0
    for q in queue:
        it = items.get(q["id"]); p = priv.get(q["id"]) or {}
        if not it or it["cls"] != "conflict" or p.get("cls") != "conflict" or it.get("witness") == "plan":
            continue
        f = pf.get((it["rid"], it["cell"][0], int(it["cell"][1]), it["cell"][2])) or {}
        if f.get("intent_fid") and RC.vkey(f.get("intent_value")) == RC.vkey(it["plan"]) and RC.vkey(it["p2"]) != RC.vkey(it["plan"]):
            letter = "A" if p.get("A") == "pass2" else "B"
            q["note"] = (f"Candidate {letter} is the independent catalog reading; the other candidate follows the writer's plan wording. On "
                         f"catalog validity and option choice candidate {letter} is the authority unless the file's text decides otherwise.")
            n += 1
    return n


# ------------------------------------------------------------------------------------------------ mix: the plan as third witness
def third_witness(rec: Dict[str, Any], synth: Dict[str, Any], intent_checked: Dict[str, Any], mix_tasks: List[str], sec_to_fid) -> Dict[str, int]:
    """Mutates rec (and synth's records when a planned record has no reading-A counterpart). Returns counts."""
    import intent_check as IC
    mix = {t.strip() for t in mix_tasks}
    cf = [f for f in (intent_checked.get("facts") or []) + (intent_checked.get("facts_writer_dropped") or []) if IC.is_catalog_fact(f)]
    rids = {f["rid"] for f in cf}
    real = dict(intent_checked, facts=[f for f in intent_checked.get("facts") or [] if IC.is_catalog_fact(f)],
                facts_writer_dropped=[f for f in intent_checked.get("facts_writer_dropped") or [] if IC.is_catalog_fact(f)],
                records=[r for r in intent_checked.get("records") or [] if r["rid"] in rids and r["task"].strip() in mix])
    if not real["facts"] and not real["facts_writer_dropped"]:
        return {"planned_catalog_facts": 0, "witness_conflicts": 0, "witness_plan_only": 0}
    Pm = RC.plan_records(real, sec_to_fid)
    # reading A's records with their reconciled values (the confirmed ones are what both readings agree on)
    A = collections.OrderedDict()
    srecs = {r["rid"]: r for r in synth["records"]}
    for it in rec["items"]:
        if it["rid"] is None:
            continue
        a = A.setdefault(it["rid"], {"task": it["task"], "key": srecs[it["rid"]]["key"], "cells": {}, "items": {}})
        a["cells"][tuple(it["cell"])] = it["plan"] if it["plan"] is not None else it["p2"]
        a["items"][tuple(it["cell"])] = it
    Q = [dict(a, rid=rid) for rid, a in A.items()]
    mq = RC.match_records(Pm, [{"task": q["task"], "key": q["key"], "cells": q["cells"]} for q in Q])
    by_p = {pr: Q[qi] for qi, pr in mq.items() if pr}
    nc = npo = 0
    nxt = len(rec["items"])
    for prid, p in Pm.items():
        q = by_p.get(prid)
        if q is None:                                          # neither reading has this planned record: a new record on the plan side
            rid = f"M{len(synth['records']):03d}"
            synth["records"].append({"rid": rid, "task": p["task"], "key": p["key"], "identity_variants": p["variants"][1:],
                                     "appearance": "", "kind_hint": "planned (mix)"})
            srecs[rid] = synth["records"][-1]
            for pc, v in p["cells"].items():
                if pc in p["links"]:
                    continue
                rec["items"].append({"id": f"I{nxt:05d}", "cls": "plan_only", "task": p["task"], "rid": rid, "p2_key": None, "cell": list(pc),
                                     "p2": None, "plan": v, "witness": "plan"}); nxt += 1; npo += 1
            continue
        amap = RC._align_rows(q["cells"], p["cells"])         # planned rows onto reading A's rows
        for pc, v in p["cells"].items():
            if pc in p["links"]:
                continue
            ac = amap.get(pc)
            it = q["items"].get(tuple(ac)) if ac else None
            if it is None:
                rec["items"].append({"id": f"I{nxt:05d}", "cls": "plan_only", "task": p["task"], "rid": q["rid"], "p2_key": None,
                                     "cell": list(ac or pc), "p2": None, "plan": v, "witness": "plan"}); nxt += 1; npo += 1
            elif it["cls"] == "confirmed" and RC.vkey(it["p2"]) != RC.vkey(v):
                it.update(cls="conflict", plan=v, witness="plan", readings_value=it["p2"]); nc += 1
    c = collections.Counter(it["cls"] for it in rec["items"])
    rec["counts"] = dict(c)
    rec["confirmed_share_raw"] = round(c["confirmed"] / max(1, sum(c.values())), 4)
    rec["queue"] = [it for it in rec["items"] if it["cls"] != "confirmed"]
    return {"planned_catalog_facts": len(real["facts"]) + len(real["facts_writer_dropped"]), "witness_conflicts": nc, "witness_plan_only": npo}
