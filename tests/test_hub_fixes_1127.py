"""Hub accept fixes of 27 Nov (reviewer-approved): multi-part quotes (step 7), the kit's review queue (step 10), argus writer.log (step 2)."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "hub")); sys.path.insert(0, os.path.join(REPO, "generator"))


def _fold(t):
    import forms as F, rows as RB
    return F.fold(RB.unbullet(t)), " ".join(F.fold(RB.unbullet(l)) for l in t.splitlines())


def test_multi_part_quotes_pass_when_every_part_is_verbatim():
    import accept as A
    text = "These settings apply across the whole enterprise.\nWorker numbers: generated automatically.\n410 | Brewhouse | BRW\n"
    tf, tf2 = _fold(text)
    assert A._quote_found("These settings apply across the whole enterprise. ... Worker numbers: generated automatically.", tf, tf2)
    assert A._quote_found("410 | Brewhouse | BRW / Worker numbers: generated automatically.", tf, tf2)
    assert not A._quote_found("These settings apply across the whole enterprise. ... Worker numbers are manual.", tf, tf2)
    assert not A._quote_found("410 / BRW", tf, tf2)                       # parts under 8 characters never count


def test_step10_prefers_the_kits_review_queue(tmp_path):
    import accept as A
    d = tmp_path / "106"; rv = d / "blind" / "review"; (rv / "reconcile" / "106").mkdir(parents=True)
    (d / "key").mkdir()
    q_i = [{"id": "I001", "task": "Manage Job", "record": "Data Centre Technician", "record_names": [], "field": "Name", "candidates": ["x"]}]
    q_j = [{"id": "J000", "task": "Manage Job", "record": "Other", "record_names": [], "field": "Name", "candidates": ["y"]}]
    json.dump({"I001": {"verdict": "drop", "reason": "not stated in the text"}}, open(rv / "review_verdicts.json", "w"))
    json.dump(q_j, open(rv / "reconcile" / "106" / "review_queue.json", "w"))
    json.dump(q_i, open(rv / "review_queue.json", "w"))
    rep = A.Report()
    A.s10_dups_drops(str(d), {"categories": []}, rep)
    assert not [f for f in rep.findings if f["step"] == 10]
    os.remove(rv / "review_queue.json")                                   # an old hand-in: only the overwritten sandbox queue
    rep = A.Report()
    A.s10_dups_drops(str(d), {"categories": []}, rep)
    assert any("does not hold the verdicts' ids" in f["msg"] for f in rep.findings)


def test_reopened_planner_gets_a_fix_attempt_with_the_validator_errors(tmp_path, monkeypatch):
    sys.path.insert(0, os.path.join(REPO))
    from kit import steps as S
    monkeypatch.setattr(S.KP, "WORK", str(tmp_path)); (tmp_path / "plans").mkdir()
    step = type("St", (), {"role": "plan"})()
    assert S.plan_fix_note("103", step, {"attempts": 1, "last_errors": ["x"]}) == ""          # no plan yet: a normal first plan
    (tmp_path / "plans" / "103.plan.json").write_text("{}")
    note = S.plan_fix_note("103", step, {"attempts": 1, "last_errors": ["banned name stem 'Zantrel' inside 'Zantrelline'"]})
    assert "FIX ATTEMPT 2" in note and "Zantrelline" in note and "keep every other" in note
    assert S.plan_fix_note("103", type("St", (), {"role": "write"})(), {"attempts": 1, "last_errors": ["x"]}) == ""


def test_wrapped_table_cell_matches_with_only_same_row_words_between():
    import plancheck as PC
    rows = [["10", "Upload proof of right to work in Hong Kong", "New starter (worker)", "3 days"]]
    text = "10 Upload proof of right to work New starter (worker) 3 days\nin Hong Kong\n"
    assert PC.wrap_present("Upload proof of right to work in Hong Kong", text, rows)
    assert not PC.wrap_present("Upload proof of right to work in Hong Kong", "Upload proof of right to work, then lunch in Hong Kong", rows)
    assert not PC.wrap_present("Collect IMSS documents", text, rows)                       # not in any cell


def test_pipe_quote_parts_must_be_whole_lines():
    import accept as A
    lines = {"D100 > D200 > D220", "D220 - Mombasa Roofing Plant", "Seq 10 | Badge | 1 day"}
    assert A._quote_found_lines("D100 > D200 > D220 | D220 - Mombasa Roofing Plant", lines)
    assert not A._quote_found_lines("D200 > D220 | D220 - Mombasa Roofing Plant", lines)    # a partial line fails


def test_link_value_kept_only_when_the_parent_has_several_values():
    sys.path.insert(0, REPO)
    from kit import submit as SU
    lk = {("Manage Grade Ladders", "Step Rate Values", "Grade Name"): [{"fileID": "Grades", "columnName": "Grade Name"}]}
    many = {"Grades": [{"Grade Name": "OG1"}, {"Grade Name": "OG2"}], "Step Rate Values": [{"Grade Name": "OG1", "Step": "1"}]}
    one = {"Grades": [{"Grade Name": "OG1"}], "Step Rate Values": [{"Grade Name": "OG1", "Step": "1"}]}
    assert SU.strip_links("Manage Grade Ladders", many, lk)["Step Rate Values"] == [{"Grade Name": "OG1", "Step": "1"}]
    assert SU.strip_links("Manage Grade Ladders", one, lk)["Step Rate Values"] == [{"Step": "1"}]


def test_citation_fallbacks_stay_verbatim():
    import citations as CI
    text = "10 Upload proof of right to work New starter (worker) 3 days\nin Hong Kong\nThe position belongs to the business unit Lanternridge\nHong Kong Operations.\nSeq 20 | Badge photo | 20\n"
    rows = [["10", "Upload proof of right to work in Hong Kong", "New starter (worker)", "3 days"]]
    q = CI._wrapped_with("Upload proof of right to work in Hong Kong", text, rows)
    assert q.startswith("10 Upload proof") and q.endswith("in Hong Kong") and CI._span(q, text)
    m = CI._multiline_with("business unit Lanternridge Hong Kong Operations", text)
    assert "Lanternridge Hong Kong Operations." in m and CI._span(m, text)
    assert CI._row_line("Badge photo", "20", text) == "Seq 20 | Badge photo | 20"
    assert CI._row_line("Badge photo", "2", text) == ""                                     # a value is matched as a whole token


def test_locate_eml_and_block_row(tmp_path):
    import locate as LO, citations as CI
    text = "From: a@x.example\nSubject: s\n\nfirst message\nFrom: b@x.example\nsecond message with Singapore\n"
    p = tmp_path / "t.eml"; p.write_text("x")
    L = LO.Locator(str(p), text)
    assert L.at(text.index("first"))["email_no"] == "1" and L.at(text.index("second"))["email_no"] == "2"
    t2 = "Checklist HK_ONB\nSeq | Task | Days\n10 | Badge | 1\n20 | Laptop | 2\nChecklist SG_ONB\n10 | Badge | 3\n"
    assert CI._block_row(["HK_ONB"], ["HK_ONB", "SG_ONB"], "Laptop", t2) == "20 | Laptop | 2"
    assert CI._block_row(["SG_ONB"], ["HK_ONB", "SG_ONB"], "Laptop", t2) == ""          # never a row outside the record's block


def test_span_prefers_exact_case():
    import citations as CI
    t = "Scope (South Africa and Botswana operations)\nOU-500 | Botswana Operations\n"
    s = CI._span_tok("Botswana Operations", t); assert t[s[0]:s[1]] == "Botswana Operations"


def test_xlsx_cell_in_chunk_ranges():
    import chunklink as CL
    assert CL.in_ranges("B12", "A1:A1;A9:B16;A18:A18") and not CL.in_ranges("C12", "A1:A1;A9:B16") and CL.in_ranges("A18", "A18:A18")


def test_address_part_never_spans_inside_the_record_name():
    import citations as CI
    t = "TW-NAS – Naas Processing Plant: Unit 7, Monread Industrial Estate, Naas, W91 X2T6"
    occ = CI._all_spans_tok("Naas", t, 0, len(t)); names = CI._all_spans("Naas Processing Plant", t, 0, len(t))
    free = [o for o in occ if not any(a <= o[0] and o[1] <= b for a, b in names)]
    assert t[free[0][0]:free[0][1]] == "Naas" and free[0][0] > t.index("Estate")
    assert CI.is_address_part("City") and CI.is_address_part("Address Line 1") and not CI.is_address_part("Status")
    assert not CI.fld_is_not_identity("Name") and CI.fld_is_not_identity("City")


def test_chunk_link_places_implied_values_by_basis(tmp_path):
    import csv, chunklink as CL
    p = tmp_path / "s.csv"
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["task", "value", "char_start", "basis_start", "part_spans"]); w.writeheader()
        w.writerow({"task": "Manage Locations", "value": "Mexico", "char_start": "", "basis_start": "15", "part_spans": ""})
        w.writerow({"task": "Data Roles", "value": "HR - Ovra", "char_start": "", "basis_start": "", "part_spans": "40:42;45:49"})
    aligned = [{"span": (0, 30), "key": "d#0:aa", "page_number": 1}, {"span": (30, 60), "key": "d#1:bb", "page_number": 2}]
    r = CL.link(str(p), aligned)
    rows = list(csv.DictReader(open(p)))
    assert rows[0]["rag_page"] == "1" and rows[1]["rag_page"] == "2" and r["by_kind"] == {"basis": "1/1", "parts": "1/1"}


def test_cvsv_ah_non_owning_placement_is_masked_not_trained_absent():
    import rows as RB
    recs = {"Manage Chart of Accounts Value Set Values": [{"key": "NAT", "variants": [], "rows": {("Line", 0): {"Value": "1150", "Account Type": "Asset"}}}]}
    assert RB.other_placement_holds("Manage Account Hierarchies", {"Header"}, recs, "1150 Cash at bank")
    assert not RB.other_placement_holds("Manage Account Hierarchies", {"Line"}, recs, "1150 Cash at bank")     # the chain section is not twin
    assert not RB.other_placement_holds("Manage Account Hierarchies", {"Header"}, recs, "2100 Payables")         # value not in context
    assert not RB.other_placement_holds("Manage Chart of Accounts Value Set Values", {"Line"}, recs, "1150")     # the owner itself trains


def test_plan_row_must_be_an_integer_and_sandbox_skips_heldout_layout_screen():
    import planner as PL, sandbox as SBX
    assert "SANDBOX = True" in SBX.SANDBOX_KITPATHS
    src = open(PL.__file__).read()
    assert "is not a row number" in src and 'getattr(_KP, "SANDBOX", False)' in src


def test_spread_rules_for_intent_plans():
    import intent_check as IC
    recs = [{"rid": f"R{i}", "task": f"T{i % 3}", "key": f"k{i}"} for i in range(4)]
    thin = {"records": recs, "facts": [{"fid": f"F{i}", "rid": "R0"} for i in range(4)]}
    e = IC.spread_errors(thin, "names_only", [], "lt10k")
    assert sum("no stated fact" in x for x in e) == 3 and any("1.00 stated facts per record" in x for x in e)
    deep = {"records": recs, "facts": [{"fid": f"F{i}", "rid": f"R{i % 4}"} for i in range(16)]}
    assert IC.spread_errors(deep, "names_only", [], "under 10k characters") == []
    many = {"records": [{"rid": f"R{i}", "task": f"T{i}", "key": "k"} for i in range(12)],
            "facts": [{"fid": f"F{i}", "rid": f"R{i % 12}"} for i in range(48)]}
    assert any("12 tasks" in x for x in IC.spread_errors(many, "names_only", [], "lt10k"))
    assert not any("tasks in this file" in x for x in IC.spread_errors(many, "names_only", [], "10k_30k"))
    # mix: the mix task's records are catalog-planned and not counted in the plain-words spread
    mixp = {"records": [{"rid": "M", "task": "Mix", "key": "m"}] + recs, "facts": deep["facts"]}
    assert IC.spread_errors(mixp, "mix", ["Mix"], "lt10k") == []


def test_intent_fix_attempt_points_at_the_sandbox_plan_and_keeps_errors():
    import steps as S
    src = open(S.__file__).read()
    assert 'where = "SB" if s.role == "plan_intent" else "ROOT"' in src and '"last_errors": rec.get("last_errors") or []' in src
    import sandbox as SBX
    assert "a FIX attempt repairs its own plan" in open(SBX.__file__).read()


def test_fix_attempt_plan_is_not_a_checked_input_and_leak_names_are_token_bounded():
    import steps as S, batch_tasks as BT
    assert 'f == f"plans/{n}.plan.json"' in open(S.__file__).read()
    import re
    src = open(BT.__file__).read()
    assert "(?<![A-Za-z0-9_])" in src
    rx = lambda forbidden, s: bool(re.search(r"(?<![A-Za-z0-9_])" + re.escape(forbidden), s))
    assert not rx("intent.md", "cat _generator/prompts/P_plan_intent.md") and rx("intent.md", "cat ../written/125/intent.md")
    assert rx("intent.md", "cat 125.intent.md")


def test_locator_handles_merged_cells(tmp_path):
    import openpyxl, locate as L
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "S1"
    ws["A1"] = "Entity"; ws["B1"] = "Country"; ws.merge_cells("A2:B2"); ws["A2"] = "Duneglow notes"; ws["A3"] = "X"; ws["B3"] = "South Africa"
    p = tmp_path / "m.xlsx"; wb.save(p)
    loc = L.Locator(str(p), "Entity Country\nDuneglow notes\nX South Africa")
    assert "S1" in loc.rows and any(c == "B" for _r, cells in loc.rows["S1"] for c, _v in cells)


def test_spread_volume_floor_is_density_aware_and_spread_failures_replan_fresh():
    import intent_check as IC, steps as S
    recs = [{"rid": f"R{i}", "task": "T", "key": f"k{i}"} for i in range(10)]
    plan = {"records": recs, "facts": [{"fid": f"F{i}", "rid": f"R{i % 10}"} for i in range(80)]}
    assert any("total facts" in e for e in IC.spread_errors(plan, "names_only", [], "30k_60k", "high"))     # 80 < 123
    assert not any("total facts" in e for e in IC.spread_errors(plan, "names_only", [], "30k_60k", "low"))  # 80 >= 74
    assert not any("total facts" in e for e in IC.spread_errors(plan, "names_only", [], "10k_30k", "medium"))
    class St: role = "plan_intent"
    import os, json
    assert S.plan_fix_note("999", St, {"last_errors": ["spread: 2.0 stated facts per record"]}) == ""


def test_review_quote_accepts_two_verbatim_parts():
    import second_review as SR, forms as F
    tf = F.fold("Game Artist | CRT | Art | R28 000\nFamily: CRT = Creative, TEC = Technical")
    assert SR._quote_ok("Game Artist | CRT | Art ... Family: CRT = Creative", tf)
    assert SR._quote_ok("Game Artist | CRT || CRT = Creative", tf)
    assert not SR._quote_ok("Game Artist | CRT ... Family: CRT = Artistic", tf)


def test_xlsx_quote_parts_pass_only_as_whole_cells_of_this_workbook(tmp_path):
    import openpyxl, quote_cells as QC
    def wb(name, cells):
        w = openpyxl.Workbook(); ws = w.active
        for i, v in enumerate(cells, 1):
            ws.cell(row=i, column=2, value=v)
        p = tmp_path / name; w.save(p); return str(p)
    a = wb("a.xlsx", ["Worker types: Employee, plus Freelancer.", "Closed 02/10: Freelancers are not on payroll."])
    b = wb("b.xlsx", ["Something else entirely."])
    QC.workbook_cells.cache_clear()
    assert QC.cell_parts_ok("Worker types: Employee, plus Freelancer. | Closed 02/10: Freelancers are not on payroll.", a)      # whole cells
    assert not QC.cell_parts_ok("Worker types: Employee | Closed 02/10: Freelancers are not on payroll.", a)                    # partial cell
    assert not QC.cell_parts_ok("Worker types: Employee, plus Freelancer. | Closed 02/10: Freelancers are not on payroll.", b)  # other workbook
    assert not QC.cell_parts_ok("Worker types: Employee, plus Freelancer.", a)                                                   # one part only
    assert not QC.cell_parts_ok("x | y", str(tmp_path / "c.pdf"))


def test_leak_scan_flags_tmp_and_claude_reads_but_not_own_tool_results_or_writes(tmp_path):
    import json, provenance as PV
    T = tmp_path / "t.jsonl"
    calls = [("Bash", {"command": "cat /private/tmp/claude-502/x/scratchpad/notes.txt"}),
             ("Read", {"file_path": "/Users/u/.claude/projects/p/memory/MEMORY.md"}),
             ("Read", {"file_path": "/Users/u/.claude/projects/p/s/tool-results/abc123.txt"}),
             ("Write", {"file_path": "/private/tmp/claude-502/x/scratchpad/h.py", "content": "x"}),
             ("Bash", {"command": "cd /SB/_generator && python run.py"})]
    with open(T, "w") as fh:
        for name, inp in calls:
            fh.write(json.dumps({"message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}) + "\n")
    hits = PV.leakage_transcript(str(T), (), allow_root="/SB")
    assert [h["forbidden"] for h in hits] == ["/private/tmp/", "/.claude/"]


def test_intent_arm_hand_in_carries_its_planner_prompt_under_blind_plan():
    import submit as SU
    assert SU.BLIND["plan_intent"] == ("plan", "plan_intent.md", "P_plan_intent.md")
    import accept as A
    assert 'fname = "plan_intent.md"' in open(A.__file__).read()


def test_step2_checks_each_stage_against_the_kit_current_when_it_was_prepared(tmp_path, monkeypatch):
    import json, hashlib, accept as A
    log = tmp_path / "kit_versions.log"
    log.write_text("2026-11-26 23:08:14 kit_stageX snapshot cut from the dev kit (kit-aaaaaaaaaaaa; x)\n"
                   "2026-11-27 00:31:50 kit-aaaaaaaaaaaa -> kit-bbbbbbbbbbbb (kit_stageX, fix)\n"
                   "2026-11-27 00:40:00 kit-zzzzzzzzzzzz -> kit-yyyyyyyyyyyy (kit_stageOther, other chain)\n")
    w = A.kit_windows(str(log), "kit_stageX")
    assert w == [("2026-11-26 23:08:14", "kit-aaaaaaaaaaaa"), ("2026-11-27 00:31:50", "kit-bbbbbbbbbbbb")]
    assert A.version_at(w, "2026-11-27 00:00:10") == "kit-aaaaaaaaaaaa" and A.version_at(w, "2026-11-27 00:35:00") == "kit-bbbbbbbbbbbb"
    # a hand-in whose review ran at 00:35 (after the cut): it must carry kit-bbbb's prompt
    vroot = tmp_path / "skill_versions"
    sh = lambda s: hashlib.sha256(s.encode()).hexdigest()
    for v, txt in (("kit-aaaaaaaaaaaa", "old review"), ("kit-bbbbbbbbbbbb", "new review")):
        (vroot / v).mkdir(parents=True)
        (vroot / v / "SKILL.lock").write_text(json.dumps({"files": {"stages/review.md": sh(txt)}}))
    d = tmp_path / "handin"; (d / "blind" / "review").mkdir(parents=True)
    (d / "stage_log.jsonl").write_text(json.dumps({"stage": "review", "prepared": {"review": "2026-11-27 00:35:00"}}) + "\n")
    (d / "plan.json").write_text("{}")
    monkeypatch.setattr(A, "BLIND", {"review": "review.md"})
    monkeypatch.setattr(A.KP, "HUB", {"skill_versions_dir": str(vroot), "person_snapshot": {"sX": "kit_stageX"}})
    log2 = tmp_path / "kit_versions.log"
    class Rep:
        def __init__(self): self.items, self.facts = [], {}
        def add(self, step, tag, msg, **k): self.items.append((step, tag, msg))
    for txt, ok in (("new review", True), ("old review", False), ("edited review", False)):
        (d / "blind" / "review" / "review.md").write_text(txt); (d / "blind" / "review" / "report.md").write_text("r")
        r = Rep(); A.s2_prompt_shas(str(d), r, "kit-bbbbbbbbbbbb", "sX")
        assert (not any("differs" in m for _s, _t, m in r.items)) == ok, (txt, r.items)


def test_writer_layout_failure_gets_a_caption_fix_note(tmp_path, monkeypatch):
    import steps as S, kitpaths as KP
    monkeypatch.setattr(KP, "WORK", str(tmp_path)); (tmp_path / "written" / "9").mkdir(parents=True); (tmp_path / "written" / "9" / "blocks.json").write_text("{}")
    class W: role = "write"
    note = S.plan_fix_note("9", W, {"attempts": 1, "last_errors": ["layout skeleton fail: [('cap', 'appendix W - W - W+')]"]})
    assert "FIX ATTEMPT 2" in note and "rename ONLY that heading" in note
    assert S.plan_fix_note("9", W, {"attempts": 1, "last_errors": ["quote missing"]}) == ""


def test_locator_finds_the_value_cell_when_the_span_is_a_whole_row(tmp_path):
    import openpyxl, locate as L
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "S1"
    ws.append(["COMPANY", "COUNTRY"]); ws.append(["Duneglow Interactive (Pty) Ltd", "South Africa"])
    p = tmp_path / "r.xlsx"; wb.save(p)
    text = "## S1\nCOMPANY | COUNTRY\nDuneglow Interactive (Pty) Ltd | South Africa\n"
    loc = L.Locator(str(p), text); st = text.index("Duneglow")
    row = "Duneglow Interactive (Pty) Ltd | South Africa"
    assert loc.at(st, row, "South Africa")["cell"] == "B2" and loc.at(st, row, "Duneglow Interactive (Pty) Ltd")["cell"] == "A2"
    assert loc.at(st, row)["cell"] == ""


def test_row_wide_span_is_narrowed_to_the_value_cell():
    import citations as CI
    text = "## S1\\nDuneglow Interactive (Pty) Ltd | South Africa | 2019/284417/07\\n"
    a = text.index("Duneglow"); b = text.index("\\n", a)
    s = CI.narrow_row_span((a, b), text, "South Africa"); assert text[s[0]:s[1]] == "South Africa"
    s = CI.narrow_row_span((a, b), text, "Duneglow Interactive (Pty) Ltd"); assert text[s[0]:s[1]] == "Duneglow Interactive (Pty) Ltd"
    s = CI.narrow_row_span((a, b), text, "2019/284417/07"); assert text[s[0]:s[1]] == "2019/284417/07"
    assert CI.narrow_row_span((a, b), text, "Botswana") is None


def test_row_span_narrowing_matches_normalised_and_synonym_cells():
    import citations as CI
    text = "## S5\\nFP-TEC-01 | Fire Alarm Technician | Permanent | 01/04/2020\\n"
    a = text.index("FP-TEC"); b = text.index("\\n", a)
    s = CI.narrow_row_span((a, b), text, "2020-04-01", (), True); assert text[s[0]:s[1]] == "01/04/2020"
    s = CI.narrow_row_span((a, b), text, "Regular", ("Permanent",), True); assert text[s[0]:s[1]] == "Permanent"


def test_audit_scan_flags_reads_outside_the_audit_folder_and_notes_writes(tmp_path, monkeypatch):
    import json, accept_audit as AA, kitpaths as KP
    base = tmp_path / "audit" / "s2_999"; (base / "coverage").mkdir(parents=True)
    T = tmp_path / "cov.jsonl"
    calls = [("Read", {"file_path": str(base / "coverage" / "document.txt")}),
             ("Write", {"file_path": "/private/tmp/x/scratchpad/build.py", "content": "x"}),
             ("Bash", {"command": "cat /Users/u/benchmark_data/C/hub/accepted/s2_999/key.json"})]
    T.write_text("".join(json.dumps({"message": {"content": [{"type": "tool_use", "name": n, "input": i}]}}) + "\n" for n, i in calls))
    (base / "agents.json").write_text(json.dumps({"coverage": "agent-x"}))
    monkeypatch.setattr(KP, "find_transcript", lambda aid: str(T))
    r = AA.audit_scan(str(base))
    assert r["coverage"]["read_hits"] == 1 and r["coverage"]["writes_outside_noted"] == ["/private/tmp/x/scratchpad/build.py"]


def test_wrapped_pdf_cell_gets_a_span():
    import citations as CI
    rows = [["Marjan Alloy Recovery LLC", "Office 1407, Sheikh Talvorn Road", "Dubai"]]
    text = "Marjan Office 1407, Sheikh Dubai\nAlloy Recovery Talvorn Road\nLLC\n"
    s = CI.wrap_span("Office 1407, Sheikh Talvorn Road", text, rows)
    assert s and text[s[0]:s[1]].startswith("Office 1407") and text[s[0]:s[1]].endswith("Talvorn Road")
    assert CI.wrap_span("Office 1407, Sheikh Talvorn Road", "Office 1407 something Sheikh Talvorn Road", rows) is None


def test_removed_conflict_needs_the_negatives_own_record(tmp_path, monkeypatch):
    import csv, steps as S, kitpaths as KP, lib
    monkeypatch.setattr(KP, "WORK", str(tmp_path)); g = tmp_path / "ground_truth"; g.mkdir()
    with open(g / "9_x__core_hr_sidecar.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["task", "record_key", "field", "value", "quote"]); w.writeheader()
        w.writerow({"task": "Manage Departments", "record_key": "Orchestra", "field": "Location", "value": "Kilnworks Rehearsal Studio", "quote": "q"})
    def neg(record):
        with open(g / "9_x__core_hr_negatives.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["kind", "task", "record", "field", "wrong_value_or_surface"]); w.writeheader()
            w.writerow({"kind": "removed", "task": "Manage Departments", "record": record, "field": "Location", "wrong_value_or_surface": "Kilnworks Rehearsal Studio"})
    neg("Orchestra Management"); assert S.removed_conflicts("9") == []
    neg("Orchestra"); assert len(S.removed_conflicts("9")) == 1


def test_wrap_match_accepts_form_filler_between_the_cell_words():
    import plancheck as PC
    rows = [["4. Bank details and P45 to payroll *", "[ ]", "________", "______"]]
    text = "4. Bank details and P45 to [ ] ________ ______\npayroll *\n"
    assert PC.wrap_present("Bank details and P45 to payroll", text, rows)
    assert not PC.wrap_present("Bank details and P45 to finance", text, rows)


def test_symbol_code_definition_is_found_on_its_raw_legend_line():
    import plancheck as PC
    plan = {"records": [{"rid": "R1", "task": "Checklist Templates", "key": "Induction"}],
            "facts": [{"fid": "K1", "rid": "R1", "form": "code_defined", "code": "*", "surface": "compulsory", "value": "Yes", "field": "Required", "section": "S1", "distance": "lookup",
                       "basis": ["* = must be done (compulsory)"]}], "negatives": [], "sections": [{"id": "S1"}]}
    text = "Induction\\n1. Collect uniform *\\n* = must be done (compulsory)\\n"
    res = PC.check(plan, {"blocks": [{"sid": "S1", "type": "paragraph", "text": text}]}, text, True)
    assert not any(d["fid"] == "K1" for d in res["facts_dropped"])


def test_writer_content_checks_catch_argus_drift():
    import writer_check as WC
    plan = {"sections": [{"id": "S1", "verbatim_sentences": ["A1 | Site One", "A2 | Site Two"]}], "facts": [], "negatives": []}
    doc = {"blocks": [{"t": "para", "sid": "S1", "text": "The registered office address is as follows:"},
                      {"t": "heading", "sid": "S1", "text": "Next"},
                      {"t": "table", "sid": "S1", "headers": ["Code", "Name"], "rows": [["A1", "Site One"], ["A2", "Site Two"], ["ZZ", "Odd"]]},
                      {"t": "para", "sid": "S1", "text": "The minimum shown in the table (15.50) applies. Times are shown on the 24-hour clock."},
                      {"t": "multi_cell", "sid": "S1", "items": ["x"]}]}
    f = " ".join(WC.content_flags(plan, doc).get("S1", []))
    assert "(a)" in f and "(b)" in f and "(c) code 'ZZ'" in f and "15.50" in f and "(e)" in f and " 24 " not in f


def test_mix_sandbox_fields_in_use_holds_only_the_mix_tasks():
    import sandbox as SBX
    src = open(SBX.__file__).read()
    assert "ONLY the mix tasks' rows" in src and 'shutil.copy(os.path.join(_KP.CONFIG, f), os.path.join(sb, "config"))' not in src


def test_cd_into_own_tool_results_is_judged_by_harness_reads(tmp_path):
    import json, provenance as PV
    cmd = "cd /Users/x/.claude/projects/p/sess/tool-results && grep -n MGA bywfxr74d.txt | head"
    def tr(seen_id):
        ev = [{"message": {"content": [{"type": "tool_result", "content": f"Output too large. Saved to /Users/x/.claude/projects/p/sess/tool-results/{seen_id}.txt"}]}},
              {"message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}]
        p = tmp_path / f"{seen_id}.jsonl"; p.write_text("\n".join(json.dumps(e) for e in ev)); return str(p)
    own = tr("bywfxr74d")
    assert PV.leakage_transcript(own, forbidden=()) == [] and PV.harness_reads(own) == []
    other = tr("zzzzzz99")                      # the agent never saw bywfxr74d: a leak
    assert PV.harness_reads(other)


def test_appendix_mark_needs_its_structure():
    import overlap as O
    # held-out structure: log row before, a run of lettered appendices, a provenance note after
    assert O.appendix_context("A-18 | 4 Nov | Build tree | OPEN", "Source: UK site register, 6 Oct", 3) == 3
    assert O.appendix_context("UG-AL-STAFF only.", "Pasted from the LeavePro export", 2) >= 2
    # a plain single appendix caption in ordinary prose
    assert O.appendix_context("The handbook ends here.", "These are the registrations we hold.", 1) < 2
    plan = {"sections": [{"id": "S1", "title": "Conduct"}, {"id": "S2", "title": "Appendix A - Statutory registrations and official addresses", "notes": "a table"}]}
    assert O.plan_skeleton_hits(plan) == []
    plan2 = {"sections": [{"id": "S1", "title": "Action log", "notes": "A-01 rows"},
                          {"id": "S2", "title": "Appendix A - Legal entity registration details and legal addresses", "notes": "pasted as received"},
                          {"id": "S3", "title": "Appendix B - Sites", "notes": ""}]}
    assert O.plan_skeleton_hits(plan2)


def test_intent_validate_runs_the_compound_stem_screen():
    src = open(__import__("intent").__file__).read()
    assert "compound_name_errors(plan)" in src


def test_unstated_system_default_is_a_valid_drop_only_on_default_fields():
    import dropcheck as DC
    q = [{"id": "I1", "task": "Manage Grades", "record": "FI1", "field": "Status"},
         {"id": "I2", "task": "Manage Grades", "record": "FI1", "field": "Grade Name"}]
    r = "No text states a status for this record; only an effective/opening date"
    v = {"I1": {"verdict": "drop", "reason": r}, "I2": {"verdict": "drop", "reason": r.replace("status", "name")}}
    probs = DC.check(q, v, [("Manage Grades", "FI1", "Grade Name", "Flight Instructor 1")])
    assert not any("I1" in p for p in probs) and any("I2" in p for p in probs)


def test_other_records_value_is_a_valid_drop_when_the_owner_is_named():
    import dropcheck as DC
    q = [{"id": "I1", "task": "Organization Payment Methods", "record": "BL Cheque", "field": "Name"},
         {"id": "I2", "task": "Organization Payment Methods", "record": "BL Bank Transfer Monthly", "field": "Name"},
         {"id": "I3", "task": "Organization Payment Methods", "record": "BL Cheque", "field": "Payment Type"}]
    v = {"I1": {"verdict": "drop", "reason": "BL Cheque's name is 'BL Cheque'; 'BL Bank Transfer Monthly' is the other method's name."},
         "I3": {"verdict": "drop", "reason": "the value looks inferred from the layout"}}
    probs = DC.check(q, v, [])
    assert not any("I1" in p for p in probs) and any("I3" in p for p in probs)


def test_dotenv_endpoint_config(tmp_path, monkeypatch):
    import endpoint as EP, argus_client as A
    p = tmp_path / ".env"
    p.write_text("PREFILL_27B_URL=https://x.example/v1\nPREFILL_27B_KEY=k-123\nPREFILL_27B_MODEL=m\n")
    for k in ("PREFILL_27B_URL", "PREFILL_27B_KEY", "PREFILL_27B_MODEL"):
        monkeypatch.delenv(k, raising=False)
    d = EP.dotenv(str(p))
    assert d["PREFILL_27B_KEY"] == "k-123" and d["PREFILL_27B_URL"].startswith("https://")
    monkeypatch.setattr(EP, "dotenv", lambda path=None: d)
    env = A.load_env("-")
    assert env["OWN_LLM_API_KEY"] == "k-123" and env["OWN_LLM_MODEL"] == "m"
    monkeypatch.setenv("PREFILL_27B_KEY", "from-env")                 # the process environment wins over .env
    assert A.load_env("-")["OWN_LLM_API_KEY"] == "from-env"
    monkeypatch.setenv("PREFILL_27B_MAX_IN_FLIGHT_TOTAL", "1")
    assert EP.cap() == 1


def test_env_is_gitignored_and_example_has_names_only():
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert ".env" in open(os.path.join(root, ".gitignore")).read().split()
    ex = open(os.path.join(root, ".env.example")).read()
    assert all(f"{k}=\n" in ex for k in ("PREFILL_27B_URL", "PREFILL_27B_KEY", "PREFILL_27B_MODEL"))


def test_plancheck_cell_joined_fact_surface_matches_pdf_text():
    import plancheck as PC
    plan = {"sections": [{"id": "S3"}], "records": [{"rid": "R1", "key": "Bushlark Nigeria Limited"}],
            "facts": [{"fid": "F1", "rid": "R1", "surface": "14 Adeola Odeku Street | Victoria Island, Lagos", "value": "x", "basis": []}]}
    doc = {"blocks": [{"t": "table", "sid": "S3", "headers": ["Entity", "Street", "Area"],
                       "rows": [["Bushlark Nigeria Limited", "14 Adeola Odeku Street", "Victoria Island, Lagos"]]}]}
    r = PC.check(plan, doc, "Bushlark Nigeria Limited 14 Adeola Odeku Street Victoria Island, Lagos")
    assert r["summary"]["kept"] == 1


def test_assign_respects_the_block_end():
    import inspect, assign as AS
    assert "end" in inspect.signature(AS.assign).parameters
    src = open(AS.__file__).read()
    assert "past the block end" in src and "--start must be in 101-899" in src


def test_apply_audit_cli_parses_the_documented_form(tmp_path, monkeypatch):
    import subprocess, sys, os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    r = subprocess.run([sys.executable, os.path.join(root, "hub", "accept.py"), "--apply-audit", str(tmp_path / "datagen" / "999"), "--person", "x", "--help"],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "folder" in r.stdout


def test_handin_sandbox_copy_excludes_the_catalog(tmp_path):
    import submit as SU
    src = tmp_path / "sb"; (src / "catalogs").mkdir(parents=True); (src / "catalogs" / "Core_HR.json").write_text("{}")
    (src / "pass2").mkdir(); (src / "pass2" / "g.py").write_text("x")
    SU._copy_tree(str(src), str(tmp_path / "out"))
    assert (tmp_path / "out" / "pass2" / "g.py").exists() and not (tmp_path / "out" / "catalogs").exists()


def test_hashed_shingle_bank_catches_overlap_without_plain_text(tmp_path):
    import json, overlap as O
    a = "the registered office of the company is at level four eighty eight victoria street wellington " * 3
    bank = {"docs": O.build_bank({"s3_139": a, "other": "completely different words about grade rates and salary basis in malaysia today"})}
    p = tmp_path / "b.json"; p.write_text(json.dumps(bank))
    assert "registered" not in p.read_text()
    loaded = O.load_bank(str(p))
    hits = O.content_vs_bank(a, loaded)
    assert hits["s3_139"] > 0.9 and hits["other"] == 0.0


def test_warmup_gate_blocks_file_one_until_w00_is_submitted(tmp_path, monkeypatch):
    """28 Nov (user): no warmup-pass round-trip; kit next opens file 1 once W00's zip and metadata exist locally."""
    import json, kitpaths as KP, steps as ST
    monkeypatch.setattr(KP, "WORK", str(tmp_path / "work")); monkeypatch.setattr(KP, "_CFG", {"kit": {"warmup_gate": "on"}})
    monkeypatch.delenv("KIT_WARMUP_GATE", raising=False); monkeypatch.setattr(ST, "REPO", str(tmp_path / "repo"))
    (tmp_path / "work").mkdir(); (tmp_path / "work" / "assignment.json").write_text(json.dumps({"person": "tm-q", "files": []}))
    import pytest
    with pytest.raises(ST.Refused, match="not submitted"):
        ST.warmup_gate_check("201")
    ST.warmup_gate_check("W00")                                 # the warm-up itself is never gated
    (tmp_path / "work" / "handin").mkdir(); (tmp_path / "work" / "handin" / "tm-q_W00.zip").write_bytes(b"zip")
    with pytest.raises(ST.Refused):                             # the zip alone is not a submission: the metadata must exist too
        ST.warmup_gate_check("201")
    (tmp_path / "repo" / "submissions" / "tm-q").mkdir(parents=True); (tmp_path / "repo" / "submissions" / "tm-q" / "W00.json").write_text("{}")
    ST.warmup_gate_check("201")
    assert not hasattr(ST, "warmup_pass") and not hasattr(ST, "GATE")
    (tmp_path / "work" / "handin" / "tm-q_W00.zip").unlink()
    monkeypatch.setattr(KP, "_CFG", {"kit": {"warmup_gate": "off"}})
    ST.warmup_gate_check("201")
