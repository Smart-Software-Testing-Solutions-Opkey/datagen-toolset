"""29 Nov: submit's report.md reads the agent transcript; when the path recorded at collect is gone it is found again by agent id."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kit"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import submit as SU


def test_missing_path_falls_back_to_agent_id(tmp_path, monkeypatch):
    t = tmp_path / "agent-abc.jsonl"
    t.write_text(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "final words"}]}}) + "\n")
    monkeypatch.setattr(SU.KP, "find_transcript", lambda aid: str(t) if aid == "abc" else None)
    assert SU.final_reply(str(tmp_path / "gone.output"), "abc") == "final words"
    assert SU.final_reply(str(t)) == "final words"
