"""Key-vs-negatives cross-check, run at emit (reviewer, 25 Nov): a kept key cell whose task+field carries a negative of a not-stated kind
(default_not_stated / default_never_stated / required_unstated / N5 / N6), or whose value equals a negative's wrong value for the same
slot, goes to blind review WITH the negative shown.
Known false-positive classes (filtered): (a) a superseded/other-record negative whose wrong value equals the kept value on a DIFFERENT
record (the value is right for its own record); (b) a field-level not-stated negative whose surface names a different value than the
kept one (e.g. 'labour-hire agencies' vs 'Permanent Employee')."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import csv, glob, json, os
import forms as F
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
NOT_STATED = ("default_not_stated", "default_never_stated", "required_unstated", "N5", "N6")


def hits(nnn):
    stem = glob.glob(os.path.join(ROOT, "ground_truth", f"{nnn}_*__{_KP.SUFFIX}.json"))[0][:-5]
    neg = list(csv.DictReader(open(stem + "_negatives.csv"))) if os.path.exists(stem + "_negatives.csv") else []
    side = list(csv.DictReader(open(stem + "_sidecar.csv")))
    vals = {}
    for r in side:
        vals.setdefault((r["task"], r["field"]), set()).add(r["value"].strip().lower())
    rowvals = {}  # (task, record, section, row) -> the row's other stated values, so a blind reviewer can tell which row an item is
    for r in side:
        if r.get("key_copy") != "Y" and r["label"] != "masked":
            rowvals.setdefault((r["task"], r["record_key"], r["file_id"], int(r["row"] or 0)), {}).setdefault(r["field"], r["value"])
    out = []
    for r in side:
        if r.get("key_copy") == "Y" or r["label"] == "masked":
            continue
        for g in neg:
            if g["task"] != r["task"]:
                continue
            if not g.get("field") and g.get("source") == "plan":
                # names_only / mix (26 Nov): an intent negative reading A could not map to a catalog slot is matched by its wrong value
                # (same task, value equal to the trap's surface); a not-stated kind without a slot has nothing to match
                if g["kind"] not in NOT_STATED and g.get("wrong_value_or_surface") and \
                        F.fold(g["wrong_value_or_surface"]) == F.fold(r["value"]) and g["kind"] not in ("superseded", "other_record", "other-record"):
                    out.append({"task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": int(r["row"] or 0), "field": r["field"],
                                "candidates": [r["value"]], "negative": {"kind": g["kind"], "surface": g.get("wrong_value_or_surface"), "matched": "by value"}})
                continue
            if g["field"] != r["field"]:
                continue
            surf = (g.get("wrong_value_or_surface") or "").strip().lower(); val = r["value"].strip().lower()
            rec = (g.get("record") or "").strip()
            if g["kind"] in NOT_STATED:
                others = vals.get((r["task"], r["field"]), set()) - {val}
                if surf and any(o and o in surf for o in others) and val not in surf:
                    continue                                   # (b) the negative names another value of this field
                out.append({"task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": int(r["row"] or 0), "field": r["field"],
                            "candidates": [r["value"]], "negative": {"kind": g["kind"], "surface": g.get("wrong_value_or_surface")}})
            elif surf == val:
                if rec and rec not in (r["record_key"],) and not r["record_key"].startswith(rec):
                    continue                                   # (a) the trap is on another record
                if g["kind"] in ("superseded", "other_record", "other-record"):
                    continue                                   # (a) the final row shares the superseded value
                out.append({"task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": int(r["row"] or 0), "field": r["field"],
                            "candidates": [r["value"]], "negative": {"kind": g["kind"], "surface": g.get("wrong_value_or_surface")}})
    for o in out:  # 27 Nov (reviewer): rows count from 0; show the row's other values (320 row-1 mask was a 1-based misread)
        rv = rowvals.get((o["task"], o["record"], o["section"], o["row"]), {})
        o["row_values"] = {k: v for k, v in rv.items() if k != o["field"]}
    return out
