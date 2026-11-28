import os
import sys

pass  # kit: sys.path is set in conftest.py
import overlap as O  # noqa: E402
import writers_v2 as W  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_skeleton_is_client_blind():
    assert O.skeleton("Table 2.1 Legal entities of Tressidor") == O.skeleton("Table 7.3 Grade ladders of Quorvane")
    assert O.skeleton("Page 3 of 9") == "page N of N"


def test_content_overlap():
    a = "one two three four five six seven eight nine ten eleven twelve"
    assert O.content(a, {"x": a})["x"] == 1.0 and O.content(a, {"y": "something else entirely here and there now"})["y"] == 0.0


def test_verdicts():
    assert O.layout_verdict([]) == "pass"
    assert O.layout_verdict([("hf", "W+ - confidential page N of N")]) == "review"
    assert O.layout_verdict([("cap", "table N . N W+")]) == "fail"


def test_writers_v2_files_do_not_hit_heldout_template(tmp_path):
    ref = O.reference_skeletons(ROOT)
    assert ref, "run calibrate_layout.py first"
    blocks = [{"t": "heading", "level": 1, "text": "Org"}, {"t": "table", "caption": "Legal entities and codes", "headers": ["A", "B"],
              "rows": [["x", "y"]] * 3}, {"t": "page_break"}, {"t": "heading", "level": 2, "text": "More"},
              {"t": "table", "caption": "Grades", "headers": ["A"], "rows": [["z"]]}]
    bad = []
    for i in range(40):
        for fmt in ("docx", "pdf"):
            p = str(tmp_path / f"f{i}.{fmt}")
            W.render({"format": fmt, "title": "T", "meta": {"client": "Quorvane", "version": "1.2", "date": "1 Nov 2026"}, "blocks": blocks},
                     p, seed=f"s{i}")
            v = O.layout_verdict(O.template_hits(O.signature(p), ref))
            if v == "fail":
                bad.append((i, fmt, O.template_hits(O.signature(p), ref)))
    assert not bad, bad[:3]
