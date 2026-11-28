"""Reviewed alias lexicon (user decision 27 Nov, relayed by the reviewer: "more variations, synonyms, common oracle terms, cross reference
fields; think it from user perspective").

config/alias_lexicon_<module>.json is a list of entries {id, level: object|field|option, task, section, field, canonical, alias,
source_class, region, note, verdict, reviewer}. Only verdict == "keep" entries are ever used. The KEY always holds the catalog-canonical
value; an alias is only how the document names it. Distinct Oracle objects are never aliases of each other (distinct_objects table).

Planner forms using the lexicon (forms.ALIAS_FORMS):
  alias_term         a value / object named by a lexicon alias (oracle_fusion or client_wording)
  cross_system_term  a legacy / other-ERP term, column header or code (ebs_legacy, other_erp:*)
  abbreviation       a widely used abbreviation (abbreviation)
Arm caution: names_only plans may use OBJECT-level entries only (field / option aliases would leak catalog structure); mix plans may use
field / option entries only on their mix tasks."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import forms as F

FORM_SOURCES = {"alias_term": ("oracle_fusion", "client_wording"),
                "cross_system_term": ("ebs_legacy", "other_erp"),
                "abbreviation": ("abbreviation",)}
REALISM_CAP = 0.25                                     # reviewer 27 Nov: at most ~25% of a file's facts in alias forms ...
CAP_EXEMPT_GENRES = ("glossary", "mapping", "legacy", "code-table", "code table", "export")   # ... unless the genre is built of them


def load(path: str) -> List[Dict[str, Any]]:
    if not path or not os.path.exists(path):
        return []
    d = json.load(open(path))
    d = d.get("entries", d) if isinstance(d, dict) else d
    return [e for e in d if str(e.get("verdict", "")).lower() == "keep"]


def for_view(entries: List[Dict[str, Any]], view: str, mix_tasks: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """The slice a planner of this catalog view may see: names_only -> object entries; mix -> object entries + field/option entries of the
    mix tasks; full -> everything."""
    if view == "full":
        return list(entries)
    mix = {t.strip() for t in (mix_tasks or [])}
    return [e for e in entries if e.get("level") == "object" or (view == "mix" and str(e.get("task", "")).strip() in mix)]


def _src_ok(form: str, sc: str) -> bool:
    return any(sc == s or sc.startswith(s + ":") for s in FORM_SOURCES.get(form, ()))


def fact_errors(f: Dict[str, Any], rec: Dict[str, Any], by_id: Dict[str, Dict[str, Any]], view: str, mix_tasks: Optional[List[str]] = None,
                legacy_system: str = "") -> List[str]:
    """Problems of one alias-form fact against the reviewed lexicon slice the planner was given."""
    p, form = str(f.get("fid")), f.get("form")
    e = by_id.get(str(f.get("alias_id") or ""))
    if e is None:
        return [f"{p}: form {form} needs alias_id of a lexicon entry in SB/inputs/alias_lexicon.json (only reviewed entries may be used)"]
    errs = []
    task = str(rec.get("task", "")).strip()
    if str(e.get("task", "")).strip() != task:
        errs.append(f"{p}: lexicon entry {e['id']} belongs to {e.get('task')!r}, not this record's task {task!r}")
    if view == "names_only" and e.get("level") != "object":
        errs.append(f"{p}: a names_only plan may use object-level aliases only ({e['id']} is {e.get('level')}-level)")
    if view == "mix" and e.get("level") != "object" and task not in {t.strip() for t in (mix_tasks or [])}:
        errs.append(f"{p}: field/option aliases only on the mix tasks ({e['id']})")
    ctx = str(e.get("context") or "")
    if ctx.startswith("legacy_system:") and F.fold(ctx.split(":", 1)[1]) != F.fold(legacy_system or ""):
        errs.append(f"{p}: {e['id']} ({e.get('alias')!r}) is usable only in a file presenting {ctx.split(':', 1)[1]} legacy (file.legacy_system)")
    if not _src_ok(form, str(e.get("source_class", ""))):
        errs.append(f"{p}: form {form} needs a {'/'.join(FORM_SOURCES[form])} entry; {e['id']} is {e.get('source_class')}")
    text = F.fold(" ".join([str(f.get("surface") or "")] + [str(b) for b in f.get("basis") or []]))
    if not F.present(str(e.get("alias", "")), text):
        errs.append(f"{p}: the alias {e.get('alias')!r} ({e['id']}) is not in the fact's surface or basis")
    if e.get("level") == "option" and F.fold(str(f.get("value", ""))) != F.fold(str(e.get("canonical", ""))):
        errs.append(f"{p}: option alias {e['id']} stands for {e.get('canonical')!r}, but the fact's value is {f.get('value')!r} (the key holds the canonical value)")
    return errs


def file_errors(plan: Dict[str, Any], density: Optional[str]) -> List[str]:
    """Floors only, never a target to stuff (reviewer 27 Nov): >=3 alias-form facts at medium/high density, >=1 at low; at most ~25% of
    the facts unless the genre is a glossary / mapping workbook / legacy export."""
    facts = plan.get("facts") or []
    n = sum(1 for f in facts if f.get("form") in F.ALIAS_FORMS)
    need = 1 if density == "low" else 3
    errs = []
    if n < need:
        errs.append(f"floor: {n} alias/cross-system/abbreviation facts, below {need} for a {density or 'medium'}-density file - name a few objects "
                    f"or values the way this file's people would (a legacy header, an Oracle or other-ERP term, an abbreviation) from SB/inputs/alias_lexicon.json")
    genre = F.fold(str((plan.get("file") or {}).get("genre") or ""))
    if facts and n / len(facts) > REALISM_CAP and not any(g in genre for g in CAP_EXEMPT_GENRES):
        errs.append(f"realism: {n}/{len(facts)} facts in alias forms (> {int(REALISM_CAP * 100)}%) - real documents use them sparingly")
    return errs


def distinct_object_errors(entries: List[Dict[str, Any]], task_objects: Dict[str, List[str]],
                           distinct: List[Dict[str, Any]]) -> List[str]:
    """Lexicon build test (reviewer 27 Nov): any alias that names ANOTHER task's object - its canonical object name or one of its object
    aliases - or crosses a distinct_objects pair is rejected automatically."""
    own = {}
    for t, names in task_objects.items():
        for nm in names:
            own.setdefault(F.fold(nm), set()).add(t)
    for e in entries:
        if e.get("level") == "object":
            own.setdefault(F.fold(e["alias"]), set()).add(e["task"])
    pairs = {(F.fold(d["a"]), F.fold(d["b"])) for d in distinct} | {(F.fold(d["b"]), F.fold(d["a"])) for d in distinct}
    errs = []
    for e in entries:
        a = F.fold(e.get("alias", ""))
        if e.get("level") == "object":
            others = own.get(a, set()) - {e["task"]}
            if others:
                errs.append(f"{e['id']}: object alias {e['alias']!r} of {e['task']!r} also names {sorted(others)}")
            if (F.fold(e.get("canonical", "")), a) in pairs:
                errs.append(f"{e['id']}: {e['canonical']!r} and {e['alias']!r} are distinct Oracle objects")
        elif e.get("level") == "field" and a in own and e.get("task") not in own[a]:
            errs.append(f"{e['id']}: field alias {e['alias']!r} names another task's object {sorted(own[a])}")
    return errs
