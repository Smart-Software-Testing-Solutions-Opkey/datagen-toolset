"""hub: the owner's command line (28 Nov), the twin of kit/kit. Owner only; the teammate kit never runs it.

  hub/hub assign <module> <person> <files> [--view V] [--batch B] [--start N]
  hub/hub accept <person>_<NNN>.zip [--module M] [--meta PATH]
  hub/hub audit <person> <NNN>                      (a step machine, like kit next)
  hub/hub done <person> <NNN> <precision|coverage|review> [--agent-id ID]
  hub/hub status [<person>]
  hub/hub warmup-record <person> --module M         (record a W00 PASS/FAIL from an existing W00 report)

hub.local.toml at the kit root (git-ignored, never in KIT.lock; hub.local.toml.example is the shipped template):
  owner = "<name>"   remote = "origin"   [modules] <alias> = "<path of that module's hub kit.toml>"
Each command picks ONE hub, sets KIT_TOML / KIT_WORK from it and calls the existing hub code (assign.py, accept.accept_handin,
accept_audit.apply, coverage_review.make/apply). No acceptance rule lives here, except the W00 gate: a file NNN is REFUSED before step 0
unless the module's hub has a W00 PASS for the person (<hub>/warmup_results/<person>.json, else a PASS in reports/<person>_W00.json)."""
from __future__ import annotations

import argparse
import ast
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from types import SimpleNamespace

try:
    import tomllib as _toml
except ModuleNotFoundError:             # pragma: no cover
    _toml = None

HUBDIR = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUBDIR)
sys.path.insert(0, os.path.join(REPO, "kit"))
import handin as H  # noqa: E402  (stdlib only; never imports kitpaths, so the hub can still be chosen before kitpaths loads)

EXAMPLE = "hub.local.toml.example"
ROLES = ("precision", "coverage")
OUT_FILE = {"precision": ("precision", "audit.json"), "coverage": ("coverage", "coverage_reader.json"),
            "review": ("coverage_review", "verdicts.json")}
BLOCKS = range(200, 900, 100)            # teammates get blocks of 100 from 200 (HUB_ONBOARDING; assign.py --start 101-899)
ZIP_RX = re.compile(r"^(?P<person>.+)_(?P<nnn>\d{3}|W00)\.zip$")


class HubError(Exception):
    """One clear line for the owner; exit 2."""


# ------------------------------------------------------------------------------------------------ hub.local.toml and the hubs
def local_path():
    return os.environ.get("HUB_LOCAL_TOML") or os.path.join(REPO, "hub.local.toml")


def load_local(path=None):
    p = path or local_path()
    if not os.path.exists(p):
        raise HubError(f"{p} is missing: copy {EXAMPLE} to hub.local.toml and set owner = \"<your name>\", remote = \"origin\" and, under "
                       "[modules], one line per module alias: corehr = \"<path of the Core HR hub's kit.toml>\" (likewise gl, absence)")
    with open(p, "rb") as fh:
        d = _toml.load(fh)
    d.setdefault("remote", "origin"); d.setdefault("owner", ""); d.setdefault("modules", {})
    d["_path"] = p
    return d


@dataclass
class Hub:
    toml: str
    aliases: list = field(default_factory=list)
    cfg: dict = field(default_factory=dict)

    def _h(self, k, default):
        v = (self.cfg.get("hub") or {}).get(k)
        return os.path.abspath(os.path.expanduser(str(v))) if v else default

    @property
    def dir(self):
        return os.path.dirname(self.toml)

    @property
    def alias(self):
        return self.aliases[0] if self.aliases else os.path.basename(self.dir)

    @property
    def module(self):
        return (self.cfg.get("kit") or {}).get("module") or "Core HR"

    @property
    def work(self):                     # kit.toml [paths] work, else the hub folder (HUBENV = KIT_WORK=<HUB> in HUB_ONBOARDING)
        v = (self.cfg.get("paths") or {}).get("work")
        return os.path.abspath(os.path.expanduser(str(v))) if v else self.dir

    @property
    def assignments_dir(self):
        return self._h("assignments_dir", os.path.join(self.work, "assignments"))

    @property
    def pool(self):
        return self._h("pool", os.path.join(self.dir, "pool.json"))

    @property
    def inbox(self):
        return self._h("inbox", os.path.join(self.work, "inbox"))

    @property
    def classes_dir(self):
        return self._h("coverage_classes_dir", os.path.join(self.dir, "coverage_classes"))

    reports = property(lambda self: os.path.join(self.work, "reports"))
    ledger = property(lambda self: os.path.join(self.work, "accepted_ledger.json"))
    inbox_meta = property(lambda self: os.path.join(self.dir, "inbox_meta"))
    warmup_dir = property(lambda self: os.path.join(self.dir, "warmup_results"))

    def report(self, person, nnn, final=False):
        return os.path.join(self.reports, f"{person}_{nnn}{'_final' if final else ''}.json")

    def audit_base(self, person, nnn):
        return os.path.join(self.work, "audit", f"{person}_{nnn}")


def _read_toml(p):
    with open(p, "rb") as fh:
        return _toml.load(fh)


def hub_for(local, alias):
    mods = local.get("modules") or {}
    if alias not in mods:
        raise HubError(f"unknown module '{alias}': add it to {local['_path']} under [modules] as {alias} = \"<path of that module's hub "
                       f"kit.toml>\" (known: {', '.join(sorted(mods)) or 'none'})")
    p = str(mods[alias] or "").strip()
    if not p:
        raise HubError(f"module '{alias}' has no path in {local['_path']}: set {alias} = \"<path of that module's hub kit.toml>\"")
    p = os.path.abspath(os.path.expanduser(p))
    if not os.path.isfile(p):
        raise HubError(f"module '{alias}': {p} does not exist: fix the path under [modules] in {local['_path']}")
    return Hub(p, [a for a, v in mods.items() if v and os.path.realpath(os.path.expanduser(str(v))) == os.path.realpath(p)], _read_toml(p))


def hubs(local):
    """Every distinct hub in the map (several aliases may name one hub); aliases with an empty path are skipped."""
    out = {}
    for a, v in (local.get("modules") or {}).items():
        if not str(v or "").strip():
            continue
        h = hub_for(local, a)
        out.setdefault(os.path.realpath(h.toml), h)
    return list(out.values())


# ------------------------------------------------------------------------------------------------ names, numbers, inference
def parse_zip(path):
    m = ZIP_RX.match(os.path.basename(path))
    if not m:
        raise HubError(f"{os.path.basename(path)!r} is not <person>_<NNN>.zip (NNN = three digits or W00), the name kit submit gives the zip")
    try:
        H.check_ids(m["person"], m["nnn"])
    except H.HandinError as e:
        raise HubError(str(e))
    return m["person"], m["nnn"]


def _assignment(h, person):
    p = os.path.join(h.assignments_dir, f"{person}.json")
    return json.load(open(p)) if os.path.exists(p) else None


def infer_hub(local, person, nnn, module=None):
    if module:
        return hub_for(local, module)
    hits = []
    for h in hubs(local):
        a = _assignment(h, person)
        if a and (nnn == "W00" or nnn in [f.get("file_no") for f in a.get("files") or []]):
            hits.append(h)
    if len(hits) == 1:
        return hits[0]
    what = f"{person}'s assignment" if nnn == "W00" else f"an assignment of {nnn} to {person}"
    if not hits:
        raise HubError(f"no hub in {local['_path']} holds {what}: pass --module <alias> ({', '.join(sorted(local.get('modules') or {}))})")
    raise HubError(f"ambiguous: {what} is in more than one hub ({', '.join(h.alias for h in hits)}): pass --module <alias>")


def _ledger(h):
    return json.load(open(h.ledger)) if os.path.exists(h.ledger) else []


def used_numbers(h, ledger=True):
    """File numbers taken in this hub: every assignment's files, plus (ledger=True) every accepted-ledger entry."""
    out = set()
    if os.path.isdir(h.assignments_dir):
        for fn in os.listdir(h.assignments_dir):
            if fn.endswith(".json"):
                try:
                    out |= {str(f.get("file_no")) for f in json.load(open(os.path.join(h.assignments_dir, fn))).get("files") or []}
                except (ValueError, AttributeError):
                    pass
    if ledger:
        out |= {str(e.get("file")) for e in _ledger(h)}
    return {x for x in out if x.isdigit()}


def next_block(used):
    for b in BLOCKS:
        if not any(b <= int(x) <= b + 99 for x in used):
            return b
    raise HubError("no free block of 100 is left in 200-899 in this hub: pass --start N (a number no assignment or ledger entry uses)")


# ------------------------------------------------------------------------------------------------ binding the kit code to one hub
def bind(h):
    """Point the existing hub code at this hub (KIT_TOML, KIT_WORK) and import it. The CLI runs one hub per process."""
    os.environ["KIT_TOML"] = h.toml; os.environ["KIT_WORK"] = h.work; os.environ.pop("KIT_MODULE", None)
    for d in ("generator", "hub"):
        if os.path.join(REPO, d) not in sys.path:
            sys.path.insert(0, os.path.join(REPO, d))
    import importlib
    if "kitpaths" in sys.modules:
        importlib.reload(sys.modules["kitpaths"])
    import accept as A, accept_audit as AA, coverage_review as CR
    return SimpleNamespace(A=A, AA=AA, CR=CR)


# ------------------------------------------------------------------------------------------------ git: the pushed metadata
def fetch_meta(h, person, nnn, remote, cwd=None):
    cwd = cwd or os.environ.get("HUB_GIT_DIR") or REPO
    rc, _o, err = H._git(["fetch", remote, H.branch(person)], cwd)
    if rc != 0:
        raise HubError(f"git fetch {remote} {H.branch(person)} failed in {cwd}: {(err or '').splitlines()[-1:] or ['?']}; "
                       "pass --meta PATH instead")
    rc, out, err = H._git(["show", f"FETCH_HEAD:{H.meta_rel(person, nnn)}"], cwd)
    if rc != 0:
        raise HubError(f"{H.meta_rel(person, nnn)} is not on {H.branch(person)} ({(err or '').splitlines()[-1:] or ['?']}): "
                       f"ask {person} to run kit/kit submit {nnn} --push-only")
    os.makedirs(h.inbox_meta, exist_ok=True)
    dest = os.path.join(h.inbox_meta, f"{person}_{nnn}.json")
    with open(dest, "w") as fh:
        fh.write(out + "\n")
    return dest


# ------------------------------------------------------------------------------------------------ W00: record and gate
def _failed_planted(ws):
    return [k if v == "wrong" else f"{k} ({v})" for k, v in (ws.get("planted") or {}).items() if v != "right"]


def record_warmup(h, person, report, report_path, owner=""):
    ws = (report.get("facts") or {}).get("warmup_score")
    if not ws:
        return None
    rec = {"person": person, "module": h.module, "verdict": "PASS" if ws.get("result") == "PASS" else "FAIL",
           "precision": ws.get("precision"), "recall": ws.get("recall"), "date": time.strftime("%Y-%m-%d"), "report": report_path,
           "failed_planted": _failed_planted(ws), "recorded_by": owner}
    os.makedirs(h.warmup_dir, exist_ok=True)
    json.dump(rec, open(os.path.join(h.warmup_dir, f"{person}.json"), "w"), indent=1)
    return rec


def warmup_state(h, person):
    """(verdict PASS/FAIL/None, source). The warmup_results record decides; without one, a PASS in an existing W00 report counts."""
    p = os.path.join(h.warmup_dir, f"{person}.json")
    if os.path.exists(p):
        r = json.load(open(p))
        return r.get("verdict"), p
    rp = h.report(person, "W00")
    if os.path.exists(rp):
        ws = (json.load(open(rp)).get("facts") or {}).get("warmup_score") or {}
        if ws.get("result"):
            return ("PASS" if ws["result"] == "PASS" else "FAIL"), rp
    return None, None


# ------------------------------------------------------------------------------------------------ the plain summary
def _pr(ws):
    return f"{ws.get('precision')}/{ws.get('recall')}"


def summary(r, person, nnn, report_path):
    f = r.get("facts") or {}; v = r.get("verdict")
    tagged = lambda t: [x["msg"] for x in r.get("findings") or [] if x.get("tag") == t]
    out = []
    if v == "REFUSED":
        probs = [p for x in r.get("findings") or [] for p in x.get("problems") or []]
        out.append(f"REFUSED ({'; '.join(tagged('REFUSED'))}{': ' + '; '.join(probs[:3]) if probs else ''})")
    elif nnn == "W00" and f.get("warmup_score"):
        ws = f["warmup_score"]
        if ws.get("result") == "PASS":
            out.append(f"W00 PASS {_pr(ws)} - tell {person} to continue")
        else:
            bad = _failed_planted(ws)
            out.append(f"W00 FAIL {_pr(ws)} - tell {person} to stop; "
                       + (f"planted cases wrong: {', '.join(bad)}" if bad else "every planted case right; precision/recall below the bar"))
    elif v == "REJECT":
        out.append(f"REJECT ({'; '.join(tagged('REJECT'))})")
    elif v == "HOLD":
        out.append(f"HOLD ({'; '.join(tagged('HOLD'))})")
        if nnn != "W00" and isinstance(f.get("launch"), dict):
            out.append(f"once a reviewer clears the HOLDs: hub/hub audit {person} {nnn} --holds-cleared-by <name>")
    elif v == "READY_FOR_AUDIT":
        out.append(f"READY_FOR_AUDIT -> needs audit: hub/hub audit {person} {nnn}")
    else:
        out.append(str(v))
    out.append(f"report: {report_path}")
    return out


# ------------------------------------------------------------------------------------------------ commands
def cmd_assign(a, local):
    h = hub_for(local, a.module)
    if os.path.exists(os.path.join(h.assignments_dir, f"{a.person}.json")):
        raise HubError(f"{os.path.join(h.assignments_dir, a.person + '.json')} exists: an assignment is never rewritten; "
                       f"give the person a new id (e.g. {a.person}-2)")
    if not os.path.exists(h.pool):
        raise HubError(f"no pool at {h.pool}: put pool.json in the hub folder (or set [hub] pool in {h.toml})")
    used = used_numbers(h)
    start = a.start if a.start is not None else next_block(used)
    end = min(start - start % 100 + 99, 899)
    if a.start is not None:              # assign.py skips assignment numbers; the ledger is checked here (never reuse a number)
        led = {str(e.get("file")) for e in _ledger(h)}
        taken = used_numbers(h, ledger=False) | {f"{i:03d}" for i in list(range(1, 100)) + list(range(900, 1000))}
        seq, no = [], start
        while len(seq) < a.files and no <= end:
            if f"{no:03d}" not in taken:
                seq.append(f"{no:03d}")
            no += 1
        clash = sorted(set(seq) & led)
        if clash:
            raise HubError(f"--start {start}: {', '.join(clash)} already in the accepted ledger; pick another --start")
    batch = a.batch or f"{a.person}-{time.strftime('%Y%m%d')}"
    cmd = [sys.executable, os.path.join(HUBDIR, "assign.py"), "--person", a.person, "--files", str(a.files), "--pool", h.pool,
           "--adir", h.assignments_dir, "--batch", batch, "--start", str(start)]
    if a.view:
        cmd += ["--view", a.view]
    env = dict(os.environ, KIT_TOML=h.toml, KIT_WORK=h.work); env.pop("KIT_MODULE", None)
    p = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=REPO)
    if p.returncode != 0:
        raise HubError("hub/assign.py: " + ((p.stderr or p.stdout).strip().splitlines() or ["failed"])[-1])
    path = os.path.join(h.assignments_dir, f"{a.person}.json")
    nums = [f["file_no"] for f in json.load(open(path))["files"]]
    print(f"ASSIGNED  {a.person}  {h.module}  {len(nums)} files {nums[0]}-{nums[-1]}  batch {batch}")
    print(f"assignment: {path}")
    print(f"send it to {a.person} and tell them: save as work/assignment.json")
    return 0


def cmd_accept(a, local):
    person, nnn = parse_zip(a.zip)
    if not os.path.isfile(a.zip):
        raise HubError(f"{a.zip} does not exist")
    h = infer_hub(local, person, nnn, a.module)
    if nnn != "W00":
        v, _src = warmup_state(h, person)
        if v != "PASS":
            print(f"REFUSED: no W00 PASS on record for {person} ({h.module})")
            print(f"  ({'the W00 on record is a FAIL' if v else 'accept their W00 first'}: hub/hub accept {person}_W00.zip"
                  f"{' --module ' + h.alias if a.module else ''}; nothing was unpacked and no report was written)")
            return 1
    meta = a.meta or fetch_meta(h, person, nnn, local["remote"])
    K = bind(h)
    r = K.A.accept_handin(os.path.abspath(a.zip), person, meta, None, a.accepted_before, audit_n=a.audit_n)
    rp = h.report(person, nnn)
    if nnn == "W00":
        rec = record_warmup(h, person, r, rp, local.get("owner") or "")
        if rec:
            print(f"recorded: {os.path.join(h.warmup_dir, person + '.json')}")
    for line in summary(r, person, nnn, rp):
        print(line)
    return 0


def cmd_warmup_record(a, local):
    h = hub_for(local, a.module)
    rp = h.report(a.person, "W00")
    if not os.path.exists(rp):
        raise HubError(f"no W00 report at {rp}: accept the W00 zip first (hub/hub accept {a.person}_W00.zip)")
    r = json.load(open(rp))
    rec = record_warmup(h, a.person, r, rp, local.get("owner") or "")
    if not rec:
        raise HubError(f"{rp} holds no warm-up score (verdict {r.get('verdict')}): configure [hub] warmup_key_dir and warmup_catalog_slice "
                       "and accept the W00 zip again")
    print(f"W00 {rec['verdict']} {rec['precision']}/{rec['recall']} recorded for {a.person} ({h.module}): "
          f"{os.path.join(h.warmup_dir, a.person + '.json')}")
    return 0


# ---- the audit step machine
def _state_path(h, person, nnn):
    return os.path.join(h.audit_base(person, nnn), "hub_steps.json")


def _load_state(h, person, nnn):
    p = _state_path(h, person, nnn)
    return json.load(open(p)) if os.path.exists(p) else {}


def _save_state(h, person, nnn, st):
    os.makedirs(os.path.dirname(_state_path(h, person, nnn)), exist_ok=True)
    json.dump(st, open(_state_path(h, person, nnn), "w"), indent=1)


def _agent(role, task_md, person, nnn):
    print(f"AGENT {role}: launch ONE sub-agent whose prompt is: Read {task_md} and do exactly what it says.")
    print(f"  ---- {task_md} (verbatim) ----")
    print(open(task_md).read().rstrip())
    print("  ---- end ----")
    print(f"  then: hub/hub done {person} {nnn} {role} [--agent-id <its agent id>]")


def _rejected(facts):
    n, e, rate = facts.get("audit_n"), facts.get("precision_errors"), facts.get("error_rate")
    return f"REJECTED ({e} errors in {n}, rate {round((rate or 0) * 100, 1)}%)"


def _root_cause_ids(findings):
    for x in findings:
        if x.startswith("root cause required"):
            return ast.literal_eval(x[x.index("["):])
    return None


def _ask_root_causes(h, person, nnn, ids, rc_path, interactive):
    rul = json.load(open(os.path.join(h.audit_base(person, nnn), "precision", "audit.json"))).get("rulings") or {}
    pkt = {p["id"]: p for p in json.load(open(os.path.join(h.audit_base(person, nnn), "precision", "precision_packet.json")))}
    rc = json.load(open(rc_path)) if os.path.exists(rc_path) else {}
    print(f"ROOT CAUSES NEEDED for {len(ids)} audit errors (a cause starting 'convention-applied' means not an error):")
    for i in ids:
        p, r = pkt.get(i, {}), rul.get(i, {})
        print(f"  {i}  {r.get('ruling')}  {p.get('task')} / {p.get('record')} / {p.get('field')} = {p.get('value')!r}: {r.get('reason')}")
    if not interactive:
        print(f"  write {rc_path} as {{\"<id>\": \"<root cause>\", ...}}, then run: hub/hub audit {person} {nnn}")
        return False
    for i in ids:
        while not (rc.get(i) or "").strip():
            rc[i] = input(f"root cause for {i}: ").strip()
    json.dump(rc, open(rc_path, "w"), indent=1)
    return True


def audit_step(h, person, nnn, K=None, holds_cleared_by=None, batch=None, interactive=False):
    """One call = one step forward (prints the step); returns the state: AGENT / ROOT_CAUSES / HOLD / CLASSES / ACCEPTED / REJECTED."""
    if nnn == "W00":
        raise HubError("W00 has no audit: its score is the accept itself (hub/hub status shows it)")
    rp = h.report(person, nnn)
    if not os.path.exists(rp):
        raise HubError(f"no report at {rp}: run hub/hub accept {person}_{nnn}.zip first")
    r = json.load(open(rp)); f = r.get("facts") or {}
    if r["verdict"] in ("REFUSED", "REJECT"):
        print(f"{r['verdict']}: nothing to audit (report: {rp})"); return r["verdict"]
    launch = f.get("launch")
    if not isinstance(launch, dict):
        raise HubError(f"the audit was not prepared for {person} {nnn} ({launch or 'no launch in the report'}): re-run hub/hub accept")
    st = _load_state(h, person, nnn); base = h.audit_base(person, nnn)
    todo = [k for k in ROLES if not st.get(k)]
    if todo:
        for k in todo:
            _agent(k, os.path.join(launch[k]["sandbox"], "TASK.md"), person, nnn)
        if len(todo) > 1:
            print("  (these two may run in parallel)")
        return "AGENT"
    rc_path = os.path.join(base, "root_causes.json")
    if st.get("applied") not in ("ACCEPT", "REJECT"):
        K = K or bind(h)
        batch = batch or ((_assignment(h, person) or {}).get("batch")) or "batch2"
        res = K.AA.apply(f["folder"], person, rc_path if os.path.exists(rc_path) else None, holds_cleared_by, batch)
        st["applied"] = res["verdict"]; st["apply_t"] = time.strftime("%Y-%m-%d %H:%M"); _save_state(h, person, nnn, st)
        if res["verdict"] == "HOLD":
            ids = _root_cause_ids(res["findings"])
            if ids and _ask_root_causes(h, person, nnn, ids, rc_path, interactive):
                return audit_step(h, person, nnn, K, holds_cleared_by, batch, interactive)
            if ids:
                return "ROOT_CAUSES"
            print("HOLD (" + "; ".join(res["findings"]) + ")")
            print(f"report: {h.report(person, nnn, final=True)}")
            return "HOLD"
        if res["verdict"] != "ACCEPT":
            print(_rejected(res["facts"]) if res["facts"].get("audit_n") else res["verdict"])
            for x in res["findings"]:
                print(f"  - {x}")
            print(f"report: {h.report(person, nnn, final=True)}")
            return "REJECTED"
    fin = json.load(open(h.report(person, nnn, final=True)))
    if st["applied"] == "REJECT":
        print(_rejected(fin["facts"])); print(f"report: {h.report(person, nnn, final=True)}"); return "REJECTED"
    cands = fin["facts"].get("coverage_candidates") or []
    if cands:
        fid = f"{person}_{nnn}"
        cp = os.path.join(h.classes_dir, f"{fid}.json")
        if not os.path.exists(cp):
            print(f"CLASSES NEEDED: {len(cands)} coverage candidates in {os.path.join(base, 'coverage_candidates.json')}")
            print(f"  write {cp}: a list of {{unit, task, record, section, row, field, value, quote, class: 1|2|3, why}} "
                  "(1 = stated or implied with a stated basis, 2 = unstated default, 3 = excluded by a convention); [] if none are misses")
            print(f"  then run: hub/hub audit {person} {nnn}")
            return "CLASSES"
        if any(int(x.get("class", 0)) == 1 for x in json.load(open(cp))):
            K = K or bind(h)
            task = os.path.join(base, "coverage_review", "TASK.md")
            if not os.path.exists(task):
                with contextlib.redirect_stdout(io.StringIO()):
                    K.CR.make(fid, cp)
            if not st.get("review"):
                _agent("review", task, person, nnn); return "AGENT"
            if not st.get("review_applied"):
                with contextlib.redirect_stdout(io.StringIO()):
                    applied, skipped = K.CR.apply(fid)
                st["review_applied"] = {"applied": len(applied), "skipped": len(skipped)}; _save_state(h, person, nnn, st)
    ff = fin["facts"]
    extra = f"; coverage review added {st['review_applied']['applied']}" if st.get("review_applied") else ""
    print(f"ACCEPTED ({ff.get('precision_errors')} errors in {ff.get('audit_n')}, coverage {ff.get('coverage_adj')}{extra})")
    print(f"accepted: {ff.get('accepted_dir')}")
    print(f"report: {h.report(person, nnn, final=True)}")
    return "ACCEPTED"


def cmd_audit(a, local):
    h = infer_hub(local, a.person, a.nnn, a.module)
    s = audit_step(h, a.person, a.nnn, holds_cleared_by=a.holds_cleared_by, batch=a.batch, interactive=sys.stdin.isatty())
    return 1 if s in ("REJECTED", "REFUSED", "REJECT") else 0


def cmd_done(a, local):
    h = infer_hub(local, a.person, a.nnn, a.module)
    base = h.audit_base(a.person, a.nnn)
    sub, fn = OUT_FILE[a.role]
    out = os.path.join(base, sub, fn)
    if not os.path.exists(out):
        raise HubError(f"{a.role} is not done: {out} does not exist (the agent writes it)")
    st = _load_state(h, a.person, a.nnn)
    st[a.role] = {"t": time.strftime("%Y-%m-%d %H:%M"), "agent_id": a.agent_id, "by": local.get("owner") or ""}
    _save_state(h, a.person, a.nnn, st)
    if a.agent_id and a.role in ROLES:     # audit_scan (accept_audit) reads agents.json for the leak scan
        ap = os.path.join(base, "agents.json")
        ag = json.load(open(ap)) if os.path.exists(ap) else {}
        ag[a.role] = a.agent_id; json.dump(ag, open(ap, "w"), indent=1)
    print(f"DONE {a.role} for {a.person} {a.nnn}; next: hub/hub audit {a.person} {a.nnn}")
    return 0


# ---- status
def file_state(h, person, nnn, ledger=None):
    led = [e for e in (ledger if ledger is not None else _ledger(h)) if e.get("person") == person and str(e.get("file")) == nnn]
    if led:
        e = led[-1]
        if e.get("verdict") == "ACCEPT":
            return "accepted"
        if e.get("verdict") == "REJECT":
            return f"rejected ({e.get('precision_errors')} errors in {e.get('audit_n')})"
    fp = h.report(person, nnn, final=True)
    if os.path.exists(fp):
        v = json.load(open(fp)).get("verdict")
        if v in ("REFUSED", "REJECT"):
            return "refused" if v == "REFUSED" else "rejected"
        return f"submitted (audit {v})"
    rp = h.report(person, nnn)
    if os.path.exists(rp):
        v = json.load(open(rp)).get("verdict")
        if v == "REFUSED":
            return "refused"
        if v == "REJECT":
            return "rejected (steps 1-12)"
        st = _load_state(h, person, nnn)
        prog = ", ".join(f"{k} {'done' if st.get(k) else 'pending'}" for k in ROLES)
        return f"submitted ({v}; {prog})"
    if os.path.exists(os.path.join(h.inbox_meta, f"{person}_{nnn}.json")) or os.path.isdir(os.path.join(h.inbox, person, nnn)):
        return "submitted (not accepted yet)"
    return "not submitted"


def status_lines(local, person=None, module=None):
    out = []
    for h in ([hub_for(local, module)] if module else hubs(local)):
        if not os.path.isdir(h.assignments_dir):
            continue
        led = _ledger(h)
        for fn in sorted(os.listdir(h.assignments_dir)):
            if not fn.endswith(".json") or (person and fn != f"{person}.json"):
                continue
            p = fn[:-5]
            try:
                files = [f["file_no"] for f in json.load(open(os.path.join(h.assignments_dir, fn))).get("files") or []]
            except (ValueError, KeyError):
                continue
            v, _src = warmup_state(h, p)
            w = v or ("submitted" if os.path.exists(os.path.join(h.inbox_meta, f"{p}_W00.json")) else "not submitted")
            out.append(f"{p}  ({h.alias}: {h.module})  W00 {w}")
            for n in files:
                out.append(f"  {n}  {file_state(h, p, n, led)}")
    if not out:
        out.append(f"no assignments{' for ' + person if person else ''} in the hubs of {local['_path']}")
    return out


def cmd_status(a, local):
    for line in status_lines(local, a.person, a.module):
        print(line)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hub", description="the owner's hub commands (assign, accept, audit, done, status, warmup-record)")
    sp = ap.add_subparsers(dest="cmd", required=True)
    x = sp.add_parser("assign", help="give a teammate a block of files"); x.add_argument("module"); x.add_argument("person")
    x.add_argument("files", type=int); x.add_argument("--view", choices=["full", "names_only", "mix"]); x.add_argument("--batch")
    x.add_argument("--start", type=int, help="first number (default: the next free block of 100 in that hub)"); x.set_defaults(fn=cmd_assign)
    x = sp.add_parser("accept", help="accept <person>_<NNN>.zip"); x.add_argument("zip"); x.add_argument("--module"); x.add_argument("--meta")
    x.add_argument("--accepted-before", type=int, default=0, help="as hub/accept.py: files of this contributor already accepted cleanly")
    x.add_argument("--audit-n", type=int, choices=(40, 80), help="as hub/accept.py: reviewer-set precision sample size")
    x.set_defaults(fn=cmd_accept)
    x = sp.add_parser("audit", help="the next audit step for one file"); x.add_argument("person"); x.add_argument("nnn"); x.add_argument("--module")
    x.add_argument("--holds-cleared-by", help="reviewer who cleared the step 1-12 HOLDs (as hub/accept.py --apply-audit)")
    x.add_argument("--batch", help="ledger batch (default: the person's assignment batch)"); x.set_defaults(fn=cmd_audit)
    x = sp.add_parser("done", help="record a finished audit agent"); x.add_argument("person"); x.add_argument("nnn")
    x.add_argument("role", choices=list(OUT_FILE)); x.add_argument("--agent-id"); x.add_argument("--module"); x.set_defaults(fn=cmd_done)
    x = sp.add_parser("status", help="assigned files and their state"); x.add_argument("person", nargs="?"); x.add_argument("--module")
    x.set_defaults(fn=cmd_status)
    x = sp.add_parser("warmup-record", help="record the W00 result from an existing W00 report"); x.add_argument("person")
    x.add_argument("--module", required=True); x.set_defaults(fn=cmd_warmup_record)
    a = ap.parse_args(argv)
    try:
        if getattr(a, "person", None) is not None:
            H.check_ids(a.person, getattr(a, "nnn", None) or "W00")
        return a.fn(a, load_local())
    except H.HandinError as e:
        print(f"hub: {e}"); return 2
    except HubError as e:
        print(f"hub: {e}"); return 2


if __name__ == "__main__":
    sys.exit(main())
