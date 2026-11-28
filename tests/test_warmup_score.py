"""Hub warm-up scorer: identity variants apply to key rows, neutral cells AND planted cases (M4 dry-run bug, 26 Nov)."""
import csv, os
import pytest

SK = os.path.expanduser("~/Desktop/prefill-datagen-skill/reference/warmup")
KD = os.path.join(SK, "KEY_open_only_after_labelling")
pytestmark = pytest.mark.skipif(not os.path.isdir(KD), reason="skill folder not present")


def _write(p, rows):
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "value"], extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def test_codes_as_record_keys_pass(tmp_path):
    import warmup_score as WS
    rows = [dict(r) for r in csv.DictReader(open(os.path.join(KD, "warmup_key.csv"))) if not r["neutral"]]
    for r in rows:
        if r["identity_variants"] and r["task"] == "Manage Locations":
            r["record_key"] = r["identity_variants"].split(";")[0]          # TB-LD instead of Lochside Depot
    rows += [{"task": "Manage Locations", "record_key": "TB-LD", "file_id": "Location Details", "row": "0", "field": "County", "value": "Argyll"}]
    p = tmp_path / "l.csv"; _write(p, rows)
    r = WS.score(str(p), KD, os.path.join(SK, "catalog_slice.json"))
    assert r["result"] == "PASS", r
    assert r["neutral_skipped"] >= 1


def test_name_only_set_record_is_right_but_a_fuller_one_is_wrong(tmp_path):
    import warmup_score as WS
    rows = [dict(r) for r in csv.DictReader(open(os.path.join(KD, "warmup_key.csv"))) if not r["neutral"]]
    rows.append({"task": "Manage Reference Data Sets", "record_key": "Tarnock Set", "file_id": "Header", "row": "0", "field": "Set Name", "value": "Tarnock Set"})
    p = tmp_path / "l.csv"; _write(p, rows)
    r = WS.score(str(p), KD, os.path.join(SK, "catalog_slice.json"))
    assert r["planted"]["X3"] == "right" and r["result"] == "PASS"                 # v1.2: name-only record is neutral
    rows.append({"task": "Manage Reference Data Sets", "record_key": "Tarnock Set", "file_id": "Header", "row": "0", "field": "Set Code", "value": "TS"})
    _write(p, rows)
    assert WS.score(str(p), KD, os.path.join(SK, "catalog_slice.json"))["planted"]["X3"] == "wrong"
