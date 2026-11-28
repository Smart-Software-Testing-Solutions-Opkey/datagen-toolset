"""27 Nov (152/159): a hub clear of an emit judgment-call halt stands when the identical halt recurs."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "kit"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import steps as ST  # noqa: E402

H = "bare-reference record Manage Job / cashier was dropped but its name is not kept as a reference value anywhere in the key"


def _st(*evs):
    return {"log": list(evs)}


def test_identical_halt_after_clear_is_ruled():
    st = _st({"event": "HALT", "reason": f"emit: {H}"}, {"event": "cleared", "by": "tovren", "authorised_by": "reviewer", "was": f"emit: {H}", "reopen": ""})
    r = ST.hub_ruled(st, "emit", {"halt": H})
    assert r and r["authorised_by"] == "reviewer"


def test_different_halt_is_not_ruled():
    st = _st({"event": "cleared", "by": "tovren", "authorised_by": "reviewer", "was": f"emit: {H}", "reopen": ""})
    assert ST.hub_ruled(st, "emit", {"halt": H + "; another"}) is None


def test_reopen_clear_is_not_a_ruling():
    st = _st({"event": "cleared", "by": "tovren", "authorised_by": "reviewer", "was": f"emit: {H}", "reopen": "review"})
    assert ST.hub_ruled(st, "emit", {"halt": H}) is None


def test_only_ruled_steps():
    st = _st({"event": "cleared", "by": "tovren", "authorised_by": "reviewer", "was": f"check: {H}", "reopen": ""})
    assert ST.hub_ruled(st, "check", {"halt": H}) is None


def test_no_clear_no_ruling():
    assert ST.hub_ruled(_st({"event": "HALT", "reason": f"emit: {H}"}), "emit", {"halt": H}) is None
