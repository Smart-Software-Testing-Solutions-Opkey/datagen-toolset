"""M3 kit side: a finished kit run (built from the skill's worked example in the kit's WORK layout, every step recorded as the machine
records it) -> `kit submit` -> the skill hand-in layout -> `hub accept` UNCHANGED gives the same verdict as the skill hand-in
(no finding but step 11's unconfigured hub lists). Plus `hub assign`."""
import csv, json, os, shutil, sys
import pytest

import kitpaths as KP
sys.path.insert(0, os.path.join(KP.REPO, "kit"))
import steps as ST  # noqa: E402
import submit as SU  # noqa: E402

SKILL = os.path.expanduser("~/Desktop/prefill-datagen-skill")
WE = os.path.join(SKILL, "reference", "worked_example")
pytestmark = pytest.mark.skipif(not os.path.isdir(WE), reason="skill folder not present")
KD = os.path.join(SKILL, "reference", "warmup", "KEY_open_only_after_labelling")


def _transcript(tr, agent, text):
    with open(tr / f"{agent}.jsonl", "w") as fh:
        fh.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")
        fh.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": f"done ({agent})"}]}}) + "\n")


def build_kit_run(tmp, monkeypatch):
    import writers_v2 as W, skill_key as SK
    work = tmp / "work"; monkeypatch.setattr(KP, "WORK", str(work)); monkeypatch.setattr(KP, "SANDBOX_BASE", str(tmp / "sb"))
    tr = tmp / "tr"; tr.mkdir(); monkeypatch.setattr(KP, "TRANSCRIPT_ROOTS", [str(tr)])
    KP.ensure_work()
    a = json.load(open(os.path.join(WE, "01_assignment.json"))); json.dump(a, open(work / "assignment.json", "w"))
    n = "900"; w = lambda *p: os.path.join(str(work), *p)
    shutil.copy(os.path.join(WE, "02_plan.json"), w("plans", f"{n}.plan.json"))
    shutil.copy(os.path.join(WE, "03_brief.md"), w("plans", f"{n}.brief.md"))
    blocks = SK.content_md_to_blocks(open(os.path.join(WE, "04_content.md")).read())
    blocks.update(format="docx", title="Core HR Workshop 2 Minutes")
    os.makedirs(w("written", n)); json.dump(blocks, open(w("written", n, "blocks.json"), "w")); open(w("written", n, "intent.md"), "w").write("minutes\n")
    doc = w("docs", f"{n}_Core_HR_Workshop_2_Minutes.docx"); W.render(blocks, doc, "seed")
    os.makedirs(w("checks", n)); open(w("checks", n, "extract.txt"), "w").write(W.extract(doc))
    # the final key in the kit's ground_truth layout: link copies filled, kit sidecar columns
    key = json.load(open(os.path.join(WE, "12_key", "900__core_hr.json")))
    sside = list(csv.DictReader(open(os.path.join(WE, "12_key", "900__core_hr_sidecar.csv"))))
    gt, errs = SK.to_gt(key, sside, os.path.basename(doc)); assert not errs, errs
    stem = w("ground_truth", f"{n}_Core_HR_Workshop_2_Minutes__core_hr")
    canon = gt.to_json(); json.dump(canon, open(stem + ".json", "w"))
    have = {(r["task"], r["record_key"], r["file_id"], r["row"], r["field"]) for r in sside}
    form = {"literal": "literal", "normalised": "normalised", "reference": "code_defined", "implied": "implied", "composed": "composed"}
    cols = ["task", "record_key", "file_id", "row", "field", "value", "label", "origin", "plan_form", "surface_form", "planned_distance",
            "measured_distance", "quote", "surface", "basis", "code", "identity_variants", "key_copy", "writer_dropped", "ref_field", "writer_added"]
    with open(stem + "_sidecar.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); wr.writeheader()
        for r in sside:
            wr.writerow(dict(r, plan_form=form.get(r["value_kind"], "literal"), measured_distance=r.get("loc", "")))
        for t, rk, sec, i, f, v in SK.key_cells(canon):
            if (t, rk, sec, str(i), f) not in have:
                wr.writerow({"task": t, "record_key": rk, "file_id": sec, "row": i, "field": f, "value": v, "label": "confirmed", "key_copy": "Y"})
    shutil.copy(os.path.join(WE, "12_key", "900__core_hr_negatives.csv"), stem + "_negatives.csv")
    m = list(csv.DictReader(open(os.path.join(WE, "12_key", "900__core_hr_masked.csv"))))
    with open(stem + "_masked.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value"], extrasaction="ignore"); wr.writeheader(); wr.writerows(m)
    os.makedirs(w("reconcile", n)); shutil.copy(os.path.join(WE, "10_review_verdicts.json"), w("reconcile", n, "review_verdicts.json"))
    # machine state: every step done (AGENT steps with their task, sandbox, transcript, tokens) or skipped
    M = ST.Machine(ST.default_steps(), verify_lock=False); st = M.load(n)
    for s in M.steps:
        if s.name in ("write_argus", "pair_review", "dup_review", "dup_apply", "negcheck_review", "negcheck_apply", "judge_review", "judge_apply"):
            st["steps"][s.name] = {"status": "skipped"}; continue
        if s.kind == "SCRIPT":
            st["steps"][s.name] = {"status": "done", "attempts": 1, "result": {"ok": True}}; continue
        sb = ""
        if s.role in ST.BLIND_ROLES:
            sb = str(tmp / "sb" / f"{n}_{s.role}"); os.makedirs(os.path.join(sb, "docs")); shutil.copy(doc, os.path.join(sb, "docs"))
        text = f"TASK {s.name} for {n}\n"; tp = w("plans", f"{n}.inputs", f"task_{s.name}.txt"); os.makedirs(os.path.dirname(tp), exist_ok=True)
        open(tp, "w").write(text); _transcript(tr, f"ag{s.name}", text)
        st["steps"][s.name] = {"status": "done", "attempts": 0, "task_path": tp, "task_sha": ST.sha_text(text), "sandbox": sb,
                               "agent_id": f"ag{s.name}", "tokens": 1000, "transcript": str(tr / f"ag{s.name}.jsonl"), "t_done": "2026-11-26 18:00:00"}
    M.snapshot(n, st); M.save(n, st)
    # the warm-up: a perfect labeller
    Wm = ST.Machine(SU.warmup_steps(), verify_lock=False); ws = Wm.load("W00")
    os.makedirs(w("warmup")); rows = [r for r in csv.DictReader(open(os.path.join(KD, "warmup_key.csv"))) if not r["neutral"]]
    with open(w("warmup", "pass2_values.csv"), "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "value"], extrasaction="ignore"); wr.writeheader(); wr.writerows(rows)
    tp = w("plans", "W00.inputs", "task_warmup.txt"); os.makedirs(os.path.dirname(tp)); open(tp, "w").write("WARM\n"); _transcript(tr, "agw", "WARM\n")
    ws["steps"] = {"warmup_prep": {"status": "done"}, "warmup": {"status": "done", "task_path": tp, "sandbox": "", "transcript": str(tr / "agw.jsonl"),
                                                                 "agent_id": "agw", "tokens": 1000}, "warmup_export": {"status": "done"}}
    Wm.save("W00", ws)
    return M, Wm, n


@pytest.fixture()
def run(tmp_path, monkeypatch):
    return build_kit_run(tmp_path, monkeypatch) + (tmp_path,)


def test_submit_writes_the_skill_layout(run):
    M, Wm, n, tmp = run
    d = SU.submit(n, machine=M, warm_machine=Wm)
    for f in ("assignment.json", "plan.json", "brief.md", "content.md", "intent.md", "document.txt", "stage_log.jsonl",
              "key/900__core_hr.json", "key/900__core_hr_sidecar.csv", "key/900__core_hr_negatives.csv", "key/900__core_hr_masked.csv", "key/900_datacard.json",
              "blind/plan/plan.md", "blind/write/write.md", "blind/complete/report.md", "blind/pass2/pass2.md", "blind/review/review_verdicts.json",
              "blind/sweep/sweep.md"):
        assert os.path.exists(os.path.join(d, f)), f
    assert os.path.exists(os.path.join(os.path.dirname(d), "warmup", "blind", "pass2", "pass2_values.csv"))
    assert not os.path.exists(os.path.join(os.path.dirname(d), "warmup_result.json"))            # the kit never scores its own warm-up
    hdr = open(os.path.join(d, "key", "900__core_hr_sidecar.csv")).readline().strip().split(",")
    assert hdr == SU.SKILL_SIDE + SU.CITE_COLS               # the skill columns, then the citation + location columns (27 Nov)
    assert json.load(open(os.path.join(d, "key", "900_datacard.json")))["skill_version"].startswith("kit-")
    with pytest.raises(SU.SubmitRefused, match="never overwritten"):
        SU.submit(n, machine=M, warm_machine=Wm)


def test_hub_accept_runs_unchanged_on_a_kit_hand_in(run, monkeypatch):
    M, Wm, n, tmp = run
    d = SU.submit(n, machine=M, warm_machine=Wm)
    import importlib, kit_version as KV
    vdir = tmp / "versions"; v = KV.build(str(vdir))
    monkeypatch.setattr(KP, "HUB", {"warmup_key_dir": KD, "warmup_catalog_slice": os.path.join(SKILL, "reference", "warmup", "catalog_slice.json"),
                                    "skill_versions_dir": str(vdir), "assignments_dir": str(tmp / "assign")})
    os.makedirs(tmp / "assign"); shutil.copy(os.path.join(WE, "01_assignment.json"), tmp / "assign" / "demo.json")
    monkeypatch.setattr(KP, "WORK", str(tmp / "hubwork"))
    import accept as A
    importlib.reload(A)
    r = A.accept(d, "demo")
    assert r["facts"]["skill_version"] == v
    real = [x for x in r["findings"] if x["step"] != 11]
    assert real == [], real
    assert r["facts"]["warmup_rescore"]["result"] == "PASS" and r["facts"]["key_values"] == 43
    # an edited kit prompt in a blind folder is caught exactly as for the skill
    p = os.path.join(d, "blind", "pass2", "pass2.md"); open(p, "a").write("\nbe generous\n")
    shutil.rmtree(os.path.join(KP.WORK, "audit"))
    assert 2 in {x["step"] for x in A.accept(d, "demo")["findings"] if x["tag"] == "HOLD"}


def test_submit_refuses_unfinished_or_halted(run):
    M, Wm, n, tmp = run
    st = M.load(n); st["steps"].pop("ledger"); M.save(n, st)
    with pytest.raises(SU.SubmitRefused, match="not finished"):
        SU.submit(n, machine=M, warm_machine=Wm)
    st["steps"]["ledger"] = {"status": "done"}; st["status"] = "HALT"; st["halt"] = "x"; M.save(n, st)
    with pytest.raises(SU.SubmitRefused, match="HALT"):
        SU.submit(n, machine=M, warm_machine=Wm)


def test_hub_assign_balances_and_never_reuses(tmp_path, monkeypatch):
    import collections, assign as AS
    monkeypatch.setattr(KP, "WORK", str(tmp_path)); monkeypatch.setattr(KP, "HUB", {})
    pool = [{"industry": f"sector{chr(97 + i) * 3}", "countries": ["United Kingdom"], "client_profile": "p"} for i in range(26)]
    a = AS.assign("alice", 10, pool); b = AS.assign("bob", 10, pool)
    fs = a["files"] + b["files"]
    assert len({f["file_no"] for f in fs}) == 20 and all("101" <= f["file_no"] < "900" for f in fs)
    assert len({f["industry"] for f in fs}) == 20 and not any(f["format"] == "pptx" for f in fs)
    c = collections.Counter(f["source_type"] for f in fs)
    assert abs(c["project_artefact"] / 20 - 0.35) <= 0.05 and abs(c["system_export"] / 20 - 0.15) <= 0.05
    assert all(f["format"] == "xlsx" for f in fs if f["source_type"] == "system_export")
    with pytest.raises(SystemExit):
        AS.assign("alice", 1, pool)
    assert a["budget_tokens"] > 0 and a["corpus_id"] == "teamgen-b2-alice"


def test_hub_assign_pool_rule_views_and_batch1_cells(tmp_path, monkeypatch):
    """Reviewer ruling 26 Nov: cell = (industry, countries, profile) used once; an industry at most 8 times (batch 1 counts); the catalog
    view follows the 60:20:20 corpus deficit with batch 1 as 20 full files, unless fixed; mix files carry 1-3 deficit tasks."""
    import collections, assign as AS, pool_build as PB
    monkeypatch.setattr(KP, "WORK", str(tmp_path)); monkeypatch.setattr(KP, "HUB", {})
    pool = [{"industry": "harbour tug operator", "countries": [c], "client_profile": f"tugs {c}"} for c in "ABCDEFGHIJ"]
    a = AS.assign("p1", 6, pool, earlier_cells=[{"industry": "harbour tug operator", "countries": ["A"]},
                                                {"industry": "tug operator for the harbour", "countries": ["Z"]}])
    assert "A" not in [f["countries"][0] for f in a["files"]]                      # batch 1's cell is used
    with pytest.raises(SystemExit):                                                # 2 earlier + 6 = 8: the industry is full
        AS.assign("p2", 1, pool, earlier_cells=[{"industry": "harbour tug operator", "countries": ["A"]},
                                                {"industry": "tug operator for the harbour", "countries": ["Z"]}])
    big = PB.build()
    assert len(big) >= 1000 and len({(c["industry"], tuple(c["countries"])) for c in big}) == len(big)
    assert max(collections.Counter(c["industry"] for c in big).values()) <= 8
    v = AS.assign("p3", 40, big)
    cv = collections.Counter(f["catalog_view"] for f in v["files"])
    assert cv["full"] == 0 and cv["names_only"] + cv["mix"] == 40 and cv["names_only"] > cv["mix"] > 0, cv
    assert all(1 <= len(f["mix_tasks"]) <= 3 for f in v["files"] if f["catalog_view"] == "mix")
    s1 = AS.assign("p4", 5, big, view="full")
    assert {f["catalog_view"] for f in s1["files"]} == {"full"}
    assert len({f["file_no"] for f in v["files"] + s1["files"]}) == 45


def test_assign_prefers_country_sets_under_the_10pct_cap(tmp_path):
    import sys, os, json
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub"))
    import assign as AS
    pool = [{"industry": f"ind{i}", "countries": ["Ireland"], "client_profile": f"ind{i}, ~100 staff, one employing company"} for i in range(5)]
    pool += [{"industry": f"other{i}", "countries": ["Kenya"], "client_profile": f"other{i}, ~100 staff, one employing company"} for i in range(5)]
    earlier = [{"industry": f"e{i}", "countries": ["Ireland"]} for i in range(3)] + [{"industry": f"x{i}", "countries": [f"C{i}"]} for i in range(17)]
    r = AS.assign("tst", 1, pool, adir=str(tmp_path), earlier_cells=earlier, view="full", start=900)
    assert r["files"][0]["countries"] == ["Kenya"]            # Ireland would be 4/21 > 10%


def test_zip_hand_ins_pass_hub_step0_then_the_unchanged_steps(run, monkeypatch):
    """28 Nov: kit submit W00 + NNN -> zips + metadata; hub accept on the ZIPS (step 0, inbox) gives the same verdict as on the folder."""
    import importlib, kit_version as KV, handin as H
    M, Wm, n, tmp = run
    ws = Wm.load("W00"); Wm.snapshot("W00", ws); Wm.save("W00", ws)
    wz, wm, wmeta = SU.handin("W00", machine=M, warm_machine=Wm, repo=str(tmp / "repo"))
    z, mp, meta = SU.handin(n, machine=M, warm_machine=Wm, repo=str(tmp / "repo"))
    txt = open(mp).read().lower()
    assert "marrowby" not in txt and "workshop" not in txt and "doc/document.docx" in meta["files"]
    vdir = tmp / "versions"; KV.build(str(vdir))
    monkeypatch.setattr(KP, "HUB", {"warmup_key_dir": KD, "warmup_catalog_slice": os.path.join(SKILL, "reference", "warmup", "catalog_slice.json"),
                                    "skill_versions_dir": str(vdir), "assignments_dir": str(tmp / "assign"), "inbox": str(tmp / "inbox")})
    os.makedirs(tmp / "assign"); shutil.copy(os.path.join(WE, "01_assignment.json"), tmp / "assign" / "demo.json")
    monkeypatch.setattr(KP, "WORK", str(tmp / "hubwork"))
    import accept as A
    importlib.reload(A)
    w = A.accept_handin(wz, "demo", wm)
    assert w["verdict"] == "READY_FOR_AUDIT" and w["facts"]["warmup_score"]["result"] == "PASS"
    r = A.accept_handin(z, "demo", mp)
    assert r["facts"]["folder"] == str(tmp / "inbox" / "demo" / n) and r["facts"]["step0_metadata"] == "matched"
    assert [x for x in r["findings"] if x["step"] != 11] == [] and r["facts"]["warmup_rescore"]["result"] == "PASS"
