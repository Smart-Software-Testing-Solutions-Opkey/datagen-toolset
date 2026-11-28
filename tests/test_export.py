import json, os
import build_rows as BR


def test_answer_only_export_has_no_reasoning(tmp_path, monkeypatch):
    rows_dir = tmp_path / "rows"; rows_dir.mkdir()
    r = {"row": "positive", "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], "target": "t",
         "teacher": {"reasoning": "secret chain of thought"}, "provenance": {"doc": "x"}}
    (rows_dir / "001.jsonl").write_text(json.dumps(r) + "\n")
    monkeypatch.setattr(BR, "ROOT", str(tmp_path))
    out = tmp_path / "v1.jsonl"
    n = BR.export_answer_only(["001"], str(out))
    rows = [json.loads(l) for l in open(out)]
    assert n == len(rows) == 1
    for x in rows:
        assert "teacher" not in x and "reasoning" not in json.dumps(x)
        assert x["messages"][-1] == {"role": "assistant", "content": "t"}
