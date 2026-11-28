"""M2 ruling 2: duplicate rows and negcheck hits go to a second blind review; apply merges / masks; HALT only on a bad review output."""
import csv, json, os, importlib
import pytest
import kitpaths as KP

KEY = {"categories": [{"CategoryID": "c", "CategoryName": "C", "tasks": [{"TaskID": "t", "TaskName": "Manage Grade Rates", "records": [
    {"record_key": "Deck", "files": {"Grade Rate Values": [{"Grade Name": "DC1", "Minimum": "28000"}, {"Grade Name": "DC1"},
                                                          {"Grade Name": "DC2", "Minimum": "30000"}]}}]}]}]}
SIDE = [("Grade Rate Values", "0", "Grade Name", "DC1"), ("Grade Rate Values", "0", "Minimum", "28000"), ("Grade Rate Values", "1", "Grade Name", "DC1"),
        ("Grade Rate Values", "2", "Grade Name", "DC2"), ("Grade Rate Values", "2", "Minimum", "30000")]


@pytest.fixture()
def sr(tmp_path, monkeypatch):
    monkeypatch.setattr(KP, "WORK", str(tmp_path))
    for d in ("ground_truth", "reconcile/900", "checks/900"):
        os.makedirs(tmp_path / d)
    (tmp_path / "checks/900/extract.txt").write_text("Deck crew grade DC1 starts at 28,000. Grade DC2 starts at 30,000.")
    stem = tmp_path / "ground_truth" / "900_X__core_hr"
    json.dump(KEY, open(str(stem) + ".json", "w"))
    with open(str(stem) + "_sidecar.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["task", "record_key", "file_id", "row", "field", "value", "label"])
        for s, r, f, v in SIDE:
            w.writerow(["Manage Grade Rates", "Deck", s, r, f, v, "confirmed"])
    with open(str(stem) + "_masked.csv", "w", newline="") as fh:
        csv.writer(fh).writerow(["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value"])
    import second_review as SR
    importlib.reload(SR)
    return SR, str(stem), tmp_path


def test_merge_joins_rows_and_renumbers_sidecar(sr):
    SR, stem, tmp = sr
    assert SR.dup_queue("900") == 1
    q = json.load(open(tmp / "reconcile/900/dup_queue.json")); assert (q[0]["row_a"], q[0]["row_b"]) == (0, 1)
    json.dump({"D000": {"verdict": "merge", "quote": "", "reason": "one grade"}}, open(tmp / "reconcile/900/dup_verdicts.json", "w"))
    r = SR.dup_apply("900"); assert r["ok"] and r["merged"] == 1
    rows = json.load(open(stem + ".json"))["categories"][0]["tasks"][0]["records"][0]["files"]["Grade Rate Values"]
    assert rows == [{"Grade Name": "DC1", "Minimum": "28000"}, {"Grade Name": "DC2", "Minimum": "30000"}]
    side = [(s["row"], s["field"], s["value"]) for s in csv.DictReader(open(stem + "_sidecar.csv"))]
    assert side == [("0", "Grade Name", "DC1"), ("0", "Minimum", "28000"), ("1", "Grade Name", "DC2"), ("1", "Minimum", "30000")]


def test_distinct_needs_a_quote_and_is_then_allowed(sr):
    SR, stem, tmp = sr
    SR.dup_queue("900")
    json.dump({"D000": {"verdict": "distinct", "quote": "", "reason": "two"}}, open(tmp / "reconcile/900/dup_verdicts.json", "w"))
    assert "halt" in SR.dup_apply("900")
    json.dump({"D000": {"verdict": "distinct", "quote": "Deck crew grade DC1 starts at 28,000.", "reason": "two"}}, open(tmp / "reconcile/900/dup_verdicts.json", "w"))
    assert SR.dup_apply("900")["ok"]


def test_missing_verdict_halts(sr):
    SR, stem, tmp = sr
    SR.dup_queue("900"); json.dump({}, open(tmp / "reconcile/900/dup_verdicts.json", "w"))
    assert "verdict missing" in SR.dup_apply("900")["halt"]


def test_negcheck_mask_and_drop(sr):
    SR, stem, tmp = sr
    q = [{"id": "N000", "task": "Manage Grade Rates", "record": "Deck", "section": "Grade Rate Values", "row": 2, "field": "Minimum", "candidates": ["30000"],
          "negative": {"kind": "superseded", "surface": "x"}},
         {"id": "N001", "task": "Manage Grade Rates", "record": "Deck", "section": "Grade Rate Values", "row": 0, "field": "Minimum", "candidates": ["28000"],
          "negative": {"kind": "superseded", "surface": "y"}}]
    json.dump(q, open(tmp / "reconcile/900/negcheck_queue.json", "w"))
    json.dump({"N000": {"verdict": "mask", "quote": "", "reason": "default"}, "N001": {"verdict": "keep", "quote": "nowhere", "reason": "?"}},
              open(tmp / "reconcile/900/negcheck_verdicts.json", "w"))
    assert "quote" in SR.negcheck_apply("900")["halt"]                     # keep without a quote found in the text
    json.dump({"N000": {"verdict": "mask", "quote": "", "reason": "default"}, "N001": {"verdict": "drop", "quote": "", "reason": "no basis"}},
              open(tmp / "reconcile/900/negcheck_verdicts.json", "w"))
    r = SR.negcheck_apply("900"); assert r == {"ok": True, "keep": 0, "drop": 1, "mask": 1}
    rows = json.load(open(stem + ".json"))["categories"][0]["tasks"][0]["records"][0]["files"]["Grade Rate Values"]
    assert "Minimum" not in rows[0] and "Minimum" not in rows[2]
    m = list(csv.DictReader(open(stem + "_masked.csv"))); assert len(m) == 1 and m[0]["plan_value"] == "30000"


def test_bare_reference_drop_rule():
    """Reviewer ruling 27 Nov (file 106): a bare-reference drop passes only record-level and with the name kept as a reference value."""
    import dropcheck as DC
    q = [{"id": "I1", "task": "Manage Job", "record": "Data Centre Technician", "record_names": [], "field": "Name"},
         {"id": "I2", "task": "Manage Positions", "record": "LRP-DCT-014", "record_names": [], "field": "Head Count"}]
    bare = {"verdict": "drop", "reason": "appears only as the Job reference value on the positions"}
    keep = {"verdict": "keep", "reason": "stated"}
    cells = [("Manage Positions", "LRP-DCT-014", "Job", "Data Centre Technician")]
    assert DC.check(q, {"I1": bare, "I2": keep}, cells) == []                                      # record-level, name kept
    assert any("FIELD-level" in p for p in DC.check(q, {"I1": keep, "I2": bare}, cells + [("Manage Positions", "LRP-DCT-014", "Head Count", "3")]))
    assert any("not kept as a reference" in p for p in DC.check(q, {"I1": bare, "I2": keep}, []))   # the reference cell is gone
    assert any("inference reason" in p for p in DC.check(q, {"I1": {"verdict": "drop", "reason": "probably a default"}}, cells))
    assert DC.check(q, {"I1": {"verdict": "drop", "reason": "not stated in the file"}}, cells) == []


def test_c011_open_item_drop_needs_open_marker_on_source_line():
    import dropcheck as DC
    q = [{"id": "I1", "task": "Manage Legal Jurisdictions", "record": "CA Jurisdiction", "record_names": [], "field": "Legal Entity Registration Code",
          "candidates": ["ZA Company Registration Number"]}]
    v = {"I1": {"verdict": "drop", "reason": "only source is A-04, still to be validated (C-011)"}}
    ok_text = "A-04 | Registration code is ZA Company Registration Number | Validated N | to be validated in January"
    bad_text = "A-04 | Registration code is ZA Company Registration Number | Validated Y"
    assert DC.check(q, v, [], text=ok_text) == []
    assert any("no open marker" in p for p in DC.check(q, v, [], text=bad_text))
    table = "ID | Assumption | Owner | Validated (Y/N)\nA-04 | Code is ZA Company Registration Number | ops | N"
    assert DC.check(q, v, [], text=table) == []                                       # (b) status column cell N
    noted = "A-04 | Code is ZA Company Registration Number | ops\nNote: A-04 to be validated in January"
    assert DC.check(q, v, [], text=noted) == []                                       # (c) a line naming the row id is open
    closed = "ID | Assumption | Owner | Validated (Y/N)\nA-04 | Code is ZA Company Registration Number | ops | Y"
    assert any("no open marker" in p for p in DC.check(q, v, [], text=closed))


def test_bare_mention_drop_without_referencing_field_passes():
    import dropcheck as DC
    q = [{"id": "I1", "task": "Manage Legal Authorities", "record": "KRA", "record_names": [], "field": "Name", "candidates": ["KRA"]}]
    v = {"I1": {"verdict": "drop", "reason": "a bare mention: only a name, not its own record"}}
    assert DC.check(q, v, [], ref_tasks={"Manage Job"}) == []                          # no catalog field refers to legal authorities
    assert any("not kept as a reference" in p for p in DC.check(q, v, [], ref_tasks={"Manage Legal Authorities"}))
    import json, kitpaths as KP, os
    rt = DC.referenced_tasks(json.load(open(os.path.join(KP.CATALOGS, "Core_HR.json"))))
    assert "Manage Legal Authorities" not in rt and "Manage Locations" in rt


def test_generic_word_underscore_word_sheet_names_are_not_held_out_marks():
    """Reviewer ruling 27 Nov (file 104): 'sheet:W _ W' is too generic; other skeleton marks are unchanged."""
    import overlap as O
    dist = {("hf", "sheet:W _ W"), ("hf", "sheet:W - W - N"), ("cap", "table N . N W+")}
    new = {("hf", "sheet:W _ W"), ("hf", "sheet:W - W - N"), ("cap", "table N . N W+")}
    assert O.template_hits(new, dist) == [("cap", "table N . N W+"), ("hf", "sheet:W - W - N")]
