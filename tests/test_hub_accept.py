"""M3-hub: `hub accept` on a synthetic skill hand-in built from the skill's worked example (passes), and tampered variants that must fail
at the right step."""
import csv, json, os, shutil
import pytest

import kitpaths as KP

SKILL = os.path.expanduser("~/Desktop/prefill-datagen-skill")
WE = os.path.join(SKILL, "reference", "worked_example")
HUBV = os.path.join(KP.REPO, "hub", "skill_versions", "v1.1")
pytestmark = pytest.mark.skipif(not (os.path.isdir(WE) and os.path.isdir(HUBV)), reason="skill folder or hub/skill_versions fixture not present (owner machine only; G18)")
STAGES = ["plan", "plan_checks", "brief", "write", "render", "completeness", "pass2", "reconcile", "review", "emit", "sweep", "datacard"]


def _docx_from_md(md, path):
    from docx import Document
    d = Document(); table = None
    for line in md.splitlines():
        s = line.strip()
        if s.startswith("# ["):
            d.add_heading(s.split("] ", 1)[1], level=1); table = None; continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(set(c) <= set("-:") for c in cells if c):
                continue
            if table is None:
                table = d.add_table(rows=0, cols=len(cells))
            row = table.add_row().cells
            for i, c in enumerate(cells):
                row[i].text = c
            continue
        table = None
        if s:
            d.add_paragraph(s)
    d.save(path)


def build_handin(root):
    datagen_dir = root / "datagen"; f = datagen_dir / "900"; (f / "key").mkdir(parents=True)
    a = json.load(open(os.path.join(WE, "01_assignment.json")))
    (f / "assignment.json").write_text(json.dumps(a["files"][0]))
    shutil.copy(os.path.join(WE, "02_plan.json"), f / "plan.json")
    shutil.copy(os.path.join(WE, "03_brief.md"), f / "brief.md")
    shutil.copy(os.path.join(WE, "04_content.md"), f / "content.md")
    (f / "intent.md").write_text("intent\n")
    doc = f / "900_Core_HR_Workshop_2_Minutes.docx"
    _docx_from_md(open(os.path.join(WE, "04_content.md")).read(), str(doc))
    import writers_v2 as W
    (f / "document.txt").write_text(W.extract(str(doc)))
    for s in ("json", "sidecar.csv", "negatives.csv", "masked.csv"):
        src = os.path.join(WE, "12_key", "900__core_hr" + ("." + s if s == "json" else "_" + s))
        shutil.copy(src, f / "key" / os.path.basename(src))
    shutil.copy(os.path.join(WE, "12_key", "900_datacard.json"), f / "key" / "900_datacard.json")
    for stage, fn in (("plan", "plan.md"), ("write", "write.md"), ("complete", "complete.md"), ("pass2", "pass2.md"), ("review", "review.md"), ("sweep", "sweep.md")):
        b = f / "blind" / stage; b.mkdir(parents=True)
        shutil.copy(os.path.join(HUBV, "stages", fn), b / fn)
        for s in ("CONVENTIONS.md", "formats.md", "checks.md"):
            shutil.copy(os.path.join(HUBV, s), b / s)
        (b / "report.md").write_text("report\n")
    shutil.copy(os.path.join(WE, "10_review_verdicts.json"), f / "blind" / "review" / "review_verdicts.json")
    with open(f / "stage_log.jsonl", "w") as fh:
        for s in STAGES:
            fh.write(json.dumps({"stage": s, "checks": {"prompt_unchanged": "yes", "ok": "yes"}}) + "\n")
    # warm-up labels: the hub key's own non-neutral rows (a perfect labeller)
    kd = os.path.join(SKILL, "reference", "warmup", "KEY_open_only_after_labelling")
    w = datagen_dir / "warmup" / "blind" / "pass2"; w.mkdir(parents=True)
    rows = [r for r in csv.DictReader(open(os.path.join(kd, "warmup_key.csv"))) if not r["neutral"]]
    with open(w / "pass2_values.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "value"], extrasaction="ignore"); wr.writeheader(); [wr.writerow(r) for r in rows]
    (datagen_dir / "warmup_result.json").write_text(json.dumps({"result": "PASS"}))
    return f


@pytest.fixture()
def hub(tmp_path, monkeypatch):
    import importlib
    kd = os.path.join(SKILL, "reference", "warmup", "KEY_open_only_after_labelling")
    monkeypatch.setattr(KP, "HUB", {"warmup_key_dir": kd, "warmup_catalog_slice": os.path.join(SKILL, "reference", "warmup", "catalog_slice.json")})
    monkeypatch.setattr(KP, "WORK", str(tmp_path / "hubwork"))
    (tmp_path / "hubwork" / "assignments").mkdir(parents=True)
    a = json.load(open(os.path.join(WE, "01_assignment.json")))
    (tmp_path / "hubwork" / "assignments" / "demo.json").write_text(json.dumps(a))
    monkeypatch.setitem(KP.HUB, "assignments_dir", str(tmp_path / "hubwork" / "assignments"))
    import accept as A
    importlib.reload(A)
    return A, build_handin(tmp_path)


def steps(r, tag=None):
    return {f["step"] for f in r["findings"] if tag is None or f["tag"] == tag}


def test_clean_handin_has_no_method_findings(hub):
    A, f = hub
    r = A.accept(str(f), "demo")
    real = [x for x in r["findings"] if x["step"] != 11]          # step 11 needs the hub-local plain list / eval texts (not in tests)
    assert real == [], real
    assert r["facts"]["warmup_rescore"]["result"] == "PASS"
    assert r["facts"]["audit_n"] == 80 and "contributor's first 2 files" in r["facts"]["audit_n_why"]
    assert os.path.exists(r["facts"]["audit_packet"])


def test_edited_stage_prompt_is_held(hub):
    A, f = hub
    p = f / "blind" / "pass2" / "pass2.md"; p.write_text(p.read_text() + "\nbe generous\n")
    assert 2 in steps(A.accept(str(f), "demo"), "HOLD")


def test_hand_edited_value_out_of_options_is_rejected(hub):
    A, f = hub
    k = f / "key" / "900__core_hr.json"; s = k.read_text().replace('"Annually"', '"Yearly"'); k.write_text(s)
    assert 6 in steps(A.accept(str(f), "demo"), "REJECT")


def test_checklist_no_is_held(hub):
    A, f = hub
    p = f / "stage_log.jsonl"; lines = p.read_text().splitlines(); lines[9] = json.dumps({"stage": "emit", "checks": {"no_key_value_hand_edited": "no"}})
    p.write_text("\n".join(lines) + "\n")
    assert 3 in steps(A.accept(str(f), "demo"), "HOLD")


def test_failed_warmup_is_rejected(hub):
    A, f = hub
    w = f.parent / "warmup" / "blind" / "pass2" / "pass2_values.csv"
    rows = list(csv.DictReader(open(w)))[:10]
    with open(w, "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0])); wr.writeheader(); [wr.writerow(r) for r in rows]
    assert 4 in steps(A.accept(str(f), "demo"), "REJECT")


def test_trap_value_in_key_is_held(hub):
    A, f = hub
    k = f / "key" / "900__core_hr.json"; k.write_text(k.read_text().replace('"32500"', '"31000"'))
    assert 9 in steps(A.accept(str(f), "demo"), "HOLD")


def test_duplicate_partial_row_is_held(hub):
    A, f = hub
    k = f / "key" / "900__core_hr.json"; key = json.loads(k.read_text())
    for c in key["categories"]:
        for t in c["tasks"]:
            if t["TaskName"] == "Manage Grade Rates":
                rows = t["records"][0]["files"]["Grade Rate Values"]; rows.append({"Grade Name": rows[0]["Grade Name"]})
    k.write_text(json.dumps(key))
    assert 10 in steps(A.accept(str(f), "demo"), "HOLD")


def test_drop_with_inference_reason_is_held(hub):
    A, f = hub
    p = f / "blind" / "review" / "review_verdicts.json"; v = json.loads(p.read_text())
    v["I003"] = {"verdict": "drop", "quote": "", "reason": "only inferred from Scotland"}
    p.write_text(json.dumps(v))
    assert 10 in steps(A.accept(str(f), "demo"), "HOLD")


def test_unknown_quote_is_flagged(hub):
    A, f = hub
    p = f / "key" / "900__core_hr_sidecar.csv"; rows = list(csv.DictReader(open(p)))
    rows[0]["quote"] = "This sentence is nowhere in the document."
    with open(p, "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0])); wr.writeheader(); [wr.writerow(r) for r in rows]
    assert 7 in steps(A.accept(str(f), "demo"))
