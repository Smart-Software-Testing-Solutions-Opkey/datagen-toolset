import csv
import os
import sys

pass  # kit: sys.path is set in conftest.py
import judge as J  # noqa: E402


def test_sample_and_judge(tmp_path):
    p = tmp_path / "s.csv"
    with open(p, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["task", "record_key", "file_id", "row", "field", "value", "label", "plan_form", "key_copy"])
        for i in range(20):
            w.writerow(["T", f"R{i}", "S", 0, "City", f"Town{i}", "confirmed" if i % 4 else "reviewed_kept", ["literal", "implied"][i % 2], ""])
    s = J.sample(str(p), 6, "x")
    assert len(s) == 6 and all(r["label"] == "confirmed" for r in s) and {r["plan_form"] for r in s} == {"literal", "implied"}
    answers = iter(['{"verdict": "SUPPORTED", "quote": "q"}', 'no json', '{"verdict": "NOT_SUPPORTED", "quote": ""}'] + ['{"verdict":"SUPPORTED"}'] * 3)
    res = J.judge(s, "doc", lambda m: next(answers))
    sm = J.summary(res)
    assert sm["judged"] == 6 and sm["disagree"] == 2 and sm["unparsed"] == 1 and len(sm["to_claude_review"]) == 2
