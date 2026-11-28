"""Catalog view names_only / mix, kit side (needs the catalog, so it never runs in a planner sandbox).

validate(plan, view, mix_tasks) -> (errors, screen)
  errors  intent_check.check (structure + identity) + the batch-1 validator on a mix plan's catalog facts + screen FAILs
  screen  the field-name screen (reviewer-approved refinement, 26 Nov):
            1. a planner read of a catalog file          -> FAIL (the leakage scan of the plan_intent step, batch_tasks.scan)
            2. an internal catalog identifier in the plan -> FAIL: a TaskID, or a code-like section fileName/fileId or systemField
               (underscore, camelCase, letters glued to digits: XLE_MANAGE_..., LegalEmployerName, Line6, Additional Information23)
            3. a display field name of 3+ words          -> FLAG (listed for the hub accept report; never blocks)
            4. display names of 1-2 words                -> ignored (ordinary words: Name, Start Date, Status)
          Names inside a task name the planner was given, and (mix) every name of the mix tasks' own definitions, are not screened."""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Any, Dict, List, Tuple

import kitpaths as _KP
import intent_check as IC

CODE_LIKE = re.compile(r"_|[a-z][A-Z]|[A-Za-z]\d+\b")


def _raw():
    return json.load(open(os.path.join(_KP.CATALOGS, _KP.CAT_FILE)))


@lru_cache(maxsize=1)
def task_names() -> List[str]:
    return [t["TaskName"].strip() for c in _raw()["categoriesSchema"] for t in c["Tasks"]]


@lru_cache(maxsize=1)
def places() -> List[str]:
    import planner as PL
    return sorted(PL._real_places())


def _fold(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


@lru_cache(maxsize=8)
def screen_sets(mix: Tuple[str, ...] = ()) -> Tuple[Tuple[str, ...], Tuple[str, ...]]:
    """(internal identifiers, display names of 3+ words) the plan must not / should not carry."""
    ids, disp, own = set(), set(), set()
    tnames = [_fold(t) for t in task_names()]
    for c in _raw()["categoriesSchema"]:
        for t in c["Tasks"]:
            mine = t["TaskName"].strip() in mix
            names = [str(t["TaskID"]).strip()]
            for s in t.get("SubtasksForFieldData") or []:
                for f in s["Files"]:
                    names += [str(f.get("fileName") or "").strip(), str(f.get("fileId") or "").strip()]
                    for x in f["Fields"]:
                        names.append(str(x.get("systemField") or "").strip())
            for i, n in enumerate(names):
                if not n:
                    continue
                if mine:
                    own.add(n); continue
                if i == 0 or CODE_LIKE.search(n):
                    ids.add(n)
                elif len(n.split()) >= 3:
                    disp.add(n)
    ids -= own; disp -= own
    ids = {i for i in ids if _fold(i) not in set(tnames)}    # 27 Nov (Absence 405): a TaskID equal to a task NAME the planner was given
    disp = {d for d in disp if not any(_fold(d) in tn for tn in tnames)}
    return tuple(sorted(ids)), tuple(sorted(disp))


def _strings(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, f"{path}.{k}" if path else k)
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _strings(v, f"{path}[{i}]")
    elif isinstance(x, str):
        yield path, x


def field_screen(plan: Dict[str, Any], view: str, mix_tasks: List[str] = ()) -> Dict[str, List[Dict[str, str]]]:
    ids, disp = screen_sets(tuple(sorted(t.strip() for t in mix_tasks)))
    tn = {_fold(t) for t in task_names()}
    out = {"fail": [], "flag": []}
    probe = dict(plan)
    probe["facts"] = [{k: v for k, v in f.items() if not (IC.is_catalog_fact(f) and k in IC.CATALOG_KEYS)} for f in plan.get("facts") or []]
    for path, s in _strings(probe):
        if path.endswith(".task") and _fold(s) in tn:
            continue
        for kind, names in (("fail", ids), ("flag", disp)):
            for n in names:
                if len(n) < 4:
                    continue
                if re.search(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", s, re.I):
                    out[kind].append({"name": n, "where": path})
    return out


def mix_catalog_errors(plan: Dict[str, Any], mix_tasks: List[str]) -> List[str]:
    """The batch-1 validator (planner.validate) on a mix plan's catalog facts only (records of the mix tasks)."""
    import planner as PL
    mix = {t.strip() for t in mix_tasks}
    cf = [f for f in plan.get("facts") or [] if IC.is_catalog_fact(f)]
    rids = {f["rid"] for f in cf}
    sub = dict(plan, facts=cf, records=[r for r in plan.get("records") or [] if r["rid"] in rids and r.get("task", "").strip() in mix],
               negatives=[n for n in plan.get("negatives") or [] if n.get("field")])
    base = set(PL.validate(dict(sub, facts=[], records=[])))
    return [e for e in PL.validate(sub) if e not in base]


def validate(plan: Dict[str, Any], view: str, mix_tasks: List[str] = (), size: str = None, density: str = None,
             floors: bool = None) -> Tuple[List[str], Dict[str, Any]]:
    import lexicon as LX                                     # 27 Nov (user decision): kind floors + reviewed alias lexicon, from the kit config
    floors_on = (str((_KP._CFG.get("kit") or {}).get("kind_floors", "off")).lower() == "on") if floors is None else bool(floors)
    lex = LX.for_view(LX.load((os.path.join(_KP.CONFIG, _KP.LEXICON_FILE) if _KP.LEXICON_FILE else "")), view, list(mix_tasks)) if floors_on else None
    errs = IC.check(plan, view, task_names(), set(places()), list(mix_tasks), size, density, floors_on, lex)
    if view == "mix":
        errs += mix_catalog_errors(plan, list(mix_tasks))
    sc = field_screen(plan, view, list(mix_tasks))
    errs += [f"field-name screen: internal catalog identifier {h['name']!r} at {h['where']} (a {view} planner never sees it)" for h in sc["fail"]]
    import overlap as O
    errs += [f"held-out layout mark {sk!r} in the plan: title tables and sections without that numbering" for _k, sk in O.plan_skeleton_hits(plan)]
    import planner as _PLN                                   # reviewer ruling 27 Nov (129): the full-arm compound-stem screen applies to intent plans too
    errs += _PLN.compound_name_errors(plan)
    errs += _PLN.client_stem_errors(plan)
    errs += _PLN.personal_data_errors(plan)                  # reviewer protection rule 27 Nov: no personal identifiers, even as traps                    # 27 Nov (151): the corpus client-stem screen was missing from the intent arms
    return errs, sc
