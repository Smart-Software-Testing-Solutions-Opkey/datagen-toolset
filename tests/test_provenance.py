import json
import os
import sys

import pytest

pass  # kit: sys.path is set in conftest.py
import provenance as PV  # noqa: E402


def test_row_provenance_requires_every_field():
    full = {k: "x" for k in PV.ROW_FIELDS}
    full["label_classes"] = {"confirmed": 1}
    assert PV.row_provenance_ok(full) == []
    part = dict(full, rag_id="", teacher_run=None)
    assert set(PV.row_provenance_ok(part)) == {"rag_id", "teacher_run"}


def test_one_prompt_per_dataset():
    rows = [{"provenance": {"system_prompt_sha": "c1715d52"}}] * 3
    assert PV.one_prompt(rows) == "c1715d52"
    with pytest.raises(ValueError):
        PV.one_prompt(rows + [{"provenance": {"system_prompt_sha": "deadbeef"}}])


def test_freeze_and_verify(tmp_path, monkeypatch):
    monkeypatch.setattr(PV, "ROOT", str(tmp_path))
    (tmp_path / "docs").mkdir(); (tmp_path / "ground_truth").mkdir()
    (tmp_path / "docs" / "901_a.docx").write_text("doc")
    (tmp_path / "ground_truth" / "901_a__core_hr.json").write_text("{}")
    vid = PV.freeze("pilotT", ["901"], changelog="first")
    assert vid.startswith("adp-corehr-i-pilotT-") and PV.verify_frozen("pilotT") == []
    (tmp_path / "ground_truth" / "901_a__core_hr.json").write_text('{"edited": 1}')
    assert PV.verify_frozen("pilotT") == ["ground_truth/901_a__core_hr.json"]
    with pytest.raises(FileExistsError):
        PV.freeze("pilotT", ["901"])


def test_transcript_leakage(tmp_path):
    t = tmp_path / "t.jsonl"
    ev = [{"message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "/x/ROOT/docs/001_a.docx"}}]}},
          {"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "cat /x/ROOT/plans/001.plan.json"}}]}},
          {"message": {"content": [{"type": "tool_result", "content": "ls: plans written docs"}]}}]
    t.write_text("\n".join(json.dumps(e) for e in ev))
    hits = PV.leakage_transcript(str(t))
    assert len(hits) == 1 and hits[0]["forbidden"] == "/plans/"


def test_banned_text_check(monkeypatch):
    import banned_hash as BH                                         # 28 Nov: invented banned entries, so no held-out name is in the kit
    d = {"salt": "t", "earlier": {BH.h("t", "zantrel")}, "earlier_codes": {BH.h("t", "ZQX")}, "names": set(), "codes": set(),
         "industry_words": set(), "seeds_used": set()}
    monkeypatch.setattr(BH, "load", lambda: d)
    r = PV.leakage_banned("Our parent Zantrel Group and the ZQX team met in London.")
    assert "Zantrel" in r["fail"] and "ZQX" in r["fail"]


def test_reasoning_quote_stats():
    rows = [{"reasoning": 'It says "Quorvane Mill 2 is in Rochdale" and "something invented here"',
             "messages": [{"content": "L1: Quorvane Mill 2 is in Rochdale"}]}]
    assert PV.reasoning_quote_stats(rows) == {"rows_with_reasoning": 1, "quotes": 2, "quotes_outside_context": 1}


def test_transcript_leakage_allows_own_sandbox(tmp_path):
    t = tmp_path / "t.jsonl"
    sb = "/x/scratch/adp_sandbox/001_review"
    ev = [{"message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": sb + "/reconcile/001/review_queue.json"}}]}},
          {"message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "/x/ROOT/reconcile/001/review_private.json"}}]}}]
    t.write_text("\n".join(json.dumps(e) for e in ev))
    hits = PV.leakage_transcript(str(t), allow_root=sb)
    assert len(hits) == 2 and all("ROOT" in h["input"] for h in hits)     # only the access outside the sandbox (two forbidden marks)


def test_harness_tool_results_reads(tmp_path):
    """Reviewer ruling 27 Nov: own saved output = fine; another agent's / a constructed path = leak (full-id match)."""
    import json, provenance as PV
    def tr(events):
        p = tmp_path / f"t{len(list(tmp_path.iterdir()))}.jsonl"
        with open(p, "w") as fh:
            for e in events:
                fh.write(json.dumps({"type": "x", "message": {"content": [e]}}) + "\n")
        return str(p)
    saved = {"type": "tool_result", "content": "Output too large; saved to /Users/u/.claude/projects/p/s/tool-results/toolu_ABC123.txt"}
    read_own = {"type": "tool_use", "name": "Read", "input": {"file_path": "/Users/u/.claude/projects/p/s/tool-results/toolu_ABC123.txt"}}
    read_other = {"type": "tool_use", "name": "Read", "input": {"file_path": "/Users/u/.claude/projects/p/s/tool-results/toolu_XYZ999.txt"}}
    read_prefix = {"type": "tool_use", "name": "Read", "input": {"file_path": "/Users/u/.claude/projects/p/s/tool-results/toolu_ABC12.txt"}}
    assert PV.harness_reads(tr([saved, read_own])) == []
    assert len(PV.harness_reads(tr([saved, read_other]))) == 1                  # another agent's file
    assert len(PV.harness_reads(tr([read_own]))) == 1                           # constructed before it was ever seen
    assert len(PV.harness_reads(tr([saved, read_prefix]))) == 1                 # a prefix of a seen id is not that id
