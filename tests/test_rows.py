"""Row builder v2: blockers 1-2 (records/values outside the context, unlocated visible values), items 5, 6, 9, 10, empty-row cap."""
import csv
import json
import os
import sys

pass  # kit: sys.path is set in conftest.py
import rows as RB  # noqa: E402

COLS = ["task", "record_key", "file_id", "row", "field", "value", "label", "plan_form", "surface", "basis", "code", "quote",
        "identity_variants", "key_copy"]
T = "Manage Locations"
RAG = [("Sites", 1, "Site | Code | City | Set | Open"),
       ("Sites", 2, "Quorvane Mill 2 | QM2 | Rochdale | UKC | Yes"),
       ("Sites", 3, "Quorvane Dye House | QDH | Bury | UKC | No"),
       ("Sets", 1, "UKC = UK Common Set"),
       ("Sets", 2, "All sites in the register are in England."),
       ("Mail", 1, "The new mill (QM2) opens on"),
       ("Mail", 2, "15th March 2027 as agreed."),
       ("Mail", 3, "Status of every site: Yes")]


def key(tmp, extra_side=(), masked=()):
    stem = str(tmp / "k")
    recs = [{"record_key": "Quorvane Mill 2", "files": {"Location Details": [
        {"City": "Rochdale", "Location Set": "UK Common Set", "Country": "United Kingdom", "Effective Start Date": "2027-03-15",
         "Status": "Active"}]}}]
    json.dump({"categories": [{"CategoryID": "c", "CategoryName": "c", "tasks": [{"TaskID": "t", "TaskName": T, "records": recs}]}]},
              open(stem + ".json", "w"))
    side = [("City", "Rochdale", "literal", "Rochdale", "", "", ""),
            ("Location Set", "UK Common Set", "code_defined", "UK Common Set", "", "UKC", ""),
            ("Country", "United Kingdom", "implied", "United Kingdom", "All sites in the register are in England.", "", ""),
            ("Effective Start Date", "2027-03-15", "normalised", "15th March 2027", "", "", "The new mill (QM2) opens on 15th March 2027"),
            ("Status", "Active", "option_synonym", "Yes", "", "", "Quorvane Mill 2 | QM2 | Rochdale | UKC | Yes")] + list(extra_side)
    with open(stem + "_sidecar.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(COLS)
        for f, v, form, surf, basis, code, quote in side:
            w.writerow([T, "Quorvane Mill 2", "Location Details", 0, f, v, "confirmed", form, surf, basis, code, quote, "QM2", ""])
    with open(stem + "_masked.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value"])
        for m in masked:
            w.writerow([T, "Quorvane Mill 2", m, 0, "X", "", ""])
    return RB.load_key(stem)


HEAD = ("TASK: Manage Locations\nRECORD FIELDS:\n  (section Location Details: x)\n- Location Details|City (String)\n- Location Details|Location Set (D)\n"
        "- Location Details|Country (D)\n- Location Details|Effective Start Date (Date)\n- Location Details|Status (D)\n\n")


def call(keys, rag=None):
    units = {}
    for u, n, t in (rag or RAG):
        if (u, n) in keys:
            units.setdefault(u, []).append(f"L{n}: {t}")
    doc = "\n\n".join(f"## UNIT: {u}\n" + "\n".join(ls) for u, ls in units.items())
    return {"task": T, "_test_sys_ok": True, "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": HEAD + "DOCUMENT (u):\n\n" + doc}]}


ALL = {(u, n) for u, n, _ in RAG}


def test_full_context_every_form_and_cross_unit_implied_pointer(tmp_path):
    recs, side, masked = key(tmp_path)
    t = RB.target_for(call(ALL - {("Mail", 3)}), recs, side, masked, RAG)
    assert t["row"] == "positive", t
    r = t["target"]["records"][0]
    assert r["values"] == {"Location Details|City": "Rochdale", "Location Details|Location Set": "UK Common Set",
                           "Location Details|Country": "United Kingdom", "Location Details|Effective Start Date": "2027-03-15",
                           "Location Details|Status": "Active"}
    assert r["implied"] == {"Location Details|Country": {"unit": "Sets", "line": 2}}     # basis in another unit -> {unit, line}
    assert r["source"] == {"unit": "Sites", "line": 2}


def test_invisible_record_gives_an_empty_target(tmp_path):
    recs, side, masked = key(tmp_path)
    t = RB.target_for(call({("Sites", 1), ("Sites", 3)}), recs, side, masked, RAG)
    assert t["row"] == "empty_target"


def test_blocker1_value_visible_record_not_named_excludes_row(tmp_path):
    recs, side, masked = key(tmp_path)
    rag = [x if x[:2] != ("Mail", 1) else ("Mail", 1, "The new mill opens on") for x in RAG]
    k = (T, "Quorvane Mill 2", "Location Details", "0", "Effective Start Date")
    side2 = dict(side); side2[k] = dict(side[k], quote="The new mill opens on 15th March 2027")
    t = RB.target_for(call({("Mail", 1), ("Mail", 2), ("Sites", 1)}, rag), recs, side2, masked, rag)   # the date is visible, the mill is not named
    assert t["row"] == "excluded_ambiguous"
    assert any("record not named" in a[3] for a in t["ambiguous"])


def test_value_visible_but_unlinked_excludes_row(tmp_path):
    recs, side, masked = key(tmp_path)
    rag = [x if x[:2] != ("Mail", 1) else ("Mail", 1, "The new mill opens on") for x in RAG]
    k = (T, "Quorvane Mill 2", "Location Details", "0", "Effective Start Date")
    side2 = dict(side); side2[k] = dict(side[k], quote="The new mill opens on 15th March 2027")
    t = RB.target_for(call(ALL, rag), recs, side2, masked, rag)        # the mill is named elsewhere, the date never names it
    assert t["row"] == "excluded_ambiguous" and any("not linked" in a[3] for a in t["ambiguous"])


def test_blocker1_short_token_off_record_line_excludes_row(tmp_path):
    recs, side, masked = key(tmp_path)
    k = (T, "Quorvane Mill 2", "Location Details", "0", "Status")
    side2 = dict(side); side2[k] = dict(side[k], quote="Status of every site: Yes")     # the Yes that counts is on a line without the record
    t = RB.target_for(call(ALL), recs, side2, masked, RAG)
    assert t["row"] == "excluded_ambiguous" and any("short token" in a[3] for a in t["ambiguous"])


def test_blocker2_unmatched_value_with_quote_in_context_excludes_row(tmp_path):
    recs, side, masked = key(tmp_path)
    k = (T, "Quorvane Mill 2", "Location Details", "0", "City")
    side2 = dict(side)
    side2[k] = dict(side[k], surface="Rochdale Central", quote="Quorvane Mill 2 | QM2 | Rochdale | UKC | Yes")
    recs["Manage Locations"][0]["rows"][("Location Details", 0)]["City"] = "Rochdale Central"
    t = RB.target_for(call(ALL), recs, side2, masked, RAG)
    assert t["row"] == "excluded_ambiguous" and any("not matched" in a[3] for a in t["ambiguous"])


def test_multiline_quote_and_partial_evidence(tmp_path):
    recs, side, masked = key(tmp_path)
    t = RB.target_for(call({("Sites", 1), ("Sites", 2), ("Mail", 1)}), recs, side, masked, RAG)   # quote spans Mail 1-2; only L1 here
    # the date's own line (Mail 2) is outside the context: correct omission, the row stays positive without it
    assert t["row"] == "positive" and "Location Details|Effective Start Date" not in t["target"]["records"][0]["values"]
    t2 = RB.target_for(call(ALL - {("Mail", 3)}), recs, side, masked, RAG)      # both quote lines in: matched across lines
    assert t2["target"]["records"][0]["values"]["Location Details|Effective Start Date"] == "2027-03-15"


def test_code_without_its_definition_in_context_is_invisible(tmp_path):
    recs, side, masked = key(tmp_path)
    t = RB.target_for(call({("Sites", 1), ("Sites", 2)}), recs, side, masked, RAG)
    vals = t["target"]["records"][0]["values"]
    assert t["row"] == "positive" and "Location Details|Location Set" not in vals and vals["Location Details|City"] == "Rochdale"


def test_identity_written_as_the_context_writes_it(tmp_path):
    recs, side, masked = key(tmp_path)
    rag = [("Sites", 1, "Site code | City"), ("Sites", 2, "QM2 | Rochdale")] + [x for x in RAG if x[0] != "Sites"]
    t = RB.target_for(call(set()) | {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": HEAD +
                      "DOCUMENT (u):\n\n## UNIT: Sites\nL1: Site code | City\nL2: QM2 | Rochdale"}]}, recs, side, masked, rag)
    assert t["row"] == "positive" and t["target"]["records"][0]["identity"] == "QM2"


def test_stale_context_and_system_prompt_are_excluded(tmp_path):
    recs, side, masked = key(tmp_path)
    c = call(ALL)
    c["messages"][1]["content"] = c["messages"][1]["content"].replace("Rochdale |", "Rochdale (old) |")
    assert RB.target_for(c, recs, side, masked, RAG)["row"] == "excluded_stale_context"
    c2 = call(ALL); c2.pop("_test_sys_ok")
    assert RB.target_for(c2, recs, side, masked, RAG)["row"] == "excluded_system_prompt"


def test_masked_section_excludes(tmp_path):
    recs, side, masked = key(tmp_path, masked=["Location Details"])
    assert RB.target_for(call(ALL), recs, side, masked, RAG)["row"] == "excluded_masked"


def test_reasoning_rule():
    tgt = {"records": [{"identity": "QM2", "values": {"Location Details|City": "Rochdale"}}]}
    ctx = "L2: Quorvane Mill 2 | QM2 | Rochdale"
    assert RB.reasoning_ok('The row "Quorvane Mill 2 | QM2 | Rochdale" gives City: Rochdale.', tgt, tgt, ctx)[0]
    assert not RB.reasoning_ok("City: Rochdale", {"records": []}, tgt, ctx)[0]                       # teacher values differ
    assert not RB.reasoning_ok("so City is Bury", tgt, tgt, ctx)[0]                                  # asserts another value
    assert not RB.reasoning_ok('it says "Quorvane Mill 9 is in Leeds"', tgt, tgt, ctx)[0]             # quote outside the context
    assert not RB.reasoning_ok("fine", tgt, {"records": []}, ctx)[0]                                  # empty target


def test_empty_cap():
    rows = [{"row": "positive"}] * 3 + [{"row": "empty_target", "i": i} for i in range(10)]
    out = RB.cap_empty(rows, "s")
    assert sum(r["row"] == "empty_target" for r in out) == 3 and RB.cap_empty(rows, "s") == out


def test_reference_code_as_written_when_definition_not_in_context(tmp_path):
    recs, side, masked = key(tmp_path)
    k = (T, "Quorvane Mill 2", "Location Details", "0", "Location Set")
    side2 = dict(side); side2[k] = dict(side[k], ref_field="Y")
    only_rec = call({("Sites", 1), ("Sites", 2)})                            # 'UKC' at the record, 'UKC = UK Common Set' not in context
    t = RB.target_for(only_rec, recs, side2, masked, RAG)
    assert t["target"]["records"][0]["values"]["Location Details|Location Set"] == "UKC"
    t2 = RB.target_for(call(ALL - {("Mail", 3)}), recs, side2, masked, RAG)   # with the definition: the name
    assert t2["target"]["records"][0]["values"]["Location Details|Location Set"] == "UK Common Set"
