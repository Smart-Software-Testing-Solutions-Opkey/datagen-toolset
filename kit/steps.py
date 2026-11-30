"""M2: the step machine. One file at a time; `kit next NNN` prints exactly ONE thing to do:
  SCRIPT  `kit run NNN <step>`                      (the kit runs batch-1 code)
  AGENT   a task file + a label                    (the contributor's Claude passes the file's text VERBATIM as a sub-agent prompt, then
                                                    `kit done NNN <step> --agent-id ID --tokens N`)
  WAIT    a reason                                 (endpoint released, spend stop, ready to submit)
  HALT    a reason                                 (classifier stop, tamper, validator a reviewer must look at; only the hub clears it)

State: WORK/state/NNN.json. Guarantees (each tested):
- a step runs only when it is the step `next` names; a failed validator never advances (it re-opens its upstream step, 3 attempts max,
  then HALT);
- AGENT collection checks, in order: the transcript exists; its first user message IS the task text (sha); no refusal / classifier stop in it;
  the sandbox inputs are unchanged (manifest); the leakage scan (blind roles); the outputs parse; then the outputs are collected;
- every file the kit tracks for NNN is snapshotted after each step; a change made outside the kit (a hand-edited key, plan, document) ->
  HALT;
- spend: a stage whose measured tokens exceed its estimate (config/stage_estimates.json) x 1.2 -> WAIT until the hub raises the budget;
- endpoint steps (writer, judge) WAIT and are re-run when the endpoint does not answer (refused, unreachable, 429, 503)."""
from __future__ import annotations

import glob
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "generator"))
import kitpaths as KP  # noqa: E402

MAX_ATTEMPTS = 3
BLIND_ROLES = ("complete", "pass2", "pass2a", "plan_intent", "pair", "review", "dup", "negcheck", "sweep", "judge_review")
REVIEW_DROP_OK = r"no (stated )?basis|not (stated|in the (text|document|file))|nowhere in the|does not (state|appear)"


@dataclass
class Step:
    name: str
    kind: str                                         # SCRIPT | AGENT
    run: Optional[Callable[[str], Dict[str, Any]]] = None          # SCRIPT: -> {"ok": bool, "errors": [...], "halt": str?, ...}
    task: Optional[Callable[[str], tuple]] = None                  # AGENT: -> (task text, sandbox dir or None)
    role: str = ""
    writes: List[str] = field(default_factory=list)                # AGENT writing straight into WORK: globs ({n} = file no)
    schema: Optional[Callable[[str], List[str]]] = None            # AGENT: output problems after collection
    collect: Optional[Callable[[str], Any]] = None
    when: Callable[[str], bool] = lambda n: True                   # applicable? (else skipped)
    on_fail: Any = ""                                               # step re-opened when a validator fails (a name, or n -> name)
    group: str = ""                                                 # AGENT steps that may run in parallel


class Refused(Exception):
    pass


def sha_text(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


def sha_file(p: str) -> str:
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


TRACKED = ("plans/{n}.*", "plans/{n}.inputs/*", "written/{n}/*", "docs/{n}_*", "checks/{n}/*", "pass2/{n}/*", "pass2a/{n}/*", "reconcile/{n}/*",
           "ground_truth/{n}_*", "audit/sweep_option_choice/{n}_*")


class Machine:
    def __init__(self, steps: List[Step], verify_lock: bool = True, estimates: Optional[Dict[str, Any]] = None):
        self.steps = steps; self.by = {s.name: s for s in steps}; self.verify_lock = verify_lock
        self._est = estimates

    # ------------------------------------------------------------------------------------------------ state
    def path(self, n):
        return os.path.join(KP.WORK, "state", f"{n}.json")

    def load(self, n):
        p = self.path(n)
        if os.path.exists(p):
            return json.load(open(p))
        return {"file": n, "status": "active", "halt": "", "wait": "", "steps": {}, "snapshot": {}, "log": []}

    def save(self, n, st):
        os.makedirs(os.path.dirname(self.path(n)), exist_ok=True)
        json.dump(st, open(self.path(n), "w"), indent=1, ensure_ascii=False, default=str)

    def log(self, st, ev, **kw):
        st["log"].append({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "event": ev, **kw})

    def estimates(self):
        if self._est is None:
            self._est = json.load(open(os.path.join(KP.CONFIG, "stage_estimates.json")))
        return self._est

    # ------------------------------------------------------------------------------------------------ tamper
    def tracked(self, n):
        out = {}
        for g in TRACKED:
            for p in glob.glob(os.path.join(KP.WORK, g.format(n=n))):
                if os.path.isfile(p):
                    out[os.path.relpath(p, KP.WORK)] = sha_file(p)
        return out

    def snapshot(self, n, st):
        st["snapshot"] = self.tracked(n)

    def tamper(self, n, st, allow: List[str] = ()):
        import fnmatch
        now = self.tracked(n); old = st.get("snapshot") or {}
        pats = [a.format(n=n) for a in allow]
        changed = sorted(p for p in set(now) | set(old) if now.get(p) != old.get(p) and not any(fnmatch.fnmatch(p, a) for a in pats))
        return changed

    # ------------------------------------------------------------------------------------------------ guards
    def _guards(self, n, st, allow=()):
        if self.verify_lock:
            import kitcli
            errs = kitcli.verify(quiet=True)
            if errs:
                raise Refused("kit verify failed (the kit was changed): " + "; ".join(errs[:5]))
        if st["status"] == "HALT":
            raise Refused(f"HALT: {st['halt']} (only the hub clears it: kit clear {n} --by <reviewer>)")
        ch = self.tamper(n, st, allow)
        if ch:
            self.halt(n, f"files changed outside the kit: {ch[:8]}", st)
            raise Refused(f"HALT: files changed outside the kit: {ch[:8]}")

    def _active_allow(self, st):
        return [w for s in self.steps if st["steps"].get(s.name, {}).get("status") == "prepared" for w in s.writes]

    # ------------------------------------------------------------------------------------------------ next
    def pending(self, n, st):
        """The first not-finished step (and its parallel siblings); applicability is decided (and recorded) on the way."""
        for s in self.steps:
            rec = st["steps"].get(s.name, {})
            if rec.get("status") in ("done", "skipped"):
                continue
            if not rec.get("status") and not s.when(n):
                st["steps"][s.name] = {"status": "skipped"}; self.log(st, "skipped", step=s.name); continue
            sib = [s]
            if s.group:
                sib += [x for x in self.steps if x.group == s.group and x is not s and
                        st["steps"].get(x.name, {}).get("status") not in ("done", "skipped") and
                        (st["steps"].get(x.name, {}).get("status") or x.when(n))]
            return sib
        return []

    def next(self, n) -> Dict[str, Any]:
        warmup_gate_check(n)                                   # 28 Nov (user): file 1 starts once W00 is submitted (the hub gates on its score)
        st = self.load(n)
        self._guards(n, st, self._active_allow(st))
        if st.get("wait"):
            return {"kind": "WAIT", "reason": st["wait"]}
        todo = self.pending(n, st)
        if not todo:
            self.save(n, st)
            return {"kind": "WAIT", "reason": "all steps done: ready to submit"}
        s = todo[0]
        if s.kind == "SCRIPT":
            self.save(n, st)
            out = {"kind": "SCRIPT", "step": s.name, "command": f"kit/kit run {n} {s.name}"}
            if st.get("endpoint_wait", {}).get("step") == s.name:
                out["note"] = "last run waited for the endpoint: " + st["endpoint_wait"]["reason"]
            return out
        out = {"kind": "AGENT", "step": s.name, "agents": []}
        for x in [y for y in todo if y.kind == "AGENT"]:
            try:
                out["agents"].append(self.prepare(n, x, st))
            except Refused:
                raise
            except Exception as e:                                   # noqa: BLE001 - a kit bug while preparing: loud, nothing recorded
                import traceback
                tb = traceback.format_exc().strip().splitlines()
                self.log(st, "kit_error", step=x.name, error=f"{type(e).__name__}: {e}"); self.snapshot(n, st); self.save(n, st)
                raise Refused(f"KIT ERROR preparing {x.name} (nothing was recorded; report this to the hub): {type(e).__name__}: {e} | "
                              f"{tb[-3] if len(tb) > 2 else ''}")
        self.snapshot(n, st); self.save(n, st)
        return out

    def prepare(self, n, s, st):
        rec = st["steps"].get(s.name) or {}
        if rec.get("status") == "prepared" and os.path.exists(rec["task_path"]) and sha_file(rec["task_path"]) == rec["task_file_sha"]:
            return {"step": s.name, "label": s.role or s.name, "task_file": rec["task_path"]}
        text, sb = s.task(n)
        text = text.rstrip() + "\n" + plan_fix_note(n, s, rec) if plan_fix_note(n, s, rec) else text
        if sb and s.role == "plan_intent" and not plan_fix_note(n, s, rec):
            stale = os.path.join(sb, "plans", f"{n}.plan.json")        # a fresh plan starts from nothing: no earlier plan in the sandbox
            if os.path.exists(stale):
                os.remove(stale)
        man = ""
        if sb:                                            # atomic: inputs are in place; the manifest is written LAST and named by the task
            files = {}
            for dp, _dn, fns in os.walk(sb, followlinks=False):
                for f in fns:
                    p = os.path.join(dp, f)
                    if not os.path.islink(p) and "/.venv" not in p:
                        files[os.path.relpath(p, sb)] = sha_file(p)
            mp = os.path.join(sb, "_MANIFEST.json")
            json.dump({"file": n, "step": s.name, "files": files}, open(mp, "w"), indent=1, sort_keys=True)
            man = sha_file(mp)
            text = text.rstrip() + f"\n(Sandbox manifest sha {man[:16]}.)\n"
        d = os.path.join(KP.WORK, "plans", f"{n}.inputs"); os.makedirs(d, exist_ok=True)
        tp = os.path.join(d, f"task_{s.name}.txt")
        open(tp, "w").write(text)
        kit_v = "kit-" + hashlib.sha256(open(os.path.join(KP.REPO, "KIT.lock"), "rb").read()).hexdigest()[:12]   # stamp (27 Nov ruling)
        floors_now = str((KP._CFG.get("kit") or {}).get("kind_floors", "off")).lower() == "on"     # 27 Nov: a plan keeps the rules it was made under
        st["steps"][s.name] = {"status": "prepared", "kit": kit_v, "floors": floors_now, "attempts": rec.get("attempts", 0), "last_errors": rec.get("last_errors") or [],
                               "task_path": tp, "task_sha": sha_text(text),
                               "task_file_sha": sha_file(tp), "sandbox": sb or "", "manifest_sha": man, "t": time.strftime("%Y-%m-%d %H:%M:%S")}
        self.log(st, "prepared", step=s.name, task_sha=sha_text(text)[:12])
        return {"step": s.name, "label": s.role or s.name, "task_file": tp}

    # ------------------------------------------------------------------------------------------------ run (SCRIPT)
    def run(self, n, name) -> Dict[str, Any]:
        st = self.load(n)
        self._guards(n, st, self._active_allow(st))
        if st.get("wait"):
            raise Refused(f"WAIT: {st['wait']}")
        todo = self.pending(n, st)
        if not todo or todo[0].name != name or todo[0].kind != "SCRIPT":
            raise Refused(f"`{name}` is not the next step (next: {todo[0].name if todo else 'none'}); run `kit/kit next {n}`")
        s = todo[0]
        import endpoint as EP
        try:
            res = s.run(n) or {}
        except EP.EndpointWait as e:
            res = None; wait = e
        except Exception as e:                                       # noqa: BLE001 - a kit bug: no state change, loud, re-runnable
            import traceback
            tb = traceback.format_exc().strip().splitlines()
            self.log(st, "kit_error", step=name, error=f"{type(e).__name__}: {e}")
            self.snapshot(n, st); self.save(n, st)                   # any partial writes were the kit's own; the step re-runs whole
            raise Refused(f"KIT ERROR in step {name} (nothing was recorded; report this to the hub): {type(e).__name__}: {e} | {tb[-3] if len(tb) > 2 else ''}")
        if res is None:
            e = wait
            st["endpoint_wait"] = {"step": name, "reason": str(e), "t": time.strftime("%Y-%m-%d %H:%M:%S")}
            self.log(st, "endpoint_wait", step=name, reason=str(e)); self.save(n, st)
            return {"kind": "WAIT", "reason": str(e) + " - run the same command again later", "step": name}
        rec = st["steps"].get(name) or {}
        ruled = hub_ruled(st, name, res) if res.get("halt") else None
        if ruled:                                                    # 27 Nov (152/159): a judgment-call halt the hub already ruled on
            res = {"ok": True, "hub_ruling": ruled}
            self.log(st, "hub_ruling_applied", step=name, authorised_by=ruled.get("authorised_by"))
        if res.get("halt"):
            st["steps"][name] = {"status": "failed", "attempts": rec.get("attempts", 0) + 1, "result": res}
            self.halt(n, f"{name}: {res['halt']}", st)
            return {"kind": "HALT", "reason": st["halt"], "result": res}
        if res.get("ok", True):
            st["steps"][name] = {"status": "done", "attempts": rec.get("attempts", 0) + 1, "result": res, "t": time.strftime("%Y-%m-%d %H:%M:%S")}
            self.log(st, "done", step=name); self.snapshot(n, st); self.save(n, st)
            return {"kind": "DONE", "step": name, "result": res}
        return self._fail(n, st, s, res)

    def _fail(self, n, st, s, res):
        up = (s.on_fail(n) if callable(s.on_fail) else s.on_fail) or s.name
        att = (st["steps"].get(up) or {}).get("attempts", 0) + 1
        self.log(st, "failed", step=s.name, errors=res.get("errors"), reopens=up)
        if att >= MAX_ATTEMPTS:
            st["steps"][s.name] = {"status": "failed", "result": res}
            self.halt(n, f"{s.name} failed {att} times: {res.get('errors')}", st)
            return {"kind": "HALT", "reason": st["halt"], "result": res}
        names = [x.name for x in self.steps]
        self._archive_downstream(n, up, st)
        for x in names[names.index(up):]:
            st["steps"].pop(x, None)
        st["steps"][up] = {"attempts": att, "last_errors": res.get("errors")}
        self.snapshot(n, st); self.save(n, st)
        return {"kind": "FAILED", "step": s.name, "errors": res.get("errors"), "reopened": up, "attempt": att}

    # ------------------------------------------------------------------------------------------------ done (AGENT)
    def done(self, n, name, agent_id, tokens: int, stopped: str = "") -> Dict[str, Any]:
        st = self.load(n); s = self.by.get(name)
        rec = st["steps"].get(name) or {}
        if not s or s.kind != "AGENT" or rec.get("status") != "prepared":
            raise Refused(f"`{name}` is not a prepared AGENT step; run `kit/kit next {n}`")
        self._guards(n, st, s.writes)
        if stopped:
            self.halt(n, f"{name}: agent stopped ({stopped})", st)
            return {"kind": "HALT", "reason": st["halt"]}
        T = KP.find_transcript(agent_id)
        if T is None:
            raise Refused(f"no transcript for agent {agent_id} under {KP.TRANSCRIPT_ROOTS}: the step stays open (never skipped)")
        first, refusal = read_transcript(T)
        if refusal:
            self.halt(n, f"{name}: the agent's transcript ends in a refusal / classifier stop", st)
            return {"kind": "HALT", "reason": st["halt"]}
        if first is None:
            self.halt(n, f"TRANSCRIPT LAYOUT NOT RECOGNISED: {T} has no first user message the kit can read. Claude Code's transcript format "
                         f"may have changed; the kit cannot verify agents until the hub updates kitpaths/steps (report this to the hub)", st)
            return {"kind": "HALT", "reason": st["halt"]}
        if sha_text(first.strip()) != sha_text(open(rec["task_path"]).read().strip()):
            raise Refused(f"{name}: the agent's first message is not the task text (it must be passed verbatim); re-launch it")
        problems = []
        if rec.get("sandbox"):
            man = json.load(open(os.path.join(rec["sandbox"], "_MANIFEST.json")))
            if sha_file(os.path.join(rec["sandbox"], "_MANIFEST.json")) != rec["manifest_sha"]:
                problems.append("sandbox manifest changed")
            for f, h in man["files"].items():
                if s.role == "plan_intent" and f == f"plans/{n}.plan.json":
                    continue                                 # a FIX attempt's own plan: copied in to be repaired, so it is the output (27 Nov)
                p = os.path.join(rec["sandbox"], f)
                if not os.path.exists(p) or sha_file(p) != h:
                    problems.append(f"sandbox input changed: {f}")
        if s.role in BLIND_ROLES:
            import batch_tasks as BT
            os.makedirs(os.path.join(KP.WORK, "checks", n), exist_ok=True)
            hits = BT.scan(n, s.role, agent_id)
            if hits:
                problems.append(f"leakage: {len(hits)} tool calls outside the sandbox")
        if not problems and s.collect:
            try:
                s.collect(n)
            except Exception as e:                                       # noqa: BLE001 - a missing output is a problem, not a crash
                problems.append(f"collect failed: {type(e).__name__}: {e}")
        if not problems and s.schema:
            sp = s.schema(n)
            # 27 Nov (Absence 403): an output-shape failure is judged on what collect copied; keep the sandbox like a collect failure so a
            # kit-side mistake (a wrong glob) never costs the agent's work
            problems += [f"collect failed: output check: {p}" for p in sp]
        if problems:
            return self._agent_fail(n, st, s, problems)
        est = (self.estimates()["stages"].get(s.role or name) or {}).get("estimate")
        over = bool(est) and tokens > est * self.estimates().get("over_factor", 1.2)
        st["steps"][name] = dict(rec, status="done", agent_id=agent_id, tokens=tokens, transcript=T, estimate=est, over=over,
                                 t_done=time.strftime("%Y-%m-%d %H:%M:%S"))
        self._spend_log(n, name, s.role, agent_id, tokens)
        if over:
            st["wait"] = f"spend stop: {name} used {tokens:,} tokens > {est:,} x 1.2; the hub must raise the budget (kit raise-budget {n} --by <reviewer>)"
        self.log(st, "done", step=name, agent=agent_id, tokens=tokens)
        self.snapshot(n, st); self.save(n, st)
        return {"kind": "DONE", "step": name, "wait": st.get("wait", "")}

    def _agent_fail(self, n, st, s, problems):
        rec = st["steps"][s.name]; att = rec.get("attempts", 0) + 1
        self.log(st, "agent_refused", step=s.name, problems=problems)
        if att >= MAX_ATTEMPTS:
            self.halt(n, f"{s.name}: {problems}", st)
            return {"kind": "HALT", "reason": st["halt"]}
        if any(str(p).startswith("collect failed") for p in problems):
            # reviewer ruling 27 Nov (file 116): a failed COLLECT keeps the prepared task and its sandbox - the agent's output is still
            # in it; fix the cause and run `done` again with the same agent id (never re-prepare, which would rebuild the sandbox)
            st["steps"][s.name] = dict(rec, attempts=att, last_errors=problems)
            self.snapshot(n, st); self.save(n, st)
            return {"kind": "FAILED", "step": s.name, "errors": problems, "attempt": att, "kept": "prepared task + sandbox (collect failure)"}
        st["steps"][s.name] = {"attempts": att, "last_errors": problems}
        self.snapshot(n, st); self.save(n, st)
        return {"kind": "FAILED", "step": s.name, "errors": problems, "attempt": att}

    DOWNSTREAM_CHECKS = ("judge.json", "drop_rules.json", "leakage_review.json", "leakage_sweep.json", "leakage_judge_review.json",
                         "leakage_pair_review.json", "leakage_dup_review.json", "leakage_negcheck_review.json")

    def _archive_downstream(self, n, reopen, st):
        """Reviewer ruling 27 Nov (file 116): a reopen at or before `reconcile` moves work/reconcile/NNN and the later steps' check files
        to work/_superseded/<step>_NNN_vK, so no stale downstream state survives a re-plan / re-write."""
        names = [x.name for x in self.steps]
        if "reconcile" not in names or reopen not in names or names.index(reopen) > names.index("reconcile"):
            return []
        import shutil
        moved = []
        k = 1 + sum(1 for e in st.get("log") or [] if e.get("event") == "archived_downstream")
        dst = os.path.join(KP.WORK, "_superseded", f"{reopen}_{n}_v{k}")
        src = os.path.join(KP.WORK, "reconcile", n)
        if os.path.isdir(src) and os.listdir(src):
            os.makedirs(dst, exist_ok=True); shutil.move(src, os.path.join(dst, "reconcile")); moved.append("reconcile/")
        for f in self.DOWNSTREAM_CHECKS:
            p = os.path.join(KP.WORK, "checks", n, f)
            if os.path.exists(p):
                os.makedirs(os.path.join(dst, "checks"), exist_ok=True); shutil.move(p, os.path.join(dst, "checks", f)); moved.append(f)
        if moved:
            self.log(st, "archived_downstream", reopen=reopen, to=dst, moved=moved)
        return moved

    def _spend_log(self, n, name, role, agent_id, tokens):
        d = os.path.join(KP.WORK, "ledger"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "tokens.jsonl"), "a") as fh:
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "stage": role or name, "file": n, "model": "claude (subagent)",
                                 "agent": agent_id, "usage": {"total_tokens": tokens}}) + "\n")
        dc = os.path.join(KP.WORK, "datacards"); os.makedirs(dc, exist_ok=True)
        with open(os.path.join(dc, "agents.jsonl"), "a") as fh:
            fh.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M"), "file": n, "stage": role or name, "agent": agent_id}) + "\n")

    # ------------------------------------------------------------------------------------------------ halt / hub
    def halt(self, n, reason, st=None):
        st = st or self.load(n)
        st["status"] = "HALT"; st["halt"] = reason; self.log(st, "HALT", reason=reason); self.save(n, st)
        return {"kind": "HALT", "reason": reason}

    def clear(self, n, by, reopen: str = "", authorised_by: str = "hub", fix: str = ""):
        st = self.load(n)
        if not by:
            raise Refused("clear needs --by <reviewer>")
        if fix and reopen not in ("plan", "plan_intent"):
            raise Refused("--fix needs --reopen plan or plan_intent (it seeds the planner's FIX attempt)")
        st["status"] = "active"; self.log(st, "cleared", by=by, authorised_by=authorised_by, was=st["halt"], reopen=reopen, fix=fix); st["halt"] = ""
        if reopen:
            self._archive_downstream(n, reopen, st)
            names = [x.name for x in self.steps]
            for x in names[names.index(reopen):]:
                st["steps"].pop(x, None)
            if fix:                                       # reviewer ruling 29 Nov (422): a hub-ordered FIX of the existing plan, not a fresh plan -
                st["steps"][reopen] = {"attempts": 1, "last_errors": [f"hub ruling: {fix}"]}   # the planner gets the FIX note (plan_fix_note)
        self.snapshot(n, st); self.save(n, st)

    def raise_budget(self, n, by, authorised_by: str = "hub"):
        st = self.load(n)
        if not by:
            raise Refused("raise-budget needs --by <reviewer>")
        self.log(st, "budget_raised", by=by, authorised_by=authorised_by, was=st.get("wait")); st["wait"] = ""; self.save(n, st)


RULED_STEPS = ("emit",)     # halts that are judgment calls the hub decides (ruling 26 Nov); never guards, files or budgets


def hub_ruled(st, name, res):
    """27 Nov (152/159): a hub `clear` of a judgment-call halt is the hub's ruling. When the step re-runs and halts with the IDENTICAL
    reason the hub cleared (nothing changed), the ruling stands: the step passes and the ruling is recorded. A different halt
    (anything changed in the key or verdicts) halts again. Only RULED_STEPS; a clear with --reopen is a re-run order, not a ruling."""
    if name not in RULED_STEPS:
        return None
    want = f"{name}: {res.get('halt')}"
    for ev in reversed(st.get("log") or []):
        if ev.get("event") == "cleared":
            if ev.get("was") == want and not ev.get("reopen"):
                return {"was": want, "by": ev.get("by"), "authorised_by": ev.get("authorised_by"), "t": ev.get("t")}
            return None
    return None


def warmup_gate_on():
    return str(os.environ.get("KIT_WARMUP_GATE") or (KP._CFG.get("kit") or {}).get("warmup_gate", "on")).lower() != "off"


def warmup_submitted(repo=None):
    """28 Nov (user): W00 counts as SUBMITTED when its zip (WORK/handin/<person>_W00.zip) and its metadata (submissions/<person>/W00.json
    at the kit root) both exist. The hub's score gates acceptance at the hub (hub/hub accept), not here."""
    person = KP.assignment().get("person")
    return (os.path.exists(os.path.join(KP.WORK, "handin", f"{person}_W00.zip"))
            and os.path.exists(os.path.join(repo or REPO, "submissions", str(person), "W00.json")))


def warmup_gate_check(n):
    if n == "W00" or not warmup_gate_on() or warmup_submitted():
        return
    raise Refused("the warm-up W00 is not submitted yet: finish it (kit/kit next W00), run kit/kit submit W00 and send its zip to the "
                  "owner; file 1 starts once it is submitted")


def removed_conflicts(n):
    """A record in the final key that also has a 'removed' negative: a HOLD with both quotes (the document's words decide which wins)."""
    import csv as _csv
    gt = glob.glob(os.path.join(KP.WORK, "ground_truth", f"{n}_*__{KP.SUFFIX}_sidecar.csv"))
    ng = glob.glob(os.path.join(KP.WORK, "ground_truth", f"{n}_*__{KP.SUFFIX}_negatives.csv"))
    if not gt or not ng:
        return []
    rows = list(_csv.DictReader(open(gt[0])))
    recs = {(r["task"], r["record_key"]): r for r in rows}
    import lib
    names = {tid: t["name"].strip() for tid, t in lib.catalog(KP.MODULE).tasks.items()}
    out = []
    for x in _csv.DictReader(open(ng[0])):
        if (x.get("kind") or "") != "removed":
            continue
        task = names.get(x.get("task"), x.get("task"))
        # a conflict = the key HOLDS the removed value in that field (an old value elsewhere on a kept record is no conflict)
        hit = [r for r in rows if r["task"] == task and r["field"] == x.get("field") and r["value"] == x.get("wrong_value_or_surface")
               and (not x.get("record") or r["record_key"] == x.get("record"))]      # the SAME record (27 Nov, 125: another record's value)
        k = (task, hit[0]["record_key"]) if hit else None
        if k in recs:
            r = recs[k]
            out.append(f"key record {k[0]} / {k[1]} also has a 'removed' negative ({x.get('field')} = {x.get('wrong_value_or_surface')!r}); "
                       f"key quote: {(r.get('evidence_quote') or r.get('quote') or r.get('surface') or '')[:120]!r}")
    return out


def plan_fix_note(n, s, rec):
    """Reviewer ruling 27 Nov (files 103/116): a planner re-opened by a failed validator is a FIX attempt on its own plan - it gets the
    validator's errors and keeps everything they do not name (cheaper than a fresh plan; no hand edits)."""
    errs = rec.get("last_errors") or []
    if s.role == "write" and errs and all(e.startswith("layout skeleton fail") for e in errs):
        b = os.path.join(KP.WORK, "written", n, "blocks.json")         # 27 Nov (file 125): a caption fix, not a rewrite
        if os.path.exists(b):
            return (f"FIX ATTEMPT {rec.get('attempts', 1) + 1}: ROOT/written/{n}/blocks.json already exists and the layout check refuses it:\n"
                    + "\n".join(f"  - {e}" for e in errs[:10]) + "\n"
                    "A heading or caption has the shape shown (W = a word): rename ONLY that heading so it no longer has that shape (e.g. one dash "
                    "at most, or no 'Appendix X - ...' pattern), change nothing else in blocks.json, re-run the quote check and render once. "
                    "Reply briefly: what you renamed.\n")
    p = os.path.join(KP.WORK, "plans", f"{n}.plan.json")
    if s.role not in ("plan", "plan_intent") or not errs or not os.path.exists(p):
        return ""
    if s.role == "plan_intent" and any(e.startswith(("spread:", "floor:")) or "a record with no stated fact" in e for e in errs):
        return ""                                         # reviewer ruling 27 Nov: a spread failure is a FRESH re-plan (a FIX can only delete)
    lines = "\n".join(f"  - {e}" for e in errs[:40])
    where = "SB" if s.role == "plan_intent" else "ROOT"          # intent planners work in a sandbox: the plan is copied into SB/plans (27 Nov)
    return (f"FIX ATTEMPT {rec.get('attempts', 1) + 1}: {where}/plans/{n}.plan.json already exists and the validator refuses it with:\n{lines}\n"
            "Read that plan, fix ONLY what these errors name (a name: replace it everywhere it occurs, e-mail domains included), keep every other "
            "record, fact, section and negative unchanged, and validate until 0 errors. Reply briefly: what you changed.\n")


def read_transcript(path):
    """(first user message text, ended in a refusal?) of a Claude Code sub-agent transcript (jsonl)."""
    first = None; refusal = False
    for line in open(path, errors="replace"):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        m = ev.get("message") or {}
        if first is None and (ev.get("type") == "user" or m.get("role") == "user"):
            c = m.get("content")
            if isinstance(c, list):
                c = "".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
            if isinstance(c, str) and c.strip():
                first = c
        if m.get("stop_reason") == "refusal" or ev.get("stop_reason") == "refusal":
            refusal = True
    return first, refusal


# ------------------------------------------------------------------------------------------------ the batch-1 stage list
def _json_ok(path_glob, keys=()):
    def chk(n):
        ps = glob.glob(os.path.join(KP.WORK, path_glob.format(n=n)))
        if not ps:
            return [f"missing output {path_glob.format(n=n)}"]
        try:
            d = json.load(open(ps[0]))
        except ValueError as e:
            return [f"{ps[0]}: not JSON ({e})"]
        return [f"{ps[0]}: no key {k!r}" for k in keys if isinstance(d, dict) and k not in d]
    return chk


def _nonempty(path_tmpl):
    def w(n):
        p = os.path.join(KP.WORK, path_tmpl.format(n=n))
        return os.path.exists(p) and bool(json.load(open(p)))
    return w


def default_steps() -> List[Step]:
    import batch_prep as BP, batch_tasks as BT, pipeline as PL, planner as PN, sandbox as SB, writer_check as WC, second_review as SR
    W = lambda n: KP.spec(n).get("writer", "claude")
    argus = lambda n: W(n) == "argus-base"
    full = lambda n: KP.view(n) == "full"                 # catalog view (user decision 26 Nov): full = batch-1 method, unchanged
    intent = lambda n: KP.view(n) != "full"               # names_only / mix: intent planner + readings A and B (abreconcile)

    def prep(n):
        files = [f["file_no"] for f in KP.assignment()["files"]]
        BP.prep(KP.spec(n), files[: files.index(n)]); return {"ok": True}

    def validate(n):
        errs, screen = PL.validate_any(n, PL.load_plan(n))
        # 27 Nov (reviewer, kind floors): floors are minima, never targets to stuff. A plan short only on floors gets ONE fresh re-plan; the
        # re-plan is then accepted with the shortfalls flagged for the hub report (realism first).
        floor_only = bool(errs) and all(e.startswith("floor:") for e in errs)
        st_ = json.load(open(os.path.join(KP.WORK, "state", f"{n}.json"))) if os.path.exists(os.path.join(KP.WORK, "state", f"{n}.json")) else {}
        up = "plan" if full(n) else "plan_intent"
        if floor_only and ((st_.get("steps") or {}).get(up) or {}).get("attempts", 0) >= 2:
            return {"ok": True, "errors": [], "floor_flags": errs[:20]}
        out = {"ok": not errs, "errors": errs[:20]}
        if screen is not None:                            # the field-name screen: FAILs are errors above; FLAGs go to the hub report
            os.makedirs(os.path.join(KP.WORK, "checks", n), exist_ok=True)
            json.dump(screen, open(os.path.join(KP.WORK, "checks", n, "field_screen.json"), "w"), indent=1, ensure_ascii=False)
            out["field_screen"] = {"fail": len(screen["fail"]), "flag": len(screen["flag"])}
        import planner as _PLN                            # held-out tokens anywhere in the plan: a FLAG for the hub report (29 Nov)
        hf = _PLN.heldout_plan_flags(PL.load_plan(n))
        if hf:
            os.makedirs(os.path.join(KP.WORK, "checks", n), exist_ok=True)
            json.dump({"heldout_tokens": hf}, open(os.path.join(KP.WORK, "checks", n, "heldout_flags.json"), "w"), indent=1)
            out["heldout_flags"] = hf[:20]
        return out

    def pass2a_schema(n):
        import abreconcile as AB
        return _json_ok("pass2a/{n}/*__" + KP.SUFFIX + ".json", ("categories",))(n) or AB.intent_map_problems(n)

    def check(n):
        summary, ov = PL.step_check(n)
        import banned_hash as BH                          # the document text as the hub screens it (step 11), 27 Nov
        txt = open(os.path.join(KP.WORK, "checks", n, "extract.txt")).read()
        hits = BH.earlier_in_text(txt)
        if hits:
            return {"ok": False, "errors": [f"earlier-corpus names in the document: {hits} (the hub would reject it)"], "summary": summary}
        comp = BH.compound_in_text(txt)                    # banned stems glued into longer words (27 Nov)
        if comp:
            return {"ok": False, "errors": [f"banned name stems inside longer words: {comp[:5]} (the hub holds it)"], "summary": summary}
        if ov.get("layout") == "fail":
            return {"ok": False, "errors": [f"layout skeleton fail: {ov.get('layout_hits')[:3]}"], "summary": summary}
        if not ov.get("content_pass", True):
            return {"ok": False, "errors": [f"content overlap {ov.get('content_max')} with {ov.get('content_top')[:2]}"], "summary": summary}
        return {"ok": True, "summary": summary, "overlap": ov}

    def emit(n):
        import re
        sm = PL.step_emit(n, W(n))
        import csv as _csv, dropcheck as DC                # C-004 + the bare-reference rule (reviewer ruling 27 Nov, file 106)
        probs = []
        vp = os.path.join(KP.WORK, "reconcile", n, "review_verdicts.json")
        if os.path.exists(vp):
            queue = json.load(open(os.path.join(KP.WORK, "reconcile", n, "review_queue.json")))
            side = glob.glob(os.path.join(KP.WORK, "ground_truth", f"{n}_*__{KP.SUFFIX}_sidecar.csv"))
            rows_ = list(_csv.DictReader(open(side[0]))) if side else []
            cells = [(r["task"], r["record_key"], r["field"], r["value"]) for r in rows_]
            key_rows = [(r["task"], r["record_key"], r.get("file_id", ""), r.get("row", ""), r["field"], r["value"]) for r in rows_]
            dlog = []
            raw = json.load(open(os.path.join(KP.CATALOGS, KP.CAT_FILE)))
            text = open(os.path.join(KP.WORK, "checks", n, "extract.txt")).read()
            probs = DC.check(queue, json.load(open(vp)), cells, text=text, ref_tasks=DC.referenced_tasks(raw), log=dlog, key_rows=key_rows)
            if dlog:
                json.dump(dlog, open(os.path.join(KP.WORK, "checks", n, "drop_rules.json"), "w"), indent=1)
        probs += removed_conflicts(n)                      # reviewer ruling 27 Nov (closed sites): the document's words decide
        if probs:                                         # a judgment call: the hub decides (ruling 26 Nov)
            return {"halt": "; ".join(probs[:6])}
        return {"ok": True, "summary": sm, "duplicate_rows": SR.dup_queue(n)}

    def negcheck(n):
        return {"ok": True, **PL.step_negcheck(n)}

    def sweep_collect(n):
        SB.collect(n, "sweep")
        src = os.path.join(KP.SANDBOX_BASE, f"{n}_sweep", "sweep", f"{n}_packet.json")
        d = os.path.join(KP.WORK, "audit", "sweep_option_choice"); os.makedirs(d, exist_ok=True)
        import shutil
        shutil.copy(src, os.path.join(d, f"{n}_packet.json"))

    def judge(n):
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(REPO, "generator", "run_judge.py"), n, "-"], capture_output=True, text=True,
                           env=dict(os.environ, KIT_WORK=KP.WORK))
        if r.returncode:
            if "EndpointWait" in r.stderr:
                import endpoint as EP
                raise EP.EndpointWait(r.stderr.strip().splitlines()[-1])
            return {"ok": False, "errors": [r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "judge failed"]}
        return {"ok": True, "out": r.stdout[-400:]}

    def judge_q(n):
        p = os.path.join(KP.WORK, "checks", n, "judge.json")
        return os.path.exists(p) and bool(json.load(open(p))["summary"].get("to_claude_review"))

    def ledger(n):
        import provenance as PV
        out = PL.step_ledger(n, W(n))
        dc = PV.datacard(n, W(n))
        json.dump(dc, open(os.path.join(KP.WORK, "datacards", f"{n}.json"), "w"), indent=1)
        return {"ok": True, "ledger": out}

    ag = lambda role: (lambda n: (getattr(BT, role)(n), os.path.join(KP.SANDBOX_BASE, f"{n}_{'judge' if role == 'judge_review' else role}")))
    return [
        Step("prep", "SCRIPT", run=prep),
        Step("plan", "AGENT", task=lambda n: (BP.task_text(KP.spec(n)), None), role="plan", writes=["plans/{n}.plan.json", "plans/{n}.*"],
             schema=_json_ok("plans/{n}.plan.json", ("facts", "records", "sections")), when=full),
        Step("plan_intent", "AGENT", task=lambda n: (BT.plan_intent(n), os.path.join(KP.SANDBOX_BASE, f"{n}_plan_intent")), role="plan_intent",
             collect=lambda n: SB.collect(n, "plan_intent"), schema=_json_ok("plans/{n}.plan.json", ("facts", "records", "sections")), when=intent),
        Step("validate", "SCRIPT", run=validate, on_fail=lambda n: "plan" if full(n) else "plan_intent"),
        Step("brief", "SCRIPT", run=lambda n: {"ok": True, "out": str(PL.step_brief(n))[:200]}),
        Step("write", "AGENT", task=lambda n: (BT.writer(n), None), role="write", writes=["written/{n}/*"],
             schema=_json_ok("written/{n}/blocks.json"), when=lambda n: not argus(n)),
        Step("write_argus", "SCRIPT", run=lambda n: (PL.step_argus_write(n, "-"), {"ok": True})[1], when=argus),
        Step("render", "SCRIPT", run=lambda n: {"ok": True, "out": str(PL.step_render(n))[:200]}),
        Step("check", "SCRIPT", run=check, on_fail="write"),
        Step("writer_check", "SCRIPT", run=lambda n: (lambda r: {"ok": not r.get("hold"), "result": r,
                                                                  "errors": [f"writer check still fails after the argus re-write: {r.get('content_after')}"] if r.get("hold") else []})(WC.run(n, "-" if argus(n) else None))),
        Step("complete", "AGENT", task=ag("complete"), role="complete", collect=lambda n: SB.collect(n, "complete"),
             schema=_json_ok("checks/{n}/writer_added.json"), group="readings", when=full),
        Step("pass2a", "AGENT", task=ag("pass2a"), role="pass2a", collect=lambda n: SB.collect(n, "pass2a"), schema=pass2a_schema,
             group="readings", when=intent),
        Step("pass2", "AGENT", task=ag("pass2"), role="pass2", collect=lambda n: SB.collect(n, "pass2"),
             schema=_json_ok("pass2/{n}/*__" + KP.SUFFIX + ".json", ("categories",)), group="readings"),
        Step("complete_merge", "SCRIPT", run=lambda n: {"ok": True, "result": PL.step_complete_merge(n)}, when=full),
        Step("a_plan", "SCRIPT", run=lambda n: {"ok": True, "result": PL.step_a_plan(n)}, when=intent),
        Step("pairs", "SCRIPT", run=lambda n: {"ok": True, "pairs": PL.step_pairs(n)}),
        Step("pair_review", "AGENT", task=ag("pair"), role="pair", collect=lambda n: SB.collect(n, "pair"),
             schema=_json_ok("reconcile/{n}/pair_verdicts.json"), when=_nonempty("reconcile/{n}/pair_queue.json")),
        Step("reconcile", "SCRIPT", run=lambda n: {"ok": True, "result": PL.step_reconcile(n)}),
        Step("review", "AGENT", task=ag("review"), role="review", collect=lambda n: SB.collect(n, "review"),
             schema=_json_ok("reconcile/{n}/review_verdicts.json"), when=_nonempty("reconcile/{n}/review_queue.json")),
        Step("emit", "SCRIPT", run=emit),
        Step("dup_review", "AGENT", task=ag("dup"), role="dup", collect=lambda n: SB.collect(n, "dup"),
             schema=_json_ok("reconcile/{n}/dup_verdicts.json"), when=_nonempty("reconcile/{n}/dup_queue.json")),
        Step("dup_apply", "SCRIPT", run=SR.dup_apply, when=_nonempty("reconcile/{n}/dup_queue.json")),
        Step("negcheck", "SCRIPT", run=negcheck),
        Step("negcheck_review", "AGENT", task=ag("negcheck"), role="negcheck", collect=lambda n: SB.collect(n, "negcheck"),
             schema=_json_ok("reconcile/{n}/negcheck_verdicts.json"), when=_nonempty("reconcile/{n}/negcheck_queue.json")),
        Step("negcheck_apply", "SCRIPT", run=SR.negcheck_apply, when=_nonempty("reconcile/{n}/negcheck_queue.json")),
        Step("sweep", "AGENT", task=ag("sweep"), role="sweep", collect=sweep_collect,
             schema=_json_ok("audit/sweep_option_choice/{n}_sweep.json")),
        Step("sweep_apply", "SCRIPT", run=lambda n: {"ok": True, "result": str(__import__("sweep").apply(n))[:300]}),
        Step("judge", "SCRIPT", run=judge),
        Step("judge_review", "AGENT", task=ag("judge_review"), role="judge_review", collect=lambda n: SB.collect(n, "judge_review"),
             schema=_json_ok("reconcile/{n}/judge_verdicts.json"), when=judge_q),
        Step("judge_apply", "SCRIPT", run=lambda n: {"ok": True, "result": PL.step_judge_apply(n)}, when=judge_q),
        Step("ledger", "SCRIPT", run=ledger),
    ]
