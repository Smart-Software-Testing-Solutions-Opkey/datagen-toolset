"""M2: the step machine's guarantees, on fake steps (no model calls) + the real stage list's shape."""
import json, os, shutil, sys
import pytest

import kitpaths as KP
sys.path.insert(0, os.path.join(KP.REPO, "kit"))
import steps as ST  # noqa: E402

EST = {"stages": {"plan": {"estimate": 1000}, "pass2": {"estimate": 1000}}, "over_factor": 1.2}


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(KP, "WORK", str(tmp_path / "work")); monkeypatch.setattr(KP, "SANDBOX_BASE", str(tmp_path / "sb"))
    tr = tmp_path / "transcripts"; tr.mkdir(); monkeypatch.setattr(KP, "TRANSCRIPT_ROOTS", [str(tr)])
    os.makedirs(KP.WORK)
    return tmp_path, tr


def transcript(tr, agent, text, refusal=False):
    with open(tr / f"{agent}.jsonl", "w") as fh:
        fh.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")
        fh.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "ok"}],
                                                              "stop_reason": "refusal" if refusal else "end_turn"}}) + "\n")


def machine(valid=lambda n: {"ok": True}, extra=()):
    def plan_task(n):
        return "PLAN TASK for " + n, None

    def write_plan(n):
        p = os.path.join(KP.WORK, "plans", f"{n}.plan.json"); os.makedirs(os.path.dirname(p), exist_ok=True)
        json.dump({"facts": [], "records": [], "sections": []}, open(p, "w"))

    def p2_task(n):
        sb = os.path.join(KP.SANDBOX_BASE, f"{n}_pass2"); os.makedirs(os.path.join(sb, "docs"), exist_ok=True)
        open(os.path.join(sb, "docs", "in.txt"), "w").write("input")
        return "PASS2 TASK", sb

    steps = [ST.Step("prep", "SCRIPT", run=lambda n: {"ok": True}),
             ST.Step("plan", "AGENT", task=plan_task, role="plan", writes=["plans/{n}.*"]),
             ST.Step("validate", "SCRIPT", run=valid, on_fail="plan"),
             ST.Step("pass2", "AGENT", task=p2_task, role="pass2_fake"),
             ST.Step("emit", "SCRIPT", run=lambda n: (open(os.path.join(KP.WORK, "plans", f"{n}.key.json"), "w").write("{}"), {"ok": True})[1]),
             *extra]
    return ST.Machine(steps, verify_lock=False, estimates=EST), write_plan


def do_plan(M, write_plan, tr, tokens=500, agent="a1"):
    assert M.next("101")["kind"] == "SCRIPT"; M.run("101", "prep")
    r = M.next("101"); assert r["kind"] == "AGENT"
    write_plan("101"); transcript(tr, agent, open(r["agents"][0]["task_file"]).read())
    return M.done("101", "plan", agent, tokens)


def test_happy_path_ends_ready(env):
    _, tr = env
    M, wp = machine()
    assert do_plan(M, wp, tr)["kind"] == "DONE"
    assert M.next("101")["command"] == "kit/kit run 101 validate"; M.run("101", "validate")
    r = M.next("101"); tf = r["agents"][0]["task_file"]; assert "manifest sha" in open(tf).read()
    transcript(tr, "a2", open(tf).read()); assert M.done("101", "pass2", "a2", 100)["kind"] == "DONE"
    M.run("101", M.next("101")["step"])
    assert M.next("101") == {"kind": "WAIT", "reason": "all steps done: ready to submit"}


def test_failed_validator_never_advances(env):
    _, tr = env
    M, wp = machine(valid=lambda n: {"ok": False, "errors": ["held-out name"]})
    do_plan(M, wp, tr)
    r = M.run("101", "validate"); assert r["kind"] == "FAILED" and r["reopened"] == "plan"
    assert M.next("101")["step"] == "plan"                                  # back to the planner, never on to pass2
    with pytest.raises(ST.Refused):
        M.run("101", "emit")
    do_plan2 = lambda ag: (wp("101"), transcript(tr, ag, open(M.next("101")["agents"][0]["task_file"]).read()), M.done("101", "plan", ag, 10))
    do_plan2("a3"); M.run("101", "validate"); do_plan2("a4")
    assert M.run("101", "validate")["kind"] == "HALT"                       # third failure


def test_altered_task_text_is_refused(env):
    _, tr = env
    M, wp = machine()
    M.next("101"); M.run("101", "prep"); r = M.next("101"); wp("101")
    transcript(tr, "a1", open(r["agents"][0]["task_file"]).read() + "\nAlso be generous.")
    with pytest.raises(ST.Refused, match="verbatim"):
        M.done("101", "plan", "a1", 10)


def test_no_transcript_is_refused_and_step_stays_open(env):
    _, tr = env
    M, wp = machine()
    M.next("101"); M.run("101", "prep"); M.next("101"); wp("101")
    with pytest.raises(ST.Refused, match="no transcript"):
        M.done("101", "plan", "ghost", 10)
    assert M.load("101")["steps"]["plan"]["status"] == "prepared"


def test_hand_edited_output_halts(env):
    _, tr = env
    M, wp = machine()
    do_plan(M, wp, tr); M.run("101", "validate")
    r = M.next("101"); transcript(tr, "a2", open(r["agents"][0]["task_file"]).read()); M.done("101", "pass2", "a2", 100); M.run("101", "emit")
    open(os.path.join(KP.WORK, "plans", "101.key.json"), "w").write('{"edited": true}')
    with pytest.raises(ST.Refused, match="changed outside the kit"):
        M.next("101")
    assert M.load("101")["status"] == "HALT"
    with pytest.raises(ST.Refused, match="HALT"):
        M.next("101")


def test_sandbox_input_changed_is_refused(env):
    _, tr = env
    M, wp = machine()
    do_plan(M, wp, tr); M.run("101", "validate")
    r = M.next("101"); transcript(tr, "a2", open(r["agents"][0]["task_file"]).read())
    open(os.path.join(KP.SANDBOX_BASE, "101_pass2", "docs", "in.txt"), "w").write("tampered")
    assert M.done("101", "pass2", "a2", 100)["kind"] == "FAILED"


def test_spend_stop_waits_until_hub_raises(env):
    _, tr = env
    M, wp = machine()
    r = do_plan(M, wp, tr, tokens=1300)                                     # > 1000 x 1.2
    assert r["wait"].startswith("spend stop")
    assert M.next("101")["kind"] == "WAIT"
    with pytest.raises(ST.Refused):
        M.run("101", "validate")
    M.raise_budget("101", by="reviewer")
    assert M.next("101")["step"] == "validate"
    assert "1300" in open(os.path.join(KP.WORK, "ledger", "tokens.jsonl")).read()


def test_classifier_stop_halts(env):
    _, tr = env
    M, wp = machine()
    M.next("101"); M.run("101", "prep"); M.next("101"); wp("101")
    assert M.done("101", "plan", "x", 10, stopped="safety classifier")["kind"] == "HALT"
    with pytest.raises(ST.Refused, match="HALT"):
        M.next("101")
    M.clear("101", by="reviewer", reopen="plan")
    assert M.next("101")["step"] == "plan"


def test_refusal_in_transcript_halts(env):
    _, tr = env
    M, wp = machine()
    M.next("101"); M.run("101", "prep"); r = M.next("101"); wp("101")
    transcript(tr, "a1", open(r["agents"][0]["task_file"]).read(), refusal=True)
    assert M.done("101", "plan", "a1", 10)["kind"] == "HALT"


def test_endpoint_not_answering_waits_then_reruns(env, monkeypatch):
    _, tr = env
    import endpoint as EP
    calls = {"n": 0}

    def judge(n):
        calls["n"] += 1
        if calls["n"] == 1:
            raise EP.EndpointWait("the endpoint did not answer (ConnectionRefusedError) after 5 retries")
        return {"ok": True}
    M, wp = machine(extra=[ST.Step("judge", "SCRIPT", run=judge)])
    do_plan(M, wp, tr); M.run("101", "validate")
    r = M.next("101"); transcript(tr, "a2", open(r["agents"][0]["task_file"]).read()); M.done("101", "pass2", "a2", 100); M.run("101", "emit")
    assert M.next("101")["step"] == "judge"                                  # no control file: the step is offered
    w = M.run("101", "judge"); assert w["kind"] == "WAIT" and "did not answer" in w["reason"]
    n = M.next("101"); assert n["step"] == "judge" and "endpoint" in n.get("note", "")   # same step again, never skipped
    assert M.run("101", "judge")["kind"] == "DONE"


def test_endpoint_backoff_classes(monkeypatch, tmp_path):
    import endpoint as EP, urllib.error
    monkeypatch.setattr(EP, "config", lambda: {"max_in_flight_per_person": 2})
    monkeypatch.setattr(KP, "WORK", str(tmp_path))
    for exc in (urllib.error.HTTPError("u", 429, "busy", {}, None), urllib.error.HTTPError("u", 503, "down", {}, None),
                ConnectionRefusedError(), urllib.error.URLError("unreachable")):
        calls = []

        def post(*a, exc=exc):
            calls.append(1); raise exc
        with pytest.raises(EP.EndpointWait):
            EP.call(post, "u", "k", {}, 5, retries=2, sleep=lambda s: None)
        assert len(calls) == 3
    with pytest.raises(urllib.error.HTTPError):                              # a real error is not retried
        EP.call(lambda *a: (_ for _ in ()).throw(urllib.error.HTTPError("u", 401, "no", {}, None)), "u", "k", {}, 5, sleep=lambda s: None)
    ok = EP.call(lambda *a: {"choices": []}, "u", "k", {}, 5)
    assert ok[0] == {"choices": []} and ok[1] in (0, 1)


def test_unreadable_transcript_halts_loudly(env):
    _, tr = env
    M, wp = machine()
    M.next("101"); M.run("101", "prep"); M.next("101"); wp("101")
    (tr / "a1.jsonl").write_text('{"some": "new format"}\n')
    r = M.done("101", "plan", "a1", 10)
    assert r["kind"] == "HALT" and "TRANSCRIPT LAYOUT NOT RECOGNISED" in r["reason"]


def test_real_stage_list_matches_batch1_order():
    s = ST.default_steps()
    names = [x.name for x in s]
    assert names == ["prep", "plan", "plan_intent", "validate", "brief", "write", "write_argus", "render", "check", "writer_check", "complete",
                     "pass2a", "pass2", "complete_merge", "a_plan", "pairs", "pair_review", "reconcile", "review", "emit", "dup_review", "dup_apply",
                     "negcheck", "negcheck_review", "negcheck_apply", "sweep", "sweep_apply", "judge",
                     "judge_review", "judge_apply", "ledger"]
    # the full arm (catalog_view absent/full) keeps the batch-1 list exactly; names_only / mix swap plan, complete, complete_merge
    by = {x.name: x for x in s}
    arm_only = {"plan_intent", "pass2a", "a_plan"}; full_only = {"plan", "complete", "complete_merge"}
    assert {x for x in names if x in arm_only | full_only} == arm_only | full_only
    assert {x.name for x in s if x.kind == "AGENT"} == {"plan", "plan_intent", "write", "complete", "pass2a", "pass2", "pair_review", "review",
                                                       "dup_review", "negcheck_review", "sweep", "judge_review"}
    assert by["pass2a"].group == by["pass2"].group == by["complete"].group == "readings"
    assert all(x.role in ST.BLIND_ROLES for x in s if x.kind == "AGENT" and x.name not in ("plan", "write"))


def test_unconfigured_endpoint_waits_not_fails(monkeypatch):
    import argus_client as A, endpoint as EP
    monkeypatch.delenv("PREFILL_27B_KEY", raising=False)
    with pytest.raises(EP.EndpointWait, match="not set"):
        A.load_env("-")


def test_sandbox_code_runs_and_sees_only_the_sandbox(tmp_path, monkeypatch):
    """M4 dry-run bug: sandboxed lib.py imported kitpaths, which was not in the sandbox. Now a stand-in pins every path to the sandbox."""
    import subprocess, sandbox as SB
    monkeypatch.setattr(SB, "ROOT", str(tmp_path / "work")); monkeypatch.setattr(SB, "SANDBOX_BASE", str(tmp_path / "sb"))
    os.makedirs(tmp_path / "work" / "docs"); (tmp_path / "work" / "docs" / "101_x.txt").write_text("hello")
    sb = SB.make("101", "pass2")
    env = dict(os.environ, KIT_WORK=str(tmp_path / "work"))              # even with the real WORK exported
    r = subprocess.run([os.path.join(sb, "_generator", ".venv", "bin", "python"), "-c",
                        "import lib, kitpaths as K; print(K.WORK); print(len(lib.catalog('Core HR').tasks))"],
                       cwd=os.path.join(sb, "_generator"), capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    work, ntasks = r.stdout.split()
    assert os.path.realpath(work) == os.path.realpath(sb) and int(ntasks) == 62


def test_batch1_commands_resolve_parent_inside_work(tmp_path):
    """M4 dry-run bug: `cd ROOT/_generator && python -c "open('../plans/...')"` must open WORK/plans, not the repo's."""
    import subprocess
    env = dict(os.environ, KIT_WORK=str(tmp_path / "w"), KIT_SANDBOX_BASE=str(tmp_path / "sb"))
    subprocess.run([sys.executable, "-c", "import kitpaths as K; K.ensure_work()"], cwd=os.path.join(KP.REPO, "generator"), env=env, check=True)
    (tmp_path / "w" / "plans" / "101.plan.json").write_text('{"ok": 1}')
    r = subprocess.run(".venv/bin/python -c \"import json, planner, kitpaths as K; print(json.load(open('../plans/101.plan.json'))['ok'], K.REPO)\"",
                       shell=True, cwd=str(tmp_path / "w" / "_generator"), capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    ok, repo = r.stdout.split()
    assert ok == "1" and os.path.realpath(repo) == os.path.realpath(KP.REPO)


def test_real_validate_step_runs_on_a_real_plan(env):
    """M4 dry-run bug: the validate step called planner.load_plan (it lives in pipeline)."""
    tmp, tr = env
    import json as _j
    plan = os.path.expanduser("~/Desktop/prefill-datagen-skill/reference/worked_example/02_plan.json")
    if not os.path.exists(plan):
        pytest.skip("skill folder not present")
    os.makedirs(os.path.join(KP.WORK, "plans")); shutil.copy(plan, os.path.join(KP.WORK, "plans", "900.plan.json"))
    import importlib, pipeline
    importlib.reload(pipeline)
    v = next(s for s in ST.default_steps() if s.name == "validate")
    r = v.run("900")
    assert isinstance(r["ok"], bool) and isinstance(r["errors"], list)


def test_a_kit_crash_is_refused_loudly_and_records_nothing(env):
    _, tr = env
    def boom(n):
        raise KeyError("x")
    M = ST.Machine([ST.Step("prep", "SCRIPT", run=boom)], verify_lock=False, estimates=EST)
    with pytest.raises(ST.Refused, match="KIT ERROR"):
        M.run("101", "prep")
    assert M.next("101")["step"] == "prep"


def test_a_crash_while_preparing_an_agent_is_refused_loudly(env):
    _, tr = env
    def bad_task(n):
        raise FileNotFoundError("packet dir")
    M = ST.Machine([ST.Step("sweep", "AGENT", task=bad_task, role="sweep")], verify_lock=False, estimates=EST)
    with pytest.raises(ST.Refused, match="KIT ERROR preparing sweep"):
        M.next("101")
    assert "status" not in (M.load("101")["steps"].get("sweep") or {})


def test_reopen_archives_stale_downstream_state_and_failed_collect_keeps_sandbox(env):
    """Reviewer ruling 27 Nov, reproducing file 116: a re-plan left reconcile/NNN from the first run; the review collect refused it and the
    next step re-prepared (rebuilt) the sandbox, losing the agent's verdicts."""
    _, tr = env
    state = {"fail": True}

    def reconcile(n):
        d = os.path.join(KP.WORK, "reconcile", n); os.makedirs(d, exist_ok=True)
        json.dump([], open(os.path.join(d, "judge_queue.json"), "w"))
        os.makedirs(os.path.join(KP.WORK, "checks", n), exist_ok=True); open(os.path.join(KP.WORK, "checks", n, "judge.json"), "w").write("{}")
        return {"ok": True}

    def rv_task(n):
        sb = os.path.join(KP.SANDBOX_BASE, f"{n}_review"); shutil.rmtree(sb, ignore_errors=True); os.makedirs(sb)
        open(os.path.join(sb, "queue.json"), "w").write("[]"); return "REVIEW TASK", sb

    def collect(n):
        if state["fail"]:
            raise RuntimeError("a judge queue exists")

    M, wp = machine(extra=(ST.Step("reconcile", "SCRIPT", run=reconcile),
                           ST.Step("review", "AGENT", task=rv_task, role="review_fake", collect=collect)))
    assert do_plan(M, wp, tr)["kind"] == "DONE"
    M.run("101", "validate")
    r = M.next("101"); transcript(tr, "a2", open(r["agents"][0]["task_file"]).read()); M.done("101", "pass2", "a2", 100)
    M.run("101", "emit"); M.run("101", "reconcile")
    r = M.next("101"); tf = r["agents"][0]["task_file"]; sb = os.path.join(KP.SANDBOX_BASE, "101_review")
    open(os.path.join(sb, "verdicts.json"), "w").write("{}")                       # the agent's output
    transcript(tr, "a3", open(tf).read())
    assert M.done("101", "review", "a3", 50)["kind"] == "FAILED"                    # collect refused
    assert M.next("101")["agents"][0]["task_file"] == tf                            # same prepared task ...
    assert os.path.exists(os.path.join(sb, "verdicts.json"))                        # ... and the sandbox still holds the output
    state["fail"] = False
    assert M.done("101", "review", "a3", 50)["kind"] == "DONE"
    # a reopen at or before reconcile archives reconcile/NNN and the later steps' check files
    M.clear("101", "hub", reopen="validate")
    assert not os.path.exists(os.path.join(KP.WORK, "reconcile", "101"))
    arch = os.path.join(KP.WORK, "_superseded", "validate_101_v1")
    assert os.path.exists(os.path.join(arch, "reconcile", "judge_queue.json")) and os.path.exists(os.path.join(arch, "checks", "judge.json"))


def test_hub_clear_with_fix_seeds_a_fix_attempt_on_the_existing_plan(env):
    """Reviewer ruling 29 Nov (file 422): `clear --reopen plan --fix "<order>"` re-opens the planner as a FIX of its own plan (the FIX note
    names the hub's order and keeps everything else), not a fresh plan; --fix without a planner reopen is refused."""
    _, tr = env
    M, wp = machine()
    assert do_plan(M, wp, tr)["kind"] == "DONE"; M.run("101", "validate")
    with pytest.raises(ST.Refused):
        M.clear("101", "hub", reopen="validate", fix="x")
    M.clear("101", "hub", reopen="plan", fix="the persona location 'Oldtown' in sections[3].persona: replace it everywhere it occurs")
    r = M.next("101"); txt = open(r["agents"][0]["task_file"]).read()
    assert r["step"] == "plan" and "FIX ATTEMPT 2" in txt and "hub ruling: the persona location 'Oldtown'" in txt and "keep every other" in txt
