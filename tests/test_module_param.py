"""27 Nov (user priority GL + Absence): the kit is module-parametric. Each module resolves its catalog, key suffix, prompts, warm-up dir,
module config files, genres and conventions; Core HR stays byte-identical. Run in a subprocess per module (kitpaths resolves at import)."""
import json, os, subprocess, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable

PROBE = r'''
import sys, os, json
sys.path.insert(0, "generator"); sys.path.insert(0, "hub")
import kitpaths as KP, lib, intent as I, batch_tasks as BT, sandbox as SB, assign as A
out = {"module": KP.MODULE, "cat": KP.CAT_FILE, "suffix": KP.SUFFIX, "prompts": os.path.basename(KP.PROMPTS), "warm": KP.WARMUP_DIR,
       "fiu": KP.cfg("fields_in_use.json"), "conv": os.path.basename(KP.MODULE_CONVENTIONS) if KP.MODULE_CONVENTIONS else None,
       "tasks": len(I.task_names()), "cat_tasks": len(lib.catalog(KP.MODULE).tasks), "conv_mentions": KP.MODULE in BT.CONV,
       "sb_module": "MODULE = %r" % KP.MODULE in SB.sandbox_kitpaths(), "genres": sorted(A.GENRES),
       "prompt_files": sorted(os.listdir(KP.PROMPTS)), "cfg_exists": os.path.exists(os.path.join(KP.CONFIG, KP.cfg("fields_in_use.json")))
       and os.path.exists(os.path.join(KP.CONFIG, KP.cfg("catalog_compact.json")))}
print(json.dumps(out))
'''


def _probe(module):
    env = dict(os.environ, KIT_MODULE=module)
    env.pop("KIT_TOML", None)
    r = subprocess.run([PY, "-c", PROBE], cwd=REPO, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_core_hr_unchanged():
    p = _probe("Core HR")
    assert p["cat"] == "Core_HR.json" and p["suffix"] == "core_hr" and p["prompts"] == "prompts" and p["warm"] == "warmup"
    assert p["fiu"] == "fields_in_use.json" and p["conv"] is None and p["sb_module"]


def test_general_ledger_and_absence_resolve():
    for mod, cat, suf, conv in (("General Ledger", "General_Ledger.json", "general_ledger", "CONVENTIONS_GL.md"),
                                ("Absence Management", "Absence_Management.json", "absence_management", "CONVENTIONS_AB.md")):
        p = _probe(mod)
        assert p["cat"] == cat and p["suffix"] == suf and p["prompts"] == f"prompts_{suf}" and p["warm"] == f"warmup_{suf}"
        assert p["conv"] == conv and p["conv_mentions"] and p["sb_module"] and p["cfg_exists"]
        assert p["tasks"] == p["cat_tasks"] > 20
        assert "P_pass2.md" in p["prompt_files"] and p["genres"] == ["bundle", "everyday_business", "project_artefact", "system_export"]
        txt = open(os.path.join(REPO, "generator", f"prompts_{suf}", "P_pass2.md")).read()
        assert f"## MODULE: {mod}" in txt and cat in txt and "Core_HR.json" not in txt


def test_work_marker_names_the_module_without_kit_toml(tmp_path):
    """Code run from WORK/_generator (links into the repo, no KIT_TOML) reads WORK/kit_module.txt (GL 308, 27 Nov)."""
    work = tmp_path / "work"; g = work / "_generator"; g.mkdir(parents=True)
    for f in os.listdir(os.path.join(REPO, "generator")):
        if f.endswith(".py"):
            os.symlink(os.path.join(REPO, "generator", f), g / f)
    (work / "kit_module.txt").write_text("General Ledger\n")
    env = {k: v for k, v in os.environ.items() if k not in ("KIT_TOML", "KIT_MODULE")}
    r = subprocess.run([PY, "-c", "import kitpaths as KP; print(KP.MODULE, KP.CAT_FILE)"], cwd=str(g), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "General Ledger General_Ledger.json"


def test_no_hard_coded_core_hr_suffix_in_kit_code():
    """27 Nov (Absence 403): the readings' output check globbed *__core_hr.json. Code (not docs/prompts) must use KP.SUFFIX / KP.CAT_FILE."""
    import re
    bad = []
    for d in ("generator", "hub", "kit"):
        for f in os.listdir(os.path.join(REPO, d)):
            if not f.endswith(".py") or f in ("kitpaths.py", "module_prompts.py", "lib.py"):
                continue
            for i, line in enumerate(open(os.path.join(REPO, d, f)), 1):
                code = line.split("#", 1)[0]
                if re.search(r'["\'][^"\']*(__core_hr|Core_HR\.json)', code) or re.search(r'"module":\s*"Core HR"', code):
                    bad.append(f"{d}/{f}:{i}")
    assert not bad, bad
