"""Dry run, no model calls (v2, after the reviewer's methodology audit): a hand-written toy plan goes through every stage with faults injected
at known places; every stage's counts must equal the injected ones, in every format. Covers blockers 1-2 and items 3-5. Output:
checks/dryrun_report.json."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib  # noqa: E402
import overlap as O  # noqa: E402
import planner as PL  # noqa: E402
import plancheck as PC  # noqa: E402
import reconcile as RC  # noqa: E402
import rows as RB  # noqa: E402
import writers_v2 as W  # noqa: E402

import kitpaths as _KP  # kit: machine paths come from config
ROOT = _KP.WORK

PLAN = {
    "file_no": "D01", "seed": "claude-opus-2026-11-i:dry", "client": {"name": "Quorvane Textiles plc", "industry": "technical textiles",
                                                                      "countries": ["United Kingdom"], "people": ["Odile Quillanet-Fry"]},
    "file": {"source_type": "bundle", "format": "docx", "genres": ["policy extract", "email thread"], "dayfirst": True, "chars_target": 3000},
    "sections": [{"id": "S1", "source": "register", "genre": "site register", "persona": "facilities lead"},
                 {"id": "S2", "source": "register", "genre": "notes", "persona": "facilities lead"},
                 {"id": "S3", "source": "email", "genre": "email", "persona": "HR lead"}],
    "records": [{"rid": "R1", "task": "Manage Locations", "key": "Quorvane Mill 2", "identity_variants": ["QM2"], "appearance": "row"},
                {"rid": "R2", "task": "Manage Locations", "key": "Quorvane Dye House", "identity_variants": ["QDH"], "appearance": "row"}],
    "facts": [
        {"fid": "F1", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "City", "value": "Rochdale", "form": "literal",
         "surface": "Rochdale", "section": "S1", "distance": "row"},
        {"fid": "F2", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "Postal Code", "value": "OL16 1AA",
         "form": "literal", "surface": "OL16 1AA", "section": "S2", "distance": "other_section"},
        {"fid": "F3", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "Effective Start Date", "value": "2027-03-15",
         "form": "normalised", "surface": "15th March 2027", "section": "S3", "distance": "other_source"},
        {"fid": "F4", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "Address Line 1", "value": "Canal Wharf Road",
         "form": "literal", "surface": "Canal Wharf Road", "section": "S1", "distance": "row"},
        {"fid": "F5", "rid": "R2", "catalog_section": "Location Details", "row": 0, "field": "City", "value": "Bury", "form": "literal",
         "surface": "Bury", "section": "S1", "distance": "row"},
        {"fid": "F6", "rid": "R2", "catalog_section": "Location Details", "row": 0, "field": "Status", "value": "Active", "form": "option_synonym",
         "surface": "running normally", "section": "S2", "distance": "other_section"},
        {"fid": "F7", "rid": "R2", "catalog_section": "Location Details", "row": 0, "field": "Postal Code", "value": "BL9 0XY", "form": "literal",
         "surface": "BL9 0XY", "section": "S2", "distance": "section"}],
    "negatives": [{"nid": "N1", "kind": "superseded", "rid": "R1", "field": "City", "surface": "Heywood", "section": "S3"}]}
DROP_BY_WRITER = {"F7"}                                    # injected: the writer leaves this fact out


def fake_writer(plan):
    """Stands in for the writer: every fact but F7, each distant fact naming its record (brief rule since 24 Nov)."""
    return [
        {"t": "heading", "sid": "S1", "level": 1, "text": "Site register"},
        {"t": "table", "sid": "S1", "caption": "Sites", "headers": ["Site", "Code", "Town", "Street"],
         "rows": [["Quorvane Mill 2", "QM2", "Rochdale", "Canal Wharf Road"], ["Quorvane Dye House", "QDH", "Bury", ""]]},
        {"t": "heading", "sid": "S2", "level": 1, "text": "Facilities notes"},
        {"t": "para", "sid": "S2", "text": "Post code for QM2 is OL16 1AA. QDH is running normally after the refit."},
        {"t": "email", "sid": "S3", "from": "Odile Quillanet-Fry", "to": "Facilities", "date": "2 Nov 2026", "subject": "Mill opening",
         "blocks": [{"t": "para", "text": "QM2 opens on 15th March 2027 (we dropped the Heywood option)."}]}]


def fake_pass2(plan_checked):
    """Stands in for pass 2: the kept facts, then injected faults: 1 miss, 1 extra value, 1 conflict, 1 extra record, the code variant as key."""
    recs = {}
    for f in plan_checked["facts"]:
        r = next(x for x in plan_checked["records"] if x["rid"] == f["rid"])
        k = "QM2" if r["rid"] == "R1" else r["key"]
        recs.setdefault(k, {"record_key": k, "files": {"Location Details": [{}]}})["files"]["Location Details"][0][f["field"]] = f["value"]
    del recs["QM2"]["files"]["Location Details"][0]["Address Line 1"]            # miss      -> plan_only -> review
    recs["QM2"]["files"]["Location Details"][0]["Country"] = "United Kingdom"      # extra     -> pass2_only -> review
    recs["QM2"]["files"]["Location Details"][0]["Postal Code"] = "OL16 1AB"        # conflict  -> review (A/B/mask only)
    recs["Heywood Store"] = {"record_key": "Heywood Store", "files": {"Location Details": [{"City": "Heywood"}]}}   # trap read as a record
    return {"categories": [{"CategoryID": "c", "CategoryName": "c", "tasks": [{"TaskID": "t", "TaskName": "Manage Locations",
                                                                              "records": list(recs.values())}]}]}


# expected, item 3/4: Address Line 1 (pass-2 miss) and BL9 0XY (writer dropped, kept for review) are plan_only, never auto-labelled or deleted
EXPECT_RECON = {"confirmed": 4, "conflict": 1, "pass2_only": 2, "plan_only": 2}


def as_rag(text: str):
    """The extracted text as RAG-like lines: one unit per 4 non-empty lines, L-numbers restarting per unit."""
    out, cur, u = [], 0, 1
    for ln in [l for l in text.split("\n") if l.strip()]:
        cur += 1
        out.append((f"part {u}", cur, ln))
        if cur == 4:
            u, cur = u + 1, 0
    return out


HEAD = ("TASK: Manage Locations\nRECORD FIELDS:\n  (section Location Details: x)\n- Location Details|City (String)\n- Location Details|Postal Code (String)\n"
        "- Location Details|Effective Start Date (Date)\n- Location Details|Address Line 1 (String)\n- Location Details|Status (Dropdown)\n"
        "- Location Details|Country (Dropdown)\n\n")


def call_for(rag, keep):
    units = {}
    for u, n, t in rag:
        if keep(u, n, t):
            units.setdefault(u, []).append(f"L{n}: {t}")
    doc = "\n\n".join(f"## UNIT: {u}\n" + "\n".join(v) for u, v in units.items())
    return {"task": "Manage Locations", "_test_sys_ok": True,
            "messages": [{"role": "system", "content": "s"}, {"role": "user", "content": HEAD + "DOCUMENT (units):\n\n" + doc}]}


def run(fmt: str, tmp: str) -> dict:
    rep = {"format": fmt}
    assert not PL.validate(PLAN), PL.validate(PLAN)
    blocks = fake_writer(PLAN)
    doc = {"format": fmt, "title": "Quorvane sites", "meta": {"client": "Quorvane", "version": "0.3", "date": "2 Nov 2026"}}
    if fmt in ("docx", "pdf", "txt"):
        doc["blocks"] = blocks
    elif fmt == "xlsx":
        doc["sheets"] = [{"name": "Register", "sid": "S1", "blocks": [b for b in blocks if b["sid"] == "S1"]},
                         {"name": "Notes", "sid": "S2", "blocks": [b for b in blocks if b["sid"] == "S2"]},
                         {"name": "Mail", "sid": "S3", "blocks": [{"t": "para", "sid": "S3", "text": blocks[-1]["blocks"][0]["text"]}]}]
    elif fmt == "pptx":
        doc["slides"] = [{"title": "Sites", "sid": "S1", "blocks": [b for b in blocks if b["sid"] == "S1" and b["t"] != "heading"]},
                         {"title": "Notes", "sid": "S2", "blocks": [b for b in blocks if b["sid"] == "S2" and b["t"] != "heading"]},
                         {"title": "Opening", "sid": "S3", "blocks": blocks[-1]["blocks"]}]
    elif fmt == "eml":
        doc["messages"] = [{"from": "fac@q.test", "to": "hr@q.test", "date": "1 Nov 2026", "subject": "Sites", "sid": "S1",
                            "blocks": [b for b in blocks if b["sid"] in ("S1", "S2") and b["t"] != "heading"]},
                           {"from": "hr@q.test", "to": "fac@q.test", "date": "2 Nov 2026", "subject": "RE: Sites", "sid": "S3",
                            "blocks": blocks[-1]["blocks"]}]
    path = os.path.join(tmp, f"D01.{fmt}")
    W.render(doc, path, seed=f"dry-{fmt}")
    text = W.extract(path)
    chk = PC.check(PLAN, doc, text)
    rep["plan_check"] = chk["summary"]
    assert {d["fid"] for d in chk["facts_dropped"]} == DROP_BY_WRITER, fmt
    pc = PC.apply(PLAN, chk)
    assert [f["fid"] for f in pc["facts_writer_dropped"]] == ["F7"]                       # item 4: kept for review, not deleted
    s2f = lambda t, s: PL.cat().sec[(t, s)]
    key = fake_pass2(pc)
    assert RC.pair_queue(pc, key, s2f) == []                                                # every record matched (QM2 by its variant)
    rec = RC.reconcile(pc, key, s2f)
    assert rec["counts"] == EXPECT_RECON, (fmt, rec["counts"])
    q, priv = RC.export_queue(rec, pc, pc["seed"])
    blind = {}
    for x in q:
        if len(x["candidates"]) == 2:
            blind[x["id"]] = {"verdict": "A" if x["candidates"][0] == "OL16 1AA" else "B", "quote": "Post code for QM2 is OL16 1AA"}
        elif x["record"] == "Heywood Store":
            blind[x["id"]] = {"verdict": "drop"}
        elif x["field"] == "Country":
            blind[x["id"]] = {"verdict": "mask"}
        elif x["candidates"] == ["Canal Wharf Road"]:
            blind[x["id"]] = {"verdict": "keep", "quote": "Quorvane Mill 2 | QM2 | Rochdale | Canal Wharf Road"}
        else:
            blind[x["id"]] = {"verdict": "drop"}                                            # BL9 0XY: not in the text
    fin = RC.apply_verdicts(rec, RC.import_verdicts(blind, priv))
    assert fin["counts"] == {"confirmed": 4, "reviewed_kept": 2, "masked": 1, "dropped": 2}, fin["counts"]
    rep["reconcile"] = {k: fin[k] for k in ("counts", "confirmed_share_raw", "confirmed_share", "reviewed_kept_share", "masked_share",
                                            "dropped_share_of_items")}
    stem = os.path.join(tmp, f"D01_{fmt}__{_KP.SUFFIX}")
    RC.emit(fin, pc, lib.catalog(_KP.MODULE).tasks, stem, os.path.basename(path), s2f)
    rep["layout"] = O.layout_verdict(O.template_hits(O.signature(path), O.reference_skeletons(ROOT))) if fmt != "eml" else "n/a"
    # rows on a RAG-like rendering of the file
    rag = as_rag(text)
    recs, side, masked = RB.load_key(stem)
    allc = call_for(rag, lambda u, n, t: True)
    t_all = RB.target_for(allc, recs, side, masked, rag)
    assert t_all["row"] == "excluded_masked"                                                 # Country is masked (§7b.4)
    t_pos = RB.target_for(allc, recs, side, set(), rag)
    r1 = next(r for r in t_pos["target"]["records"] if r["identity"] in ("Quorvane Mill 2", "QM2"))
    assert r1["values"] == {"Location Details|City": "Rochdale", "Location Details|Postal Code": "OL16 1AA",
                            "Location Details|Effective Start Date": "2027-03-15", "Location Details|Address Line 1": "Canal Wharf Road"}, r1
    # blocker 1: a context that shows the opening date line but where the record's name/code is cut out -> the row is excluded
    rag_b1 = [(u, n, t.replace("QM2 opens", "The new mill opens")) for u, n, t in rag]
    side_b1 = {k: dict(v, quote=v.get("quote", "").replace("QM2 opens", "The new mill opens")) for k, v in side.items()}
    c_b1 = call_for(rag_b1, lambda u, n, t: "15th March 2027" in t)
    t_b1 = RB.target_for(c_b1, recs, side_b1, set(), rag_b1)
    assert t_b1["row"] == "excluded_ambiguous", (fmt, t_b1)
    # blocker 2: a value whose text the RAG lost (City 'Rochdale' -> 'Rochdal'), its quote line in the context -> the row is excluded
    rag_b2 = [(u, n, t.replace("Rochdale", "Rochdal")) for u, n, t in rag]
    kq = next(k for k in side if k[4] == "City" and side[k]["value"] == "Rochdale")
    side_b2 = dict(side); side_b2[kq] = dict(side[kq], quote="Quorvane Mill 2")
    t_b2 = RB.target_for(call_for(rag_b2, lambda u, n, t: True), recs, side_b2, set(), rag_b2)
    assert t_b2["row"] == "excluded_ambiguous" and any("not matched" in a[3] for a in t_b2["ambiguous"]), (fmt, t_b2.get("ambiguous"))
    rep["rows"] = {"masked": t_all["row"], "unmasked": t_pos["row"], "blocker1": t_b1["row"], "blocker2": t_b2["row"]}
    return rep


def main():
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        for fmt in ("docx", "pdf", "xlsx", "pptx", "eml", "txt"):
            out[fmt] = run(fmt, tmp)
    json.dump(out, open(os.path.join(ROOT, "checks", "dryrun_report.json"), "w"), indent=1)
    return out


if __name__ == "__main__":
    for k, v in main().items():
        print(k, json.dumps({x: v[x] for x in ("plan_check", "reconcile", "layout", "rows")}))
