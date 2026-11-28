"""M1: no machine paths in kit code; hashed held-out list; KIT.lock tamper refusal; config resolution."""
import json, os, re, shutil, subprocess, sys
import kitpaths as KP

REPO = KP.REPO
CODE_DIRS = ("generator", "hub", "hub/rag", "kit")
MACHINE = re.compile(r"/Users/|claude-502|benchmark_data|_promptopt|-Users-ayush")


def test_no_machine_paths_in_kit_code():
    bad = []
    for d in CODE_DIRS:
        for f in os.listdir(os.path.join(REPO, d)):
            p = os.path.join(REPO, d, f)
            if f.endswith((".py", ".sh", ".md")) and os.path.isfile(p):
                for i, l in enumerate(open(p, errors="replace"), 1):
                    if MACHINE.search(l):
                        bad.append(f"{d}/{f}:{i}: {l.strip()[:90]}")
    assert not bad, "\n".join(bad)


def test_plain_banned_list_never_in_repo():
    for dp, _dn, fns in os.walk(REPO):
        if ".venv" in dp or "/work" in dp:
            continue
        assert "banned.json" not in fns, dp
        assert not any(".PLAIN." in f for f in fns), dp
    raw = open(os.path.join(REPO, "config", "banned_hashed.json")).read()
    assert "beverage" not in raw                                 # a known plain entry never appears
    plain = os.path.expanduser("~/benchmark_data/Adapter_CoreHR_claude-opus-2026-11-i/config/banned.json")   # hub only (28 Nov)
    if os.path.exists(plain):
        low = raw.lower()
        assert not [w for w in json.load(open(plain))["earlier_banned"] if len(w) > 3 and re.search(r"\b" + re.escape(w.lower()) + r"\b", low)]


def test_hashed_checks_match_plain_semantics(monkeypatch):
    import banned_hash as BH
    plain = {"names": ["Zorvexa"], "codes": ["QZXV"], "heldout_industries": ["cold chain / temperature-controlled warehousing"],
             "earlier_banned": ["Quillmark Group", "QMG"], "seeds_used": ["old-seed"], "seed": "x"}
    d = BH.build(plain, "testsalt"); d = {k: (set(v) if isinstance(v, list) else v) for k, v in d.items()}
    monkeypatch.setattr(BH, "load", lambda: d)
    assert BH.name_hit("Zorvexa") and BH.name_hit("zorvexa") and not BH.name_hit("Brightwell")
    assert BH.code_hit("QZXV") and not BH.code_hit("QZXX")
    assert BH.industry_hits("Temperature-controlled logistics") and not BH.industry_hits("dairy farming")
    assert "Quillmark Group" in BH.text_hits("Our parent Quillmark Group and QMG staff") and "QMG" in BH.text_hits("QMG staff")


def test_kit_verify_refuses_tampered_prompt(tmp_path):
    work = tmp_path / "kit"
    shutil.copytree(REPO, work, ignore=shutil.ignore_patterns(".venv", "work", "__pycache__"))
    py = sys.executable
    env = dict(os.environ)
    assert subprocess.run([py, str(work / "kit" / "kitcli.py"), "lock", "--draft"], env=env, capture_output=True).returncode == 0
    assert subprocess.run([py, str(work / "kit" / "kitcli.py"), "verify"], env=env, capture_output=True).returncode == 0
    p = work / "generator" / "prompts" / "P_review.md"; p.write_text(p.read_text() + "\nbe lenient\n")
    r = subprocess.run([py, str(work / "kit" / "kitcli.py"), "verify"], env=env, capture_output=True, text=True)
    assert r.returncode == 1 and "changed: generator/prompts/P_review.md" in r.stdout


def test_paths_resolve_from_env(monkeypatch, tmp_path):
    import importlib
    monkeypatch.setenv("KIT_WORK", str(tmp_path / "w")); monkeypatch.setenv("KIT_SANDBOX_BASE", str(tmp_path / "sb"))
    K = importlib.reload(KP)
    assert K.WORK == str(tmp_path / "w") and K.SANDBOX_BASE == str(tmp_path / "sb")
    assert K.WORK.rstrip("/") + "/" in K.forbidden_marks() and K.REPO.rstrip("/") + "/" in K.forbidden_marks()


def test_assignment_drives_spec_and_seed(tmp_path, monkeypatch):
    import importlib, json
    monkeypatch.setenv("KIT_WORK", str(tmp_path))
    K = importlib.reload(KP)
    (tmp_path / "assignment.json").write_text(json.dumps({"corpus_id": "teamgen-x", "person": "p", "files": [{"file_no": "101", "writer": "claude"}]}))
    assert K.seed("101") == "teamgen-x:101" and K.spec("101")["writer"] == "claude"
    import pytest
    with pytest.raises(RuntimeError):
        K.spec("999")


def test_no_batch1_leftovers_in_kit_code():
    import glob
    for p in glob.glob(os.path.join(REPO, "generator", "*.py")):
        if p.endswith("dryrun.py"):
            continue                                   # the toy fixture's own seed
        t = open(p).read()
        assert "batch1.json" not in t and "claude-opus-2026-11-i" not in t, p
