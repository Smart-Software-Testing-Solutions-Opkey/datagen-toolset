"""M3-hub steps 13-15 with a STUB auditor (no model calls): launch sandboxes are blind, results apply by the bar, errors become masks with a
root cause, the canonical key is written and the batch bars pool the ledger."""
import csv, json, os
import pytest

import kitpaths as KP
import pytest
from test_hub_accept import hub, build_handin, SKILL, WE, HUBV  # noqa: F401  (fixture re-used)
pytestmark = pytest.mark.skipif(not (os.path.isdir(WE) and os.path.isdir(HUBV)), reason="skill folder or hub/skill_versions fixture not present (owner machine only; G18)")


def _prep(A, f, accepted_before=0):
    r = A.accept(str(f), "demo", contributor_accepted=accepted_before)
    assert r["verdict"] == "HOLD" and {x["step"] for x in r["findings"]} == {11}, r["findings"]   # step 11: no hub-local lists in tests
    return r


def _stub(base, errors=(), reader_extra=()):
    pkt = json.load(open(os.path.join(base, "precision", "precision_packet.json")))
    rul = {p["id"]: {"ruling": "ok", "quote": "q", "reason": "stated", "correct": ""} for p in pkt}
    for i in errors:
        rul[pkt[i]["id"]] = {"ruling": "wrong_value", "quote": "q", "reason": "stub error", "correct": "x"}
    json.dump({"rulings": rul}, open(os.path.join(base, "precision", "audit.json"), "w"))
    units = json.load(open(os.path.join(base, "coverage", "coverage_units.json")))
    side = list(csv.DictReader(open(os.path.join(base, "precision", "sidecar.csv"))))
    vals = [{"task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": 0, "field": r["field"], "value": r["value"], "quote": ""}
            for r in side]
    reader = {u["unit"]: vals[:] for u in units}
    for u in units:
        reader[u["unit"]] += list(reader_extra)
    json.dump(reader, open(os.path.join(base, "coverage", "coverage_reader.json"), "w"))
    return pkt


def test_launch_sandboxes_are_blind(hub):
    A, f = hub
    r = _prep(A, f)
    L = r["facts"]["launch"]
    cov = set(os.listdir(L["coverage"]["sandbox"])); pre = set(os.listdir(L["precision"]["sandbox"]))
    assert not cov & {"key.json", "sidecar.csv", "negatives.csv", "precision_packet.json"}
    assert {"key.json", "sidecar.csv", "precision_packet.json", "TASK.md", "document.txt", "Core_HR.json"} <= pre
    assert "label" not in open(os.path.join(L["precision"]["sandbox"], "sidecar.csv")).readline()
    assert "private.json" not in pre | cov
    pkt = json.load(open(os.path.join(L["precision"]["sandbox"], "precision_packet.json")))
    assert len(pkt) == min(80, r["facts"]["key_values"])
    assert all(L[k]["est_tokens"] > 0 for k in L)


def test_audit_size_rules():
    import accept_audit as AA
    assert AA.audit_size(0.90, False, 2)[0] == 40
    assert AA.audit_size(0.84, False, 2)[0] == 80
    assert AA.audit_size(0.90, True, 2)[0] == 80
    assert AA.audit_size(0.90, False, 1)[0] == 80


def test_clean_audit_accepts_and_writes_canonical_key(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900"); _stub(base)
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer")
    assert r["verdict"] == "ACCEPT", r
    assert r["facts"]["coverage_adj"] == 1.0 and r["facts"]["error_rate"] == 0.0
    out = r["facts"]["accepted_dir"]; key = json.load(open(os.path.join(out, "900__core_hr.json")))
    assert key["categories"]
    side = list(csv.DictReader(open(os.path.join(out, "900__core_hr_sidecar.csv"))))
    cells = sum(len(row) for c in key["categories"] for t in c["tasks"] for rec in t["records"] for rows in rec["files"].values() for row in rows)
    assert len(side) == cells and r["facts"]["link_copies"] == sum(1 for x in side if x.get("key_copy") == "Y") > 0
    led = json.load(open(os.path.join(KP.WORK, "accepted_ledger.json")))
    assert led[-1]["verdict"] == "ACCEPT" and led[-1]["client"] == "Marrowby Ferries Ltd"
    assert os.path.exists(os.path.join(KP.WORK, "accepted_texts", "demo_900.txt"))
    b = AA.batch_bars()
    assert b["result"] == "PASS" and b["accepted"]["files"] == 1


def test_uncleared_holds_block_apply(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); _stub(AA.adir("demo", "900"))
    assert AA.apply(str(f), "demo")["verdict"] == "HOLD"


def test_too_many_errors_reject(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900"); pkt = _stub(base, errors=range(len(json.load(open(os.path.join(base, "precision", "precision_packet.json")))) // 40 + 1))
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer")
    assert r["verdict"] == "REJECT"
    assert AA.batch_bars()["rejected_files"] == [["demo", "900"]] or AA.batch_bars()["rejected_files"] == [("demo", "900")]


def test_one_error_needs_root_cause_then_is_masked(hub, tmp_path):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900"); pkt = _stub(base, errors=[0])
    assert AA.apply(str(f), "demo", holds_cleared_by="reviewer")["verdict"] == "HOLD"
    rc = tmp_path / "rc.json"; rc.write_text(json.dumps({pkt[0]["id"]: "pass 2 and plan agreed on a misread table cell"}))
    r = AA.apply(str(f), "demo", str(rc), holds_cleared_by="reviewer")
    assert r["verdict"] == "ACCEPT", r
    out = r["facts"]["accepted_dir"]
    m = list(csv.DictReader(open(os.path.join(out, "900__core_hr_masked.csv"))))
    assert any(x["field"] == pkt[0]["field"] and x["plan_value"] == pkt[0]["value"] and "root cause" in x["reason"] for x in m)
    side = list(csv.DictReader(open(os.path.join(out, "900__core_hr_sidecar.csv"))))
    assert not any(s["task"] == pkt[0]["task"] and s["record_key"] == pkt[0]["record"] and s["field"] == pkt[0]["field"] and
                   s["value"] == pkt[0]["value"] and str(s["row"]) == str(pkt[0]["row"]) for s in side)


def test_coverage_candidate_is_reported_and_counted(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); base = AA.adir("demo", "900")
    _stub(base, reader_extra=[{"task": "Manage Locations", "record": "Quayside Terminal", "section": "Location Details", "row": 0,
                               "field": "Description", "value": "main ferry terminal", "quote": ""}])
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer")
    assert r["facts"]["coverage_candidates"] and r["facts"]["coverage_adj"] < 1.0
    assert json.load(open(os.path.join(base, "coverage_candidates.json"))) == r["facts"]["coverage_candidates"]


def test_prepare_never_overwrites_results(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); _stub(AA.adir("demo", "900"))
    with pytest.raises(SystemExit):
        A.accept(str(f), "demo")
