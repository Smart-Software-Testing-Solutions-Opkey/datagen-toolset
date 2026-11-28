"""27 Nov (153): coverage_review.apply resolves a reader's row NAME to the row that carries it, and a re-apply is idempotent."""
import csv, json, os
import coverage_review as CR


def _setup(tmp_path, monkeypatch):
    work = tmp_path / "work"; acc = work / "accepted" / "s3_900"; acc.mkdir(parents=True)
    key = {"categories": [{"tasks": [{"TaskName": "Checklist Templates", "records": [{"record_key": "C1", "files": {"Tasks": [
        {"Task Name": "Induction"}, {"Task Name": "White card"}]}}]}]}]}
    json.dump(key, open(acc / "900__core_hr.json", "w"))
    with open(acc / "900__core_hr_sidecar.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "value", "label", "value_kind", "scope", "quote", "surface"])
        w.writeheader(); w.writerow({"task": "Checklist Templates", "record_key": "C1", "file_id": "Tasks", "row": "0", "field": "Task Name", "value": "Induction"})
    sb = tmp_path / "audit" / "s3_900" / "coverage_review"; sb.mkdir(parents=True)
    (sb / "document.txt").write_text("White card - the card is copied.\nInduction - nobody passes the gate.")
    json.dump([{"id": "V0", "task": "Checklist Templates", "record": "C1", "section": "Tasks", "row": "White card", "field": "Description", "value": "the card is copied"},
               {"id": "V1", "task": "Checklist Templates", "record": "C1", "section": "Tasks", "row": "Induction", "field": "Description", "value": "nobody passes the gate"}],
              open(sb / "queue.json", "w"))
    json.dump({"V0": {"verdict": "add", "quote": "the card is copied", "value": "the card is copied"},
               "V1": {"verdict": "add", "quote": "nobody passes the gate", "value": "nobody passes the gate"}}, open(sb / "verdicts.json", "w"))
    monkeypatch.setattr(CR.KP, "WORK", str(work)); monkeypatch.setattr(CR, "_adir", lambda fid: str(tmp_path / "audit" / fid))
    return acc


def test_named_rows_resolve_and_reapply_is_idempotent(tmp_path, monkeypatch):
    acc = _setup(tmp_path, monkeypatch)
    applied, skipped = CR.apply("s3_900")
    assert sorted(applied) == ["V0", "V1"] and not skipped
    rows = json.load(open(acc / "900__core_hr.json"))["categories"][0]["tasks"][0]["records"][0]["files"]["Tasks"]
    assert rows[1]["Description"] == "the card is copied" and rows[0]["Description"] == "nobody passes the gate"
    applied, skipped = CR.apply("s3_900")
    assert sorted(applied) == ["V0", "V1"] and not skipped


def test_record_name_as_row_on_a_one_row_section(tmp_path, monkeypatch):
    acc = _setup(tmp_path, monkeypatch)
    sb = tmp_path / "audit" / "s3_900" / "coverage_review"
    key = json.load(open(acc / "900__core_hr.json"))
    key["categories"][0]["tasks"][0]["records"].append({"record_key": "TRU A", "files": {"Classification": [{}]}})
    json.dump(key, open(acc / "900__core_hr.json", "w"))
    json.dump([{"id": "V0", "task": "Checklist Templates", "record": "TRU A", "section": "Classification", "row": "TRU A", "field": "Tax Reporting Unit", "value": "Yes"}],
              open(sb / "queue.json", "w"))
    (sb / "document.txt").write_text("TRU A is a tax reporting unit: Yes")
    json.dump({"V0": {"verdict": "add", "quote": "TRU A is a tax reporting unit", "value": "Yes"}}, open(sb / "verdicts.json", "w"))
    applied, skipped = CR.apply("s3_900")
    assert applied == ["V0"] and not skipped
