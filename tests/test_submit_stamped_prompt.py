"""27 Nov (156/163): submit copies a sandbox-less stage's prompt from the kit version that prepared it."""
import os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, "kit")); sys.path.insert(0, os.path.join(R, "generator"))
import submit as SU  # noqa: E402


def test_stamped_copy_wins(tmp_path, monkeypatch):
    v = tmp_path / "kit-aaaaaaaaaaaa" / "stages"; v.mkdir(parents=True); (v / "write.md").write_text("old prompt")
    monkeypatch.setitem(SU.KP.HUB, "skill_versions_dir", str(tmp_path))
    assert SU.stamped_prompt({"kit": "kit-aaaaaaaaaaaa"}, "write.md", "P_write.md") == str(v / "write.md")


def test_falls_back_to_current(tmp_path, monkeypatch):
    monkeypatch.setitem(SU.KP.HUB, "skill_versions_dir", str(tmp_path))
    assert SU.stamped_prompt({"kit": "kit-bbbbbbbbbbbb"}, "write.md", "P_write.md") == os.path.join(SU.KP.PROMPTS, "P_write.md")
    assert SU.stamped_prompt({}, "write.md", "P_write.md") == os.path.join(SU.KP.PROMPTS, "P_write.md")
