"""kit: the contributor command line. M1 provides `doctor`, `verify` and (maintainer only) `lock`; M2 adds next/run/done/status.

KIT.lock pins the sha256 of every file that is method or behaviour: generator code and prompts, catalogs, config, CONVENTIONS.md,
kit code, hub code, requirements and endpoints.toml. `kit verify` recomputes them and refuses on any mismatch."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "generator"))
try:
    import kitpaths as KP  # noqa: E402
    KP_ERROR = None
except RuntimeError as _e:          # 28 Nov: the module comes from work/assignment.json; with no source, or a disagreement, only lock / verify
    KP, KP_ERROR = None, str(_e)    # run (they need no module); every other command stops with this one line (main)

LOCK = os.path.join(REPO, "KIT.lock")
LOCKED_DIRS = ("generator", "generator/prompts", "catalogs", "config", "kit", "hub", "hub/rag", "conventions")
LOCKED_FILES = ("requirements.txt", "endpoints.toml", "README.md", ".env.example", ".gitignore", ".claude/settings.json", ".claude/skills/prefill-datagen/SKILL.md",
                "hub.local.toml.example")
SKIP = (".pyc",)


def locked_paths():
    out = []
    for d in LOCKED_DIRS:
        p = os.path.join(REPO, d)
        if os.path.isdir(p):
            out += [os.path.join(d, f) for f in sorted(os.listdir(p)) if os.path.isfile(os.path.join(p, f)) and not f.endswith(SKIP) and not f.startswith(".")]
    out += [f for f in LOCKED_FILES if os.path.exists(os.path.join(REPO, f))]
    return sorted(set(out))


def sha(path):
    return hashlib.sha256(open(os.path.join(REPO, path), "rb").read()).hexdigest()


def cmd_lock(a):
    files = {p: sha(p) for p in locked_paths()}
    d = {"kit": "prefill-datagen-kit", "draft": bool(a.draft), "note": "the kit version is the git commit that contains this file",
         "files": files}
    json.dump(d, open(LOCK, "w"), indent=1, sort_keys=True)
    print(f"KIT.lock written: {len(files)} files{' (DRAFT)' if a.draft else ''}")


def verify(quiet=False):
    if not os.path.exists(LOCK):
        return ["KIT.lock missing"]
    d = json.load(open(LOCK)); errs = []
    now = set(locked_paths())
    for p, h in d["files"].items():
        if p not in now:
            errs.append(f"missing: {p}")
        elif sha(p) != h:
            errs.append(f"changed: {p}")
    for p in sorted(now - set(d["files"])):
        errs.append(f"not in KIT.lock: {p}")
    if not quiet:
        print("kit verify: OK" if not errs else "kit verify: REFUSED\n  " + "\n  ".join(errs))
    return errs


def cmd_verify(a):
    sys.exit(1 if verify() else 0)


SOFFICE_APP = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
REQUIRED_PINS = ("openpyxl", "pdfplumber")       # 28 Nov: xlsx reading and the PDF/docx page render; doctor FAILs without them


def soffice_check():
    """(good, message) for LibreOffice, REQUIRED for the docx page render (generator/locate.py). Same search order as locate.soffice():
    $KIT_SOFFICE, the macOS app, `soffice` on PATH. Prints the version when present."""
    cands = (os.environ.get("KIT_SOFFICE"), SOFFICE_APP, shutil.which("soffice"))
    b = next((c for c in cands if c and os.path.exists(c)), None)
    if not b:
        return False, ("LibreOffice is REQUIRED (docx page rendering) and `soffice` was found neither on PATH nor at " + SOFFICE_APP +
                       ": install it with `brew install --cask libreoffice` or from https://www.libreoffice.org/download/")
    try:
        out = subprocess.run([b, "--version"], capture_output=True, text=True, timeout=120).stdout.strip()
    except Exception as e:
        return False, f"LibreOffice at {b} does not run (`soffice --version`: {e})"
    if not out:
        return False, f"LibreOffice at {b} printed no version (`soffice --version`)"
    v = out.splitlines()[0].strip()
    return True, f"{v if v.lower().startswith('libreoffice') else 'LibreOffice ' + v} ({b})"   # `soffice --version` already names it


def pin_checks(want, version_fn):
    """[(good, message)] for every pin in requirements.txt (installed vs pin), plus a FAIL for a REQUIRED_PINS package that is not pinned."""
    out = [(False, f"{pkg} is not pinned in requirements.txt (required)") for pkg in REQUIRED_PINS if pkg not in want]
    for pkg, v in want.items():
        try:
            got = version_fn(pkg)
        except Exception:
            got = None
        out.append((got == v, f"{pkg}=={v} (installed: {got or 'MISSING'})"))
    return out


def cmd_doctor(a):
    ok = True
    def line(good, msg):
        nonlocal ok
        ok &= bool(good); print(("ok   " if good else "FAIL ") + msg)
    line(sys.version_info[:2] == (3, 12), f"python {platform.python_version()} (need 3.12)")
    want = {l.split("==")[0].lower(): l.split("==")[1].strip() for l in open(os.path.join(REPO, "requirements.txt")) if "==" in l}
    try:
        from importlib.metadata import version
        for good, msg in pin_checks(want, version):
            line(good, msg)
    except Exception as e:  # pragma: no cover
        line(False, f"package check: {e}")
    line(shutil.which("git") is not None, "git on PATH")
    line(*soffice_check())
    import endpoint as EPT
    envp = os.path.join(REPO, ".env"); de = EPT.dotenv(envp)
    have = {k: bool(os.environ.get(k) or de.get(k)) for k in EPT.ENV_NAMES}
    if not os.path.exists(envp) and not all(os.environ.get(k) for k in ("PREFILL_27B_URL", "PREFILL_27B_KEY")):
        line(False, f"no .env at the kit root ({envp}): copy .env.example to .env and fill PREFILL_27B_URL, PREFILL_27B_KEY and "
                    "PREFILL_27B_MODEL with the values your lead gives you (never commit .env; values are never printed)")
    else:
        for k in EPT.ENV_NAMES:
            line(have[k] or k == "PREFILL_27B_MODEL", f"{k} is set ({'environment' if os.environ.get(k) else '.env' if de.get(k) else 'missing'}; value never shown)")
    line(".env" in open(os.path.join(REPO, ".gitignore")).read().split(), ".env is git-ignored")
    print(f"info 27B in-flight cap for you: {EPT.cap()} (per person, within the configured total)")
    for k, v in KP.resolved().items():
        if k == "HUB keys":
            print(f"info {k}: {v}")
        elif isinstance(v, list):
            line(any(os.path.isdir(x) for x in v), f"{k}: {v}")
        else:
            line(os.path.isdir(v) or k in ("WORK", "SANDBOX_BASE", "SLOTS_DIR"), f"{k}: {v}")
    line(not verify(quiet=True), "kit verify (KIT.lock matches)")
    import glob as _g
    found = [(r, len(_g.glob(os.path.join(r, "**", "*.output"), recursive=True) + _g.glob(os.path.join(r, "**", "agent-*.jsonl"), recursive=True)))
             for r in KP.TRANSCRIPT_ROOTS if os.path.isdir(r)]
    for r, k in found:
        print(f"info transcript root discovered: {r} ({k} sub-agent transcripts)")
    line(bool(found), "a Claude Code transcript root exists (the kit verifies every agent from its transcript; the first collection "
                      "HALTs loudly if the layout is not the one it knows)")
    print("doctor: OK" if ok else "doctor: problems above")
    sys.exit(0 if ok else 1)


def _machine(nnn=None):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import steps as ST, submit as SU
    KP.ensure_work()
    return ST, ST.Machine(SU.warmup_steps() if nnn == SU.WARM else ST.default_steps())


def cmd_submit(a):
    """28 Nov (public repo): the hand-in folder, its zip (work/handin/<person>_<NNN>.zip, to the owner by any channel) and its metadata
    (submissions/<person>/<NNN>.json); then ONLY that JSON is committed and pushed to datagen/<person> (kit/handin.py). No network,
    no access, no remote: the retry commands are printed and the exit is 0 (the zip and the metadata stay valid)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import steps as ST, submit as SU, handin as H
    KP.ensure_work()
    try:
        person = KP.assignment().get("person")
        if a.push_only:
            H.check_ids(person, a.nnn)
            mp = os.path.join(REPO, H.meta_rel(person, a.nnn))
            if not os.path.exists(mp):
                raise SU.SubmitRefused(f"no metadata at {mp}: run kit/kit submit {a.nnn} first")
            zp = os.path.join(KP.WORK, "handin", H.zip_name(person, a.nnn))
        else:
            zp, mp, meta = SU.handin(a.nnn)
            print(f"SUBMITTED  {a.nnn}  (skill version {SU.version()})")
            print(f"  zip       {zp}  (sha256 {meta['zip_sha256']})")
            print(f"  metadata  {mp}  ({len(meta['files'])} files; hashes only)")
    except (SU.SubmitRefused, ST.Refused, H.HandinError, RuntimeError) as e:
        print(f"REFUSED  {e}"); sys.exit(2)
    ok, msg = H.publish(REPO, person, a.nnn, KP.WORK)
    if ok:
        print(f"PUSHED  {H.meta_rel(person, a.nnn)} -> {H.branch(person)} ({msg}). Send the zip to the owner: {zp}")
    else:
        print(f"NOT PUSHED  {msg}")
        print("  retry (in your own terminal, once the network / access is fixed):")
        for c in H.retry_commands(REPO, KP.WORK, person, a.nnn):
            print("    " + c)
        print(f"zip is valid; send it to the owner: {zp}")
    sys.exit(0)


def _show(r):
    k = r.get("kind")
    if k == "AGENT":
        print("AGENT")
        for x in r["agents"]:
            print(f"  label {x['label']}: launch ONE sub-agent whose prompt is the full text of {x['task_file']} (verbatim, nothing added)")
            print(f"    then: kit/kit done <NNN> {x['step']} --agent-id <id> --tokens <total_tokens from the agent's result>")
        if len(r["agents"]) > 1:
            print("  (these may run in parallel)")
    elif k == "SCRIPT":
        print(f"SCRIPT  {r['command']}")
    else:
        print(f"{k}  " + json.dumps({x: y for x, y in r.items() if x != "kind"}, ensure_ascii=False, default=str)[:1500])


def cmd_step(a):
    ST, M = _machine(a.nnn)
    try:
        if a.cmd == "next":
            r = M.next(a.nnn)
        elif a.cmd == "run":
            r = M.run(a.nnn, a.step)
        elif a.cmd == "done":
            r = M.done(a.nnn, a.step, a.agent_id, a.tokens, a.stopped or "")
        elif a.cmd == "halt":
            r = M.halt(a.nnn, a.reason)
        elif a.cmd == "clear":
            M.clear(a.nnn, a.by, a.reopen or "", a.authorised_by, getattr(a, "fix", None) or ""); r = {"kind": "CLEARED"}
        elif a.cmd == "raise-budget":
            M.raise_budget(a.nnn, a.by, a.authorised_by); r = {"kind": "BUDGET_RAISED"}
        else:
            st = M.load(a.nnn)
            r = {"kind": "STATUS", "status": st["status"], "halt": st["halt"], "wait": st.get("wait"),
                 "steps": {k: v.get("status") for k, v in st["steps"].items()}}
    except ST.Refused as e:
        print(f"REFUSED  {e}"); sys.exit(2)
    _show(r)
    sys.exit(0 if r.get("kind") not in ("HALT", "FAILED") else 3)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kit")
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("doctor").set_defaults(fn=cmd_doctor)
    sp.add_parser("verify").set_defaults(fn=cmd_verify)
    l = sp.add_parser("lock", help="maintainer only: write KIT.lock"); l.add_argument("--draft", action="store_true"); l.set_defaults(fn=cmd_lock)
    for c, h in (("next", "print the ONE next step"), ("status", "this file's state")):
        x = sp.add_parser(c, help=h); x.add_argument("nnn"); x.set_defaults(fn=cmd_step)
    x = sp.add_parser("run", help="run the SCRIPT step `next` printed"); x.add_argument("nnn"); x.add_argument("step"); x.set_defaults(fn=cmd_step)
    x = sp.add_parser("done", help="collect an AGENT step"); x.add_argument("nnn"); x.add_argument("step")
    x.add_argument("--agent-id", required=True); x.add_argument("--tokens", type=int, required=True)
    x.add_argument("--stopped", help="the agent stopped (classifier / refusal / partial): its reason; HALTs the file"); x.set_defaults(fn=cmd_step)
    x = sp.add_parser("halt", help="stop this file (classifier stop or anything the hub must see)"); x.add_argument("nnn"); x.add_argument("--reason", required=True); x.set_defaults(fn=cmd_step)
    x = sp.add_parser("clear", help="HUB ONLY: clear a HALT (run only the exact command the hub sends)"); x.add_argument("nnn"); x.add_argument("--by", required=True); x.add_argument("--reopen"); x.add_argument("--fix", help="with --reopen plan/plan_intent: the hub's FIX order for the existing plan (29 Nov)")
    x.add_argument("--authorised-by", default="hub", help="logged in the file's state (reviewer ruling 27 Nov)"); x.set_defaults(fn=cmd_step)
    x = sp.add_parser("raise-budget", help="HUB ONLY: lift a spend stop (run only the exact command the hub sends)"); x.add_argument("nnn"); x.add_argument("--by", required=True)
    x.add_argument("--authorised-by", default="hub", help="logged in the file's state (reviewer ruling 27 Nov)"); x.set_defaults(fn=cmd_step)
    x = sp.add_parser("submit", help="hand in a finished file (NNN) or the warm-up (W00): folder, zip, metadata; pushes ONLY the metadata")
    x.add_argument("nnn"); x.add_argument("--push-only", action="store_true", help="retry only the metadata push of an earlier submit")
    x.set_defaults(fn=cmd_submit)
    a = ap.parse_args(argv)
    if KP is None and a.cmd not in ("lock", "verify"):
        print(f"REFUSED  {KP_ERROR}"); sys.exit(2)
    a.fn(a)


if __name__ == "__main__":
    main()
