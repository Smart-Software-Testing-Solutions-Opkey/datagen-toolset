import os
import sys

pass  # kit: sys.path is set in conftest.py
import completeness as CM  # noqa: E402
import dryrun as D  # noqa: E402
import plancheck as PC  # noqa: E402
import planner as PL  # noqa: E402
import reconcile as RC  # noqa: E402
import writers_v2 as W  # noqa: E402


def checked():
    blocks = {"blocks": D.fake_writer(D.PLAN)}
    text = W.blocks_to_text(blocks["blocks"])
    return PC.apply(D.PLAN, PC.check(D.PLAN, blocks, text)), blocks, text


def test_writer_added_facts_merge_and_confirm_against_pass2():
    pc, blocks, text = checked()
    added = [{"task": "Manage Locations", "record": "QM2", "record_names": ["QM2"], "section": "Location Details", "row": 0,
              "field": "Code", "value": "QM2", "form": "literal", "surface": "QM2", "quote": "Quorvane Mill 2 | QM2"},          # writer added a code
             {"task": "Manage Locations", "record": "Quorvane Dye House", "section": "Location Details", "row": 0, "field": "City",
              "value": "Bury", "surface": "Bury", "quote": "Bury"},                                                              # already planned
             {"task": "Manage Locations", "record": "QM2", "section": "Location Details", "row": 0, "field": "Status", "value": "Live",
              "surface": "QM2", "quote": "QM2"},                                                                                 # invalid option
             {"task": "Manage Locations", "record": "QM2", "section": "Location Details", "row": 0, "field": "Postal Code",
              "value": "XX1", "surface": "XX1", "quote": "nowhere"},                                                             # not in text
             {"task": "Manage Locations", "record": "QM2", "section": "Location Extra Information", "row": 0, "field": "Code",
              "value": "QM2", "surface": "QM2", "quote": "QM2"}]                                                                 # link field
    out, log = CM.merge(pc, added, blocks, text)
    assert log["merged"] == 1 and len(log["skipped"]) == 4, log
    wa = [f for f in out["facts"] if f.get("writer_added")]
    assert wa[0]["field"] == "Code" and wa[0]["measured_distance"] == "row"
    s2f = lambda t, s: PL.cat().sec[(t, s)]
    key = D.fake_pass2(pc)
    key["categories"][0]["tasks"][0]["records"][0]["files"]["Location Details"][0]["Code"] = "QM2"
    assert any(it["cls"] == "confirmed" and it["cell"][2] == "Code" for it in RC.reconcile(out, key, s2f)["items"])
    assert not any(it["cls"] == "pass2_only" and it["cell"][2] == "Code" for it in RC.reconcile(out, key, s2f)["items"])


def test_new_record_from_the_text():
    pc, blocks, text = checked()
    added = [{"task": "Manage Locations", "record": "Quorvane Dye House Annex", "record_names": [], "section": "Location Details", "row": 0,
              "field": "City", "value": "Bury", "surface": "Bury", "quote": "Quorvane Dye House | QDH | Bury"}]
    out, log = CM.merge(pc, added, blocks, text)
    assert log["new_records"] == 1 and any(r.get("writer_added") for r in out["records"])


def test_plan_facts_export_is_blind_to_pass2():
    pc, _, _ = checked()
    pf = CM.plan_facts(pc)
    assert {"records", "facts"} == set(pf) and all(set(f) == {"task", "record", "section", "row", "field", "value"} for f in pf["facts"])
