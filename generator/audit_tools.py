"""C10 batch audit tooling (blind): precision packets and coverage units, and the coverage comparison.

precision_packet(nnn, n=40): a stratified sample (by label and task, link copies excluded) of the final key's values, WITHOUT labels or plan
  columns, for a blind auditor (sandbox role 'audit'): id, task, record, section, row, field, value.
coverage_units(nnn, k=3): k units (sections of the file, by their heading text) chosen with a fixed seed; the coverage reader (role
  'coverage', never sees the key) writes every catalog value each unit states.
compare_coverage(nnn): key values located in each unit (by their quote / surface text) vs the reader's values -> per unit: found by reader,
  in key, reader values missing from the key ('missed' candidates for a ruling), coverage = key∩reader / reader.
"""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import collections
import csv
import glob
import json
import os
import random
import re
from typing import Any, Dict, List

import forms as F

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK


def _stem(nnn):
    return glob.glob(os.path.join(ROOT, "ground_truth", f"{nnn}_*__{_KP.SUFFIX}_sidecar.csv"))[0][:-len("_sidecar.csv")]


def precision_packet(nnn: str, n: int = 40, seed: str = "20261125") -> List[Dict[str, Any]]:
    rows = [r for r in csv.DictReader(open(_stem(nnn) + "_sidecar.csv")) if r.get("key_copy") != "Y"]
    rnd = random.Random(f"{seed}:{nnn}")
    strata: Dict[tuple, list] = {}
    for r in rows:
        strata.setdefault((r["label"], r["task"]), []).append(r)
    keys = sorted(strata)
    for k in keys:
        rnd.shuffle(strata[k])
    out, i = [], 0
    while len(out) < min(n, len(rows)):
        k = keys[i % len(keys)]
        if strata[k]:
            out.append(strata[k].pop())
        i += 1
        if i > 100000:
            break
    pkt = [{"id": f"A{j:03d}", "task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": r["row"], "field": r["field"],
            "value": r["value"]} for j, r in enumerate(out)]
    priv = {p["id"]: {"label": r["label"]} for p, r in zip(pkt, out)}
    os.makedirs(os.path.join(ROOT, "audit", "pilot"), exist_ok=True)
    json.dump(pkt, open(os.path.join(ROOT, "audit", "pilot", f"{nnn}_precision_packet.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(priv, open(os.path.join(ROOT, "audit", "pilot", f"{nnn}_precision_private.json"), "w"), indent=1)
    return pkt


def coverage_units(nnn: str, k: int = 3, seed: str = "20261125") -> List[Dict[str, str]]:
    plan = json.load(open(os.path.join(ROOT, "plans", f"{nnn}.plan.json")))
    # units are drawn from sections the plan puts at least one fact in (a background-only slide measures nothing: 012, 25 Nov)
    with_facts = {f.get("section") or f.get("sid") for f in plan.get("facts") or []}
    secs = [s for s in plan["sections"] if s.get("title") and (s["id"] in with_facts or not with_facts)]
    rnd = random.Random(f"{seed}:units:{nnn}")
    pick = sorted(rnd.sample(secs, min(k, len(secs))), key=lambda s: plan["sections"].index(s))
    units = [{"unit": s["id"], "title": s["title"]} for s in pick]
    json.dump(units, open(os.path.join(ROOT, "audit", "pilot", f"{nnn}_coverage_units.json"), "w"), indent=1)
    return units


def unit_text(nnn: str, title: str, next_titles: List[str]) -> str:
    text = open(os.path.join(ROOT, "checks", nnn, "extract.txt")).read()
    tf = text
    i = tf.lower().find(title.lower()[:40])
    if i < 0:
        return ""
    j = min([x for x in (tf.lower().find(t.lower()[:40], i + 1) for t in next_titles) if x > 0] or [len(tf)])
    return tf[i:j]


def compare_coverage(nnn: str, reader: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    plan = json.load(open(os.path.join(ROOT, "plans", f"{nnn}.plan.json")))
    titles = [s.get("title", "") for s in plan["sections"]]
    side = list(csv.DictReader(open(_stem(nnn) + "_sidecar.csv")))
    out = {}
    for u in json.load(open(os.path.join(ROOT, "audit", "pilot", f"{nnn}_coverage_units.json"))):
        later = titles[titles.index(u["title"]) + 1:] if u["title"] in titles else []
        ut = F.fold(unit_text(nnn, u["title"], later))
        key_vals = {(r["task"], r["field"], F.fold(r["value"])) for r in side if r.get("key_copy") != "Y" and ut and
                    (F.present(r.get("surface") or r["value"], ut) or (r.get("quote") and F.fold(r["quote"])[:60] in ut))}
        rv = {(x["task"], x["field"], F.fold(str(x["value"]))) for x in reader.get(u["unit"]) or reader.get(u["title"]) or []}
        # coverage asks whether the key holds what the reader found - anywhere in the file's key (a value's evidence can sit in another
        # unit: a code legend, a README rule), not only among the key values attributed to this unit
        all_key = {(r["task"], r["field"], F.fold(r["value"])) for r in side if r.get("key_copy") != "Y"}
        both = rv & all_key
        out[u["unit"]] = {"title": u["title"], "reader_values": len(rv), "key_values_in_unit": len(key_vals), "both": len(both),
                          "coverage": round(len(both) / max(1, len(rv)), 4), "reader_not_in_key": sorted(rv - all_key)[:50]}
    return out


def classify_gaps(nnn: str, res: Dict[str, Any]) -> Dict[str, Any]:
    """Each reader value missing from the key, mechanically: 'held_other_form' when the key holds a value for the same task and field
    whose record matches and which is the same fact in another form (a code for a name), else 'candidate' for a human / agent ruling."""
    allside = list(csv.DictReader(open(_stem(nnn) + "_sidecar.csv")))
    links = {(r["task"], r["field"]) for r in allside if r.get("key_copy") == "Y"}
    side = [r for r in allside if r.get("key_copy") != "Y"]
    by_tf = {}
    for r in side:
        by_tf.setdefault((r["task"], r["field"]), set()).add(F.fold(r["value"]))
    stem = _stem(nnn)
    neg_tf, neg_surf = set(), collections.defaultdict(str)
    if os.path.exists(stem + "_negatives.csv"):
        for r in csv.DictReader(open(stem + "_negatives.csv")):
            if r.get("kind") in ("superseded", "rejected", "example", "tbd", "open", "not_allowed"):
                neg_tf.add((r["task"], r["field"])); neg_surf[(r["task"], r["field"])] += " " + F.fold(r.get("wrong_value_or_surface") or "")
    masked = set()
    if os.path.exists(stem + "_masked.csv"):
        for r in csv.DictReader(open(stem + "_masked.csv")):
            masked |= {(r["task"], r["field"], F.fold(r.get("plan_value") or "")), (r["task"], r["field"], F.fold(r.get("pass2_value") or ""))}
    any_val = {F.fold(r["value"]) for r in side}
    out = {}
    for u, r in res.items():
        cls = []
        for (t, f, v) in r["reader_not_in_key"]:
            held = by_tf.get((t, f), set())
            # 'held_other_task': the reader filed the fact under a twin task (Manage Action Reasons) while the key holds the same value
            # under the task the file's structure decides (Manage Actions / Action Reasons) - the fact is in the key (record rule, 25 Nov)
            if not held and f in ("Name", "Reason", "Action Reason") and v in any_val:
                cls.append({"task": t, "field": f, "value": v, "class": "held_other_task", "key_values_same_field": []})
                continue
            # 'masked': the value is a masked cell; 'trap_field': the field has a superseded/rejected/example trap and the key holds
            # another (final) value - the reader recorded the unit's earlier statement (reported, excluded from the adjusted coverage)
            klass = ("masked" if (t, f, v) in masked else "reader_wrong_slot_link" if (t, f) in links else
                     "trap_field" if (t, f) in neg_tf and (held or (v and v in neg_surf[(t, f)])) else "held_other_form" if held else "candidate")
            cls.append({"task": t, "field": f, "value": v, "class": klass, "key_values_same_field": sorted(held)[:6]})
        out[u] = cls
    return out


def adjusted_coverage(res: Dict[str, Any], gaps: Dict[str, Any]) -> Dict[str, Any]:
    """Coverage per unit and pooled: (in key + held in another form) / (reader values - masked - trap_field - link-slot mistakes)."""
    out, num, den, rnum, rden = {}, 0, 0, 0, 0
    for u, r in res.items():
        c = collections.Counter(g["class"] for g in gaps[u])
        d = r["reader_values"] - c["masked"] - c["trap_field"] - c["reader_wrong_slot_link"]
        n = r["both"] + c["held_other_form"] + c["held_other_task"]
        # a unit stating no catalog value (reader found none) has no coverage to measure: n/a, never 0
        out[u] = {"coverage_raw": r["coverage"] if r["reader_values"] else None, "coverage_adj": round(n / d, 4) if d > 0 else None,
                  "classes": dict(c)}
        num += n; den += d; rnum += r["both"]; rden += r["reader_values"]
    out["_pooled"] = {"num": num, "den": den, "coverage_adj": round(num / max(1, den), 4), "coverage_raw": round(rnum / max(1, rden), 4)}
    return out
