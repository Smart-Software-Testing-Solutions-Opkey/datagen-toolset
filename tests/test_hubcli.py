"""28 Nov: hub/hub (hub/hubcli.py), the owner's assign / accept / audit / done / status / warmup-record, over the existing hub code.
Git runs only in temp repos (a local bare repo is the remote). Hubs here are temp folders with their own kit.toml."""
import csv, json, os, shutil, subprocess, sys
from types import SimpleNamespace
import pytest

import kitpaths as KP
sys.path.insert(0, os.path.join(KP.REPO, "kit")); sys.path.insert(0, os.path.join(KP.REPO, "hub"))
import handin as H  # noqa: E402
import hubcli as HC  # noqa: E402
import kitcli  # noqa: E402

PY = sys.executable
HUBCLI = os.path.join(KP.REPO, "hub", "hubcli.py")


SPEC = {"source_type": "everyday_business", "genre": "policy extract", "format": "docx", "writer": "claude", "size": "M", "density": "medium",
        "industry": "old industry", "countries": ["Elsewhere"], "client_profile": "old profile", "tester_style": False, "catalog_view": "full"}


def mkhub(root, name, module=None, assignments=None, ledger=None, hub=None):
    d = root / name; w = d / "work"; (w / "assignments").mkdir(parents=True)
    t = f'[paths]\nwork = "{w}"\nsandbox_base = "{root / "sb"}"\n'
    if module:
        t += f'\n[kit]\nmodule = "{module}"\n'
    if hub:
        t += "\n[hub]\n" + "".join(f'{k} = "{v}"\n' for k, v in hub.items())
    (d / "kit.toml").write_text(t)
    for p, files in (assignments or {}).items():
        (w / "assignments" / f"{p}.json").write_text(json.dumps({"person": p, "batch": "b1", "files": [dict(SPEC, file_no=n) for n in files]}))
    if ledger is not None:
        (w / "accepted_ledger.json").write_text(json.dumps(ledger))
    return str(d / "kit.toml")


def mklocal(tmp, monkeypatch, modules, owner="owner-x"):
    p = tmp / "hub.local.toml"
    p.write_text(f'owner = "{owner}"\nremote = "origin"\n\n[modules]\n' + "".join(f'{a} = "{v}"\n' for a, v in modules.items()))
    monkeypatch.setenv("HUB_LOCAL_TOML", str(p))
    return HC.load_local(str(p))


def run(*args, env=None):
    r = subprocess.run([PY, HUBCLI, *args], capture_output=True, text=True, env=dict(os.environ, **(env or {})), cwd=KP.REPO)
    return r.returncode, r.stdout.strip().splitlines(), r.stderr


# ------------------------------------------------------------------------------------------------ hub.local.toml
def test_alias_mapping_several_aliases_one_hub(tmp_path, monkeypatch):
    ch = mkhub(tmp_path, "corehr_hub"); gl = mkhub(tmp_path, "gl_hub", "General Ledger")
    local = mklocal(tmp_path, monkeypatch, {"corehr": ch, "core_hr": ch, "gl": gl, "absence": ""})
    hs = HC.hubs(local)
    assert len(hs) == 2 and sorted(hs[0].aliases) == ["core_hr", "corehr"]
    h = HC.hub_for(local, "gl")
    assert h.module == "General Ledger" and h.work == str(tmp_path / "gl_hub" / "work")
    assert h.assignments_dir == str(tmp_path / "gl_hub" / "work" / "assignments") and h.dir == str(tmp_path / "gl_hub")
    assert HC.hub_for(local, "core_hr").module == "Core HR"


def test_missing_map_prints_one_line_and_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("HUB_LOCAL_TOML", str(tmp_path / "nope" / "hub.local.toml"))
    assert HC.main(["status"]) == 2
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "is missing: copy hub.local.toml.example to hub.local.toml" in out[0] and "[modules]" in out[0]


def test_unknown_or_empty_alias_prints_what_to_add(tmp_path, monkeypatch, capsys):
    mklocal(tmp_path, monkeypatch, {"gl": mkhub(tmp_path, "gl_hub", "General Ledger"), "absence": ""})
    assert HC.main(["assign", "payroll", "tm-a", "3"]) == 2
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and "unknown module 'payroll'" in out[0] and 'payroll = "<path of that module\'s hub kit.toml>"' in out[0]
    assert HC.main(["status", "--module", "absence"]) == 2
    assert "module 'absence' has no path" in capsys.readouterr().out


def test_example_is_safe_and_shipped():
    t = open(os.path.join(KP.REPO, "hub.local.toml.example")).read()
    import tomllib
    d = tomllib.loads(t)
    assert set(d["modules"]) >= {"corehr", "core_hr", "gl", "absence"} and all(v == "" for v in d["modules"].values())
    assert d["owner"] == "" and "/Users/" not in t and "benchmark_data" not in t
    assert "hub.local.toml.example" in kitcli.locked_paths() and "hub.local.toml" not in kitcli.locked_paths()


# ------------------------------------------------------------------------------------------------ names and inference
def test_zip_name_parsing():
    assert HC.parse_zip("/x/y/p_123.zip") == ("p", "123")
    assert HC.parse_zip("p_W00.zip") == ("p", "W00")
    assert HC.parse_zip("tm-anna_2_301.zip") == ("tm-anna_2", "301")
    for bad in ("p-123.zip", "p_12.zip", "P_123.zip", "p_123.tar", "p_w00.zip", "_123.zip"):
        with pytest.raises(HC.HubError):
            HC.parse_zip(bad)


def test_module_inference(tmp_path, monkeypatch):
    ch = mkhub(tmp_path, "ch", assignments={"tm-a": ["201", "202"], "tm-b": ["301"]})
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-a": ["401"], "tm-c": ["301"]})
    local = mklocal(tmp_path, monkeypatch, {"corehr": ch, "core_hr": ch, "gl": gl})
    assert HC.infer_hub(local, "tm-a", "202").module == "Core HR"
    assert HC.infer_hub(local, "tm-a", "401").module == "General Ledger"
    assert HC.infer_hub(local, "tm-c", "W00").module == "General Ledger"           # W00: the person's (only) assignment
    with pytest.raises(HC.HubError, match="ambiguous"):
        HC.infer_hub(local, "tm-a", "W00")                                       # assigned in two hubs
    with pytest.raises(HC.HubError, match="no hub .* pass --module"):
        HC.infer_hub(local, "tm-a", "999")
    with pytest.raises(HC.HubError, match="no hub"):
        HC.infer_hub(local, "tm-z", "W00")
    assert HC.infer_hub(local, "tm-a", "W00", module="gl").module == "General Ledger"


# ------------------------------------------------------------------------------------------------ git: the metadata fetch
def git(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture()
def gitenv(tmp_path, monkeypatch):
    (tmp_path / "gitconfig").write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig")); monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for k in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{k}_NAME", "Test"); monkeypatch.setenv(f"GIT_{k}_EMAIL", "test@example.invalid")
    bare = str(tmp_path / "remote.git"); git(str(tmp_path), "init", "-q", "--bare", "-b", "main", bare)
    tm = tmp_path / "teammate"; tm.mkdir(); git(str(tm), "init", "-q", "-b", "main")
    (tm / "submissions" / "tm-q").mkdir(parents=True); (tm / "submissions" / "tm-q" / "201.json").write_text('{"nnn": "201", "person": "tm-q"}\n')
    git(str(tm), "add", "."); git(str(tm), "commit", "-q", "-m", "meta"); git(str(tm), "remote", "add", "origin", bare)
    git(str(tm), "push", "-q", "origin", "HEAD:refs/heads/datagen/tm-q")
    owner = tmp_path / "ownerkit"; owner.mkdir(); git(str(owner), "init", "-q", "-b", "main"); git(str(owner), "remote", "add", "origin", bare)
    return str(owner)


def test_fetch_meta_from_the_person_branch(tmp_path, monkeypatch, gitenv):
    h = HC.hub_for(mklocal(tmp_path, monkeypatch, {"gl": mkhub(tmp_path, "gl", "General Ledger")}), "gl")
    p = HC.fetch_meta(h, "tm-q", "201", "origin", cwd=gitenv)
    assert p == str(tmp_path / "gl" / "inbox_meta" / "tm-q_201.json") and json.load(open(p)) == {"nnn": "201", "person": "tm-q"}
    with pytest.raises(HC.HubError, match="is not on datagen/tm-q"):
        HC.fetch_meta(h, "tm-q", "202", "origin", cwd=gitenv)
    with pytest.raises(HC.HubError, match="git fetch origin datagen/tm-x failed"):
        HC.fetch_meta(h, "tm-x", "201", "origin", cwd=gitenv)


def test_accept_fetches_meta_then_calls_accept_handin(tmp_path, monkeypatch, gitenv, capsys):
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-q": ["201"]})
    local = mklocal(tmp_path, monkeypatch, {"gl": gl}); h = HC.hub_for(local, "gl")
    HC.record_warmup(h, "tm-q", {"facts": {"warmup_score": {"result": "PASS", "precision": 1.0, "recall": 1.0, "planted": {}}}}, "r")
    monkeypatch.setenv("HUB_GIT_DIR", gitenv)
    calls = []
    A = SimpleNamespace(accept_handin=lambda zp, person, meta, *a, **k: calls.append((zp, person, meta)) or
                        {"verdict": "READY_FOR_AUDIT", "facts": {}, "findings": []})
    monkeypatch.setattr(HC, "bind", lambda hub: SimpleNamespace(A=A))
    zp = tmp_path / "tm-q_201.zip"; zp.write_bytes(b"zip")
    assert HC.main(["accept", str(zp)]) == 0
    assert calls == [(str(zp), "tm-q", str(tmp_path / "gl" / "inbox_meta" / "tm-q_201.json"))]
    out = capsys.readouterr().out.splitlines()
    assert out == ["READY_FOR_AUDIT -> needs audit: hub/hub audit tm-q 201", f"report: {h.report('tm-q', '201')}"]


# ------------------------------------------------------------------------------------------------ summaries
def test_summary_lines():
    ok = {"verdict": "READY_FOR_AUDIT", "facts": {"warmup_score": {"result": "PASS", "precision": 1.0, "recall": 0.95, "planted": {"X1": "right"}}},
          "findings": []}
    assert HC.summary(ok, "tm-a", "W00", "/r.json") == ["W00 PASS 1.0/0.95 - tell tm-a to continue", "report: /r.json"]
    bad = {"verdict": "REJECT", "facts": {"warmup_score": {"result": "FAIL", "precision": 0.9, "recall": 0.5,
                                                          "planted": {"X1": "right", "C1": "wrong", "traps_avoided": "wrong: [('Currency', 'USD')]"}}},
           "findings": [{"step": 4, "tag": "REJECT", "msg": "warm-up FAIL"}]}
    assert HC.summary(bad, "tm-a", "W00", "/r.json")[0] == \
        "W00 FAIL 0.9/0.5 - tell tm-a to stop; planted cases wrong: C1, traps_avoided (wrong: [('Currency', 'USD')])"
    ready = {"verdict": "READY_FOR_AUDIT", "facts": {"launch": {}}, "findings": []}
    assert HC.summary(ready, "tm-a", "201", "/r.json") == ["READY_FOR_AUDIT -> needs audit: hub/hub audit tm-a 201", "report: /r.json"]
    ref = {"verdict": "REFUSED", "facts": {}, "findings": [{"step": 0, "tag": "REFUSED", "msg": H.REFUSED, "problems": ["zip sha256 differs"]}]}
    assert HC.summary(ref, "tm-a", "201", "/r.json")[0] == f"REFUSED ({H.REFUSED}: zip sha256 differs)"
    hold = {"verdict": "HOLD", "facts": {"launch": {"precision": {}}}, "findings": [{"step": 11, "tag": "HOLD", "msg": "no plain list"}]}
    assert HC.summary(hold, "tm-a", "201", "/r.json")[:2] == ["HOLD (no plain list)",
                                                             "once a reviewer clears the HOLDs: hub/hub audit tm-a 201 --holds-cleared-by <name>"]


# ------------------------------------------------------------------------------------------------ W00 gate (amendment 28 Nov)
@pytest.fixture()
def gated(tmp_path, monkeypatch):
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-q": ["201"]})
    local = mklocal(tmp_path, monkeypatch, {"gl": gl}); h = HC.hub_for(local, "gl")
    calls = []
    A = SimpleNamespace(accept_handin=lambda zp, person, meta, *a, **k: calls.append(zp) or {"verdict": "REJECT", "facts": {},
                                                                                          "findings": [{"step": 1, "tag": "REJECT", "msg": "x"}]})
    monkeypatch.setattr(HC, "bind", lambda hub: SimpleNamespace(A=A))
    zp = tmp_path / "tm-q_201.zip"; zp.write_bytes(b"zip"); mp = tmp_path / "m.json"; mp.write_text("{}")
    return h, calls, ["accept", str(zp), "--meta", str(mp)]


def test_file_without_w00_pass_is_refused_then_goes_through_after_a_pass(gated, capsys):
    h, calls, argv = gated
    assert HC.main(argv) == 1 and calls == []
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "REFUSED: no W00 PASS on record for tm-q (General Ledger)"
    HC.record_warmup(h, "tm-q", {"facts": {"warmup_score": {"result": "PASS", "precision": 1.0, "recall": 1.0, "planted": {}}}}, "r")
    assert HC.main(argv) == 0 and len(calls) == 1 and capsys.readouterr().out.startswith("REJECT (x)")


def test_a_w00_fail_is_recorded_and_files_are_then_refused(gated, capsys):
    h, calls, argv = gated
    rec = HC.record_warmup(h, "tm-q", {"facts": {"warmup_score": {"result": "FAIL", "precision": 0.8, "recall": 0.7,
                                                                  "planted": {"C1": "wrong", "C2": "right"}}}}, "/rep.json", "owner-x")
    saved = json.load(open(os.path.join(h.dir, "warmup_results", "tm-q.json")))
    assert saved == rec and {k: saved[k] for k in ("person", "module", "verdict", "precision", "recall", "report", "failed_planted")} == \
        {"person": "tm-q", "module": "General Ledger", "verdict": "FAIL", "precision": 0.8, "recall": 0.7, "report": "/rep.json", "failed_planted": ["C1"]}
    assert saved["date"]
    assert HC.main(argv) == 1 and calls == []
    assert "REFUSED: no W00 PASS on record for tm-q (General Ledger)" in capsys.readouterr().out


def test_fallback_from_an_existing_w00_report_and_warmup_record(gated, capsys):
    h, calls, argv = gated
    os.makedirs(h.reports)
    json.dump({"verdict": "READY_FOR_AUDIT", "findings": [], "facts": {"warmup_score": {"result": "PASS", "precision": 1.0, "recall": 1.0,
                                                                                        "planted": {"G6": "right"}}}},
              open(h.report("tm-q", "W00"), "w"))
    assert HC.warmup_state(h, "tm-q") == ("PASS", h.report("tm-q", "W00"))
    assert HC.main(argv) == 0 and len(calls) == 1
    capsys.readouterr()
    assert HC.main(["warmup-record", "tm-q", "--module", "gl"]) == 0
    assert capsys.readouterr().out.startswith("W00 PASS 1.0/1.0 recorded for tm-q (General Ledger)")
    assert json.load(open(os.path.join(h.dir, "warmup_results", "tm-q.json")))["verdict"] == "PASS"
    assert HC.main(["warmup-record", "tm-none", "--module", "gl"]) == 2


# ------------------------------------------------------------------------------------------------ real W00 + file accepts (subprocess)
def _gl_key(root):
    kd = root / "key"; kd.mkdir()
    cols = ["task", "record_key", "identity_variants", "file_id", "row", "field", "value", "neutral", "quote", "case"]
    rows = [["Manage Ledgers", "Main Ledger", "", "Header", "0", "Ledger Name", "Main Ledger", "", "q", ""],
            ["Manage Ledgers", "Main Ledger", "", "Header", "0", "Currency", "GBP", "", "q", "C1"]]
    with open(kd / "warmup_key.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
    (kd / "neutral_cells.json").write_text('{"cells": []}'); (root / "slice.json").write_text('{"tasks": {}}')
    return str(kd), str(root / "slice.json"), rows


def _w00_zip(root, person, rows):
    lab = root / f"{person}_labels.csv"
    with open(lab, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["task", "record_key", "file_id", "row", "field", "value"])
        w.writerows([[r[0], r[1], r[3], r[4], r[5], r[6]] for r in rows])
    return _package(root, person, "W00", "warmup/", [("blind/pass2/pass2_values.csv", str(lab))])


def _package(root, person, nnn, rootdir, entries):
    src = dict(entries)
    zp, mp, _m = H.package(person=person, nnn=nnn, root=rootdir, entries=entries, read=lambda r: open(src[r], "rb").read(),
                           zip_dir=str(root / "zips"), meta_path=str(root / "meta" / f"{person}_{nnn}.json"), batch="b1", assignment_id="x",
                           assignment_sha256="0", module="General Ledger", catalog_view="full", kit_version="kit-test", spend_tokens=0,
                           steps_passed=1, steps_skipped=0, warmup="submitted")
    return zp, mp


def _file_zip(root, person, nnn, module):
    d = root / f"src_{person}_{nnn}"; d.mkdir()
    (d / "assignment.json").write_text(json.dumps({"file_no": nnn, "module": module}))
    return _package(root, person, nnn, f"{nnn}/", [("assignment.json", str(d / "assignment.json"))])


def test_real_w00_pass_and_fail_through_accept_handin(tmp_path):
    kd, sl, rows = _gl_key(tmp_path)
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-p": ["201", "202"], "tm-f": ["301"]},
               hub={"warmup_key_dir": kd, "warmup_catalog_slice": sl})
    (tmp_path / "hub.local.toml").write_text(f'owner = "owner-x"\n[modules]\ngl = "{gl}"\n')
    env = {"HUB_LOCAL_TOML": str(tmp_path / "hub.local.toml")}
    rc, out, err = run("accept", *(lambda z: (z[0], "--meta", z[1]))(_w00_zip(tmp_path, "tm-p", rows)), env=env)
    assert rc == 0, err
    assert out[-2] == "W00 PASS 1.0/1.0 - tell tm-p to continue" and out[-1].endswith("/gl/work/reports/tm-p_W00.json")
    assert json.load(open(tmp_path / "gl" / "warmup_results" / "tm-p.json"))["verdict"] == "PASS"
    zp, mp = _file_zip(tmp_path, "tm-p", "201", "General Ledger")
    rc, out, err = run("accept", zp, "--meta", mp, env=env)                      # past the gate: steps 1-12 run (a toy hand-in: REJECT)
    assert rc == 0 and out[0].startswith("REJECT (") and "module mismatch" not in out[0], (out, err)
    zp, mp = _file_zip(tmp_path, "tm-p", "202", "Core HR")
    rc, out, err = run("accept", zp, "--meta", mp, env=env)                      # step 1: another module's hand-in is REJECTed
    assert "module mismatch: the hand-in's assignment says 'Core HR', this hub is 'General Ledger'" in out[0], (out, err)
    rc, out, err = run("accept", *(lambda z: (z[0], "--meta", z[1]))(_w00_zip(tmp_path, "tm-f", rows[:1])), env=env)
    assert out[-2] == "W00 FAIL 1.0/0.5 - tell tm-f to stop; planted cases wrong: C1", (out, err)
    assert json.load(open(tmp_path / "gl" / "warmup_results" / "tm-f.json"))["failed_planted"] == ["C1"]
    zp, mp = _file_zip(tmp_path, "tm-f", "301", "General Ledger")
    rc, out, err = run("accept", zp, "--meta", mp, env=env)
    assert rc == 1 and out[0] == "REFUSED: no W00 PASS on record for tm-f (General Ledger)"
    assert not os.path.exists(tmp_path / "gl" / "work" / "reports" / "tm-f_301.json")


# ------------------------------------------------------------------------------------------------ the audit step machine (stubbed apply)
@pytest.fixture()
def auditfx(tmp_path, monkeypatch):
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-a": ["201"]})
    local = mklocal(tmp_path, monkeypatch, {"gl": gl}); h = HC.hub_for(local, "gl")
    base = h.audit_base("tm-a", "201")
    launch = {}
    for k in ("precision", "coverage"):
        os.makedirs(os.path.join(base, k)); open(os.path.join(base, k, "TASK.md"), "w").write(f"You are the {k} task.\n")
        launch[k] = {"sandbox": os.path.join(base, k), "launch_prompt": "x", "est_tokens": 1, "est_basis": "x"}
    os.makedirs(h.reports)
    json.dump({"verdict": "READY_FOR_AUDIT", "facts": {"folder": "/inbox/tm-a/201", "launch": launch}, "findings": []},
              open(h.report("tm-a", "201"), "w"))
    json.dump([{"id": "A000", "task": "T", "record": "R", "field": "F", "value": "v"}], open(os.path.join(base, "precision", "precision_packet.json"), "w"))
    json.dump({"rulings": {"A000": {"ruling": "wrong_value", "reason": "misread"}}}, open(os.path.join(base, "precision", "audit.json"), "w"))
    script = {"verdicts": []}; calls = []

    def apply(folder, person, rc, holds, batch):
        calls.append((folder, person, rc, holds, batch))
        v, facts, findings = script["verdicts"].pop(0)
        json.dump({"verdict": v, "facts": facts, "findings": findings}, open(h.report(person, "201", final=True), "w"))
        return {"verdict": v, "facts": facts, "findings": findings}
    cr = SimpleNamespace(make=lambda fid, cp: open(os.path.join(base, "coverage_review", "TASK.md"), "w").write("review task\n")
                         if os.makedirs(os.path.join(base, "coverage_review"), exist_ok=True) is None else None,
                         apply=lambda fid: (["V000"], []))
    monkeypatch.setattr(HC, "bind", lambda hub: SimpleNamespace(AA=SimpleNamespace(apply=apply), CR=cr))
    return h, base, script, calls


ACC = {"audit_n": 40, "precision_errors": 0, "error_rate": 0.0, "coverage_adj": 1.0, "accepted_dir": "/acc/tm-a_201", "coverage_candidates": []}


def test_audit_step_machine_to_accepted(auditfx, capsys):
    h, base, script, calls = auditfx
    assert HC.main(["audit", "tm-a", "201"]) == 0
    out = capsys.readouterr().out
    assert out.count("AGENT ") == 2 and "You are the precision task." in out and "You are the coverage task." in out
    assert f"Read {os.path.join(base, 'precision', 'TASK.md')} and do exactly what it says." in out
    assert "hub/hub done tm-a 201 precision" in out
    assert HC.main(["done", "tm-a", "201", "coverage"]) == 2                    # the reader has not written coverage_reader.json
    json.dump({}, open(os.path.join(base, "coverage", "coverage_reader.json"), "w"))
    assert HC.main(["done", "tm-a", "201", "precision", "--agent-id", "a1"]) == 0
    assert HC.main(["done", "tm-a", "201", "coverage", "--agent-id", "a2"]) == 0
    assert json.load(open(os.path.join(base, "agents.json"))) == {"precision": "a1", "coverage": "a2"}
    capsys.readouterr()
    script["verdicts"] = [("HOLD", dict(ACC, precision_errors=1), ["root cause required for each audit error before it is masked: ['A000']"]),
                          ("ACCEPT", ACC, [])]
    assert HC.main(["audit", "tm-a", "201"]) == 0
    out = capsys.readouterr().out
    rc = os.path.join(base, "root_causes.json")
    assert "ROOT CAUSES NEEDED for 1 audit errors" in out and "A000  wrong_value  T / R / F = 'v': misread" in out and f"write {rc}" in out
    json.dump({"A000": "pass 2 misread a table cell"}, open(rc, "w"))
    assert HC.main(["audit", "tm-a", "201"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "ACCEPTED (0 errors in 40, coverage 1.0)" and calls[-1] == ("/inbox/tm-a/201", "tm-a", rc, None, "b1")
    assert HC.main(["audit", "tm-a", "201"]) == 0 and len(calls) == 2           # applied once; a re-run only reports


def test_audit_rejected(auditfx, capsys):
    h, base, script, calls = auditfx
    json.dump({}, open(os.path.join(base, "coverage", "coverage_reader.json"), "w"))
    HC.main(["done", "tm-a", "201", "precision"]); HC.main(["done", "tm-a", "201", "coverage"]); capsys.readouterr()
    script["verdicts"] = [("REJECT", dict(ACC, precision_errors=3, error_rate=0.075), ["3 audit errors in 40 (allowed 1): rejected"])]
    assert HC.main(["audit", "tm-a", "201"]) == 1
    assert capsys.readouterr().out.splitlines()[0] == "REJECTED (3 errors in 40, rate 7.5%)"
    assert HC.main(["audit", "tm-a", "201"]) == 1 and len(calls) == 1


def test_audit_coverage_review_classes(auditfx, capsys):
    h, base, script, calls = auditfx
    json.dump({}, open(os.path.join(base, "coverage", "coverage_reader.json"), "w"))
    HC.main(["done", "tm-a", "201", "precision"]); HC.main(["done", "tm-a", "201", "coverage"]); capsys.readouterr()
    script["verdicts"] = [("ACCEPT", dict(ACC, coverage_candidates=[{"task": "T", "field": "F", "value": "v", "unit": "U1"}]), [])]
    HC.main(["audit", "tm-a", "201"])
    out = capsys.readouterr().out
    cp = os.path.join(h.classes_dir, "tm-a_201.json")
    assert out.startswith("CLASSES NEEDED: 1 coverage candidates") and f"write {cp}" in out
    os.makedirs(h.classes_dir); json.dump([{"task": "T", "record": "R", "section": "S", "field": "F", "value": "v", "class": 1}], open(cp, "w"))
    HC.main(["audit", "tm-a", "201"])
    assert "AGENT review" in (out := capsys.readouterr().out) and "review task" in out
    assert HC.main(["done", "tm-a", "201", "review"]) == 2
    json.dump({}, open(os.path.join(base, "coverage_review", "verdicts.json"), "w"))
    HC.main(["done", "tm-a", "201", "review"]); capsys.readouterr()
    HC.main(["audit", "tm-a", "201"])
    assert capsys.readouterr().out.splitlines()[0] == "ACCEPTED (0 errors in 40, coverage 1.0; coverage review added 1)"


# ------------------------------------------------------------------------------------------------ assign
def _pool(n):
    return [{"industry": f"industry number {chr(97 + i)}{chr(97 + i)}x", "countries": [f"Country {i}"], "client_profile": f"profile {i}"} for i in range(n)]


def test_assign_next_free_block_never_reuses_numbers(tmp_path, monkeypatch, capsys):
    ch = mkhub(tmp_path, "ch", assignments={"tm-a": ["200", "201"], "tm-b": ["301"]}, ledger=[{"person": "g1", "file": "402", "verdict": "ACCEPT"}])
    (tmp_path / "ch" / "pool.json").write_text(json.dumps(_pool(12)))
    local = mklocal(tmp_path, monkeypatch, {"corehr": ch}); h = HC.hub_for(local, "corehr")
    assert HC.next_block(HC.used_numbers(h)) == 500
    assert HC.main(["assign", "corehr", "tm-new", "3", "--view", "full"]) == 0
    out = capsys.readouterr().out.splitlines()
    a = json.load(open(os.path.join(h.assignments_dir, "tm-new.json")))
    assert [f["file_no"] for f in a["files"]] == ["500", "501", "502"] and a["batch"].startswith("tm-new-2") and a["module"] == "Core HR"
    assert out[1] == f"assignment: {os.path.join(h.assignments_dir, 'tm-new.json')}" and out[2].endswith("save as work/assignment.json")
    assert HC.main(["assign", "corehr", "tm-new", "2"]) == 2                     # never rewritten
    assert HC.main(["assign", "corehr", "tm-l", "2", "--start", "401"]) == 2     # 402 is in the ledger
    assert "already in the accepted ledger" in capsys.readouterr().out
    assert HC.main(["assign", "corehr", "tm-s", "2", "--start", "200", "--view", "full"]) == 0
    assert [f["file_no"] for f in json.load(open(os.path.join(h.assignments_dir, "tm-s.json")))["files"]] == ["202", "203"]


# ------------------------------------------------------------------------------------------------ status
def test_status_lines(tmp_path, monkeypatch, capsys):
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-a": ["201", "202", "203", "204", "205", "206"]},
               ledger=[{"person": "tm-a", "file": "201", "verdict": "ACCEPT"}, {"person": "tm-a", "file": "202", "verdict": "REJECT",
                                                                                "precision_errors": 3, "audit_n": 40}])
    local = mklocal(tmp_path, monkeypatch, {"gl": gl}); h = HC.hub_for(local, "gl")
    os.makedirs(h.reports); os.makedirs(h.inbox_meta)
    json.dump({"verdict": "REFUSED", "facts": {}, "findings": []}, open(h.report("tm-a", "203"), "w"))
    json.dump({"verdict": "READY_FOR_AUDIT", "facts": {}, "findings": []}, open(h.report("tm-a", "204"), "w"))
    open(os.path.join(h.inbox_meta, "tm-a_205.json"), "w").write("{}")
    HC.record_warmup(h, "tm-a", {"facts": {"warmup_score": {"result": "PASS", "precision": 1.0, "recall": 1.0}}}, "r")
    assert HC.main(["status", "tm-a"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "tm-a  (gl: General Ledger)  W00 PASS", "  201  accepted", "  202  rejected (3 errors in 40)", "  203  refused",
        "  204  submitted (READY_FOR_AUDIT; precision pending, coverage pending)", "  205  submitted (not accepted yet)", "  206  not submitted"]
    assert HC.main(["status", "tm-zz"]) == 0 and "no assignments for tm-zz" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ the kit side stays narrow
def test_hub_local_toml_is_ignored_and_never_published(tmp_path, monkeypatch, gitenv):
    repo = tmp_path / "teammate"
    shutil.copy(os.path.join(KP.REPO, ".gitignore"), repo / ".gitignore")
    (repo / "hub.local.toml").write_text('owner = "x"\n'); (repo / "hub.local.toml.example").write_text("x\n")
    assert subprocess.run(["git", "check-ignore", "-q", "hub.local.toml"], cwd=str(repo)).returncode == 0
    assert subprocess.run(["git", "check-ignore", "-q", "hub.local.toml.example"], cwd=str(repo)).returncode == 1
    (repo / "submissions" / "tm-q" / "202.json").write_text('{"nnn": "202"}\n')
    ok, msg = H.publish(str(repo), "tm-q", "202", str(tmp_path / "work")); assert ok, msg
    tree = git(str(tmp_path / "remote.git"), "ls-tree", "-r", "--name-only", "refs/heads/datagen/tm-q").splitlines()
    assert "hub.local.toml" not in tree and sorted(tree) == ["submissions/tm-q/201.json", "submissions/tm-q/202.json"]


def test_kit_verify_passes_with_hub_local_toml_present(tmp_path, monkeypatch):
    for p in kitcli.locked_paths():
        os.makedirs(tmp_path / os.path.dirname(p), exist_ok=True); shutil.copy(os.path.join(KP.REPO, p), tmp_path / p)
    monkeypatch.setattr(kitcli, "REPO", str(tmp_path)); monkeypatch.setattr(kitcli, "LOCK", str(tmp_path / "KIT.lock"))
    kitcli.cmd_lock(type("A", (), {"draft": False})())
    (tmp_path / "hub.local.toml").write_text('owner = "x"\n[modules]\ngl = "/somewhere/kit.toml"\n')
    assert kitcli.verify(quiet=True) == [] and "hub.local.toml" not in kitcli.locked_paths()
    assert {"hub/hub", "hub/hubcli.py", "hub.local.toml.example"} <= set(kitcli.locked_paths())


def test_settings_json_has_no_hub_commands():
    s = json.load(open(os.path.join(KP.REPO, ".claude", "settings.json")))
    allow = " ".join(s["permissions"]["allow"])
    assert "hub/hub" not in allow and "hubcli" not in allow and "hub/" not in allow and "warmup-pass" not in allow


def test_warmup_pass_is_gone_from_the_cli(capsys):
    with pytest.raises(SystemExit) as e:
        kitcli.main(["warmup-pass", "--score", "1.0/1.0", "--by", "x"])
    assert e.value.code == 2 and "invalid choice: 'warmup-pass'" in capsys.readouterr().err


def test_kit_next_opens_file_one_once_w00_is_submitted(tmp_path, monkeypatch, capsys):
    import steps as ST
    monkeypatch.setattr(KP, "WORK", str(tmp_path / "work")); monkeypatch.setattr(KP, "_CFG", {"kit": {"warmup_gate": "on"}})
    monkeypatch.delenv("KIT_WARMUP_GATE", raising=False); monkeypatch.setattr(ST, "REPO", str(tmp_path / "repo"))
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "assignment.json").write_text(json.dumps({"person": "tm-q", "module": "Core HR", "files": [{"file_no": "201"}]}))
    with pytest.raises(SystemExit) as e:
        kitcli.main(["next", "201"])
    assert e.value.code == 2 and "the warm-up W00 is not submitted yet" in capsys.readouterr().out
    (tmp_path / "work" / "handin").mkdir(); (tmp_path / "work" / "handin" / "tm-q_W00.zip").write_bytes(b"z")
    (tmp_path / "repo" / "submissions" / "tm-q").mkdir(parents=True); (tmp_path / "repo" / "submissions" / "tm-q" / "W00.json").write_text("{}")
    try:
        kitcli.main(["next", "201"])
    except SystemExit:
        pass
    assert "W00 is not submitted" not in capsys.readouterr().out                  # past the gate, with no warmup-pass at all


# ------------------------------------------------------------------------------------------------ module from the assignment (amendment 2)
PROBE = "import sys; sys.path.insert(0, 'generator'); import kitpaths as KP; print(KP.MODULE)"


def _probe(tmp_path, assignment=None, toml=None, env_module=None):
    w = tmp_path / "w"; w.mkdir(exist_ok=True)
    if assignment is not None:
        (w / "assignment.json").write_text(json.dumps(assignment))
    env = {k: v for k, v in os.environ.items() if k not in ("KIT_MODULE", "KIT_TOML")}
    env["KIT_WORK"] = str(w)
    if env_module:
        env["KIT_MODULE"] = env_module
    # the repo has no kit.toml; a teammate-side kit.toml is simulated by a kit copy holding generator/ and kit.toml
    root = tmp_path / "kitcopy"
    if not root.exists():
        shutil.copytree(os.path.join(KP.REPO, "generator"), root / "generator", ignore=shutil.ignore_patterns("__pycache__"))
    if toml is not None:
        (root / "kit.toml").write_text(toml)
    elif (root / "kit.toml").exists():
        (root / "kit.toml").unlink()
    r = subprocess.run([PY, "-c", PROBE], cwd=str(root), env=env, capture_output=True, text=True)
    return r.returncode, (r.stdout.strip().splitlines() or [""])[-1], r.stderr.strip().splitlines()[-1:] or [""]


def test_module_comes_from_the_assignment_without_kit_toml(tmp_path):
    rc, out, err = _probe(tmp_path, {"person": "p", "module": "General Ledger", "files": []})
    assert rc == 0 and out == "General Ledger", err


def test_no_module_source_refuses(tmp_path):
    rc, out, err = _probe(tmp_path, {"person": "p", "files": []})
    assert rc != 0 and "ModuleError: no module: copy the assignment" in err[0]
    rc, out, err = _probe(tmp_path)
    assert rc != 0 and "no module" in err[0]


def test_module_mismatch_refuses(tmp_path):
    rc, out, err = _probe(tmp_path, {"person": "p", "module": "General Ledger", "files": []}, toml='[kit]\nmodule = "Core HR"\n')
    assert rc != 0 and "assignment says 'General Ledger', kit.toml says 'Core HR'" in err[0]
    rc, out, err = _probe(tmp_path, {"person": "p", "module": "General Ledger", "files": []}, env_module="Absence Management")
    assert rc != 0 and "KIT_MODULE says 'Absence Management'" in err[0]
    rc, out, err = _probe(tmp_path, {"person": "p", "module": "General Ledger", "files": []}, toml='[kit]\nmodule = "General Ledger"\n')
    assert rc == 0 and out == "General Ledger"                                    # agreeing sources are fine


def test_old_assignment_without_module_falls_back_to_kit_toml(tmp_path):
    rc, out, err = _probe(tmp_path, {"person": "p", "files": []}, toml='[kit]\nmodule = "Absence Management"\n')
    assert rc == 0 and out == "Absence Management", err


def test_kit_cli_refuses_in_one_line_without_a_module(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("KIT_MODULE", "KIT_TOML")}
    env["KIT_WORK"] = str(tmp_path / "w")
    r = subprocess.run([PY, os.path.join(KP.REPO, "kit", "kitcli.py"), "status", "201"], env=env, capture_output=True, text=True)
    assert r.returncode == 2 and r.stdout.strip().startswith("REFUSED  no module:") and len(r.stdout.strip().splitlines()) == 1
    r = subprocess.run([PY, os.path.join(KP.REPO, "kit", "kitcli.py"), "verify"], env=env, capture_output=True, text=True)
    assert "REFUSED  no module" not in r.stdout                                  # lock / verify need no module (maintainer)


def test_hub_runs_keep_the_hub_kit_toml(tmp_path):
    gl = mkhub(tmp_path, "gl", "General Ledger")
    env = {k: v for k, v in os.environ.items() if k != "KIT_MODULE"}
    env["KIT_TOML"] = gl
    r = subprocess.run([PY, "-c", PROBE], cwd=KP.REPO, env=env, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "General Ledger"


def test_backfill_adds_module_and_keeps_bak(tmp_path):
    gl = mkhub(tmp_path, "gl", "General Ledger", assignments={"tm-a": ["201"], "tm-b": ["301"]})
    adir = tmp_path / "gl" / "work" / "assignments"
    b = json.load(open(adir / "tm-b.json")); b["module"] = "Core HR"; (adir / "tm-b.json").write_text(json.dumps(b))
    before = (adir / "tm-a.json").read_text()
    import backfill_module as BF
    r = BF.backfill(gl)
    assert r["added"] == ["tm-a.json"] and r["mismatch"] == ["tm-b.json"]
    a = json.load(open(adir / "tm-a.json"))
    assert a["module"] == "General Ledger" and list(a) == ["person", "batch", "module", "files"] and a["files"][0]["file_no"] == "201"
    assert (adir / "tm-a.json.bak").read_text() == before
    assert json.load(open(adir / "tm-b.json"))["module"] == "Core HR" and not (adir / "tm-b.json.bak").exists()
    assert BF.backfill(gl)["added"] == [] and not (adir / "tm-a.json.bak.1").exists()      # idempotent


# ------------------------------------------------------------------------------------------------ a whole owner session on the worked example
from test_hub_accept import hub as wehub, SKILL, WE, HUBV  # noqa: E402,F401  (fixture: the real accept bound to a temp hub WORK)


@pytest.mark.skipif(not (os.path.isdir(WE) and os.path.isdir(HUBV)), reason="skill folder or hub/skill_versions fixture not present (owner machine only)")
def test_owner_session_end_to_end(wehub, tmp_path, monkeypatch, capsys):
    """assign -> accept W00 -> accept a file -> audit (stub agents) -> status, with the REAL accept_handin / accept_audit.apply."""
    import accept_audit as AA, coverage_review as CR
    from test_hub_audit import _stub
    A, f = wehub
    hd = tmp_path / "hubdir"; hd.mkdir()
    (hd / "kit.toml").write_text(f'[paths]\nwork = "{KP.WORK}"\n\n[hub]\nassignments_dir = "{KP.HUB["assignments_dir"]}"\n'
                                 f'warmup_key_dir = "{KP.HUB["warmup_key_dir"]}"\nwarmup_catalog_slice = "{KP.HUB["warmup_catalog_slice"]}"\n')
    (hd / "pool.json").write_text(json.dumps(_pool(6)))
    mklocal(tmp_path, monkeypatch, {"corehr": str(hd / "kit.toml"), "core_hr": str(hd / "kit.toml")}, owner="ayush")
    monkeypatch.setattr(HC, "bind", lambda h: SimpleNamespace(A=A, AA=AA, CR=CR))
    src = {"blind/pass2/pass2_values.csv": str(f.parent / "warmup" / "blind" / "pass2" / "pass2_values.csv")}
    kw = dict(batch=None, assignment_id="x", assignment_sha256="0", module="Core HR", catalog_view="full", kit_version="kit-test", spend_tokens=0,
              steps_passed=1, steps_skipped=0, warmup="submitted")
    wz, wm = H.package(person="demo", nnn="W00", root="warmup/", entries=list(src.items()), read=lambda r: open(src[r], "rb").read(),
                       zip_dir=str(tmp_path / "zips"), meta_path=str(tmp_path / "meta" / "demo_W00.json"), **kw)[:2]
    fsrc = {r: str(f / r) for r in H.listing(str(f))}
    fz, fm = H.package(person="demo", nnn="900", root="900/", entries=list(fsrc.items()), read=lambda r: open(fsrc[r], "rb").read(),
                       zip_dir=str(tmp_path / "zips"), meta_path=str(tmp_path / "meta" / "demo_900.json"), **kw)[:2]
    log = []

    def hub(*args):
        rc = HC.main(list(args))
        out = capsys.readouterr().out.replace(str(tmp_path), "<tmp>").replace(KP.REPO, "<kit>")
        log.append("$ hub/hub " + " ".join(str(a).replace(str(tmp_path), "<tmp>") for a in args) + "\n" + out)
        return rc, out

    rc, out = hub("assign", "corehr", "tm-new", "3", "--view", "full")
    assert rc == 0 and "3 files 200-202" in out
    rc, out = hub("accept", wz, "--meta", wm)
    assert "W00 PASS 1.0/1.0 - tell demo to continue" in out
    rc, out = hub("accept", fz, "--meta", fm)
    assert out.startswith("HOLD (") and "--holds-cleared-by" in out             # step 11 HOLD (no hub-local lists in tests)
    rc, out = hub("audit", "demo", "900", "--holds-cleared-by", "reviewer")
    assert out.count("AGENT ") == 2
    base = AA.adir("demo", "900")
    _stub(base)                                                                  # the two audit agents' outputs (stubbed)
    log.append("(the owner's Claude runs the two TASK.md agents; stubbed here: precision/audit.json + coverage/coverage_reader.json)\n")
    hub("done", "demo", "900", "precision"); hub("done", "demo", "900", "coverage")
    rc, out = hub("audit", "demo", "900", "--holds-cleared-by", "reviewer")
    assert out.startswith("ACCEPTED (0 errors in"), out
    rc, out = hub("status")
    assert "demo  (corehr: Core HR)  W00 PASS" in out and "  900  accepted" in out and "  200  not submitted" in out
    if os.environ.get("HUB_TRANSCRIPT"):
        open(os.environ["HUB_TRANSCRIPT"], "w").write("\n".join(log))
