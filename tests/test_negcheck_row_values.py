"""Reviewer ruling 27 Nov (GL 320): the negcheck queue counts rows from 0 and shows each item's other row values, so a blind reviewer
cannot misread row 1 as the first row (320 row 1 = 10100 TYPE A was masked as if it were the 10000 header)."""
import csv, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import negcheck as NC
import batch_tasks as BT

COLS = ["task", "record_key", "file_id", "row", "field", "value", "label", "key_copy"]


def _write(tmp, side, neg):
    gt = os.path.join(tmp, "ground_truth"); os.makedirs(gt, exist_ok=True)
    stem = os.path.join(gt, f"320_x__{NC._KP.SUFFIX}")
    open(stem + ".json", "w").write("{}")
    with open(stem + "_sidecar.csv", "w", newline="") as f:
        w = csv.DictWriter(f, COLS); w.writeheader(); [w.writerow(dict(zip(COLS, r))) for r in side]
    with open(stem + "_negatives.csv", "w", newline="") as f:
        w = csv.DictWriter(f, ["source", "kind", "task", "record", "field", "wrong_value_or_surface", "quote"]); w.writeheader(); [w.writerow(g) for g in neg]


def test_items_carry_zero_based_row_values(tmp_path, monkeypatch):
    T = "Manage Chart of Accounts Value Set Values"
    side = [(T, "KBG_ACCOUNT", "Line", "0", "Value", "10000", "stated", ""),
            (T, "KBG_ACCOUNT", "Line", "0", "Description", "FIXED ASSETS", "stated", ""),
            (T, "KBG_ACCOUNT", "Line", "1", "Value", "10100", "stated", ""),
            (T, "KBG_ACCOUNT", "Line", "1", "Description", "Brewhouse Plant & Equipment", "stated", ""),
            (T, "KBG_ACCOUNT", "Line", "1", "Account Type", "Asset", "stated", ""),
            (T, "KBG_ACCOUNT", "Line", "1", "Value Set Code", "KBG_ACCOUNT", "stated", "Y")]
    neg = [{"source": "plan", "kind": "required_unstated", "task": T, "record": "KBG_ACCOUNT", "field": "Account Type",
            "wrong_value_or_surface": "FIXED ASSETS", "quote": ""}]
    _write(str(tmp_path), side, neg); monkeypatch.setattr(NC, "ROOT", str(tmp_path))
    out = NC.hits("320")
    assert len(out) == 1 and out[0]["row"] == 1
    assert out[0]["row_values"] == {"Value": "10100", "Description": "Brewhouse Plant & Equipment"}   # no own field, no key copies


def test_task_text_says_rows_count_from_zero():
    src = open(BT.__file__).read()
    assert "Rows count from 0 within" in src and "`row_values` shows the other values on that row" in src
