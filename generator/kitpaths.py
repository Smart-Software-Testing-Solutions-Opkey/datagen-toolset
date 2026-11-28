"""Every machine-specific location the kit uses, resolved once: environment variable > kit.toml > default.

Static, versioned kit content lives in the repo: catalogs/, config/, generator/prompts/. Everything a run writes lives under WORK
(plans, docs, written, checks, pass2, reconcile, ground_truth, audit, datacards, ledger, state, sandboxes). `kit doctor` prints the
resolved values and fails on any that is missing. Nothing here ever holds a secret: keys come only from the environment.
"""
from __future__ import annotations

import os

try:                                    # Python 3.11+
    import tomllib as _toml
except ModuleNotFoundError:             # pragma: no cover
    _toml = None

REPO = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))   # realpath: WORK/_generator links here
GENERATOR = os.path.join(REPO, "generator")
PROMPTS = os.path.join(GENERATOR, "prompts")
CATALOGS = os.path.join(REPO, "catalogs")
CONFIG = os.path.join(REPO, "config")


def _load_toml() -> dict:
    p = os.environ.get("KIT_TOML", os.path.join(REPO, "kit.toml"))
    if _toml and os.path.exists(p):
        with open(p, "rb") as fh:
            return _toml.load(fh)
    return {}


_CFG = _load_toml()

# module (27 Nov, user priority: GL + Absence on the same kit): kit.toml [kit] module = "General Ledger" | "Absence Management" | "Core HR"
MODULES = {"Core HR": {"catalog": "Core_HR.json", "suffix": "core_hr", "conventions": None, "lexicon": "alias_lexicon_corehr.json",
                       "short": "corehr"},
           "General Ledger": {"catalog": "General_Ledger.json", "suffix": "general_ledger", "conventions": "CONVENTIONS_GL.md", "lexicon": None,
                              "short": "gl"},
           "Absence Management": {"catalog": "Absence_Management.json", "suffix": "absence_management", "conventions": "CONVENTIONS_AB.md",
                                  "lexicon": None, "short": "absence"}}
def _work_marker_module():
    """27 Nov (GL 308): code run from WORK/_generator (per-file links into the repo) has no KIT_TOML; WORK/kit_module.txt, written by
    ensure_work, names the corpus module. The link path (abspath, not realpath) finds WORK."""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kit_module.txt")
    try:
        return open(p).read().strip() or None
    except OSError:
        return None


class ModuleError(RuntimeError):
    """The module cannot be resolved (no source, or two sources disagree): one clear line, raised at import (kit/kit prints it)."""


def _assignment_module():
    """28 Nov (user): the module named at the top of WORK/assignment.json ("module"), or None (no assignment, or an old one without it)."""
    w = os.environ.get("KIT_WORK") or (_CFG.get("paths") or {}).get("work") or os.path.join(REPO, "work")
    try:
        import json as _json
        with open(os.path.join(os.path.abspath(os.path.expanduser(str(w))), "assignment.json")) as fh:
            v = _json.load(fh).get("module")
    except (OSError, ValueError, AttributeError):
        return None
    return str(v).strip() or None if v else None


def _resolve_module():
    """28 Nov (user): the module comes from the assignment. Teammate side (no KIT_TOML): WORK/assignment.json "module" > KIT_MODULE / kit.toml
    > the WORK marker; no source -> refuse; the assignment and KIT_MODULE / kit.toml disagree -> refuse. An old assignment without "module"
    falls back to KIT_MODULE / kit.toml. Hub runs (KIT_TOML set) resolve as before: KIT_MODULE > that kit.toml > marker > Core HR."""
    env_m = os.environ.get("KIT_MODULE")
    cfg_m = env_m or (_CFG.get("kit") or {}).get("module")
    if os.environ.get("KIT_TOML"):
        return cfg_m or _work_marker_module() or "Core HR"
    asg_m = _assignment_module()
    if asg_m and cfg_m and asg_m != cfg_m:
        raise ModuleError(f"assignment says {asg_m!r}, {'KIT_MODULE' if env_m else 'kit.toml'} says {cfg_m!r}: remove the local override "
                          "(kit.toml [kit] module / KIT_MODULE) or ask the owner which module is right")
    m = asg_m or cfg_m or _work_marker_module()
    if not m:
        raise ModuleError("no module: copy the assignment the owner sent you to work/assignment.json (it names the module); "
                          "an old assignment without \"module\" needs [kit] module = \"<module>\" in kit.toml")
    return m


MODULE = _resolve_module()
if MODULE not in MODULES:
    raise ModuleError(f"unknown module {MODULE!r}: one of {sorted(MODULES)}")
CAT_FILE = MODULES[MODULE]["catalog"]
SUFFIX = MODULES[MODULE]["suffix"]
SHORT = MODULES[MODULE]["short"]
LEXICON_FILE = MODULES[MODULE]["lexicon"]
CONVENTIONS_DIR = os.path.join(REPO, "conventions")
MODULE_CONVENTIONS = (os.path.join(CONVENTIONS_DIR, MODULES[MODULE]["conventions"]) if MODULES[MODULE]["conventions"] else None)
def cfg(name: str) -> str:
    """A config file's module version (27 Nov): 'fields_in_use.json' -> 'fields_in_use_general_ledger.json' outside Core HR."""
    if MODULE == "Core HR":
        return name
    stem, ext = os.path.splitext(name)
    return f"{stem}_{SUFFIX}{ext}"


WARMUP_DIR = "warmup" if MODULE == "Core HR" else f"warmup_{SUFFIX}"   # config/<dir>: the module warm-up (27 Nov)
if MODULE != "Core HR":                                     # module prompts: generated from the Core HR set by kit/module_prompts.py
    PROMPTS = os.path.join(GENERATOR, f"prompts_{SUFFIX}")


def _get(env: str, section: str, key: str, default: str) -> str:
    v = os.environ.get(env) or (_CFG.get(section) or {}).get(key) or default
    return os.path.abspath(os.path.expanduser(str(v)))


WORK = _get("KIT_WORK", "paths", "work", os.path.join(REPO, "work"))
# sandboxes must sit OUTSIDE the repo and WORK: a blind agent touching either is a leak (the scanner forbids both)
SANDBOX_BASE = _get("KIT_SANDBOX_BASE", "paths", "sandbox_base", "~/.cache/prefill-datagen-kit/sandboxes")
VENV = _get("KIT_VENV", "paths", "venv", os.path.join(REPO, ".venv"))
SLOTS_DIR = _get("KIT_SLOTS_DIR", "paths", "slots_dir", os.path.join(WORK, "slots"))
# Claude Code sub-agent transcripts: searched in order (M2 adds discovery + the doctor self-test)
TRANSCRIPT_ROOTS = [os.path.abspath(os.path.expanduser(x)) for x in
                    (os.environ.get("KIT_TRANSCRIPT_ROOTS", "").split(os.pathsep) if os.environ.get("KIT_TRANSCRIPT_ROOTS")
                     else (_CFG.get("paths") or {}).get("transcript_roots") or [f"/private/tmp/claude-{os.getuid()}", "~/.claude/projects"]) if x]

# hub-only locations (never needed by a contributor; empty unless the hub configures them)
HUB = _CFG.get("hub") or {}


def hub_path(key: str, env: str = "") -> str:
    v = (os.environ.get(env) if env else None) or HUB.get(key)
    if not v:
        raise RuntimeError(f"hub path '{key}' is not configured (kit.toml [hub] {key} = ...); this step runs at the hub only")
    return os.path.abspath(os.path.expanduser(str(v)))


def studio_url() -> str:
    """The Studio profile documents URL the hub's upload helpers print (hub only, 28 Nov). Never in the public repo: the environment
    variable STUDIO_URL, else kit.toml [hub] studio_url; empty by default, and an error when a helper needs it."""
    v = os.environ.get("STUDIO_URL") or HUB.get("studio_url") or ""
    if not str(v).strip():
        raise RuntimeError("STUDIO_URL is not set: put the Studio profile documents URL in kit.toml [hub] studio_url "
                           "or in the STUDIO_URL environment variable (hub only; never commit it)")
    return str(v).strip()


def rag_profile() -> str:
    """The RAG profile id hub upload/registration helpers name (hub only, 28 Nov). Never in the public repo: the environment variable
    RAG_PROFILE, else kit.toml [hub] rag_profile; empty by default, and an error when a helper needs it."""
    v = os.environ.get("RAG_PROFILE") or HUB.get("rag_profile") or ""
    if not str(v).strip():
        raise RuntimeError("RAG_PROFILE is not set: put the RAG profile id in kit.toml [hub] rag_profile "
                           "or in the RAG_PROFILE environment variable (hub only; never commit it)")
    return str(v).strip()


def ensure_work() -> None:
    for d in ("plans", "docs", "written", "checks", "pass2", "reconcile", "ground_truth", "audit", "audit/sweep_option_choice", "datacards", "ledger", "state"):
        os.makedirs(os.path.join(WORK, d), exist_ok=True)
    os.makedirs(SANDBOX_BASE, exist_ok=True)
    # batch-1 task texts name ROOT/_generator (code + prompts, run with its .venv), ROOT/config and ROOT/catalogs: links into the locked
    # repo, so the texts stay byte-identical and nothing is copied (an edit would show in `kit verify`)
    # _generator is a REAL folder of per-file links (a directory link would make `..` resolve into the repo: the batch-1 commands run
    # `cd ROOT/_generator && .venv/bin/python -c "open('../plans/...')"` - M4 dry run, 26 Nov); config and catalogs are plain links
    open(os.path.join(WORK, "kit_module.txt"), "w").write(MODULE + "\n")          # 27 Nov: the module for code run from WORK/_generator
    for name, target in (("config", CONFIG), ("catalogs", CATALOGS)):
        link = os.path.join(WORK, name)
        if not os.path.lexists(link):
            os.symlink(target, link)
    g = os.path.join(WORK, "_generator")
    if os.path.islink(g):
        os.unlink(g)
    os.makedirs(g, exist_ok=True)
    for f in os.listdir(GENERATOR):
        if f in ("__pycache__", ".venv") or f.endswith(".pyc"):
            continue
        link = os.path.join(g, f)
        if not os.path.lexists(link):
            os.symlink(os.path.join(GENERATOR, f), link)
    if not os.path.lexists(os.path.join(g, ".venv")) and os.path.isdir(VENV):
        os.symlink(VENV, os.path.join(g, ".venv"))


def forbidden_marks() -> tuple:
    """Path fragments a sandboxed (blind) agent must never touch: the run's WORK folder, the kit repo, any hub-local folder."""
    marks = [WORK.rstrip("/") + "/", REPO.rstrip("/") + "/"] + [str(v).rstrip("/") + "/" for k, v in HUB.items() if k.endswith(("_root", "_dir", "_texts"))]
    return tuple(dict.fromkeys(marks))


def find_transcript(agent_id: str):
    """The Claude Code transcript of one sub-agent (<agent_id>.output or <agent_id>.jsonl) under TRANSCRIPT_ROOTS, newest first; None if absent."""
    hits = []
    for root in TRANSCRIPT_ROOTS:
        if not os.path.isdir(root):
            continue
        for dp, _dn, fns in os.walk(root):
            for fn in fns:
                if fn in (f"{agent_id}.output", f"{agent_id}.jsonl", f"agent-{agent_id}.jsonl"):
                    hits.append(os.path.join(dp, fn))
    return max(hits, key=os.path.getmtime) if hits else None


def resolved() -> dict:
    return {"REPO": REPO, "WORK": WORK, "SANDBOX_BASE": SANDBOX_BASE, "VENV": VENV, "SLOTS_DIR": SLOTS_DIR,
            "TRANSCRIPT_ROOTS": TRANSCRIPT_ROOTS, "CATALOGS": CATALOGS, "CONFIG": CONFIG, "PROMPTS": PROMPTS,
            "HUB keys": sorted(HUB)}


def assignment() -> dict:
    """The person's assignment (written by the hub): WORK/assignment.json = {"corpus_id", "person", "files": [file specs]}."""
    import json
    p = os.path.join(WORK, "assignment.json")
    if not os.path.exists(p):
        raise RuntimeError(f"no assignment at {p}: the hub gives you assignment.json; copy it there")
    return json.load(open(p))


WARMUP_SPECS = {"Core HR": {"genre": "operations memo", "industry": "bus operator", "countries": ["United Kingdom"]},
                "General Ledger": {"genre": "finance setup note", "industry": "timber merchant", "countries": ["United Kingdom"]},
                "Absence Management": {"genre": "HR setup note", "industry": "joinery manufacturer", "countries": ["United Kingdom"]}}
WARMUP_SPEC = dict({"file_no": "W00", "source_type": "warm_up", "format": "txt", "writer": "claude"}, **WARMUP_SPECS[MODULE])   # 27 Nov: per module


def spec(n: str) -> dict:
    if n == "W00":                      # the kit's warm-up (skill stage 0b): the fixed warm-up document, labelled by the pass-2 reader
        return dict(WARMUP_SPEC)
    for f in assignment()["files"]:
        if f["file_no"] == n:
            return f
    raise RuntimeError(f"file {n} is not in your assignment")


VIEWS = ("full", "names_only", "mix")


def view(n: str) -> str:
    """The file's catalog view (user decision 26 Nov, 60:20:20): what the PLANNER sees. Absent = "full" (batch 1, today's method).
    names_only: catalog task names only; mix: task names + the full definitions of the hub-assigned mix tasks; full: the whole catalog."""
    if n == "W00" or not os.path.exists(os.path.join(WORK, "assignment.json")):
        return "full"                   # no assignment: batch-1 / test tooling, the full-catalog method
    v = spec(n).get("catalog_view") or "full"
    if isinstance(v, dict):
        v = "mix" if "mix" in v else "full"
    if v not in VIEWS:
        raise RuntimeError(f"file {n}: unknown catalog_view {v!r} (one of {VIEWS})")
    return v


def mix_tasks(n: str) -> list:
    """The task names whose full catalog definitions a mix planner sees (assignment {"catalog_view": "mix", "mix_tasks": [...]})."""
    s = spec(n)
    v = s.get("catalog_view")
    out = (v.get("mix") if isinstance(v, dict) else None) or s.get("mix_tasks") or []
    return [str(x).strip() for x in out]


def seed(n: str) -> str:
    """The plan seed: '<corpus_id>:<file_no>' (corpus_id is per person and batch, from the assignment)."""
    return f"{assignment()['corpus_id']}:{n}"
