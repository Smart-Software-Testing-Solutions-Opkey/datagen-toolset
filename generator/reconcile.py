"""C7-C9: reconcile the checked plan with the independent pass-2 key, review, emit the final key. v2 (reviewer methodology audit, 24 Nov:
items 3, 4, 5 and the row-alignment fix).

Classes per value before review:
  confirmed     plan and pass 2 agree                                   -> label, no review
  plan_only     plan only (pass 2 missed it, or the writer dropped it)  -> BLIND review (item 3/4: never auto-supplied, never deleted)
  pass2_only    pass 2 only                                             -> BLIND review
  conflict      both, different values                                  -> BLIND review; verdict A / B / mask only (item 4: never drop)
Records left unmatched on BOTH sides of a task go to a paired record review first (item 5); a "same" verdict forces the pair.
After review: confirmed / reviewed_kept / masked / dropped (dropped = the text does not support it). The gate reads the CONFIRMED share;
every share is reported separately. A masked field excludes every row that touches it (design §7b.4)."""
from __future__ import annotations

import collections
import csv
import json
import random as _random
import re
from typing import Any, Dict, List, Optional, Tuple

import forms as F
import kitpaths as _KPM  # noqa: E402  (module, 27 Nov)


def vkey(v: Any) -> str:
    """Comparison key (case and space folded, dates to ISO, numbers without separators)."""
    s = F.fold(v)
    d = F.date(s)
    if d:
        return d
    if re.fullmatch(r"-?[\d.,]+", s) and any(c.isdigit() for c in s):
        n = F.number(s)
        if n is not None:
            return n
    return s


Cell = Tuple[str, int, str]                    # (catalog file id, row index, field)


def _align_multi_parent_links(gt, row_index) -> None:
    """A plan cannot state link fields (the validator rejects them). When a record's key source section (the root of a link chain) has
    several rows with different values (two payment methods in one record), lib cannot copy the key to the child rows unambiguously. The
    plan's row numbers carry the pairing: child row n belongs to root row n. Copy the root's value by that number; anything unpaired is
    left for finalize() to raise."""
    def root(tdef, fid, col, depth=0):
        x = tdef["files"].get(fid, {}).get("fields", {}).get(col) or {}
        if x.get("mappingColumnDetails") and depth < 6:
            m = x["mappingColumnDetails"][0]
            return root(tdef, m["fileID"], m["columnName"], depth + 1)
        return fid, col

    for (tid, rid), rec in gt.records.items():
        tdef = gt.cat.tasks[tid]
        for fid, rows in rec.files.items():
            for i, row in enumerate(rows):
                n = row_index.get((rid, fid, i))
                for sf, x in tdef["files"][fid]["fields"].items():
                    if sf in row or not x.get("mappingColumnDetails"):
                        continue
                    m = x["mappingColumnDetails"][0]
                    rf, rc = root(tdef, m["fileID"], m["columnName"])
                    prow = rec.files.get(rf) or []
                    vals = {pr[rc].value for pr in prow if rc in pr}
                    if len(vals) <= 1:
                        continue
                    for j, pr in enumerate(prow):
                        if row_index.get((rid, rf, j)) == n and rc in pr:
                            cp = pr[rc].copy(); cp.key_copy = True; row[sf] = cp
                            break


def plan_records(plan: Dict[str, Any], sec_to_fid) -> Dict[str, Dict[str, Any]]:
    """Plan cells per record, finalised through lib (so link copies, convention C1, exist exactly as pass 2's finalize() makes them).
    Facts the writer dropped (plan check) stay in, flagged, and go to review like any plan-only value."""
    import lib
    recs = {r["rid"]: r for r in plan.get("records") or []}
    gt = lib.GT("plan.txt", _KPM.MODULE, "plan", "plan", "reconcile")
    by_id = {t["name"].strip(): tid for tid, t in gt.cat.tasks.items()}
    grouped = collections.OrderedDict()
    facts = collections.defaultdict(dict)
    dropped = set(plan.get("dropped_by_writer") or [])
    for f in list(plan.get("facts") or []) + list(plan.get("facts_writer_dropped") or []):
        r = recs[f["rid"]]
        fid = sec_to_fid(r["task"], f["catalog_section"])
        grouped.setdefault((f["rid"], fid, int(f.get("row", 0))), {})[f["field"]] = lib.V(str(f["value"]))
        facts[f["rid"]][(fid, int(f.get("row", 0)), f["field"])] = dict(f, writer_dropped=f["fid"] in dropped)
    row_index = {}
    for (rid, fid, row), fields in sorted(grouped.items(), key=lambda x: (x[0][0], x[0][1], x[0][2])):
        rec = gt.rec(by_id[recs[rid]["task"]], rid)
        rec.row(fid, fields, loc="plan")
        row_index[(rid, fid, len(rec.files[fid]) - 1)] = row
    _align_multi_parent_links(gt, row_index)
    gt.finalize()
    out = {}
    for (tid, rid), rec in gt.records.items():
        r = recs[rid]
        e = out.setdefault(rid, {"task": r["task"], "key": r["key"], "variants": [r["key"]] + list(r.get("identity_variants") or []),
                                 "cells": {}, "facts": facts[rid], "links": set()})
        for fid, rows in rec.files.items():
            for i, row in enumerate(rows):
                pr = row_index.get((rid, fid, i), i)
                for sf, v in row.items():
                    e["cells"][(fid, pr, sf)] = str(v.value)
                    if v.key_copy:
                        e["links"].add((fid, pr, sf))
    return out


def pass2_records(key: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = []
    for c in key["categories"]:
        for t in c.get("tasks") or []:
            for r in t["records"]:
                cells = {}
                for fid, rows in (r.get("files") or {}).items():
                    for i, row in enumerate(rows):
                        for f, v in row.items():
                            if str(v).strip():
                                cells[(fid, i, f)] = str(v)
                out.append({"task": t["TaskName"].strip(), "task_id": t["TaskID"], "key": r["record_key"], "cells": cells})
    return out


def _align_rows(pc: Dict[Cell, str], qc: Dict[Cell, str]) -> Dict[Cell, Cell]:
    """Pass-2 rows onto plan rows of the same section by value overlap (at least one equal value). A pass-2 row with no overlap keeps
    a fresh index: it is never merged into an unrelated plan row (the old version mixed two rows' cells)."""
    m: Dict[Cell, Cell] = {}
    for s in {c[0] for c in pc} | {c[0] for c in qc}:
        prow, qrow = collections.defaultdict(dict), collections.defaultdict(dict)
        for (fid, i, f), v in pc.items():
            if fid == s: prow[i][f] = vkey(v)
        for (fid, i, f), v in qc.items():
            if fid == s: qrow[i][f] = vkey(v)
        if len(prow) == 1 and len(qrow) == 1:                    # single-row section: the one row is the one row
            assign = {next(iter(qrow)): next(iter(prow))}
        else:
            pairs = sorted(((sum(1 for f in pr if qr.get(f) == pr[f]), pi, qi) for pi, pr in prow.items() for qi, qr in qrow.items()),
                           reverse=True)
            used_p, assign = set(), {}
            for sc, pi, qi in pairs:
                if sc and pi not in used_p and qi not in assign:
                    assign[qi] = pi; used_p.add(pi)
        for qi in qrow:
            assign.setdefault(qi, 10_000 + qi)
        for (fid, i, f) in qc:
            if fid == s:
                m[(fid, i, f)] = (fid, assign[i], f)
    return m


def match_records(P, Q, forced: Optional[Dict[str, str]] = None) -> Dict[int, Optional[str]]:
    """pass-2 record index -> plan rid or None. Forced pairs (paired review) first, then identity (key / variant), then >= 50% overlap."""
    out: Dict[int, Optional[str]] = {}
    taken = set()
    for qi, q in enumerate(Q):
        rid = (forced or {}).get(q["key"])
        if rid and rid in P and rid not in taken:
            out[qi] = rid; taken.add(rid)
    cand = []
    for qi, q in enumerate(Q):
        if qi in out:
            continue
        for rid, p in P.items():
            if p["task"] != q["task"] or rid in taken:
                continue
            ident = vkey(q["key"]) in {vkey(x) for x in p["variants"]}
            pv = collections.Counter(vkey(v) for v in p["cells"].values())
            qv = collections.Counter(vkey(v) for v in q["cells"].values())
            ov = sum((pv & qv).values()) / max(1, min(sum(pv.values()), sum(qv.values())))
            if ident or ov >= 0.5:
                cand.append((1 if ident else 0, ov, qi, rid))
    for ident, ov, qi, rid in sorted(cand, reverse=True):
        if qi not in out and rid not in taken:
            out[qi] = rid; taken.add(rid)
    for qi in range(len(Q)):
        out.setdefault(qi, None)
    return out


def pair_queue(plan, key, sec_to_fid) -> List[Dict[str, Any]]:
    """Item 5: per task, every unmatched plan record x every unmatched pass-2 record -> 'same object?' (blind: shown as two records)."""
    P = plan_records(plan, sec_to_fid)
    Q = pass2_records(key)
    mq = match_records(P, Q)
    free_p = {rid for rid in P} - {r for r in mq.values() if r}
    out = []
    for qi, q in enumerate(Q):
        if mq[qi] is not None:
            continue
        for rid in sorted(free_p):
            p = P[rid]
            if p["task"] != q["task"]:
                continue
            out.append({"id": f"P{len(out):04d}", "task": q["task"], "record_1": {"name": q["key"], "values": sorted(set(q["cells"].values()))[:12]},
                        "record_2": {"names": p["variants"], "values": sorted(set(p["cells"].values()))[:12]}, "_p2_key": q["key"], "_rid": rid})
    return out


def forced_pairs(pairs: List[Dict[str, Any]], verdicts: Dict[str, Dict[str, Any]]) -> Dict[str, str]:
    return {p["_p2_key"]: p["_rid"] for p in pairs if (verdicts.get(p["id"]) or {}).get("verdict") == "same"}


def reconcile(plan: Dict[str, Any], key: Dict[str, Any], sec_to_fid, forced: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    P = plan_records(plan, sec_to_fid)
    Q = pass2_records(key)
    mq = match_records(P, Q, forced)
    items = []
    seen_plan = set()
    for qi, q in enumerate(Q):
        rid = mq[qi]
        if rid is None:
            for c, v in q["cells"].items():
                items.append({"cls": "pass2_only", "task": q["task"], "rid": None, "p2_key": q["key"], "cell": list(c), "p2": v, "plan": None})
            continue
        p = P[rid]
        amap = _align_rows(p["cells"], q["cells"])
        for qc, v in q["cells"].items():
            pc = amap[qc]
            if pc in p["cells"]:
                seen_plan.add((rid, pc))
                same = vkey(p["cells"][pc]) == vkey(v)
                items.append({"cls": "confirmed" if same else "conflict", "task": p["task"], "rid": rid, "p2_key": q["key"], "cell": list(pc),
                              "p2": v, "plan": p["cells"][pc], "link": pc in p["links"]})
            else:
                items.append({"cls": "pass2_only", "task": p["task"], "rid": rid, "p2_key": q["key"], "cell": list(pc), "p2": v, "plan": None})
    for rid, p in P.items():
        for pc, v in p["cells"].items():
            if (rid, pc) not in seen_plan:
                wd = (p["facts"].get(pc) or {}).get("writer_dropped", False)
                items.append({"cls": "plan_only", "task": p["task"], "rid": rid, "p2_key": None, "cell": list(pc), "p2": None, "plan": v,
                              "writer_dropped": wd, "link": pc in p["links"]})
    for i, it in enumerate(items):
        it["id"] = f"I{i:05d}"
    c = collections.Counter(it["cls"] for it in items)
    return {"items": items, "counts": dict(c), "confirmed_share_raw": round(c["confirmed"] / max(1, sum(c.values())), 4),
            "queue": [it for it in items if it["cls"] != "confirmed"]}


def is_reference_field(task: str, fid: str, field: str) -> bool:
    """A dynamic dropdown: the field names another object (a location, a legal employer, a set ...)."""
    import planner as PL
    C = PL.cat()
    tid = C.by_name.get(task)
    x = (C.c.tasks[tid]["files"].get(fid, {}).get("fields", {}).get(field) or {}) if tid else {}
    return bool(x.get("is_dropdown")) and str(x.get("isDynamicDropdown")).lower() == "true" or bool(x.get("isDynamicDropdown") is True)


def convention_verdicts(rec: Dict[str, Any], text: str) -> Dict[str, Dict[str, Any]]:
    """Reviewer ruling 24 Nov (reference fields): in the KEY a reference field holds the referenced object's NAME when the file defines
    the code. A conflict where one side is the name and the other the code, and the file has a line holding both (the definition), is
    settled mechanically for the name - never left to a reviewer's coin flip."""
    lines = [F.fold(l) for l in text.split("\n")]
    out = {}
    for it in rec["items"]:
        if it["cls"] != "conflict" or not is_reference_field(it["task"], it["cell"][0], it["cell"][2]):
            continue
        name, code = it["plan"], it["p2"]
        for a, b in ((name, code), (code, name)):
            if any(F.present(a, l) and F.present(b, l) for l in lines) and len(F.fold(b)) < len(F.fold(a)):
                out[it["id"]] = {"verdict": "plan" if a == it["plan"] else "pass2", "quote": "definition line holding both name and code",
                                 "reason": "convention: reference field = the referenced object's name (reviewer ruling 24 Nov)"}
                break
    return out


def alias_verdicts(rec: Dict[str, Any], lexicon: List[Dict[str, Any]], text: str = "") -> Dict[str, Dict[str, Any]]:
    """27 Nov (reviewer, variation layer): a conflict where one side is the canonical OPTION value and the other its reviewed lexicon alias
    is settled for the canonical value (the key always holds it), logged as alias_equiv. Only verdict == keep entries, and only when the
    entry's level matches the field: an option alias settles an option field of its own task (and field, when the entry names one).
    Anything else goes to blind review as usual."""
    out = {}
    ents = [e for e in lexicon if str(e.get("verdict", "keep")).lower() == "keep" and e.get("level") == "option"]
    for it in rec["items"]:
        if it["cls"] != "conflict":
            continue
        task, fid, field = it["task"], it["cell"][0], it["cell"][2]
        for e in ents:
            if str(e.get("task", "")).strip() != str(task).strip():
                continue
            if e.get("field") and str(e["field"]).strip() != str(field).strip():
                continue
            if e.get("section") and str(e["section"]).strip() not in ("", str(fid).strip()):
                continue
            canon, alias = vkey(e.get("canonical")), vkey(e.get("alias"))
            for side, other in (("plan", "p2"), ("p2", "plan")):
                if vkey(it[side]) == canon and vkey(it[other]) == alias:
                    out[it["id"]] = {"verdict": "plan" if side == "plan" else "pass2", "quote": "",
                                     "reason": f"alias_equiv: {e.get('alias')!r} is lexicon {e.get('id')} for {e.get('canonical')!r} (key holds the canonical value)"}
                    break
            if it["id"] in out:
                break
    return out


ALLOWED = {"plan_only": {"keep", "drop", "mask"}, "pass2_only": {"keep", "drop", "mask"}, "conflict": {"plan", "pass2", "mask"}}


def apply_verdicts(rec: Dict[str, Any], verdicts: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """verdicts (after import_verdicts): item id -> {"verdict": keep|drop|mask (single) or plan|pass2|mask (conflict), "quote"}."""
    final, masked, dropped, missing = [], [], [], []
    for it in rec["items"]:
        if it["cls"] == "confirmed":
            final.append(dict(it, value=it["p2"], label="confirmed")); continue
        v = verdicts.get(it["id"])
        if v is None:
            missing.append(it["id"]); continue
        k = v["verdict"]
        if k not in ALLOWED[it["cls"]]:
            raise ValueError(f"{it['id']}: verdict {k!r} not allowed for {it['cls']} (allowed {sorted(ALLOWED[it['cls']])})")
        if k == "mask":
            masked.append(it)
        elif k == "drop":
            dropped.append(it)
        else:
            val = it["plan"] if (it["cls"] == "plan_only" or k == "plan") else it["p2"]
            lab = "convention" if "convention:" in (v.get("reason") or "") else "reviewed_kept"
            final.append(dict(it, value=val, label=lab, origin=it["cls"], quote=v.get("quote")))
    if missing:
        raise ValueError(f"{len(missing)} queued items have no verdict: {missing[:5]}")
    total = len(rec["items"])
    kept = len(final)
    shares = {"confirmed": sum(x["label"] == "confirmed" for x in final), "reviewed_kept": sum(x["label"] == "reviewed_kept" for x in final),
              "convention": sum(x["label"] == "convention" for x in final), "masked": len(masked), "dropped": len(dropped)}
    shares = {k: v for k, v in shares.items() if v or k in ("confirmed", "reviewed_kept", "masked", "dropped")}
    return {"final": final, "masked": masked, "dropped": dropped, "counts": shares, "masked_n": len(masked), "dropped_n": len(dropped),
            "confirmed_share_raw": rec["confirmed_share_raw"],
            # the gate (item 3): confirmed share of the values that end as labels or masks; every share reported separately
            # reviewer ruling 25 Nov: convention-settled conflicts (same fact, same record/field/object, form differs under a ruled
            # convention, applied mechanically) count as agreement; both numbers are always reported
            "confirmed_share": round((shares["confirmed"] + shares.get("convention", 0)) / max(1, kept + len(masked)), 4),
            "confirmed_share_strict": round(shares["confirmed"] / max(1, kept + len(masked)), 4),
            "reviewed_kept_share": round(shares["reviewed_kept"] / max(1, kept + len(masked)), 4),
            "convention_share": round(shares.get("convention", 0) / max(1, kept + len(masked)), 4),
            "masked_share": round(len(masked) / max(1, kept + len(masked)), 4),
            "dropped_share_of_items": round(len(dropped) / max(1, total), 4)}


def export_queue(rec: Dict[str, Any], plan: Dict[str, Any], seed: str, skip=()) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, str]]]:
    """The value review queue in blind form: one or two candidates, order random; the reviewer never learns which reading is the plan."""
    rnd = _random.Random("queue:" + seed)
    recs = {r["rid"]: r for r in plan.get("records") or []}
    out, priv = [], {}
    for it in rec["queue"]:
        if it["id"] in skip:
            continue
        key = recs[it["rid"]]["key"] if it["rid"] else it["p2_key"]
        names = ([key] + list(recs[it["rid"]].get("identity_variants") or [])) if it["rid"] else [key]
        if it["cls"] == "conflict":
            order = ["plan", "pass2"]
            rnd.shuffle(order)
            cands = [it["plan"] if o == "plan" else it["p2"] for o in order]
            priv[it["id"]] = {"A": order[0], "B": order[1], "cls": "conflict"}
        else:
            cands = [it["plan"] if it["cls"] == "plan_only" else it["p2"]]
            priv[it["id"]] = {"A": "single", "cls": it["cls"]}
        out.append({"id": it["id"], "task": it["task"], "record": key, "record_names": names, "section": it["cell"][0], "row": it["cell"][1],
                    "field": it["cell"][2], "candidates": cands})
    rnd.shuffle(out)
    return out, priv


def import_verdicts(blind: Dict[str, Dict[str, Any]], priv: Dict[str, Dict[str, str]]) -> Dict[str, Dict[str, Any]]:
    """Reviewer verdicts (keep / drop / mask for one candidate; A / B / mask for two) -> apply_verdicts form."""
    out = {}
    for i, v in blind.items():
        k = v["verdict"]
        p = priv[i]
        if p["cls"] == "conflict":
            if k in ("A", "B"):
                k = p[k]
            elif k != "mask":
                raise ValueError(f"{i}: a two-candidate item takes A, B or mask, not {k!r}")
        elif k not in ("keep", "drop", "mask"):
            raise ValueError(f"{i}: a one-candidate item takes keep, drop or mask, not {k!r}")
        out[i] = dict(v, verdict=k)
    return out


def emit(final: Dict[str, Any], plan: Dict[str, Any], catalog_tasks: Dict[str, Any], out_stem: str, document: str, sec_to_fid) -> None:
    """Format A json + sidecar (label, plan form, surface, basis, code, quote, identity variants, key_copy) + masked CSV."""
    by_rec: Dict[Tuple[str, str], Dict[str, Any]] = collections.OrderedDict()
    recs = {r["rid"]: r for r in plan.get("records") or []}
    for it in final["final"]:
        key = recs[it["rid"]]["key"] if it["rid"] else it["p2_key"]
        e = by_rec.setdefault((it["task"], key), {"files": collections.defaultdict(dict)})
        fid, row, field = it["cell"]
        e["files"][(fid, row)][field] = it["value"]
    cats: Dict[str, Any] = collections.OrderedDict()
    name_to = {t["name"].strip(): (tid, t) for tid, t in catalog_tasks.items()}
    for (task, key), e in by_rec.items():
        tid, t = name_to[task]
        c = cats.setdefault(t["cat_id"], {"CategoryID": t["cat_id"], "CategoryName": t["cat_name"], "tasks": collections.OrderedDict()})
        tt = c["tasks"].setdefault(tid, {"TaskID": tid, "TaskName": task, "records": []})
        files = collections.OrderedDict()
        for (fid, row) in sorted(e["files"], key=lambda x: (x[0], x[1])):
            files.setdefault(fid, []).append(e["files"][(fid, row)])
        tt["records"].append({"record_key": key, "files": files})
    doc = {"module": _KPM.MODULE, "document": document, "categories": [dict(c, tasks=list(c["tasks"].values())) for c in cats.values()]}
    json.dump(doc, open(out_stem + ".json", "w"), indent=1, ensure_ascii=False)
    P = plan_records(plan, sec_to_fid)
    # row numbers in the sidecar / masked file are the row's position in the key json (placeholder indices of unmatched pass-2 rows
    # - 10000+ - are renumbered), so the row builder's (record, section, row) lookups line up
    ordm = collections.defaultdict(set)
    for it in final["final"] + final["masked"]:
        key = recs[it["rid"]]["key"] if it["rid"] else it["p2_key"]
        ordm[(it["task"], key, it["cell"][0])].add(it["cell"][1])
    ordm = {k: {v: i for i, v in enumerate(sorted(vs))} for k, vs in ordm.items()}

    def cellpos(it):
        key = recs[it["rid"]]["key"] if it["rid"] else it["p2_key"]
        return [it["cell"][0], ordm[(it["task"], key, it["cell"][0])][it["cell"][1]], it["cell"][2]]
    with open(out_stem + "_sidecar.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["task", "record_key", "file_id", "row", "field", "value", "label", "origin", "plan_form", "surface_form", "planned_distance",
                    "measured_distance", "quote", "surface", "basis", "code", "identity_variants", "key_copy", "writer_dropped", "ref_field", "writer_added"])
        for it in final["final"]:
            key = recs[it["rid"]]["key"] if it["rid"] else it["p2_key"]
            pf = (P.get(it["rid"], {}).get("facts") or {}).get(tuple(it["cell"]), {}) if it["rid"] else {}
            variants = list(recs[it["rid"]].get("identity_variants") or []) if it["rid"] else []
            w.writerow([it["task"], key, *cellpos(it), it["value"], it["label"], it.get("origin", ""), pf.get("form", ""), pf.get("surface_form", ""),
                        pf.get("distance", ""), pf.get("measured_distance", ""), it.get("quote") or "", pf.get("surface") or it.get("quote") or it["value"],
                        " || ".join(pf.get("basis") or []), pf.get("code", ""), " || ".join(variants), "Y" if it.get("link") else "",
                        "Y" if it.get("writer_dropped") else "", "Y" if is_reference_field(it["task"], it["cell"][0], it["cell"][2]) else "",
                        "Y" if pf.get("writer_added") else ""])
    with open(out_stem + "_masked.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value"])
        for it in final["masked"]:
            key = recs[it["rid"]]["key"] if it["rid"] else it["p2_key"]
            w.writerow([it["task"], key, *cellpos(it), it["plan"] or "", it["p2"] or ""])
