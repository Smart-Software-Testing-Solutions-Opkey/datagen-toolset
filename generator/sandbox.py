"""Item 7 (reviewer methodology audit): plan-blind agents work in a SANDBOX copy outside the corpus, holding only what their role may see.

  pass2     docs/<file>, catalogs/Core_HR.json, _generator/{lib,writers_v2,forms,run_pass2}.py, prompts/P_pass2.md, .venv (symlink)
  review    + reconcile/review_queue.json (blind A/B), prompts/P_review.md
  audit     + ground_truth/<stem>.json, the sidecar WITHOUT plan columns, negatives; prompts/P_audit.md
  coverage  docs + catalog only (a reader who never sees the key)
The corpus root's path is itself forbidden in a sandboxed agent's tool calls; provenance.leakage_transcript() checks it afterwards.
collect() copies the role's outputs back into the corpus."""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import csv
import glob
import os
import shutil
from typing import List

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK
SANDBOX_BASE = _KP.SANDBOX_BASE
PLAN_COLUMNS = ("origin", "plan_form", "surface_form", "planned_distance", "measured_distance", "surface", "basis", "code", "writer_dropped")
CORPUS_MARK = _KP.WORK.rstrip("/") + "/"


SANDBOX_KITPATHS = '''"""Sandbox stand-in for the kit's kitpaths (written by sandbox.make): every path is this sandbox; the environment is ignored."""
import os
SB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = WORK = SB
GENERATOR = os.path.join(SB, "_generator")
PROMPTS = os.path.join(GENERATOR, "prompts")
CATALOGS = os.path.join(SB, "catalogs")
CONFIG = os.path.join(SB, "config")
HUB = {}
SANDBOX = True
'''


def sandbox_kitpaths() -> str:
    """27 Nov: the stand-in carries the corpus module (name, catalog file, key suffix), baked in at sandbox creation."""
    return SANDBOX_KITPATHS + (f"MODULE = {_KP.MODULE!r}\nCAT_FILE = {_KP.CAT_FILE!r}\nSUFFIX = {_KP.SUFFIX!r}\nSHORT = {_KP.SHORT!r}\n"
                               f"LEXICON_FILE = {_KP.LEXICON_FILE!r}\nMODULE_CONVENTIONS = None\n")


DEFICIT_KEYS = ("files_so_far", "source_type", "format", "size", "density", "form", "distance", "appearance", "tasks_below_min")


def make_plan_intent(nnn: str) -> str:
    """Catalog view names_only / mix (26 Nov): the planner works in a sandbox. names_only: task NAMES only, no catalog file at all; mix:
    + catalogs/Core_HR.json sliced to the hub-assigned mix tasks. Field-level deficits are never given (they name catalog fields)."""
    import json as _j
    import intent as I
    view = _KP.view(nnn)
    sb = os.path.join(SANDBOX_BASE, f"{nnn}_plan_intent")
    if os.path.exists(sb):
        shutil.rmtree(sb)
    for d in ("_generator/prompts", "inputs", "config", "plans"):
        os.makedirs(os.path.join(sb, d))
    prev = os.path.join(ROOT, "plans", f"{nnn}.plan.json")
    if os.path.exists(prev):                              # a FIX attempt repairs its own plan (27 Nov: the intent sandbox had none)
        shutil.copy(prev, os.path.join(sb, "plans"))
    for f in ("intent_check.py", "forms.py", "banned_hash.py", "pii.py") + (("intent.py", "planner.py", "lib.py") if view == "mix" else ()):
        shutil.copy(os.path.join(HERE, f), os.path.join(sb, "_generator"))
    open(os.path.join(sb, "_generator", "kitpaths.py"), "w").write(sandbox_kitpaths())
    os.symlink(_KP.VENV, os.path.join(sb, "_generator", ".venv"))
    shutil.copy(os.path.join(_KP.PROMPTS, "P_plan_intent.md"), os.path.join(sb, "_generator", "prompts"))
    shutil.copy(os.path.join(_KP.CONFIG, "banned_hashed.json"), os.path.join(sb, "config"))
    shutil.copy(os.path.join(_KP.CONFIG, "quotas.json"), os.path.join(sb, "inputs"))
    inp = os.path.join(ROOT, "plans", f"{nnn}.inputs")
    shutil.copy(os.path.join(inp, "file_spec.json"), os.path.join(sb, "inputs"))
    shutil.copy(os.path.join(inp, "previous_files.json"), os.path.join(sb, "inputs"))
    dfc = _j.load(open(os.path.join(inp, "deficits.json")))
    out = {k: dfc[k] for k in DEFICIT_KEYS if k in dfc}
    if view in ("names_only", "mix") and isinstance(out.get("tasks_below_min"), dict):
        import intent_check as _IC                        # reviewer ruling 27 Nov: list at most the size class's task cap
        sz = _KP.spec(nnn).get("size"); cap = _IC.TASK_CAP.get(_IC.SIZE_KEY.get(sz, sz))
        if cap:
            out["tasks_below_min"] = dict(sorted(out["tasks_below_min"].items(), key=lambda kv: (-kv[1], kv[0]))[:cap])
    _j.dump(out, open(os.path.join(sb, "inputs", "task_deficits.json"), "w"), indent=1)
    _j.dump(I.task_names(), open(os.path.join(sb, "inputs", "task_names.json"), "w"), indent=0, ensure_ascii=False)
    _j.dump(I.places(), open(os.path.join(sb, "inputs", "places.json"), "w"), indent=0, ensure_ascii=False)
    # 27 Nov (user decision): kind floors switch + the reviewed alias lexicon, sliced to what this catalog view may see
    import lexicon as LX
    floors_on = str((_KP._CFG.get("kit") or {}).get("kind_floors", "off")).lower() == "on"
    _j.dump({"kind_floors": floors_on}, open(os.path.join(sb, "inputs", "floors.json"), "w"))
    lex = LX.for_view(LX.load((os.path.join(_KP.CONFIG, _KP.LEXICON_FILE) if _KP.LEXICON_FILE else "")), view, _KP.mix_tasks(nnn) if view == "mix" else [])
    if lex:
        _j.dump(lex, open(os.path.join(sb, "inputs", "alias_lexicon.json"), "w"), indent=1, ensure_ascii=False)
        shutil.copy(os.path.join(HERE, "lexicon.py"), os.path.join(sb, "_generator"))
    if view == "mix":
        mt = _KP.mix_tasks(nnn)
        _j.dump(mt, open(os.path.join(sb, "inputs", "mix_tasks.json"), "w"), indent=1, ensure_ascii=False)
        os.makedirs(os.path.join(sb, "catalogs"))
        cat = _j.load(open(os.path.join(_KP.CATALOGS, _KP.CAT_FILE)))
        for c in cat["categoriesSchema"]:
            c["Tasks"] = [t for t in c["Tasks"] if str(t["TaskName"]).strip() in mt]
        cat["categoriesSchema"] = [c for c in cat["categoriesSchema"] if c["Tasks"]]
        if sum(len(c["Tasks"]) for c in cat["categoriesSchema"]) != len(set(mt)):
            raise RuntimeError(f"mix tasks {mt} not all found in the catalog")
        _j.dump(cat, open(os.path.join(sb, "catalogs", _KP.CAT_FILE), "w"), indent=1, ensure_ascii=False)
        # lib/planner need the config files they read at import (catalog sha, fields in use)
        if os.path.exists(os.path.join(_KP.CONFIG, _KP.cfg("catalog_sha.txt"))):
            shutil.copy(os.path.join(_KP.CONFIG, _KP.cfg("catalog_sha.txt")), os.path.join(sb, "config", "catalog_sha.txt"))
        fu = os.path.join(_KP.CONFIG, _KP.cfg("fields_in_use.json"))        # 27 Nov (146): ONLY the mix tasks' rows - the full list names every field
        if os.path.exists(fu):
            d = _j.load(open(fu)); mts = set(mt)
            keep = {"summary": {"note": "mix sandbox: the mix tasks' fields only"},
                    "fields": [r for r in (d.get("fields") or []) if str(r.get("task", "")).strip() in mts]} if isinstance(d, dict) else \
                   [r for r in d if str(r.get("task", "")).strip() in mts]
            _j.dump(keep, open(os.path.join(sb, "config", "fields_in_use.json"), "w"), indent=1, ensure_ascii=False)
    return sb


def _archive(sb):
    """27 Nov (Absence 403): a rebuilt sandbox is moved to SANDBOX_BASE/_prev/<name>.<time> (agent output there is never destroyed)."""
    import time as _t
    prev = os.path.join(SANDBOX_BASE, "_prev"); os.makedirs(prev, exist_ok=True)
    shutil.move(sb, os.path.join(prev, f"{os.path.basename(sb)}.{_t.strftime('%Y%m%d-%H%M%S')}"))


def make(nnn: str, role: str) -> str:
    if role == "plan_intent":
        return make_plan_intent(nnn)
    sb = os.path.join(SANDBOX_BASE, f"{nnn}_{role}")
    if os.path.exists(sb):
        _archive(sb)
    os.makedirs(os.path.join(sb, "_generator", "prompts"))
    os.makedirs(os.path.join(sb, "docs")); os.makedirs(os.path.join(sb, "catalogs"))
    doc = glob.glob(os.path.join(ROOT, "docs", f"{nnn}_*"))[0]
    shutil.copy(doc, os.path.join(sb, "docs"))
    shutil.copy(os.path.join(_KP.CATALOGS, _KP.CAT_FILE), os.path.join(sb, "catalogs"))
    for f in ("lib.py", "writers_v2.py", "forms.py") + (("run_pass2.py",) if role in ("pass2", "pass2a") else ()):
        shutil.copy(os.path.join(HERE, f), os.path.join(sb, "_generator"))
    os.symlink(_KP.VENV, os.path.join(sb, "_generator", ".venv"))
    # the copied modules import kitpaths: a sandbox-local stand-in where everything is THIS sandbox (it ignores KIT_WORK and kit.toml, so a
    # blind agent can never be pointed at the real work folder) - M4 dry run, 26 Nov
    open(os.path.join(sb, "_generator", "kitpaths.py"), "w").write(sandbox_kitpaths())
    prompt = {"pass2a": "P_pass2.md", "negcheck": "P_review.md", "dup": "P_review.md", "pair": "P_pair.md", "pass2": "P_pass2.md", "review": "P_review.md", "judge": "P_review.md", "audit": "P_audit.md", "coverage": "P_coverage.md", "complete": "P_complete.md", "sweep": "P_sweep.md"}[role]
    shutil.copy(os.path.join(_KP.PROMPTS, prompt), os.path.join(sb, "_generator", "prompts"))
    if role in ("pass2", "pass2a"):
        os.makedirs(os.path.join(sb, "pass2", nnn))
    if role == "pass2a":                                       # reading A (names_only / mix): + the intent plan as a reading aid
        import json as _j
        shutil.copy(os.path.join(_KP.PROMPTS, "P_intent_map.md"), os.path.join(sb, "_generator", "prompts"))
        os.makedirs(os.path.join(sb, "intent"))
        ip = _j.load(open(os.path.join(ROOT, "plans", f"{nnn}.plan.json")))
        aid = {k: ip.get(k) for k in ("records", "facts", "negatives", "lookalikes", "sections")}
        _j.dump(aid, open(os.path.join(sb, "intent", f"{nnn}.intent.json"), "w"), indent=1, ensure_ascii=False)
    if role == "judge":                                        # the judge-dispute review: its own sandbox (27 Nov); the queue is written by
        os.makedirs(os.path.join(sb, "reconcile", nnn))        # pipeline.step_judge_queue
    if role == "review":
        os.makedirs(os.path.join(sb, "reconcile", nnn))
        shutil.copy(os.path.join(ROOT, "reconcile", nnn, "review_queue.json"), os.path.join(sb, "reconcile", nnn))
    if role == "audit":
        os.makedirs(os.path.join(sb, "ground_truth")); os.makedirs(os.path.join(sb, "audit"))
        stem = os.path.splitext(os.path.basename(doc))[0] + f"__{_KP.SUFFIX}"
        shutil.copy(os.path.join(ROOT, "ground_truth", stem + ".json"), os.path.join(sb, "ground_truth"))
        for extra in ("_negatives.csv",):
            p = os.path.join(ROOT, "ground_truth", stem + extra)
            if os.path.exists(p):
                shutil.copy(p, os.path.join(sb, "ground_truth"))
        with open(os.path.join(ROOT, "ground_truth", stem + "_sidecar.csv")) as fi, \
                open(os.path.join(sb, "ground_truth", stem + "_sidecar.csv"), "w", newline="") as fo:
            r = csv.DictReader(fi)
            keep = [c for c in r.fieldnames if c not in PLAN_COLUMNS]
            w = csv.DictWriter(fo, fieldnames=keep)
            w.writeheader()
            for row in r:
                w.writerow({k: row[k] for k in keep})
    if role in ("negcheck", "dup"):                            # kit M2: second blind reviews (P_review.md) on emit's queues
        os.makedirs(os.path.join(sb, "reconcile", nnn))
        shutil.copy(os.path.join(ROOT, "reconcile", nnn, f"{role}_queue.json"), os.path.join(sb, "reconcile", nnn, "review_queue.json"))
    if role == "pair":                                         # kit M2: the blind same-object pair review (P_pair.md)
        os.makedirs(os.path.join(sb, "reconcile", nnn))
        shutil.copy(os.path.join(ROOT, "reconcile", nnn, "pair_queue.json"), os.path.join(sb, "reconcile", nnn))
    if role == "coverage":
        os.makedirs(os.path.join(sb, "audit"))
    if role == "sweep":                                        # closed-option cells of the final key: value, options, quote (no plan, no pass 2)
        import json as _j, sweep as SW
        os.makedirs(os.path.join(sb, "sweep"))
        _j.dump(SW.packet(nnn), open(os.path.join(sb, "sweep", f"{nnn}_packet.json"), "w"), indent=1, ensure_ascii=False)
    if role == "complete":                                     # the plan's facts (never pass 2, never the review)
        import json as _j
        import completeness as CM
        os.makedirs(os.path.join(sb, "complete", nnn))
        pc = _j.load(open(os.path.join(ROOT, "plans", f"{nnn}.plan_checked.json")))
        _j.dump(CM.plan_facts(pc), open(os.path.join(sb, "complete", nnn, "plan_facts.json"), "w"), indent=1, ensure_ascii=False)
    return sb


def collect(nnn: str, role: str) -> List[str]:
    sb = os.path.join(SANDBOX_BASE, f"{nnn}_{'judge' if role == 'judge_review' else role}")
    if role == "review" and os.path.exists(os.path.join(ROOT, "reconcile", nnn, "judge_queue.json")) and \
            os.path.exists(os.path.join(ROOT, "reconcile", nnn, "review_verdicts.json")):
        raise RuntimeError("a judge queue exists: collect the judge-dispute review with role 'judge_review'")
    copied = []
    src_dst = {"negcheck": [(os.path.join(sb, "reconcile", nnn, "review_verdicts.json"), os.path.join(ROOT, "reconcile", nnn, "negcheck_verdicts.json"))],
               "dup": [(os.path.join(sb, "reconcile", nnn, "review_verdicts.json"), os.path.join(ROOT, "reconcile", nnn, "dup_verdicts.json"))],
               "pair": [(os.path.join(sb, "reconcile", nnn, "pair_verdicts.json"), os.path.join(ROOT, "reconcile", nnn, "pair_verdicts.json"))],
               "pass2": [(os.path.join(sb, "pass2", nnn), os.path.join(ROOT, "pass2", nnn))],
               "pass2a": [(os.path.join(sb, "pass2", nnn), os.path.join(ROOT, "pass2a", nnn))],
               "plan_intent": [(os.path.join(sb, "plans", f"{nnn}.plan.json"), os.path.join(ROOT, "plans", f"{nnn}.plan.json"))],
               "review": [(os.path.join(sb, "reconcile", nnn, "review_verdicts.json"), os.path.join(ROOT, "reconcile", nnn, "review_verdicts.json"))],
               # the judge-dispute review runs in its own NNN_judge sandbox (27 Nov); its verdicts never overwrite the value review's
               "judge_review": [(os.path.join(SANDBOX_BASE, f"{nnn}_judge", "reconcile", nnn, "review_verdicts.json"),
                                 os.path.join(ROOT, "reconcile", nnn, "judge_verdicts.json"))],
               "audit": [(os.path.join(sb, "audit"), os.path.join(ROOT, "audit", f"{nnn}_precision"))],
               "complete": [(os.path.join(sb, "complete", nnn, "writer_added.json"), os.path.join(ROOT, "checks", nnn, "writer_added.json"))],
               "coverage": [(os.path.join(sb, "audit"), os.path.join(ROOT, "audit", f"{nnn}_coverage"))],
               "sweep": [(os.path.join(sb, "sweep", f"{nnn}_sweep.json"), os.path.join(ROOT, "audit", "sweep_option_choice", f"{nnn}_sweep.json"))]}[role]
    for s, d in src_dst:
        if os.path.isdir(s):
            if os.path.exists(d):
                shutil.rmtree(d)
            shutil.copytree(s, d, symlinks=True)
        else:
            os.makedirs(os.path.dirname(d), exist_ok=True)
            shutil.copy(s, d)
        copied.append(d)
    return copied


def catalog_terms(view):
    """Rule 1 of the field-name screen (26 Nov): a names_only planner never reads a catalog file (none is in its sandbox, so any mention is
    an attempt); a mix planner reads only its sandbox slice, never the compact catalog or the field-usage file."""
    # 27 Nov (Absence 409): a mix sandbox HOLDS config/fields_in_use.json sliced to the mix tasks (ruling 146), so reading it is allowed;
    # only the compact catalog stays forbidden for mix
    return (_KP.CAT_FILE, _KP.MODULE + ".json", "catalog_compact", "catalog_slice", "fields_in_use", "/catalogs/") if view != "mix" else \
        ("catalog_compact",)


def forbidden_for(role: str, view: str = "full"):
    """Substrings a sandboxed agent's tool-call inputs must never contain."""
    import provenance as PV
    base = [f for f in PV.FORBIDDEN_FOR_BLIND if not (role in ("review", "negcheck", "dup", "pair") and f == "/reconcile/")]   # the queue lives in the sandbox
    if role == "complete":
        base += ["/pass2/"]                                    # the completeness reader is blind to pass 2
    if role == "plan_intent":                                  # its own plans/ folder is in the sandbox; catalog terms: CATALOG_TERMS
        base = [f for f in base if f != "/plans/"] + list(catalog_terms(view))
    return tuple(base) + _KP.forbidden_marks()
