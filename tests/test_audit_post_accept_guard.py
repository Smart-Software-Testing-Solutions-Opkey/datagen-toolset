"""Reviewer ruling 27 Nov (139): a re-run of apply-audit never silently overwrites logged post-accept edits - it HOLDs unless asked to
replay them; ruling masks are replayed; manual (.bak) edits need a named person who redid them."""
import csv, json, os, shutil
import pytest

from test_hub_accept import hub, WE, HUBV  # noqa: F401  (fixture re-used)
from test_hub_audit import _prep, _stub
pytestmark = pytest.mark.skipif(not (os.path.isdir(WE) and os.path.isdir(HUBV)), reason="skill folder or hub/skill_versions fixture not present (owner machine only; G18)")


def _accept(AA, f):
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer")
    assert r["verdict"] == "ACCEPT", r
    return r["facts"]["accepted_dir"]


def _ruling_mask(out):
    """a post-accept ruling mask (like C-047): drop one sidecar cell and log it in masked.csv with its rule"""
    sp = os.path.join(out, "900__core_hr_sidecar.csv"); side = list(csv.DictReader(open(sp))); cols = list(side[0].keys())
    x = next(r for r in side if r.get("key_copy") != "Y")
    mp = os.path.join(out, "900__core_hr_masked.csv"); m = list(csv.DictReader(open(mp)))
    mcols = ["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value", "reason", "rule"]
    m.append({"task": x["task"], "record_key": x["record_key"], "file_id": x["file_id"], "row": x.get("row") or "0", "field": x["field"],
              "plan_value": x["value"], "pass2_value": "", "reason": "test ruling", "rule": "C-047"})
    with open(mp, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=mcols); w.writeheader(); w.writerows([{c: r.get(c, "") for c in mcols} for r in m])
    return x


def _has(out, x):
    side = list(csv.DictReader(open(os.path.join(out, "900__core_hr_sidecar.csv"))))
    return any(r["task"] == x["task"] and r["record_key"] == x["record_key"] and r["file_id"] == x["file_id"] and r["field"] == x["field"]
               and str(r.get("row") or "0") == str(x.get("row") or "0") for r in side)


def test_rerun_holds_when_post_accept_edits_exist_then_replays_masks(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); _stub(AA.adir("demo", "900")); out = _accept(AA, f)
    x = _ruling_mask(out)
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer")
    assert r["verdict"] == "HOLD" and any("post-accept edits" in s for s in r["findings"])
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer", replay=True)
    assert r["verdict"] == "ACCEPT", r
    assert r["facts"]["post_accept_replayed"]["rule_masks"] == 1
    assert not _has(out, x)
    assert any(m["rule"] == "C-047" for m in csv.DictReader(open(os.path.join(out, "900__core_hr_masked.csv"))))


def test_manual_edits_need_a_named_replay(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); _stub(AA.adir("demo", "900")); out = _accept(AA, f)
    kp = os.path.join(out, "900__core_hr.json"); shutil.copy(kp, kp + ".bak-20261127-posrec")
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer", replay=True)
    assert r["verdict"] == "HOLD" and any("manual post-accept edits" in s for s in r["findings"])
    r = AA.apply(str(f), "demo", holds_cleared_by="reviewer", replay=True, manual_replayed_by="reviewer")
    assert r["verdict"] == "ACCEPT" and r["facts"]["post_accept_replayed"]["manual"] == ["20261127-posrec"]


def test_rerun_without_post_accept_edits_is_unchanged(hub):
    A, f = hub
    import accept_audit as AA
    _prep(A, f); _stub(AA.adir("demo", "900")); _accept(AA, f)
    assert AA.apply(str(f), "demo", holds_cleared_by="reviewer")["verdict"] == "ACCEPT"
