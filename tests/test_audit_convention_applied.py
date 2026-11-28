"""Reviewer ruling 27 Nov (155): an audit finding root-caused "convention-applied" is not an error and is never masked; a quote_issue
(value right, citation defect) is counted but never masked."""
import csv, json, os
import pytest

from test_hub_accept import hub, WE, HUBV  # noqa: F401  (fixture re-used)
from test_hub_audit import _prep, _stub
pytestmark = pytest.mark.skipif(not (os.path.isdir(WE) and os.path.isdir(HUBV)), reason="skill folder or hub/skill_versions fixture not present (owner machine only; G18)")


def _in_side(out, p):
    side = list(csv.DictReader(open(os.path.join(out, "900__core_hr_sidecar.csv"))))
    return any(s["task"] == p["task"] and s["record_key"] == p["record"] and s["field"] == p["field"] and s["value"] == p["value"]
               and str(s["row"]) == str(p["row"]) for s in side)


def _masked(out):
    return list(csv.DictReader(open(os.path.join(out, "900__core_hr_masked.csv"))))


def test_convention_applied_finding_is_not_an_error_and_not_masked(hub, tmp_path):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900"); pkt = _stub(base, errors=[0, 1])
    rc = tmp_path / "rc.json"
    rc.write_text(json.dumps({pkt[0]["id"]: "convention-applied (C-045): suburb on Address Line 2 when a city follows",
                              pkt[1]["id"]: "convention-applied (C-045): same address"}))
    r = AA.apply(str(f), "demo", str(rc), holds_cleared_by="reviewer")
    assert r["verdict"] == "ACCEPT", r
    assert r["facts"]["precision_errors"] == 0 and set(r["facts"]["convention_applied"]) == {pkt[0]["id"], pkt[1]["id"]}
    out = r["facts"]["accepted_dir"]
    assert _in_side(out, pkt[0]) and _in_side(out, pkt[1])
    assert not any("C-031" == m.get("rule") for m in _masked(out))


def test_quote_issue_is_counted_but_never_masked(hub, tmp_path):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900"); pkt = _stub(base)
    ap = os.path.join(base, "precision", "audit.json"); a = json.load(open(ap))
    a["rulings"][pkt[0]["id"]] = {"ruling": "quote_issue", "quote": "q", "reason": "sidecar row has no quote", "correct": ""}
    json.dump(a, open(ap, "w"))
    rc = tmp_path / "rc.json"; rc.write_text(json.dumps({pkt[0]["id"]: "sidecar evidence: no quote (value correct; citation gap)"}))
    r = AA.apply(str(f), "demo", str(rc), holds_cleared_by="reviewer")
    assert r["verdict"] == "ACCEPT", r
    assert r["facts"]["precision_errors"] == 1 and r["facts"]["quote_only_kept"] == [pkt[0]["id"]]
    out = r["facts"]["accepted_dir"]
    assert _in_side(out, pkt[0])
    assert not any(m.get("rule") == "C-031" for m in _masked(out))


def test_real_error_is_still_masked(hub, tmp_path):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900"); pkt = _stub(base, errors=[0])
    rc = tmp_path / "rc.json"; rc.write_text(json.dumps({pkt[0]["id"]: "a log short form read as the code (reading error)"}))
    r = AA.apply(str(f), "demo", str(rc), holds_cleared_by="reviewer")
    assert r["verdict"] == "ACCEPT" and r["facts"]["precision_errors"] == 1
    out = r["facts"]["accepted_dir"]
    assert not _in_side(out, pkt[0]) and any(m.get("rule") == "C-031" for m in _masked(out))
