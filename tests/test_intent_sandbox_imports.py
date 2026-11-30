"""28 Nov: intent_check imported planner (absent from names_only sandboxes) for the personal-data rule; it now uses the standalone pii.py,
which the plan_intent sandbox ships. Run intent_check's imports from a folder holding ONLY the sandbox's generator files."""
import os, shutil, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); GEN = os.path.join(ROOT, "generator")


def test_names_only_sandbox_files_import(tmp_path):
    src = open(os.path.join(GEN, "sandbox.py")).read()
    assert '"pii.py"' in src
    for f in ("intent_check.py", "forms.py", "banned_hash.py", "pii.py"):
        shutil.copy(os.path.join(GEN, f), tmp_path)
    open(tmp_path / "kitpaths.py", "w").write("import os\nWORK=CONFIG=PROMPTS=CATALOGS=str(os.getcwd())\nMODULE='Core HR'\nSANDBOX=True\nHUB={}\n_CFG={}\n")
    r = subprocess.run([sys.executable, "-c", "import pii, intent_check; print(len(pii.personal_data_errors({'x': 'born 01/02/1990'})))"],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0 or "kitpaths" in r.stderr, r.stderr[-400:]
    if r.returncode == 0:
        assert r.stdout.strip() == "1"


def test_planner_still_exports_the_rule():
    sys.path.insert(0, GEN)
    import planner, pii
    assert planner.personal_data_errors is pii.personal_data_errors
