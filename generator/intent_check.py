"""Catalog view names_only / mix (user decision 26 Nov, reviewer-approved design): the structural + identity check of an INTENT plan.

Self-contained on purpose: it runs inside the planner's sandbox, which holds no catalog (names_only) or only the mix tasks' slice (mix).
Inputs it needs beside the plan: task_names.json (catalog TaskName list), places.json (real place words, from the catalog's Country
options), config/banned_hashed.json (salted hashes). The kit's validate step runs the same function plus the catalog checks of a mix
plan's catalog facts and the field-name screen (intent.py), which need the catalog and therefore never run in the sandbox.

An intent plan is today's plan schema with each fact described in plain words instead of a catalog slot:
  records:   {rid, task (a catalog task NAME), key, identity_variants, appearance, kind_hint}
  facts:     {fid, rid, what (plain words: what the value is), value, form, surface, basis, code, applies_to, section, distance}
  negatives: {nid, kind, rid, task, what, surface, section, note}
A mix plan may also hold catalog facts ({..., catalog_section, row, field, value}) for records of its mix tasks only.
Usage (sandbox):  .venv/bin/python intent_check.py ../plans/NNN.plan.json [names_only|mix]"""
from __future__ import annotations

import collections
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forms as F  # noqa: E402
import kitpaths as _KPM  # noqa: E402  (module, 27 Nov)

CATALOG_KEYS = ("catalog_section", "field")
GENERIC_CODES = set("""USD EUR GBP INR SGD MYR AED ZAR KES UGX TZS AUD NZD CAD CHF JPY CNY HKD PHP BWP NAD MUR TTD BBD
HR HCM ID VAT PAYE NI NIC CEO CFO COO CHRO HQ LLC LTD PLC BV NV SA AG GMBH PTY INC CO FTE TBD TBC NA ISO IT UAT SIT SIT2 RAID GL AP AR
PO CR DOB SSN PAN TIN EIN NHS EU UK US USA UAE GCC SG MY IN ZA KE IE CA AU NZ BE NL DE FR ES PT IT PL CZ AM PM EST GMT UTC BST CET IST SST
SOP KPI SLA OKR CSV PDF XLSX PPTX DOCX HRIS ERP SAP OD LD ER EE WFH Q1 Q2 Q3 Q4 FY YTD MD VP SVP EVP GM LDG LRU PSU BU LE HCM""".split())


def _tokens(s: str) -> List[str]:
    return re.findall(r"[A-Z][a-z]{3,}(?:-[A-Z][a-z]+)?", s or "")


def is_catalog_fact(f: Dict[str, Any]) -> bool:
    return any(k in f for k in CATALOG_KEYS)


def identity_errors(plan: Dict[str, Any], places: set) -> List[str]:
    """The batch-1 validator's identity screen (planner.validate), without the catalog: banned names / coined codes / industry / seed."""
    import banned_hash as BH
    errs: List[str] = []
    client = plan.get("client") or {}
    invented = [client.get("name", "")] + list(client.get("organisations") or []) + list(client.get("people") or [])
    for s in invented:
        for t in _tokens(s):
            if BH.name_hit(t) and t.lower() not in places and not BH.is_common(t):
                errs.append(f"banned name {t!r} in {s!r}")
        if s and BH.name_hit(s):
            errs.append(f"banned name {s!r}")
    codes = []
    for r in plan.get("records") or []:
        for x in [r.get("key", "")] + list(r.get("identity_variants") or []):
            codes += re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", x or "")
    for f in plan.get("facts") or []:
        codes += re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", f.get("code") or "")
    for code in sorted(set(codes)):
        hit = [p for p in [code] + code.split("_") if BH.code_hit(p) and p not in GENERIC_CODES and p not in BH.generic_codes() and len(p) >= 3]
        if hit:
            errs.append(f"coined code {code!r} reuses an evaluation-document code {hit}")
    for w in BH.industry_hits(client.get("industry") or ""):
        errs.append(f"held-out industry {client.get('industry')!r} ~ (hashed word {w!r})")
    if str(plan.get("seed", "")).split(":")[0] in BH.load()["seeds_used"]:
        errs.append("seed already used")
    def strings(x):
        if isinstance(x, dict):
            for v in x.values():
                yield from strings(v)
        elif isinstance(x, list):
            for v in x:
                yield from strings(v)
        elif isinstance(x, str):
            yield x
    errs += [f"earlier-corpus name {w!r} in the plan text: rename or reword" for w in BH.earlier_in_text("\n".join(strings(plan)))]
    return errs


# Reviewer ruling 27 Nov (spread): names_only plans spread thin (1-2.5 facts per record against 3.9-19 in the full arm; the held-out set
# averages ~12.9 values per record). For names_only plans and the plain-words tasks of mix plans: no identity-only record, a mean of
# >= 4.0 stated facts per record, and no more tasks than the full arm's most in the size class.
MIN_FACTS_PER_RECORD = 4.0
TASK_CAP = {"lt10k": 11, "10k_30k": 13, "30k_60k": 14, "gt60k": 20}
FACT_FLOOR = {"lt10k": 32, "10k_30k": 52, "30k_60k": 123, "gt60k": 130}    # the full arm's minimum per size class (stage 1)
DENSITY_FACTOR = {"low": 0.6, "medium": 0.8, "high": 1.0}                    # reviewer ruling 27 Nov: low-density genres are not forced
SIZE_KEY = {"under 10k characters": "lt10k", "10k-30k characters": "10k_30k", "30k-60k characters": "30k_60k", "60k-90k characters": "gt60k"}


def spread_errors(plan: Dict[str, Any], view: str, mix_tasks: Optional[List[str]], size: Optional[str], density: Optional[str] = None) -> List[str]:
    mix = {t.strip() for t in (mix_tasks or [])} if view == "mix" else set()
    recs = [r for r in plan.get("records") or [] if str(r.get("task", "")).strip() not in mix]
    per = collections.Counter(f.get("rid") for f in plan.get("facts") or [])
    errs = [f"{r['rid']} ({r.get('task')}: {r.get('key')!r}): a record with no stated fact - give it the values this file would really state "
            f"about it, or turn the mention into a negative (bare mention) or background" for r in recs if not per.get(r["rid"])]
    if recs:
        mean = sum(per.get(r["rid"], 0) for r in recs) / len(recs)
        if mean < MIN_FACTS_PER_RECORD:
            errs.append(f"spread: {mean:.2f} stated facts per record (plain-words records), below {MIN_FACTS_PER_RECORD} - plan fewer tasks with "
                        f"complete records, as the people who write such documents do")
    key = SIZE_KEY.get(size, size)
    cap = TASK_CAP.get(key)
    tasks = {str(r.get("task", "")).strip() for r in plan.get("records") or []}
    floor = FACT_FLOOR.get(key)
    if floor is not None and density in DENSITY_FACTOR:
        need = int(floor * DENSITY_FACTOR[density] + 0.999)
        if len(plan.get("facts") or []) < need:
            errs.append(f"spread: {len(plan.get('facts') or [])} total facts, below {need} for a {key} {density}-density file - give the records "
                        f"the values such a document really states, rather than fewer records")
    if cap is not None and len(tasks) > cap:
        errs.append(f"spread: {len(tasks)} tasks in this file, above {cap} for its size ({key}) - the task deficits are options, not targets")
    return errs


# ---------------------------------------------------------------------------------------- kind floors + variation (27 Nov, user decision)
def _ceil(x: float) -> int:
    return int(x + 0.999)


def kind_floor_errors(plan: Dict[str, Any], density: Optional[str]) -> List[str]:
    """Per-file minimum counts scaled by the fact count (reviewer draft numbers, from the design quotas and block-1 actuals; never derived
    from held-out shares). Floors only: a plan below one gets ONE fresh re-plan, then it is accepted with a flag (realism first)."""
    facts = plan.get("facts") or []
    n = len(facts)
    if not n:
        return []
    c = collections.Counter(f.get("form") for f in facts)
    low = density == "low"
    refs = sum(1 for f in facts if f.get("form") == "code_defined" or f.get("refers_to"))
    need = {"composed": 1 if low else max(2, _ceil(0.04 * n)), "implied": _ceil((0.03 if low else 0.06) * n),
            "cross-record references (code_defined or refers_to)": _ceil(0.08 * n),
            "all-scope statements (group + parent_population)": _ceil((0.10 if low else 0.15) * n)}
    have = {"composed": c["composed"], "implied": c["implied"], "cross-record references (code_defined or refers_to)": refs,
            "all-scope statements (group + parent_population)": c["group"] + c["parent_population"]}
    errs = [f"floor: {have[k]} {k} facts, below {v} for {n} facts - add where this genre would really have them, never stuffed"
            for k, v in need.items() if have[k] < v]
    recs = plan.get("records") or []
    if len(recs) >= 4 and not any(r.get("appearance") == "rule" for r in recs):
        errs.append("floor: no record that exists only by a stated rule (appearance 'rule', e.g. 'every pay site becomes a work location')")
    return errs


def reference_errors(plan: Dict[str, Any], floors_on: bool) -> List[str]:
    """Cross-reference facts (a value that names another object): each carries refers_to + ref_style; >=7% of facts (floor), and >=3 of
    them use at least 2 styles (code, name, alias, description such as 'the Durban site')."""
    facts = plan.get("facts") or []
    errs = [f"{f.get('fid')}: refers_to needs ref_style in {F.REF_STYLES}" for f in facts if f.get("refers_to") and f.get("ref_style") not in F.REF_STYLES]
    refs = [f for f in facts if f.get("refers_to")]
    if floors_on and facts and len(refs) < _ceil(0.07 * len(facts)):
        errs.append(f"floor: {len(refs)} cross-reference facts (refers_to), below {_ceil(0.07 * len(facts))} - e.g. a department's location, "
                    f"a job's family or grade, a position's job/department/location, a location's legal address")
    if len(refs) >= 3 and len({f.get("ref_style") for f in refs}) < 2:
        errs.append("floor: all cross-references are stated the same way - vary them (code, name, alias, description) as real documents do")
    return errs


def naming_errors(plan: Dict[str, Any], density: Optional[str]) -> List[str]:
    """The same object named differently across sections or sources (a code in a table, a name in prose, a nickname in an e-mail):
    records carry variant_where {variant: section id}; >=1 such record (low density) or >=2."""
    secs = {s["id"] for s in plan.get("sections") or []}
    errs, multi = [], 0
    for r in plan.get("records") or []:
        vw = r.get("variant_where") or {}
        bad = [s for s in vw.values() if s not in secs]
        if bad:
            errs.append(f"{r.get('rid')}: variant_where names unknown sections {bad}")
        if len(set(vw.values()) | {r.get("key_section") or ""} - {""}) >= 2 and len(vw) >= 1:
            multi += 1
    need = 1 if density == "low" else 2
    if multi < need:
        errs.append(f"floor: {multi} records named differently across sections or sources (variant_where), below {need}")
    return errs


def variation_errors(plan: Dict[str, Any], view: str, mix_tasks: Optional[List[str]], density: Optional[str], base: str,
                     floors_on: Optional[bool] = None, lexicon: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """All variation-layer checks. In a planner sandbox they are switched by SB/inputs/floors.json {"kind_floors": true} and the presence of
    SB/inputs/alias_lexicon.json; the kit's own validate step passes floors_on / lexicon (the view's slice) from its config."""
    fl = os.path.join(base, "inputs", "floors.json")
    on = floors_on if floors_on is not None else (bool(json.load(open(fl)).get("kind_floors")) if os.path.exists(fl) else False)
    lexp = os.path.join(base, "inputs", "alias_lexicon.json")
    ents = lexicon if lexicon is not None else (json.load(open(lexp)) if os.path.exists(lexp) else None)
    errs = []
    if on:
        errs += kind_floor_errors(plan, density) + naming_errors(plan, density)
    errs += reference_errors(plan, on)
    if ents:
        import lexicon as LX
        by_id = {e["id"]: e for e in ents}
        recs = {r["rid"]: r for r in plan.get("records") or []}
        for f in plan.get("facts") or []:
            if f.get("form") in F.ALIAS_FORMS:
                errs += LX.fact_errors(f, recs.get(f.get("rid"), {}), by_id, view, mix_tasks, (plan.get("file") or {}).get("legacy_system") or "")
        if on:
            errs += LX.file_errors(plan, density)
    else:
        errs += [f"{f.get('fid')}: form {f.get('form')} needs the reviewed lexicon (SB/inputs/alias_lexicon.json), which this kit has not got"
                 for f in plan.get("facts") or [] if f.get("form") in F.ALIAS_FORMS]
    return errs


def check(plan: Dict[str, Any], view: str, task_names: List[str], places: set, mix_tasks: Optional[List[str]] = None,
          size: Optional[str] = None, density: Optional[str] = None, floors_on: Optional[bool] = None,
          lexicon: Optional[List[Dict[str, Any]]] = None) -> List[str]:
    """Every structural / identity problem of an intent plan (names_only or mix). Empty = it may go to the brief and the writer."""
    if view not in ("names_only", "mix"):
        raise ValueError(f"intent check is for names_only / mix plans, not {view!r}")
    mix = {t.strip() for t in (mix_tasks or [])}
    tn = {t.strip() for t in task_names}
    errs = identity_errors(plan, places)
    import planner as _PLN0
    errs += _PLN0.personal_data_errors(plan)                     # reviewer protection rule 27 Nov
    df = (plan.get("file") or {}).get("dayfirst", True)
    secs = {s["id"] for s in plan.get("sections") or []}
    recs = {r["rid"]: r for r in plan.get("records") or []}
    if len(recs) != len(plan.get("records") or []):
        errs.append("duplicate record ids")
    for r in recs.values():
        if str(r.get("task", "")).strip() not in tn:
            errs.append(f"{r['rid']}: {r.get('task')!r} is not a catalog task name")
        if not str(r.get("key") or "").strip():
            errs.append(f"{r['rid']}: no record key (the name the file uses for the object)")
    fids = collections.Counter(f.get("fid") for f in plan.get("facts") or [])
    errs += [f"duplicate fact id {k}" for k, n in fids.items() if n > 1]
    negs = plan.get("negatives") or []
    for f in plan.get("facts") or []:
        p = str(f.get("fid"))
        r = recs.get(f.get("rid"))
        if r is None:
            errs.append(f"{p}: unknown record {f.get('rid')}"); continue
        if is_catalog_fact(f):
            if view == "names_only":
                errs.append(f"{p}: a names_only plan has no catalog slots (remove catalog_section/field; say in 'what' what the value is)")
            elif str(r.get("task", "")).strip() not in mix:
                errs.append(f"{p}: catalog slots only for the mix tasks {sorted(mix)}; {r.get('task')!r} is planned in plain words")
        elif not str(f.get("what") or "").strip():
            errs.append(f"{p}: no 'what' (plain words: what this value is)")
        if f.get("form") not in F.FORMS:
            errs.append(f"{p}: unknown form {f.get('form')!r}")
        if f.get("distance") not in F.DISTANCES:
            errs.append(f"{p}: unknown distance {f.get('distance')!r}")
        if f.get("section") not in secs:
            errs.append(f"{p}: unknown plan section {f.get('section')!r}")
        form, surf, val = f.get("form"), str(f.get("surface", "")), str(f.get("value", ""))
        if not surf.strip():
            errs.append(f"{p}: no surface text")
        if not val.strip():
            errs.append(f"{p}: no value")
        if form == "literal" and F.fold(surf) != F.fold(val):
            errs.append(f"{p}: literal surface {surf!r} is not the value {val!r}")
        if form == "normalised" and not F.normalises_to(surf, val, df):
            errs.append(f"{p}: normalised surface {surf!r} does not normalise to {val!r}")
        if form in ("implied", "composed", "group", "parent_population", "exception", "code_defined") and not f.get("basis"):
            errs.append(f"{p}: form {form} needs its basis text")
        if form == "code_defined" and not f.get("code"):
            errs.append(f"{p}: code_defined needs the code used at the record")
        if form == "group" and not f.get("applies_to"):
            errs.append(f"{p}: group statement needs applies_to")
        if form == "superseded" and not any(n.get("fid") == f.get("fid") or (n.get("rid") == f.get("rid") and
                                            F.fold(n.get("what") or n.get("field") or "") == F.fold(f.get("what") or f.get("field") or ""))
                                            for n in negs):
            errs.append(f"{p}: superseded fact needs the earlier value as a negative (same fid, or same rid + what)")
    for n in negs:
        if not n.get("surface"):
            errs.append(f"{n.get('nid')}: negative without surface text")
        if view == "names_only" and n.get("field"):
            errs.append(f"{n.get('nid')}: a names_only negative has no catalog field (use 'what')")
        if n.get("task") and str(n["task"]).strip() not in tn:
            errs.append(f"{n.get('nid')}: {n['task']!r} is not a catalog task name")
    errs += spread_errors(plan, view, mix_tasks, size, density)
    errs += variation_errors(plan, view, mix_tasks, density, os.path.dirname(HERE), floors_on, lexicon)
    return errs


if __name__ == "__main__":
    plan = json.load(open(sys.argv[1])); view = sys.argv[2] if len(sys.argv) > 2 else "names_only"
    base = os.path.dirname(HERE)
    tn = json.load(open(os.path.join(base, "inputs", "task_names.json")))
    pl = set(json.load(open(os.path.join(base, "inputs", "places.json"))))
    mt = json.load(open(os.path.join(base, "inputs", "mix_tasks.json"))) if os.path.exists(os.path.join(base, "inputs", "mix_tasks.json")) else []
    fs = os.path.join(base, "inputs", "file_spec.json")
    spec = json.load(open(fs)) if os.path.exists(fs) else {}
    e = check(plan, view, tn, pl, mt, spec.get("size"), spec.get("density"))
    if view == "mix" and os.path.exists(os.path.join(base, "catalogs", _KPM.CAT_FILE)):
        import intent as I                                  # the mix slice: catalog facts checked by the batch-1 validator
        e += I.mix_catalog_errors(plan, mt)
    print(len(e)); print("\n".join(e[:80]))
