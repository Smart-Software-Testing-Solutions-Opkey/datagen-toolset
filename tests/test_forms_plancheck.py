import os
import sys

import pytest

pass  # kit: sys.path is set in conftest.py
import forms as F  # noqa: E402
import plancheck as PC  # noqa: E402


@pytest.mark.parametrize("surface,value", [
    ("22,00,000", "2200000"), ("1.080.000", "1080000"), ("98,500.00", "98500"), ("1 080 000,50", "1080000.5"), ("37.5 hours", "37.5"),
    ("fifteenth of March 2027", "2027-03-15"), ("15 March 2027", "2027-03-15"), ("March 15, 2027", "2027-03-15"), ("15-Mar-27", "2027-03-15"),
    ("15/03/2027", "2027-03-15"), ("5.30 pm", "17:30"), ("17h30", "17:30"), ("9am", "09:00"), ("12:00 am", "00:00"),
    ("Monthly", "monthly")])
def test_normalises_to(surface, value):
    assert F.normalises_to(surface, value)


@pytest.mark.parametrize("surface,value", [("22,00,000", "220000"), ("15/03/2027", "2027-15-03"), ("5.30 pm", "05:30"), ("Weekly", "Monthly")])
def test_normalises_to_rejects(surface, value):
    assert not F.normalises_to(surface, value)


def test_month_first_when_not_dayfirst():
    assert F.date("03/15/2027", dayfirst=False) == "2027-03-15"


def test_short_tokens_need_word_boundary():
    assert F.present("No", F.fold("Answer: No.")) and not F.present("No", F.fold("Notes follow"))


PLAN = {"sections": [{"id": "S1", "source": "policy"}, {"id": "S2", "source": "policy"}, {"id": "S3", "source": "email"}],
        "records": [{"rid": "R1", "task": "Manage Locations", "key": "Brook Lane Depot", "identity_variants": ["BLD-01"]}],
        "facts": [
            {"fid": "F1", "rid": "R1", "field": "City", "value": "Leeds", "form": "literal", "surface": "Leeds", "distance": "row"},
            {"fid": "F2", "rid": "R1", "field": "Postal Code", "value": "LS9 8AB", "form": "literal", "surface": "LS9 8AB", "distance": "section"},
            {"fid": "F3", "rid": "R1", "field": "Effective Start Date", "value": "2027-03-15", "form": "normalised",
             "surface": "fifteenth of March 2027", "distance": "other_source"},
            {"fid": "F4", "rid": "R1", "field": "Country", "value": "United Kingdom", "form": "implied", "surface": "United Kingdom",
             "basis": ["Leeds"], "distance": "other_section"},
            {"fid": "F5", "rid": "R1", "field": "Location Set", "value": "UK Common Set", "form": "code_defined", "code": "UKC",
             "surface": "UK Common Set", "distance": "lookup"},
            {"fid": "F6", "rid": "R1", "field": "Description", "value": "Never written", "form": "literal", "surface": "Never written",
             "distance": "row"}],
        "negatives": [{"nid": "N1", "kind": "superseded", "surface": "Wakefield"}]}
BLOCKS = {"blocks": [
    {"t": "heading", "sid": "S1", "text": "Sites"},
    {"t": "table", "sid": "S1", "headers": ["Site", "City", "Set"], "rows": [["Brook Lane Depot", "Leeds", "UKC"]]},
    {"t": "para", "sid": "S1", "text": "The depot post code is LS9 8AB. It moved from Wakefield last year."},
    {"t": "para", "sid": "S2", "text": "All sites listed are in the United Kingdom."},
    {"t": "table", "sid": "S2", "headers": ["Set code", "Set name"], "rows": [["UKC", "UK Common Set"]]},
    {"t": "email", "sid": "S3", "from": "a", "to": "b", "subject": "Go-live",
     "blocks": [{"t": "para", "text": "The new depot opens on the fifteenth of March 2027."}]}]}


def test_plan_check_presence_basis_and_distance():
    import writers_v2 as W
    text = W.blocks_to_text(BLOCKS["blocks"])
    res = PC.check(PLAN, BLOCKS, text)
    k = {x["fid"]: x for x in res["facts_kept"]}
    assert set(k) == {"F1", "F2", "F3", "F4", "F5"} and [d["fid"] for d in res["facts_dropped"]] == ["F6"]
    assert k["F1"]["measured_distance"] == "row"
    assert k["F2"]["measured_distance"] == "section"
    assert k["F3"]["measured_distance"] == "other_source"
    assert k["F4"]["measured_distance"] == "other_section"
    assert k["F5"]["measured_distance"] == "lookup"
    assert k["F3"]["surface_form"] == "normalised" and k["F1"]["surface_form"] == "literal"
    assert res["negatives"][0]["present"]
    plan2 = PC.apply(PLAN, res)
    assert [f["fid"] for f in plan2["facts"]] == ["F1", "F2", "F3", "F4", "F5"] and plan2["dropped_by_writer"] == ["F6"]


def test_missing_basis_drops_the_fact():
    import writers_v2 as W
    blocks = {"blocks": [b for b in BLOCKS["blocks"] if b.get("sid") != "S1"]}
    res = PC.check(PLAN, blocks, W.blocks_to_text(blocks["blocks"]))
    assert "F4" in [d["fid"] for d in res["facts_dropped"]]      # 'Leeds' (its basis) is gone
