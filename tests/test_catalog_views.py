"""Catalog views names_only / mix (user decision 26 Nov, reviewer-approved design): intent plan, field-name screen, planner sandbox,
leakage rule 1, readings A/B through the batch-1 reconcile (A as the plan side), plan-following notes, the mix third witness, negcheck
fallback, and the per-arm step list. No model calls."""
import copy, csv, glob, json, os, sys
import pytest

import kitpaths as KP
sys.path.insert(0, os.path.join(KP.REPO, "kit"))
import dryrun as DR  # noqa: E402
import intent as I  # noqa: E402
import intent_check as IC  # noqa: E402
import lib  # noqa: E402
import reconcile as RC  # noqa: E402

N = "D02"
SPEC = {"file_no": N, "source_type": "bundle", "genre": "site register", "format": "docx", "writer": "claude", "size": "lt10k",
        "density": "medium", "industry": "technical textiles", "countries": ["United Kingdom"], "client_profile": "x", "tester_style": False}


def intent_plan(view="names_only"):
    p = copy.deepcopy(DR.PLAN)
    p.update(file_no=N, seed="t-views:D02", catalog_view=view)
    p["file"]["title"] = "Quorvane sites"
    what = {"City": "town of the site", "Postal Code": "post code of the site", "Effective Start Date": "date the site opens",
            "Address Line 1": "street of the site", "Status": "whether the site is operating"}
    for f in p["facts"]:
        f["what"] = what[f["field"]]
        for k in ("catalog_section", "row", "field"):
            f.pop(k)
    for n in p["negatives"]:
        n["what"] = "town of the site"; n.pop("field"); n["task"] = "Manage Locations"
    return p


@pytest.fixture()
def work(tmp_path, monkeypatch):
    import pipeline as PL, abreconcile as AB, sandbox as SB, batch_tasks as BT, negcheck as NC
    import batch_prep, prep_plan_inputs, provenance, planner
    w = str(tmp_path / "work"); old = KP.WORK
    monkeypatch.setattr(KP, "WORK", w)
    for m in [x for x in list(sys.modules.values()) if getattr(x, "ROOT", None) == old and x is not KP]:
        monkeypatch.setattr(m, "ROOT", w)
    monkeypatch.setattr(KP, "SANDBOX_BASE", str(tmp_path / "sb")); monkeypatch.setattr(SB, "SANDBOX_BASE", str(tmp_path / "sb"))
    monkeypatch.setattr(PL, "EVAL_TEXTS", "")
    KP.ensure_work()
    return w


def assign(w, view="names_only", mix=()):
    s = dict(SPEC, catalog_view=view)
    if mix:
        s["mix_tasks"] = list(mix)
    json.dump({"corpus_id": "t-views", "person": "t", "files": [s]}, open(os.path.join(w, "assignment.json"), "w"))


def write_key(folder, doc, cells, purpose):
    """cells: [(task name, record key, fid, field, value, quote)] -> a finalised lib key + sidecar in folder."""
    gt = lib.GT(doc, "Core HR", "adapter", "docx", purpose)
    tid = {t["name"].strip(): k for k, t in gt.cat.tasks.items()}
    by = {}
    for task, rk, fid, field, value, quote in cells:
        by.setdefault((task, rk, fid), {})[field] = lib.V(value, quote=quote)
    for (task, rk, fid), fields in by.items():
        gt.rec(tid[task], rk).row(fid, fields, loc="t")
    gt.finalize()
    os.makedirs(folder, exist_ok=True)
    old = lib.GTDIR; lib.GTDIR = folder
    try:
        gt.write()
    finally:
        lib.GTDIR = old


# ------------------------------------------------------------------------------------------------ plan + screen
def test_intent_check_accepts_a_names_only_plan_and_rejects_catalog_slots():
    tn, pl = I.task_names(), set(I.places())
    p = intent_plan()
    assert [e for e in IC.check(p, "names_only", tn, pl) if not e.startswith("spread:")] == []   # spread rules: own test
    bad = copy.deepcopy(p); bad["facts"][0]["field"] = "City"; bad["facts"][0]["catalog_section"] = "Location Details"
    assert any("no catalog slots" in e for e in IC.check(bad, "names_only", tn, pl))
    # mix: catalog slots only on the mix tasks' records
    assert IC.check(bad, "mix", tn, pl, ["Manage Locations"]) == []
    assert any("only for the mix tasks" in e for e in IC.check(bad, "mix", tn, pl, ["Manage Grades"]))
    bad2 = copy.deepcopy(p); bad2["records"][0]["task"] = "Locations"
    assert any("not a catalog task name" in e for e in IC.check(bad2, "names_only", tn, pl))
    bad3 = copy.deepcopy(p); bad3["facts"][0].pop("what")
    assert any("no 'what'" in e for e in IC.check(bad3, "names_only", tn, pl))


def test_field_screen_fails_identifiers_flags_long_display_names_ignores_short_ones():
    p = intent_plan()
    p["sections"][0]["notes"] = "see XLE_MANAGE_LEGAL_ADDRESSES and the Effective Start Date and the Minimum Working Age"
    sc = I.field_screen(p, "names_only")
    assert {h["name"] for h in sc["fail"]} == {"XLE_MANAGE_LEGAL_ADDRESSES"}
    assert "Minimum Working Age" in {h["name"] for h in sc["flag"]}
    assert not any(h["name"] in ("City", "Status", "Name") for h in sc["fail"] + sc["flag"])          # 1-2 word names: ignored
    errs, _ = I.validate(p, "names_only")
    assert any("internal catalog identifier" in e for e in errs)
    # task names the planner was given are never screened
    p2 = intent_plan(); p2["sections"][0]["notes"] = "Manage Locations"
    assert I.field_screen(p2, "names_only")["fail"] == []


def test_mix_screen_skips_the_mix_tasks_own_names():
    ids_all, _ = I.screen_sets(())
    ids_mix, _ = I.screen_sets(("Manage Legal Addresses",))
    assert "XLE_MANAGE_LEGAL_ADDRESSES" in ids_all and "XLE_MANAGE_LEGAL_ADDRESSES" not in ids_mix


# ------------------------------------------------------------------------------------------------ sandbox + leakage rule 1
def _prep(w):
    import batch_prep as BP
    BP.prep(KP.spec(N), [])


def test_names_only_planner_sandbox_holds_no_catalog_and_no_field_deficits(work):
    import sandbox as SB
    assign(work); _prep(work)
    sb = SB.make(N, "plan_intent")
    every = [os.path.relpath(os.path.join(d, f), sb) for d, _, fs in os.walk(sb, followlinks=False) for f in fs]
    assert not any("Core_HR" in f or "catalog" in f or "fields_in_use" in f for f in every), every
    td = json.load(open(os.path.join(sb, "inputs", "task_deficits.json")))
    assert not any(k.startswith("fields") for k in td)
    assert "Manage Locations" in json.load(open(os.path.join(sb, "inputs", "task_names.json")))


def test_mix_planner_sandbox_holds_only_the_mix_slice(work):
    import sandbox as SB
    assign(work, "mix", ["Manage Locations"]); _prep(work)
    sb = SB.make(N, "plan_intent")
    cat = json.load(open(os.path.join(sb, "catalogs", "Core_HR.json")))
    assert [t["TaskName"].strip() for c in cat["categoriesSchema"] for t in c["Tasks"]] == ["Manage Locations"]


def test_planner_catalog_read_is_a_leak_for_names_only_not_for_mix_slice(work, tmp_path, monkeypatch):
    import batch_tasks as BT
    tr = tmp_path / "tr"; tr.mkdir(); monkeypatch.setattr(KP, "TRANSCRIPT_ROOTS", [str(tr)])
    os.makedirs(os.path.join(work, "checks", N), exist_ok=True)
    with open(tr / "ag1.jsonl", "w") as fh:
        fh.write(json.dumps({"type": "user", "message": {"role": "user", "content": "task"}}) + "\n")
        fh.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "name": "Bash", "input": {"command": "cd _generator && python -c \"open('../catalogs/Core_HR.json')\""}}]}}) + "\n")
    assign(work, "names_only")
    assert BT.scan(N, "plan_intent", "ag1"), "a names_only planner touching a catalog file must be a leak"
    assign(work, "mix", ["Manage Locations"])
    assert BT.scan(N, "plan_intent", "ag1") == []


# ------------------------------------------------------------------------------------------------ readings A / B end to end
def _file(work, view="names_only", mix=()):
    import pipeline as PL, writers_v2 as W
    assign(work, view, mix)
    json.dump(intent_plan(), open(os.path.join(work, "plans", f"{N}.plan.json"), "w"))
    os.makedirs(os.path.join(work, "written", N), exist_ok=True)
    json.dump({"format": "docx", "title": "Quorvane sites", "blocks": DR.fake_writer(DR.PLAN)}, open(os.path.join(work, "written", N, "blocks.json"), "w"))
    PL.step_render(N)
    PL.step_check(N)
    return os.path.basename(glob.glob(os.path.join(work, "docs", f"{N}_*"))[0])


A_CELLS = [("Manage Locations", "Quorvane Mill 2", "Location Details", "City", "Rochdale", "Rochdale"),
           ("Manage Locations", "Quorvane Mill 2", "Location Details", "Postal Code", "OL16 1AA", "Post code for QM2 is OL16 1AA"),
           ("Manage Locations", "Quorvane Mill 2", "Location Details", "Effective Start Date", "2027-03-15", "QM2 opens on 15th March 2027"),
           ("Manage Locations", "Quorvane Mill 2", "Location Details", "Address Line 1", "Canal Wharf Road", "Canal Wharf Road"),
           ("Manage Locations", "Quorvane Dye House", "Location Details", "City", "Bury", "Bury"),
           ("Manage Locations", "Quorvane Dye House", "Location Details", "Status", "Active", "QDH is running normally")]


def _imap(missing=()):
    cell = lambda rk, f: {"to": "cell", "task": "Manage Locations", "record": rk, "section": "Location Details", "row": 0, "field": f}
    m = {"facts": {"F1": cell("Quorvane Mill 2", "City"), "F2": cell("Quorvane Mill 2", "Postal Code"),
                   "F3": cell("Quorvane Mill 2", "Effective Start Date"), "F4": cell("Quorvane Mill 2", "Address Line 1"),
                   "F5": cell("Quorvane Dye House", "City"), "F6": cell("Quorvane Dye House", "Status"),
                   "F7": {"to": "not_in_text", "reason": "BL9 0XY is not in the file"}},
         "negatives": {"N1": {"to": "slot", "task": "Manage Locations", "section": "Location Details", "field": "City"}}}
    for k in missing:
        m["facts"].pop(k)
    return m


def test_intent_map_must_account_for_every_fact_and_point_at_real_cells(work):
    import abreconcile as AB
    doc = _file(work)
    write_key(os.path.join(work, "pass2a", N), doc, A_CELLS, "pass2a")
    json.dump(_imap(missing=("F7",)), open(os.path.join(work, "pass2a", N, "intent_map.json"), "w"))
    assert any("F7 not accounted" in p for p in AB.intent_map_problems(N))
    m = _imap(); m["facts"]["F1"]["record"] = "Nowhere"
    json.dump(m, open(os.path.join(work, "pass2a", N, "intent_map.json"), "w"))
    assert any("F1" in p and "not a value" in p for p in AB.intent_map_problems(N))
    json.dump(_imap(), open(os.path.join(work, "pass2a", N, "intent_map.json"), "w"))
    assert AB.intent_map_problems(N) == []


def test_names_only_file_reconciles_A_against_B_with_the_batch1_code(work):
    import abreconcile as AB, pipeline as PL
    doc = _file(work)
    assert os.path.exists(os.path.join(work, "plans", f"{N}.intent_checked.json"))
    assert not os.path.exists(os.path.join(work, "plans", f"{N}.plan_checked.json"))       # the plan side comes from reading A
    write_key(os.path.join(work, "pass2a", N), doc, A_CELLS, "pass2a")
    json.dump(_imap(), open(os.path.join(work, "pass2a", N, "intent_map.json"), "w"))
    # reading B: misses Address Line 1, reads the Dye House status as Inactive (A followed the plan's 'running normally' = Active)
    b = [c for c in A_CELLS if c[3] != "Address Line 1" and c[3] != "Status"] + \
        [("Manage Locations", "Quorvane Dye House", "Location Details", "Status", "Inactive", "QDH is running normally")]
    write_key(os.path.join(work, "pass2", N), doc, b, "pass2")
    out = PL.step_a_plan(N)
    assert out["negatives_mapped"] == 1 and out["intent_map"] == {"cell": 6, "not_in_text": 1}
    syn = json.load(open(os.path.join(work, "plans", f"{N}.plan_checked.json")))
    assert syn["synth_from"] == "reading_A" and {r["key"] for r in syn["records"]} == {"Quorvane Mill 2", "Quorvane Dye House"}
    assert "QM2" in next(r for r in syn["records"] if r["key"] == "Quorvane Mill 2")["identity_variants"]   # from the intent record
    assert PL.step_pairs(N) == 0
    counts, info = PL.step_reconcile(N)
    assert counts.get("conflict") == 1 and counts.get("plan_only") == 1 and counts.get("pass2_only", 0) == 0
    q = json.load(open(os.path.join(work, "reconcile", N, "review_queue.json")))
    priv = json.load(open(os.path.join(work, "reconcile", N, "review_private.json")))
    st = next(x for x in q if x["field"] == "Status")
    b_letter = "A" if priv[st["id"]]["A"] == "pass2" else "B"
    assert info["plan_following_notes"] == 1 and f"Candidate {b_letter} is the independent catalog reading" in st["note"]
    assert st["candidates"][0 if b_letter == "A" else 1] == "Inactive"
    assert not any("note" in x for x in q if x["field"] != "Status")
    # review + emit with the unchanged batch-1 code
    v = {}
    for x in q:
        v[x["id"]] = {"verdict": b_letter if len(x["candidates"]) == 2 else "keep", "quote": "QDH is running normally" if
                      x["field"] == "Status" else "Canal Wharf Road", "reason": "t"}
    json.dump(v, open(os.path.join(work, "reconcile", N, "review_verdicts.json"), "w"))
    sm = PL.step_emit(N, "claude")
    assert sm["final"]["confirmed"] == 4 and sm["final"]["reviewed_kept"] == 2
    side = list(csv.DictReader(open(glob.glob(os.path.join(work, "ground_truth", f"{N}_*_sidecar.csv"))[0])))
    assert next(r for r in side if r["field"] == "Status")["value"] == "Inactive"
    negs = list(csv.DictReader(open(glob.glob(os.path.join(work, "ground_truth", f"{N}_*_negatives.csv"))[0])))
    assert any(r["source"] == "plan" and r["field"] == "City" and r["wrong_value_or_surface"] == "Heywood" for r in negs)


def test_mix_plan_is_a_third_witness_for_its_catalog_facts(work):
    import abreconcile as AB, pipeline as PL
    doc = _file(work, "mix", ["Manage Locations"])
    ic = json.load(open(os.path.join(work, "plans", f"{N}.intent_checked.json")))
    # the planner had Manage Locations' definitions: two catalog facts; one disagrees with both readings, one neither reading has
    ic["facts"].append({"fid": "C1", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "Postal Code", "value": "OL16 1AB",
                        "form": "literal", "surface": "OL16 1AB", "section": "S2", "distance": "section"})
    ic["facts"].append({"fid": "C2", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "Address Line 2", "value": "Unit 4",
                        "form": "literal", "surface": "Unit 4", "section": "S1", "distance": "row"})
    json.dump(ic, open(os.path.join(work, "plans", f"{N}.intent_checked.json"), "w"))
    write_key(os.path.join(work, "pass2a", N), doc, A_CELLS, "pass2a")
    json.dump(_imap(), open(os.path.join(work, "pass2a", N, "intent_map.json"), "w"))
    write_key(os.path.join(work, "pass2", N), doc, A_CELLS, "pass2")                           # A and B agree on everything
    PL.step_a_plan(N)
    counts, info = PL.step_reconcile(N)
    assert info["witness_conflicts"] == 1 and info["witness_plan_only"] == 1, info
    assert counts.get("conflict") == 1 and counts.get("plan_only") == 1
    q = json.load(open(os.path.join(work, "reconcile", N, "review_queue.json")))
    pc = next(x for x in q if x["field"] == "Postal Code")
    assert sorted(pc["candidates"]) == ["OL16 1AA", "OL16 1AB"] and "note" not in pc
    assert any(x["field"] == "Address Line 2" and x["candidates"] == ["Unit 4"] for x in q)


def test_unmapped_intent_negative_is_matched_by_value(work):
    import negcheck as NC
    d = os.path.join(work, "ground_truth"); os.makedirs(d, exist_ok=True)
    stem = os.path.join(d, f"{N}_x__core_hr")
    json.dump({"categories": []}, open(stem + ".json", "w"))
    with open(stem + "_sidecar.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["task", "record_key", "file_id", "row", "field", "value", "label", "key_copy"])
        w.writerow(["Manage Locations", "Quorvane Mill 2", "Location Details", "0", "City", "Heywood", "confirmed", ""])
    with open(stem + "_negatives.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["source", "kind", "task", "record", "field", "wrong_value_or_surface"])
        w.writerow(["plan", "rejected_option", "Manage Locations", "R1", "", "Heywood"])
    h = NC.hits(N)
    assert len(h) == 1 and h[0]["negative"]["matched"] == "by value"


# ------------------------------------------------------------------------------------------------ the step list per arm
def test_step_applicability_per_arm(work):
    import steps as ST
    by = {s.name: s for s in ST.default_steps()}
    for view, on, off in (("full", {"plan", "complete", "complete_merge"}, {"plan_intent", "pass2a", "a_plan"}),
                          ("names_only", {"plan_intent", "pass2a", "a_plan"}, {"plan", "complete", "complete_merge"}),
                          ("mix", {"plan_intent", "pass2a", "a_plan"}, {"plan", "complete", "complete_merge"})):
        assign(work, view, ["Manage Locations"] if view == "mix" else ())
        assert all(by[x].when(N) for x in on) and not any(by[x].when(N) for x in off), view
        assert by["validate"].on_fail(N) == ("plan" if view == "full" else "plan_intent")
