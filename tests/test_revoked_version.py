"""Reviewer 28 Nov: a revoked kit version (skill_versions/_revoked/<v>/REVOKED.json) makes hub step 2 REJECT, never HOLD."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub"))
import accept as AC


def test_revoked_version_rejects(tmp_path, monkeypatch):
    root = tmp_path / "skill_versions"; (root / "_revoked" / "kit-dead").mkdir(parents=True)
    (root / "_revoked" / "kit-dead" / "REVOKED.json").write_text(json.dumps({"date": "2026-11-28", "reason": "contained a held-out surname"}))
    monkeypatch.setattr(AC.KP, "HUB", {"skill_versions_dir": str(root)})
    rep = AC.Report()
    AC.s2_prompt_shas(str(tmp_path), rep, "kit-dead")
    assert rep.verdict() == "REJECT" and "REVOKED" in str(rep.__dict__)


def test_unknown_version_still_holds(tmp_path, monkeypatch):
    root = tmp_path / "skill_versions"; root.mkdir()
    monkeypatch.setattr(AC.KP, "HUB", {"skill_versions_dir": str(root)})
    rep = AC.Report()
    AC.s2_prompt_shas(str(tmp_path), rep, "kit-unknown")
    assert rep.verdict() == "HOLD"
