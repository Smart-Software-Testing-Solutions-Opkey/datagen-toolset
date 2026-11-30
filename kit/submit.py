"""M3 (kit side): `kit submit NNN` writes EXACTLY the skill hand-in layout (prefill-datagen-skill reference/formats.md §1), so the hub runs
`hub accept` unchanged on kit and skill hand-ins (reviewer ruling 26 Nov). Plus the kit's warm-up (`kit next W00`), the skill's stage 0b:
the same labelling a pass-2 reader does, on the warm-up document, scored at the hub only.

datagen/<NNN>/
  assignment.json  plan.json  brief.md  content.md  intent.md  <NNN>_<Title>.<ext>  document.txt
  blind/<stage>/   plan, write, complete, pass2, review, review2 (the negcheck review), sweep (+ pair_review, dup_review, judge_review):
                   the stage prompt as <stage>.md, the exact task text (task.txt), the sandbox inputs the agent read, its outputs, and its
                   final reply (report.md)
  key/             <NNN>__core_hr.json (no link fields) + _sidecar.csv (skill columns) + _negatives.csv + _masked.csv + <NNN>_datacard.json
  stage_log.jsonl  one line per skill stage, from the kit's state (steps, agents, tokens, the guarantees the kit enforced)
datagen/warmup/blind/pass2/pass2_values.csv (+ the warm-up sandbox)        no warmup_result.json: the kit never sees the warm-up key
The skill version of a kit hand-in is "kit-<sha12 of KIT.lock>"; the hub builds hub/skill_versions/kit-<sha12>/ from the same kit commit
(hub/kit_version.py).
28 Nov (public repo): handin() adds the deterministic zip WORK/handin/<person>_<NNN>.zip (to the owner by any channel) and the public
metadata submissions/<person>/<NNN>.json; `kit submit` then pushes ONLY that JSON (kit/handin.py)."""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import shutil
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "generator"))
import kitpaths as KP  # noqa: E402

STAGE_MAP = [("plan", ["plan", "plan_intent"]), ("plan_checks", ["validate"]), ("brief", ["brief"]), ("write", ["write", "write_argus"]),
             ("render", ["render", "check", "writer_check"]), ("completeness", ["complete", "complete_merge"]), ("pass2", ["pass2"]),
             ("reconcile", ["pairs", "pair_review", "reconcile"]), ("review", ["review"]),
             ("emit", ["emit", "dup_review", "dup_apply", "negcheck", "negcheck_review", "negcheck_apply"]), ("sweep", ["sweep", "sweep_apply"]),
             ("datacard", ["judge", "judge_review", "judge_apply", "ledger"])]
# kit step -> (blind folder, stage prompt name in the folder, kit prompt file)
BLIND = {"plan": ("plan", "plan.md", "P_plan.md"), "plan_intent": ("plan", "plan_intent.md", "P_plan_intent.md"), "write": ("write", "write.md", "P_write.md"), "complete": ("complete", "complete.md", "P_complete.md"),
         "pass2": ("pass2", "pass2.md", "P_pass2.md"), "review": ("review", "review.md", "P_review.md"),
         "negcheck_review": ("review2", "review.md", "P_review.md"), "sweep": ("sweep", "sweep.md", "P_sweep.md"),
         "pair_review": ("pair_review", "pair.md", "P_pair.md"), "dup_review": ("dup_review", "review.md", "P_review.md"),
         "judge_review": ("judge_review", "review.md", "P_review.md")}
SKILL_SIDE = ["task", "record_key", "file_id", "row", "field", "value", "label", "value_kind", "scope", "applies_to", "quote", "loc", "surface", "convention"]
CITE_COLS = ["evidence_quote", "location", "unit_id", "char_start", "char_end", "citation_flag", "reading_surface", "basis_start", "basis_end",
             "part_spans", "page", "slide", "sheet", "cell", "email_no"]
KIND = {"literal": "literal", "normalised": "normalised", "option_synonym": "normalised", "negation": "normalised", "superseded": "normalised",
        "exception": "normalised", "code_defined": "reference", "reference": "reference", "implied": "implied", "composed": "composed",
        "group": "literal"}


def version():
    return "kit-" + hashlib.sha256(open(os.path.join(REPO, "KIT.lock"), "rb").read()).hexdigest()[:12]


# ------------------------------------------------------------------------------------------------ warm-up (W00)
WARM = "W00"


def warmup_steps():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import steps as ST, batch_tasks as BT, sandbox as SB

    def prep(n):
        os.makedirs(os.path.join(KP.WORK, "docs"), exist_ok=True)
        shutil.copy(os.path.join(KP.CONFIG, KP.WARMUP_DIR, "document.txt"), os.path.join(KP.WORK, "docs", f"{WARM}_warmup_document.txt"))
        return {"ok": True}

    def task(n):
        text = BT.pass2(n)                                     # the pass-2 reader, unchanged, on the warm-up document
        sb = os.path.join(KP.SANDBOX_BASE, f"{n}_pass2")
        keep = set(json.load(open(os.path.join(KP.CONFIG, KP.WARMUP_DIR, "tasks.json")))["tasks"])
        p = os.path.join(sb, "catalogs", KP.CAT_FILE); cat = json.load(open(p))
        for c in cat["categoriesSchema"]:
            c["Tasks"] = [t for t in c["Tasks"] if str(t["TaskName"]).strip() in keep]
        cat["categoriesSchema"] = [c for c in cat["categoriesSchema"] if c["Tasks"]]
        json.dump(cat, open(p, "w"), indent=1, ensure_ascii=False)   # the warm-up's catalog slice (6 tasks), before the manifest
        return text, sb

    def export(n):
        k = glob.glob(os.path.join(KP.WORK, "pass2", n, f"*__{KP.SUFFIX}.json"))[0]
        out = os.path.join(KP.WORK, "warmup", "pass2_values.csv"); os.makedirs(os.path.dirname(out), exist_ok=True)
        rows = [{"task": t["TaskName"], "record_key": r["record_key"], "file_id": fid, "row": i, "field": f, "value": v}
                for c in json.load(open(k))["categories"] for t in c["tasks"] for r in t["records"]
                for fid, rs in r["files"].items() for i, row in enumerate(rs) for f, v in row.items()]
        with open(out, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "value"]); w.writeheader(); w.writerows(rows)
        return {"ok": bool(rows), "errors": [] if rows else ["the warm-up labelling is empty"], "values": len(rows)}

    return [ST.Step("warmup_prep", "SCRIPT", run=prep),
            ST.Step("warmup", "AGENT", task=task, role="pass2", collect=lambda n: SB.collect(n, "pass2"),
                    schema=lambda n: [] if glob.glob(os.path.join(KP.WORK, "pass2", n, f"*__{KP.SUFFIX}.json")) else ["no pass-2 key written"]),
            ST.Step("warmup_export", "SCRIPT", run=export, on_fail="warmup")]


# ------------------------------------------------------------------------------------------------ content.md from blocks.json
def blocks_to_md(doc, plan):
    title = {s["id"]: s.get("title") or s["id"] for s in plan.get("sections") or []}
    out, cur = [], [None]

    def head(sid):
        if sid and sid != cur[0]:
            cur[0] = sid; out.extend(["", f"# [{sid}] {title.get(sid, sid)}", ""])

    def walk(bs, sid):
        for b in bs or []:
            s = b.get("sid", sid); head(s); k = b.get("t")
            if k in ("para", "quote"):
                out.extend([str(b.get("text") or ""), ""])
            elif k == "heading":
                out.extend([str(b.get("text") or ""), ""])
            elif k == "list":
                out.extend([f"- {it}" for it in b.get("items") or []] + [""])
            elif k == "kv":
                out.extend([f"- {a}: {v}" for a, v in b.get("pairs") or []] + [""])
            elif k == "table":
                if b.get("caption"):
                    out.extend([str(b["caption"]), ""])
                hd = b.get("headers") or []
                if hd:
                    out.append("| " + " | ".join(map(str, hd)) + " |"); out.append("|" + "---|" * len(hd))
                out.extend("| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in b.get("rows") or [])
                out.append("")
            elif k == "email":
                out.extend([" ".join(f"{x.title()}: {b.get(x)}" for x in ("from", "to", "subject", "date") if b.get(x)), ""])
                walk(b.get("blocks"), b.get("sid", s))
    walk(doc.get("blocks"), None)
    for sh in doc.get("sheets") or []:
        head(sh.get("sid")); walk(sh.get("blocks"), sh.get("sid"))
    for sl in doc.get("slides") or []:
        head(sl.get("sid"))
        if sl.get("title"):
            out.extend([sl["title"], ""])
        walk(sl.get("blocks"), sl.get("sid"))
        if sl.get("notes"):
            head(sl.get("notes_sid") or sl.get("sid")); out.extend([sl["notes"], ""])
    for m in doc.get("messages") or []:
        head(m.get("sid")); out.extend([" ".join(f"{x.title()}: {m.get(x)}" for x in ("from", "to", "subject", "date") if m.get(x)), ""])
        walk(m.get("blocks"), m.get("sid"))
    t = doc.get("table")
    if t:
        head(t.get("sid")); hd = t.get("headers") or []
        out.append("| " + " | ".join(map(str, hd)) + " |"); out.append("|" + "---|" * len(hd))
        out.extend("| " + " | ".join("" if c is None else str(c) for c in r) + " |" for r in t.get("rows") or [])
    return "\n".join(out).strip() + "\n"


# ------------------------------------------------------------------------------------------------ helpers
def final_reply(transcript, agent_id=None):
    """The agent's last reply. 29 Nov: the transcript path recorded at collect can vanish (a temp tasks/ folder wiped overnight); the
    same transcript is then found again by agent id under the transcript roots."""
    if (not transcript or not os.path.exists(transcript)) and agent_id:
        transcript = KP.find_transcript(agent_id) or transcript
    last = ""
    for line in open(transcript, errors="replace"):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        m = ev.get("message") or {}
        if m.get("role") == "assistant" or ev.get("type") == "assistant":
            c = m.get("content")
            t = c if isinstance(c, str) else "".join(p.get("text", "") for p in c or [] if isinstance(p, dict) and p.get("type") == "text")
            if t.strip():
                last = t
    return last


def _links():
    """(task, section, field) -> the link's mappingColumnDetails."""
    import lib
    out = {}
    for t in lib.catalog(KP.MODULE).tasks.values():
        for fid, f in t["files"].items():
            for sf, x in f["fields"].items():
                if x.get("mappingColumnDetails"):
                    out[(t["name"], fid, sf)] = x["mappingColumnDetails"]
    return out


def parent_values(record_files, maps):
    """Distinct values of a link's parent column(s) inside one record."""
    return {str(row.get(m["columnName"])) for m in maps for row in record_files.get(m["fileID"]) or [] if row.get(m["columnName"]) not in (None, "")}


def strip_links(task, record_files, lk):
    """Link fields are not written (the hub fills them) - EXCEPT a link whose parent section holds more than one distinct value: the hub
    cannot fill it, so the stated value is kept (reviewer ruling 27 Nov, file 110: Step Rate Values -> Grades.Grade Name)."""
    out = {}
    for fid, rows in record_files.items():
        new = []
        for row in rows:
            keep = {}
            for f, v in row.items():
                maps = lk.get((task, fid, f))
                if maps is None or len(parent_values(record_files, maps)) > 1:
                    keep[f] = v
            new.append(keep)
        out[fid] = new
    return out


def stamped_prompt(rec, pname, kprompt):
    """27 Nov (156/163): a sandbox-less stage (the writer reads ROOT/_generator/prompts) read the prompt of the kit that PREPARED it,
    not the one present at submit (a cut in between changes it). Prefer the stamped kit's registered stage copy
    (hub skill_versions/<kit>/stages/<pname>); else the current prompt (a teammate machine without the hub's versions)."""
    vdir = os.path.expanduser(str(KP.HUB.get("skill_versions_dir") or ""))
    kit = str(rec.get("kit") or "")
    if vdir and kit:
        p = os.path.join(vdir, kit, "stages", pname)
        if os.path.exists(p):
            return p
    return os.path.join(KP.PROMPTS, kprompt)


def _copy_tree(src, dst):
    shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(".venv", "__pycache__", "_MANIFEST.json", "catalogs"))
    # reviewer ruling 27 Nov (G3): the catalog copy is NOT handed in - hub accept reads catalogs from the kit (2.2 MB per blind stage)


# ------------------------------------------------------------------------------------------------ submit
class SubmitRefused(Exception):
    pass


def submit(n, out_root=None, machine=None, warm_machine=None):
    import steps as ST
    M = machine or ST.Machine(ST.default_steps())
    st = M.load(n)
    if st["status"] == "HALT":
        raise SubmitRefused(f"{n} is HALTed: {st['halt']}")
    todo = M.pending(n, st)
    if todo:
        raise SubmitRefused(f"{n} is not finished: next step {todo[0].name}")
    M._guards(n, st)                                           # lock + tamper, as for every command
    W = warm_machine or ST.Machine(warmup_steps())
    if W.pending(WARM, W.load(WARM)) or W.load(WARM)["status"] == "HALT":
        raise SubmitRefused("the warm-up (kit next W00) is not finished")
    root = out_root or os.path.join(KP.WORK, "datagen"); d = os.path.join(root, n)
    if os.path.exists(d):
        raise SubmitRefused(f"{d} exists; move it away first (a hand-in is never overwritten)")
    os.makedirs(os.path.join(d, "key")); os.makedirs(os.path.join(d, "blind"))
    w = lambda *p: os.path.join(KP.WORK, *p)
    spec = KP.spec(n)
    if KP.assignment().get("module"):                         # 28 Nov: hub step 1 checks the hand-in's module against the hub's
        spec = dict(spec, module=KP.assignment()["module"])
    json.dump(spec, open(os.path.join(d, "assignment.json"), "w"), indent=1, ensure_ascii=False)
    plan = json.load(open(w("plans", f"{n}.plan.json")))
    shutil.copy(w("plans", f"{n}.plan.json"), os.path.join(d, "plan.json"))
    shutil.copy(w("plans", f"{n}.brief.md"), os.path.join(d, "brief.md"))
    blocks = json.load(open(w("written", n, "blocks.json")))
    open(os.path.join(d, "content.md"), "w").write(blocks_to_md(blocks, plan))
    ip = w("written", n, "intent.md")
    open(os.path.join(d, "intent.md"), "w").write(open(ip).read() if os.path.exists(ip) else "(argus-base writer: no intent note)\n")
    doc = glob.glob(w("docs", f"{n}_*"))[0]
    shutil.copy(doc, d); shutil.copy(w("checks", n, "extract.txt"), os.path.join(d, "document.txt"))
    # blind folders
    for step, (folder, pname, kprompt) in BLIND.items():
        rec = st["steps"].get(step) or {}
        if rec.get("status") != "done":
            continue
        b = os.path.join(d, "blind", folder); os.makedirs(b, exist_ok=True)
        if rec.get("sandbox") and os.path.isdir(rec["sandbox"]):
            _copy_tree(rec["sandbox"], b)
        seen = os.path.join(rec.get("sandbox") or "", "_generator", "prompts", kprompt)   # the prompt the agent read, when its sandbox had one
        shutil.copy(seen if rec.get("sandbox") and os.path.exists(seen) else stamped_prompt(rec, pname, kprompt), os.path.join(b, pname))
        shutil.copy(rec["task_path"], os.path.join(b, "task.txt"))
        open(os.path.join(b, "report.md"), "w").write(final_reply(rec.get("transcript"), rec.get("agent_id")) + "\n")
    wl = w("written", n, "writer.log")                         # an argus-written file: the writer's call log is its blind write record (27 Nov)
    if str(plan.get("writer") or KP.spec(n).get("writer") or "").startswith("argus") and os.path.exists(wl):
        b = os.path.join(d, "blind", "write"); os.makedirs(b, exist_ok=True); shutil.copy(wl, os.path.join(b, "writer.log"))
    for step in ("complete", "pass2", "review", "sweep"):        # a stage the kit skipped (empty queue) still hands in its folder
        folder, pname, kprompt = BLIND[step]; b = os.path.join(d, "blind", folder)
        if (st["steps"].get(step) or {}).get("status") == "skipped" and not os.path.exists(b):
            os.makedirs(b); shutil.copy(os.path.join(KP.PROMPTS, kprompt), os.path.join(b, pname))
            open(os.path.join(b, "report.md"), "w").write(f"skipped by the kit: {step} had nothing to do (empty queue); no agent was run\n")
    if (st["steps"].get("review") or {}).get("status") == "done":
        shutil.copy(w("reconcile", n, "review_verdicts.json"), os.path.join(d, "blind", "review", "review_verdicts.json"))
        # the queue those verdicts answer (27 Nov): judge_review reuses the NNN_review sandbox and overwrites ITS queue with the J* items
        if os.path.exists(w("reconcile", n, "review_queue.json")):
            shutil.copy(w("reconcile", n, "review_queue.json"), os.path.join(d, "blind", "review", "review_queue.json"))
    if (st["steps"].get("negcheck_review") or {}).get("status") == "done":
        shutil.copy(w("reconcile", n, "negcheck_verdicts.json"), os.path.join(d, "blind", "review2", "review_verdicts.json"))
    # key
    stem = glob.glob(w("ground_truth", f"{n}_*__{KP.SUFFIX}.json"))[0][:-5]
    lk = _links()
    key = json.load(open(stem + ".json"))
    for c in key["categories"]:
        for t in c["tasks"]:
            for r in t["records"]:
                r["files"] = strip_links(t["TaskName"], r["files"], lk)
    key["document"] = os.path.basename(doc)
    json.dump(key, open(os.path.join(d, "key", f"{n}__{KP.SUFFIX}.json"), "w"), indent=1, ensure_ascii=False)
    cells = {(t["TaskName"], r["record_key"], fid, str(i), f) for c in key["categories"] for t in c["tasks"] for r in t["records"]
             for fid, rows in r["files"].items() for i, row in enumerate(rows) for f in row}
    side = []
    for x in csv.DictReader(open(stem + "_sidecar.csv")):
        k = (x["task"], x["record_key"], x["file_id"], str(x.get("row") or 0), x["field"])
        if k not in cells or x.get("key_copy") == "Y":
            continue
        pf = x.get("plan_form") or x.get("surface_form") or ""
        side.append({"task": x["task"], "record_key": x["record_key"], "file_id": x["file_id"], "row": x.get("row") or "0", "field": x["field"],
                     "value": x["value"], "label": x["label"], "value_kind": KIND.get(pf, "literal"), "scope": "group" if pf == "group" else "record",
                     "applies_to": "", "quote": x.get("quote") or "", "loc": x.get("measured_distance") or "", "surface": x.get("surface") or "",
                     "convention": "kit convention verdict" if x["label"] == "convention" else "",
                     **{c: x.get(c) or "" for c in CITE_COLS}})          # the citation + location columns travel with the hand-in
    with open(os.path.join(d, "key", f"{n}__{KP.SUFFIX}_sidecar.csv"), "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=SKILL_SIDE + CITE_COLS); wr.writeheader(); wr.writerows(side)
    with open(os.path.join(d, "key", f"{n}__{KP.SUFFIX}_negatives.csv"), "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["source", "kind", "task", "record", "field", "wrong_value_or_surface", "quote"], extrasaction="ignore")
        wr.writeheader()
        for x in (csv.DictReader(open(stem + "_negatives.csv")) if os.path.exists(stem + "_negatives.csv") else []):
            wr.writerow(dict(x, quote=x.get("wrong_value_or_surface") if x.get("source") == "plan" else ""))
    with open(os.path.join(d, "key", f"{n}__{KP.SUFFIX}_masked.csv"), "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value", "reason", "rule"], extrasaction="ignore")
        wr.writeheader()
        for x in (csv.DictReader(open(stem + "_masked.csv")) if os.path.exists(stem + "_masked.csv") else []):
            wr.writerow(dict(x, reason=x.get("reason") or "masked by the kit (reconcile verdict, sweep, judge or negcheck review)", rule=x.get("rule") or ""))
    # datacard + stage log
    tokens = {k: v.get("tokens") or 0 for k, v in st["steps"].items()}
    labels = [x["label"] for x in side]
    nm = sum(1 for _ in csv.DictReader(open(os.path.join(d, "key", f"{n}__{KP.SUFFIX}_masked.csv"))))
    text = open(os.path.join(d, "document.txt")).read()
    dc = {"file_no": n, "seed": KP.seed(n), "person": KP.assignment().get("person"), "corpus_id": KP.assignment().get("corpus_id"),
          "source_type": spec.get("source_type"), "format": spec.get("format"), "genres": plan.get("file", {}).get("genres") or [spec.get("genre")],
          "writer": spec.get("writer"), "size_chars": len(text), "density": spec.get("density"),
          "client": {"industry": (plan.get("client") or {}).get("industry"), "countries": (plan.get("client") or {}).get("countries")},
          "facts_planned": len(plan.get("facts") or []), "values_final": len(side),
          "confirmed_share": round((labels.count("confirmed") + labels.count("convention")) / max(1, len(side) + nm), 4),
          "masked_share": round(nm / max(1, len(side) + nm), 4), "traps": len(plan.get("negatives") or []),
          "stages_run": [k for k, v in st["steps"].items() if v.get("status") == "done"], "stops": [e for e in st["log"] if e["event"] in ("failed", "agent_refused", "HALT", "cleared")],
          "spend_tokens": sum(tokens.values()), "skill_version": version()}
    json.dump(dc, open(os.path.join(d, "key", f"{n}_datacard.json"), "w"), indent=1, ensure_ascii=False, default=str)
    target = (plan.get("file") or {}).get("chars_target") or 0
    with open(os.path.join(d, "stage_log.jsonl"), "w") as fh:
        for stage, ks in STAGE_MAP:
            recs = {k: st["steps"].get(k) or {} for k in ks}
            ag = [k for k in ks if k in BLIND or k in ("plan", "write")]
            checks = {"kit_steps_done_in_order": all(r.get("status") in ("done", "skipped") for r in recs.values())}
            if any(recs[k].get("status") == "done" for k in ag):
                checks.update(prompt_unchanged=True, task_text_verbatim_sha=True, sandbox_manifest_unchanged=True, leakage_scan_clean=True,
                              report_saved=True)
            if stage == "render":
                checks["size_within_15pct"] = (abs(len(text) - target) <= 0.15 * target) if target else True
            fh.write(json.dumps({"stage": stage, "when": max([r.get("t_done") or r.get("t") or "" for r in recs.values()] or [""]),
                                 "agent": "sub-agent" if ag else "main", "kit_steps": {k: r.get("status", "") for k, r in recs.items()},
                                 "agents": {k: r.get("agent_id") for k, r in recs.items() if r.get("agent_id")},
                                 "prepared": {k: r.get("t") for k, r in recs.items() if r.get("t")},
                                 "kit": {k: r.get("kit") for k, r in recs.items() if r.get("kit")},
                                 "tokens": sum(r.get("tokens") or 0 for r in recs.values()), "result": {k: r.get("result") for k, r in recs.items() if r.get("result")},
                                 "checks": checks, "notes": "checks enforced by the kit's step machine (kit/steps.py), not self-reported"},
                                default=str, ensure_ascii=False) + "\n")
    # warm-up (once per person; copied with every hand-in so each folder is complete)
    wd = os.path.join(root, "warmup")
    if not os.path.exists(wd):
        wst = W.load(WARM)["steps"]["warmup"]
        b = os.path.join(wd, "blind", "pass2"); os.makedirs(b)
        if wst.get("sandbox") and os.path.isdir(wst["sandbox"]):
            _copy_tree(wst["sandbox"], b)
        shutil.copy(os.path.join(KP.WORK, "warmup", "pass2_values.csv"), os.path.join(b, "pass2_values.csv"))
        shutil.copy(os.path.join(KP.PROMPTS, "P_pass2.md"), os.path.join(b, "pass2.md"))
        shutil.copy(wst["task_path"], os.path.join(b, "task.txt"))
        open(os.path.join(b, "report.md"), "w").write(final_reply(wst.get("transcript"), wst.get("agent_id")) + "\n")
    M.log(st, "submitted", to=d, version=version()); M.save(n, st)
    return d


# ------------------------------------------------------------------------------------------------ hand-in transport (user-approved, 28 Nov)
# The repo is public: the hand-in goes to the owner as work/handin/<person>_<NNN>.zip by any channel, and only
# submissions/<person>/<NNN>.json (hashes and counts, kit/handin.py) is pushed, to datagen/<person>, by kit/handin.publish.
def _H():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import handin as H
    return H


def _counts(st):
    vals = [v.get("status") for v in st["steps"].values()]
    return sum(v.get("tokens") or 0 for v in st["steps"].values()), vals.count("done"), vals.count("skipped")


def warmup_status(W, repo=None):
    import steps as ST
    if ST.warmup_submitted(repo):
        return "submitted for the hub's score"
    ws = W.load(WARM)
    done = not W.pending(WARM, ws) and ws["status"] != "HALT"
    return ("finished; " if done else "not finished; ") + ("not submitted" if ST.warmup_gate_on() else "warm-up gate off")


def handin(n, machine=None, warm_machine=None, repo=None):
    """`kit submit NNN|W00`: the hand-in folder (NNN, as before), then its deterministic zip and its public metadata.
    Returns (zip path, metadata path, metadata). Nothing is ever overwritten."""
    import steps as ST
    H = _H()
    repo = repo or REPO
    a = KP.assignment(); person = a.get("person")
    try:
        H.check_ids(person, n)
    except H.HandinError as e:
        raise SubmitRefused(str(e))
    zdir = os.path.join(KP.WORK, "handin"); mp = os.path.join(repo, H.meta_rel(person, n))
    for p in (os.path.join(zdir, H.zip_name(person, n)), mp):
        if os.path.exists(p):
            raise SubmitRefused(f"{p} exists; a hand-in is never overwritten (after a failed push run only: kit/kit submit {n} --push-only)")
    W = warm_machine or ST.Machine(warmup_steps())
    common = dict(batch=a.get("batch"), assignment_id=a.get("corpus_id"), module=KP.MODULE, kit_version=version(),
                  assignment_sha256=H.sha_file(os.path.join(KP.WORK, "assignment.json")))
    if n == WARM:
        ws = W.load(WARM)
        if ws["status"] == "HALT" or W.pending(WARM, ws):
            raise SubmitRefused("the warm-up (kit next W00) is not finished")
        W._guards(WARM, ws)
        csvp = os.path.join(KP.WORK, "warmup", "pass2_values.csv")
        if not os.path.exists(csvp):
            raise SubmitRefused(f"no warm-up labels at {csvp}")
        tok, done, skip = _counts(ws)
        entries = [("blind/pass2/pass2_values.csv", csvp)]
        res = _package(H, person, n, "warmup/", entries, zdir, mp, catalog_view="full", spend_tokens=tok, steps_passed=done,
                       steps_skipped=skip, warmup="submitted for the hub's score", **common)
        W.log(ws, "submitted", zip=res[0], version=version()); W.save(WARM, ws)
        return res
    M = machine or ST.Machine(ST.default_steps())
    d = os.path.join(KP.WORK, "datagen", n)
    st = M.load(n)
    if not (os.path.isdir(d) and st["log"] and st["log"][-1].get("event") == "submitted"):
        d = submit(n, machine=M, warm_machine=W)         # the folder exactly as before (refuses if it exists)
        st = M.load(n)
    # else: the folder was written by this kit's last submit and never packaged (an interrupted submit): package it now
    tok, done, skip = _counts(st)
    entries = [(r, os.path.join(d, r)) for r in H.listing(d)]
    return _package(H, person, n, f"{n}/", entries, zdir, mp, catalog_view=KP.view(n), spend_tokens=tok, steps_passed=done,
                    steps_skipped=skip, warmup=warmup_status(W, repo), **common)


def _package(H, person, n, root, entries, zdir, mp, **fields):
    src = dict(entries)
    try:
        return H.package(person=person, nnn=n, root=root, entries=entries, read=lambda r: open(src[r], "rb").read(), zip_dir=zdir,
                         meta_path=mp, **fields)
    except H.HandinError as e:
        raise SubmitRefused(str(e))
