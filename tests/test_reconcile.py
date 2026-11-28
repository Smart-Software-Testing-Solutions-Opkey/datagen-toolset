"""Reconciler v2: items 3 (plan-only -> blind review, confirmed share), 4 (no deletion of stated values; conflicts A/B/mask), 5 (paired
record review), row-alignment fix, link copies, blind queue."""
import csv
import json
import os
import sys

import pytest

pass  # kit: sys.path is set in conftest.py
import lib  # noqa: E402
import planner as PL  # noqa: E402
import reconcile as R  # noqa: E402

S2F = lambda t, s: PL.cat().sec[(t, s)]
LD = "Location Details"


def fact(fid, rid, field, value, sec=LD, row=0, **k):
    return dict({"fid": fid, "rid": rid, "catalog_section": sec, "row": row, "field": field, "value": value, "form": "literal",
                 "surface": value, "distance": "row"}, **k)


PLAN = {"records": [{"rid": "R1", "task": "Manage Locations", "key": "Quorvane Mill 2", "identity_variants": ["QM2"]},
                    {"rid": "R2", "task": "Manage Locations", "key": "Quorvane Depot", "identity_variants": []},
                    {"rid": "R3", "task": "Manage Locations", "key": "Quorvane Dye House", "identity_variants": ["DH"]}],
        "facts": [fact("F1", "R1", "City", "Rochdale"), fact("F2", "R1", "Effective Start Date", "2027-03-15", form="normalised", surface="15th March 2027"),
                  fact("F3", "R1", "Postal Code", "OL16 1AA"), fact("F6", "R2", "City", "Bury"), fact("F8", "R3", "City", "Heywood")],
        "facts_writer_dropped": [fact("F9", "R1", "Address Line 1", "Canal Wharf Road")], "dropped_by_writer": ["F9"]}


def key(recs):
    return {"categories": [{"CategoryID": "c", "CategoryName": "c", "tasks": [{"TaskID": "t", "TaskName": "Manage Locations", "records": recs}]}]}


P2 = key([{"record_key": "QM2", "files": {LD: [{"City": "Rochdale", "Effective Start Date": "15/03/2027", "Postal Code": "OL16 1AB",
                                                 "Address Line 2": "Unit 4"}]}},
          {"record_key": "Quorvane Showroom", "files": {LD: [{"City": "Leeds"}]}},
          {"record_key": "The dye works", "files": {LD: [{"City": "Heywood"}]}}])


def test_classes_plan_only_goes_to_review_and_writer_dropped_is_kept():
    rec = R.reconcile(PLAN, P2, S2F)
    c = rec["counts"]
    # confirmed: City, Start Date (R1), City Heywood matched by value overlap (R3 'The dye works');
    # conflict: Postal Code; pass2_only: Address Line 2, Showroom City; plan_only: Bury (R2), Canal Wharf Road (writer-dropped F9)
    assert c == {"confirmed": 3, "conflict": 1, "pass2_only": 2, "plan_only": 2}, c
    assert any(it.get("writer_dropped") for it in rec["items"] if it["cls"] == "plan_only")
    assert len(rec["queue"]) == 5


def test_conflict_cannot_be_dropped_and_shares_are_separate():
    rec = R.reconcile(PLAN, P2, S2F)
    conflict = next(it for it in rec["queue"] if it["cls"] == "conflict")
    with pytest.raises(ValueError):
        R.apply_verdicts(rec, {it["id"]: {"verdict": "drop"} for it in rec["queue"]})
    v = {it["id"]: ({"verdict": "plan", "quote": "OL16 1AA"} if it is conflict else
                    {"verdict": "keep", "quote": "q"} if it["cls"] == "plan_only" else
                    {"verdict": "drop"} if it["p2_key"] == "Quorvane Showroom" else {"verdict": "mask"}) for it in rec["queue"]}
    fin = R.apply_verdicts(rec, v)
    assert fin["counts"] == {"confirmed": 3, "reviewed_kept": 3, "masked": 1, "dropped": 1}
    assert fin["confirmed_share"] == round(3 / 7, 4) and fin["masked_share"] == round(1 / 7, 4)


def test_blind_queue_round_trip_and_verdict_vocabulary():
    rec = R.reconcile(PLAN, P2, S2F)
    q, priv = R.export_queue(rec, PLAN, "x")
    assert all("plan" not in json.dumps(x) for x in q)
    two = next(x for x in q if len(x["candidates"]) == 2)
    pick = "A" if two["candidates"][0] == "OL16 1AA" else "B"
    blind = {x["id"]: ({"verdict": pick, "quote": "q"} if x is two else {"verdict": "keep", "quote": "q"}) for x in q}
    fin = R.apply_verdicts(rec, R.import_verdicts(blind, priv))
    kept = {it["cell"][2]: it["value"] for it in fin["final"] if it["label"] == "reviewed_kept"}
    assert kept["Postal Code"] == "OL16 1AA" and kept["Address Line 1"] == "Canal Wharf Road"
    with pytest.raises(ValueError):
        R.import_verdicts({two["id"]: {"verdict": "drop"}}, priv)                 # two candidates: A, B or mask only


def test_paired_record_review_forces_a_pair():
    plan = dict(PLAN, facts=[fact("F6", "R2", "City", "Bury"), fact("F7", "R2", "Postal Code", "BL9 0XY"),
                             fact("F10", "R2", "Address Line 1", "Mill Road")], facts_writer_dropped=[],
                records=PLAN["records"][1:2])
    p2 = key([{"record_key": "Bury depot", "files": {LD: [{"City": "Bury", "Postal Code": "BL9 0XZ", "Address Line 1": "Mill Lane"}]}}])
    pq = R.pair_queue(plan, p2, S2F)
    assert len(pq) == 1 and pq[0]["record_1"]["name"] == "Bury depot"
    rec0 = R.reconcile(plan, p2, S2F)
    assert rec0["counts"].get("confirmed", 0) == 0                                 # 1 of 3 values overlap: below the 50% match bar
    rec = R.reconcile(plan, p2, S2F, forced=R.forced_pairs(pq, {pq[0]["id"]: {"verdict": "same"}}))
    assert rec["counts"] == {"confirmed": 1, "conflict": 2}, rec["counts"]


def test_row_alignment_never_mixes_unrelated_rows():
    plan = {"records": [{"rid": "R1", "task": "Manage Locations", "key": "QM2", "identity_variants": []}],
            "facts": [fact("F1", "R1", "Effective Start Date", "2027-01-01", sec="Location Extra Information", row=0),
                      fact("F2", "R1", "Effective Start Date", "2027-06-01", sec="Location Extra Information", row=1)]}
    p2 = key([{"record_key": "QM2", "files": {"Location Extra Information": [{"Effective Start Date": "2027-06-01"},
                                                                             {"Effective Start Date": "2028-01-01"}]}}])
    rec = R.reconcile(plan, p2, S2F)
    assert rec["counts"] == {"confirmed": 1, "pass2_only": 1, "plan_only": 1}, rec["counts"]      # never a 2027-01-01 vs 2028-01-01 conflict


def test_link_copies_on_both_sides_are_confirmed():
    plan = {"records": [{"rid": "R1", "task": "Manage Locations", "key": "Quorvane Mill 2", "identity_variants": []}],
            "facts": [fact("F1", "R1", "Code", "QM2"), fact("F2", "R1", "Location Set", "UK Set"),
                      fact("F3", "R1", "Effective Start Date", "2027-01-01", sec="Location Extra Information")]}
    p2 = key([{"record_key": "Quorvane Mill 2", "files": {LD: [{"Code": "QM2", "Location Set": "UK Set"}],
                                                           "Location Extra Information": [{"Effective Start Date": "2027-01-01", "Code": "QM2",
                                                                                           "Location Set": "UK Set"}]}}])
    rec = R.reconcile(plan, p2, S2F)
    assert rec["counts"] == {"confirmed": 5}, rec["counts"]
    assert sum(1 for it in rec["items"] if it.get("link")) == 2


def test_emit_sidecar_columns(tmp_path):
    rec = R.reconcile(PLAN, P2, S2F)
    v = {it["id"]: ({"verdict": "plan", "quote": "q"} if it["cls"] == "conflict" else {"verdict": "keep", "quote": "q"}) for it in rec["queue"]}
    fin = R.apply_verdicts(rec, v)
    stem = str(tmp_path / "001_x__core_hr")
    R.emit(fin, PLAN, lib.catalog("Core HR").tasks, stem, "001_x.docx", S2F)
    side = list(csv.DictReader(open(stem + "_sidecar.csv")))
    assert {r["label"] for r in side} == {"confirmed", "reviewed_kept"}
    assert any(r["identity_variants"] == "QM2" for r in side) and any(r["writer_dropped"] == "Y" for r in side)


def test_reference_field_conflict_settled_for_the_name():
    plan = {"records": [{"rid": "R1", "task": "Manage Departments", "key": "Glass Cutting", "identity_variants": []}],
            "facts": [fact("F1", "R1", "Location", "Sheffield Processing Plant", sec="Header")]}
    p2 = {"categories": [{"CategoryID": "c", "CategoryName": "c", "tasks": [{"TaskID": "t", "TaskName": "Manage Departments", "records": [
        {"record_key": "Glass Cutting", "files": {"Header": [{"Location": "SHFP"}]}}]}]}]}
    if not R.is_reference_field("Manage Departments", "Header", "Location"):
        pytest.skip("catalog field is not a dynamic dropdown")
    rec = R.reconcile(plan, p2, S2F)
    text = "Location register\\nSHFP | Sheffield Processing Plant | Sheffield\\nGlass Cutting | SHFP"
    auto = R.convention_verdicts(rec, text)
    assert len(auto) == 1 and next(iter(auto.values()))["verdict"] == "plan"
    fin = R.apply_verdicts(rec, auto)
    assert fin["counts"]["convention"] == 1 and fin["final"][0]["value"] == "Sheffield Processing Plant"
    assert R.convention_verdicts(rec, "no definition line here") == {}


def test_multi_parent_links_align_by_plan_row():
    """Two payment methods in one record: child rows pair with the root rows of the link chain by the plan's row number."""
    import reconcile as RC
    F = lambda fid, sec, row, field, v: {"fid": fid, "rid": "R1", "catalog_section": sec, "row": row, "field": field, "value": v}
    plan = {"records": [{"rid": "R1", "task": "Organization Payment Methods", "key": "X LDG"}],
            "facts": [F("F1", "Create Organization Payment Method", 0, "Name", "A Method"),
                      F("F2", "Create Organization Payment Method", 1, "Name", "B Method"),
                      F("F3", "Create Payment Source", 0, "Payment Source Name", "Source A"),
                      F("F4", "Create Payment Source", 1, "Payment Source Name", "Source B")]}
    out = RC.plan_records(plan, lambda t, s: s)
    cells = out["R1"]["cells"]
    assert cells[("Create Payment Source", 0, "Name")] == "A Method"
    assert cells[("Create Payment Source", 1, "Name")] == "B Method"
