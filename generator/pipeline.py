"""Per-file step runner (one file at a time). Steps:
  brief NNN                -> plans/NNN.brief.md (+ per-section briefs for an argus-base writer)
  argus_write NNN ENVFILE  -> written/NNN/blocks.json via argus-base, one call per section, through the gate (slot_056..063)
  render NNN               -> docs/NNN_<stem>.<ext>, checks/NNN/extract.txt
  check NNN                -> checks/NNN/plan_check.json, plans/NNN.plan_checked.json, checks/NNN/overlap.json
  reconcile NNN            -> reconcile/NNN/diff.json, review_queue.json (blind), review_private.json
  emit NNN                 -> ground_truth/NNN_<stem>__core_hr.{json,_sidecar.csv,_masked.csv,_negatives.csv}, ledger entry
"""
from __future__ import annotations
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import csv
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK
sys.path.insert(0, HERE)
import brief as BR  # noqa: E402
import forms as F  # noqa: E402
import lib  # noqa: E402
import overlap as O  # noqa: E402
import planner as PL  # noqa: E402
import plancheck as PC  # noqa: E402
import reconcile as RC  # noqa: E402
import writers_v2 as W  # noqa: E402

EVAL_TEXTS = _KP.HUB.get("eval_texts", "")   # hub-only (8-gram content overlap)


def _eval_keys():
    """Hub-only (28 Nov: no protected-document names in the kit): the name keys that select the protected evaluation texts live in
    the hub, `[hub] eval_overlap_keys` or overlap_keys.json beside the eval_texts folder (a JSON list of substrings). None -> ()."""
    p = _KP.HUB.get("eval_overlap_keys") or (os.path.join(os.path.dirname(os.path.normpath(os.path.expanduser(EVAL_TEXTS))), "overlap_keys.json")
                                             if EVAL_TEXTS else "")
    try:
        return tuple(json.load(open(os.path.expanduser(p))))
    except (OSError, ValueError, TypeError):
        return ()


def P(*a):
    return os.path.join(ROOT, *a)


def load_intent(nnn):
    return json.load(open(P("plans", f"{nnn}.intent_checked.json")))


def load_plan(nnn, checked=False):
    return json.load(open(P("plans", f"{nnn}.plan_checked.json" if checked else f"{nnn}.plan.json")))


def stem_of(plan):
    t = re.sub(r"[^A-Za-z0-9]+", "_", plan["file"].get("title") or "file").strip("_")[:60]
    return f"{plan['file_no']}_{t}"


def s2f(task, section):
    return PL.cat().sec[(task, section)]


# ------------------------------------------------------------------------------------------------ brief
def plan_made_with_floors(nnn) -> bool:
    """27 Nov (user rule: a new cut applies only to agents launched after it): the variation-layer floors and lexicon checks apply to a plan
    only when its planner step was PREPARED with kind_floors on (stamped at prepare). Plans made before that are validated as before."""
    sp_ = os.path.join(_KP.WORK, "state", f"{nnn}.json")
    if not os.path.exists(sp_):
        return False
    steps = json.load(open(sp_)).get("steps") or {}
    rec = steps.get("plan_intent") or steps.get("plan") or {}
    if "floors" in rec:
        return bool(rec["floors"])
    fj = os.path.join(rec.get("sandbox") or "", "inputs", "floors.json")      # prepared before the stamp existed: what its sandbox said
    return bool(json.load(open(fj)).get("kind_floors")) if rec.get("sandbox") and os.path.exists(fj) else False


def validate_any(nnn, plan):
    """The plan validator for the file's catalog view: batch-1 planner.validate (full) or the intent check + field screen (names_only, mix)."""
    view = _KP.view(nnn)
    if view == "full":
        return PL.validate(plan), None
    import intent as I
    sp = _KP.spec(nnn)
    return I.validate(plan, view, _KP.mix_tasks(nnn), sp.get("size"), sp.get("density"), floors=plan_made_with_floors(nnn))


def step_brief(nnn):
    plan = load_plan(nnn)
    errs, _ = validate_any(nnn, plan)
    if errs:
        raise SystemExit(f"plan invalid ({len(errs)}): {errs[:5]}")
    open(P("plans", f"{nnn}.brief.md"), "w").write(BR.file_brief(plan))
    return P("plans", f"{nnn}.brief.md")


# ------------------------------------------------------------------------------------------------ argus-base writer
def _json_in(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON")
    return json.loads(m.group(0))


def step_argus_write(nnn, envfile):
    import argus_client as A
    plan = load_plan(nnn)
    env = A.load_env(envfile)
    tpl = open(os.path.join(HERE, "prompts", "P_write_section_argus.md")).read()
    sys_t = tpl.split("SYSTEM:\n", 1)[1].split("\nUSER:\n", 1)[0].strip()
    usr_t = tpl.split("\nUSER:\n", 1)[1].strip()
    c, f = plan["client"], plan["file"]
    header = (f"File: {f.get('title')} - a {', '.join(f.get('genres') or [])} ({f['source_type']}, {f['format']}) for {c['name']} "
              f"({c.get('industry')}; {', '.join(c.get('countries') or [])}). People: {', '.join(c.get('people') or [])}. "
              f"Dates {'day first' if f.get('dayfirst') else 'month first or in words'}. English only, realistic, no Oracle screen names.")
    secs = []
    log = []
    for s in plan["sections"]:
        sb = BR.section_brief(plan, s["id"])
        msgs = [{"role": "system", "content": sys_t.replace("{sid}", s["id"])},
                {"role": "user", "content": usr_t.replace("{file_header}", header).replace("{section_brief}", sb)}]
        out = None
        attempts = 0
        for attempt in range(3):                              # reviewer ruling 27 Nov: up to 3 tries; the reminder only on retry turns
            attempts = attempt + 1
            text = A.chat(msgs, env, stage="write", file_no=nnn, max_tokens=6000)
            try:
                out = _json_in(text)
                break
            except (ValueError, json.JSONDecodeError):
                msgs = msgs + [{"role": "assistant", "content": text[:4000]},
                               {"role": "user", "content": "Return ONLY the JSON object {\"blocks\": [...]}, nothing else: JSON only, no prose, no code fence."}]
        if out is None:
            raise SystemExit(f"section {s['id']}: no JSON after {attempts} tries")
        bl = out.get("blocks") or []
        for b in bl:
            b.setdefault("sid", s["id"])
        secs.append((s, bl))
        log.append({"sid": s["id"], "blocks": len(bl), "attempts": attempts})
    fmt = f["format"]
    doc = {"format": fmt, "title": f.get("title", ""), "meta": {"client": c["name"], "author": (c.get("people") or [""])[0],
                                                               "version": f.get("version", "1.0"), "date": f.get("date", "")}}
    if fmt in ("docx", "pdf", "txt"):
        doc["blocks"] = [b for _, bl in secs for b in bl]
    elif fmt == "xlsx":
        doc["sheets"] = [{"name": (s.get("title") or s["id"])[:31], "sid": s["id"], "blocks": bl, "freeze": True} for s, bl in secs]
    elif fmt == "pptx":
        doc["slides"] = [{"title": s.get("title") or s["id"], "sid": s["id"], "blocks": [b for b in bl if b.get("t") != "heading"]}
                         for s, bl in secs]
    elif fmt == "eml":
        people = [s.get("persona", "") for s, _ in secs]
        doc["messages"] = [{"from": s.get("persona", ""), "to": s.get("to") or people[(k + 1) % len(people)] or c["name"],
                            "date": s.get("date") or f.get("date", ""), "subject": ("RE: " if k else "") + (secs[0][0].get("title") or ""),
                            "sid": s["id"], "blocks": bl} for k, (s, bl) in enumerate(secs)]
    os.makedirs(P("written", nnn), exist_ok=True)
    json.dump(doc, open(P("written", nnn, "blocks.json"), "w"), indent=1, ensure_ascii=False)
    open(P("written", nnn, "writer.log"), "w").write(json.dumps({"writer": "argus-base", "sections": log}) + "\n")
    return doc


# ------------------------------------------------------------------------------------------------ render + checks
def step_render(nnn):
    plan = load_plan(nnn)
    doc = json.load(open(P("written", nnn, "blocks.json")))
    doc.setdefault("format", plan["file"]["format"])
    doc.setdefault("title", plan["file"].get("title", ""))
    doc.setdefault("meta", {"client": plan["client"]["name"], "version": plan["file"].get("version", "1.0"), "date": plan["file"].get("date", "")})
    for old in glob.glob(P("docs", f"{nnn}_*")):
        os.remove(old)
    path = P("docs", f"{stem_of(plan)}.{doc['format']}")
    W.render(doc, path, seed=plan["seed"])
    os.makedirs(P("checks", nnn), exist_ok=True)
    open(P("checks", nnn, "extract.txt"), "w").write(W.extract(path))
    return path


def step_check(nnn):
    plan = load_plan(nnn)
    doc = json.load(open(P("written", nnn, "blocks.json")))
    text = open(P("checks", nnn, "extract.txt")).read()
    res = PC.check(plan, doc, text, dayfirst=plan["file"].get("dayfirst", True))
    json.dump(res, open(P("checks", nnn, "plan_check.json"), "w"), indent=1)
    pc = PC.apply(plan, res)
    # names_only / mix: the checked INTENT plan; the reconcile's plan side is built later from reading A (abreconcile.synth_plan)
    out = f"{nnn}.plan_checked.json" if _KP.view(nnn) == "full" else f"{nnn}.intent_checked.json"
    json.dump(pc, open(P("plans", out), "w"), indent=1, ensure_ascii=False)
    # overlap: content vs evaluation documents (+ earlier new files), layout vs the held-out template marks
    keys = _eval_keys()
    others = {os.path.basename(p)[:-4]: open(p, errors="replace").read() for p in glob.glob(os.path.join(EVAL_TEXTS, "*.txt"))
              if any(k in p for k in keys)}
    for p in glob.glob(P("checks", "*", "extract.txt")):
        k = p.split(os.sep)[-2]
        if k != nnn:
            others["new_" + k] = open(p).read()
    pt = _KP.HUB.get("prior_texts")                           # hub-only: earlier batches' accepted texts (batch 1 = b1_NNN.txt), 27 Nov
    for p in glob.glob(os.path.join(os.path.expanduser(pt), "*.txt")) if pt else []:
        others["prior_" + os.path.basename(p)[:-4]] = open(p, errors="replace").read()
    cont = O.content(text, others)
    bank = O.load_bank(os.path.join(_KP.CONFIG, O.BANK))          # 27 Nov: the hashed accepted-text bank shipped with the snapshot
    for k, v in O.content_vs_bank(text, {k: b for k, b in bank.items() if k != f"new_{nnn}"}).items():
        cont["bank_" + ("heldout_" if k.startswith("H") else "accepted_") + k] = v
    path = glob.glob(P("docs", f"{nnn}_*"))[0]
    hits = O.template_hits(O.signature(path), O.reference_skeletons(ROOT)) if not path.endswith(".eml") else []
    ov = {"content_max": max(cont.values()) if cont else 0.0, "content_top": sorted(cont.items(), key=lambda x: -x[1])[:5],
          "layout_hits": hits, "layout": O.layout_verdict(hits), "content_pass": (max(cont.values()) if cont else 0.0) < 0.01}
    json.dump(ov, open(P("checks", nnn, "overlap.json"), "w"), indent=1)
    return res["summary"], ov


# ------------------------------------------------------------------------------------------------ reconcile + emit
def _pass2_key(nnn):
    keys = [p for p in glob.glob(P("pass2", nnn, f"*__{_KP.SUFFIX}.json"))]
    if len(keys) != 1:
        raise SystemExit(f"expected one pass-2 key, found {keys}")
    return keys[0], json.load(open(keys[0]))


def step_pairs(nnn):
    """Item 5: records unmatched on both sides -> blind pair review (reconcile/NNN/pair_queue.json; private map kept apart)."""
    pc = load_plan(nnn, checked=True)
    _, key = _pass2_key(nnn)
    pq = RC.pair_queue(pc, key, s2f)
    os.makedirs(P("reconcile", nnn), exist_ok=True)
    json.dump([{k: v for k, v in x.items() if not k.startswith("_")} for x in pq], open(P("reconcile", nnn, "pair_queue.json"), "w"), indent=1)
    json.dump(pq, open(P("reconcile", nnn, "pair_private.json"), "w"), indent=1)
    return len(pq)


def step_reconcile(nnn):
    pc = load_plan(nnn, checked=True)
    kp, key = _pass2_key(nnn)
    forced = {}
    pp = P("reconcile", nnn, "pair_private.json")
    if os.path.exists(pp) and json.load(open(pp)):
        pv = P("reconcile", nnn, "pair_verdicts.json")
        if not os.path.exists(pv):
            raise SystemExit("pair review pending: reconcile/NNN/pair_verdicts.json missing")
        forced = RC.forced_pairs(json.load(open(pp)), json.load(open(pv)))
    rec = RC.reconcile(pc, key, s2f, forced=forced)
    view = _KP.view(nnn); witness = {}
    if view == "mix":                                         # the plan's catalog facts as a third witness (abreconcile.third_witness)
        import abreconcile as AB
        witness = AB.third_witness(rec, pc, load_intent(nnn), _KP.mix_tasks(nnn), s2f)
        json.dump(pc, open(P("plans", f"{nnn}.plan_checked.json"), "w"), indent=1, ensure_ascii=False)
    os.makedirs(P("reconcile", nnn), exist_ok=True)
    json.dump(rec, open(P("reconcile", nnn, "diff.json"), "w"), indent=1, ensure_ascii=False, default=list)
    auto = RC.convention_verdicts(rec, open(P("checks", nnn, "extract.txt")).read())
    import lexicon as _LX                                   # 27 Nov: canonical vs its reviewed option alias -> the canonical value
    for k, v in RC.alias_verdicts(rec, _LX.load((os.path.join(_KP.CONFIG, _KP.LEXICON_FILE) if _KP.LEXICON_FILE else ""))).items():
        auto.setdefault(k, v)
    json.dump(auto, open(P("reconcile", nnn, "convention_verdicts.json"), "w"), indent=1)
    q, priv = RC.export_queue(rec, pc, pc["seed"], skip=set(auto))
    side = {}
    sc = kp[:-5] + "_sidecar.csv"
    if os.path.exists(sc):                                   # pass 2's own quotes only (never the plan's surface or basis)
        names = {tid: t["name"].strip() for tid, t in PL.cat().c.tasks.items()}
        for x in csv.DictReader(open(sc)):
            if x.get("row_type") not in (None, "", "value"):
                continue
            side[(names.get(x.get("task_id"), x.get("task_id")), x.get("record_key"), x.get("section") or x.get("file_id"),
                  x.get("field") or x.get("system_field"))] = x.get("evidence_quote") or x.get("quote")
    # blindness: a quote would reveal the candidate's origin (only pass 2 has quotes) - the reviewer finds the evidence in the file
    for it in q:
        it.pop("quotes", None)
    notes = 0
    if view != "full":                                        # reviewer addition 2: B is the catalog authority where A followed the plan
        import abreconcile as AB
        notes = AB.conflict_notes(rec, pc, q, priv)
    json.dump(q, open(P("reconcile", nnn, "review_queue.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(priv, open(P("reconcile", nnn, "review_private.json"), "w"), indent=1)
    extra = {"plan_following_notes": notes, **witness} if view != "full" else {}
    return rec["counts"], {"to_blind_review": len(q), "convention_resolved": len(auto), "forced_pairs": len(forced), **extra}


def step_emit(nnn, writer):
    pc = load_plan(nnn, checked=True)
    rec = json.load(open(P("reconcile", nnn, "diff.json")))
    priv = json.load(open(P("reconcile", nnn, "review_private.json")))
    vp = P("reconcile", nnn, "review_verdicts.json")
    blind = json.load(open(vp)) if os.path.exists(vp) else {}
    rec.setdefault("queue", [it for it in rec["items"] if it["cls"] != "confirmed"])
    ap = P("reconcile", nnn, "convention_verdicts.json")
    verdicts = RC.import_verdicts(blind, priv)
    verdicts.update(json.load(open(ap)) if os.path.exists(ap) else {})
    fin = RC.apply_verdicts(rec, verdicts)
    path = glob.glob(P("docs", f"{nnn}_*"))[0]
    stem = P("ground_truth", os.path.splitext(os.path.basename(path))[0] + f"__{_KP.SUFFIX}")
    RC.emit(fin, pc, lib.catalog(_KP.MODULE).tasks, stem, os.path.basename(path), s2f)
    # negatives: the plan's (present in the text) + pass 2's traps
    chk = json.load(open(P("checks", nnn, "plan_check.json")))
    present = {n["nid"] for n in chk["negatives"] if n["present"]}
    with open(stem + "_negatives.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["source", "kind", "task", "record", "field", "wrong_value_or_surface"])
        for n in pc.get("negatives") or []:
            if n["nid"] in present:
                w.writerow(["plan", n.get("kind"), n.get("task", ""), n.get("rid", ""), n.get("field", ""), n.get("surface")])
        for p in glob.glob(P("pass2", nnn, f"*__{_KP.SUFFIX}_negatives.csv")):
            for x in csv.DictReader(open(p)):
                w.writerow(["pass2", x.get("trap_kind"), x.get("task_id"), x.get("record_key"), x.get("system_field"), x.get("wrong_value")])
    summary = {"file": nnn, "writer": writer, "reconcile": rec["counts"], "final": fin["counts"],
               "confirmed_share_raw": fin["confirmed_share_raw"], "confirmed_share": fin["confirmed_share"],
               "confirmed_share_strict": fin["confirmed_share_strict"],
               "reviewed_kept_share": fin["reviewed_kept_share"], "convention_share": fin["convention_share"], "masked_share": fin["masked_share"],
               "dropped_share_of_items": fin["dropped_share_of_items"], "queue": len(blind)}
    import citations as CI                                    # citation columns (reviewer ruling 27 Nov), mechanical
    summary["citations"] = CI.add(stem + "_sidecar.csv", CI.Sources(ROOT, nnn))
    json.dump(summary, open(P("reconcile", nnn, "summary.json"), "w"), indent=1)
    return summary



def step_negcheck(nnn):
    """Key-vs-negatives cross-check run right after emit (reviewer, 25 Nov): writes reconcile/NNN/negcheck_queue.json; a non-empty queue
    goes to a blind review (role review, negative shown) before audits."""
    import negcheck as NC
    q = [dict(x, id=f"N{i:03d}") for i, x in enumerate(NC.hits(nnn))]
    json.dump(q, open(P("reconcile", nnn, "negcheck_queue.json"), "w"), indent=1, ensure_ascii=False)
    return {"negcheck_hits": len(q)}


def step_judge_queue(nnn):
    """Item 7: confirmed values the argus-base judge disputes go to a blind Claude review (one candidate: keep / drop / mask)."""
    import sandbox as SB
    j = json.load(open(P("checks", nnn, "judge.json")))["summary"]["to_claude_review"]
    q = [{"id": f"J{i:03d}", "task": r["task"], "record": r["record_key"], "record_names": [r["record_key"]], "section": r["file_id"],
          "row": int(r.get("row") or 0), "field": r["field"], "candidates": [r["value"]]} for i, r in enumerate(j)]
    json.dump(q, open(P("reconcile", nnn, "judge_queue.json"), "w"), indent=1, ensure_ascii=False)
    sb = SB.make(nnn, "judge")
    json.dump(q, open(os.path.join(sb, "reconcile", nnn, "review_queue.json"), "w"), indent=1, ensure_ascii=False)
    return sb, len(q)


def step_judge_apply(nnn):
    """Apply the Claude verdicts on judge-disputed confirmed values: drop removes the label, mask moves it to the masked file."""
    q = {x["id"]: x for x in json.load(open(P("reconcile", nnn, "judge_queue.json")))}
    v = json.load(open(P("reconcile", nnn, "judge_verdicts.json")))
    path = glob.glob(P("docs", f"{nnn}_*"))[0]
    stem = P("ground_truth", os.path.splitext(os.path.basename(path))[0] + f"__{_KP.SUFFIX}")
    out = {"keep": 0, "drop": 0, "mask": 0}
    hit = {}
    for i, x in q.items():
        k = v[i]["verdict"]
        out[k] += 1
        if k != "keep":
            hit[(x["task"], x["record"], x["section"], str(x["row"]), x["field"])] = k
    if hit:
        doc = json.load(open(stem + ".json"))
        for c in doc["categories"]:
            for t in c["tasks"]:
                for r in t["records"]:
                    for fid, rows in r["files"].items():
                        for i, row in enumerate(rows):
                            for f in list(row):
                                if (t["TaskName"], r["record_key"], fid, str(i), f) in hit:
                                    row.pop(f)
        json.dump(doc, open(stem + ".json", "w"), indent=1, ensure_ascii=False)
        rows_ = list(csv.DictReader(open(stem + "_sidecar.csv")))
        keep = [r for r in rows_ if (r["task"], r["record_key"], r["file_id"], str(r["row"]), r["field"]) not in hit]
        with open(stem + "_sidecar.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows_[0].keys())); w.writeheader(); w.writerows(keep)
        with open(stem + "_masked.csv", "a", newline="") as fh:
            w = csv.writer(fh)
            for (t, rk, fid, row, f), k in hit.items():
                if k == "mask":
                    w.writerow([t, rk, fid, row, f, "", ""])
    sm = json.load(open(P("reconcile", nnn, "summary.json")))
    sm["judge_review"] = out
    json.dump(sm, open(P("reconcile", nnn, "summary.json"), "w"), indent=1)
    return out


def step_complete_merge(nnn):
    """Reviewer ruling 25 Nov: merge the completeness pass's writer_added facts into the checked plan (logged), before reconciliation."""
    import completeness as CM
    pc = load_plan(nnn, checked=True)
    if any(f.get("writer_added") for f in pc.get("facts") or []):
        raise SystemExit("writer_added facts already merged")
    added = json.load(open(P("checks", nnn, "writer_added.json")))
    doc = json.load(open(P("written", nnn, "blocks.json")))
    text = open(P("checks", nnn, "extract.txt")).read()
    out, log = CM.merge(pc, added, doc, text)
    json.dump(out, open(P("plans", f"{nnn}.plan_checked.json"), "w"), indent=1, ensure_ascii=False)
    json.dump(log, open(P("checks", nnn, "writer_added_merge.json"), "w"), indent=1, default=str)
    return {k: (v if not isinstance(v, list) else len(v)) for k, v in log.items()}


def step_a_plan(nnn):
    """names_only / mix: reading A's key becomes the reconcile's plan side (abreconcile.synth_plan)."""
    import abreconcile as AB
    return AB.synth_plan(nnn)


def step_ledger(nnn, writer):
    """Append this file's MEASURED actuals to the corpus ledger (replacing an earlier entry for the same file)."""
    view = _KP.view(nnn)
    pc = load_plan(nnn, checked=True) if view == "full" else load_intent(nnn)     # forms / distances / appearance: what the writer followed
    path = glob.glob(P("docs", f"{nnn}_*"))[0]
    text = open(P("checks", nnn, "extract.txt")).read()
    stem = P("ground_truth", os.path.splitext(os.path.basename(path))[0] + f"__{_KP.SUFFIX}")
    fields = sorted({(x["task"], x["file_id"], x["field"]) for x in csv.DictReader(open(stem + "_sidecar.csv"))})
    n = len(text)
    size = "lt10k" if n < 10000 else "10k_30k" if n < 30000 else "30k_60k" if n < 60000 else "gt60k"
    fmt = pc["file"]["format"]
    meta = {"file": nnn, "writer": writer, "source_type": pc["file"]["source_type"], "format": "eml_txt" if fmt in ("eml", "txt", "csv") else fmt,
            "genres": pc["file"].get("genres", []), "size": size, "density": pc["file"].get("density", "medium"),
            "flags": {"dayfirst": bool(pc["file"].get("dayfirst")), "versioned": bool(pc["file"].get("versioned")),
                      "identity_variants": any(r.get("identity_variants") for r in pc["records"]), "typos": bool((pc.get("noise") or {}).get("typos"))}}
    entry = PL.file_actuals(pc, fields, meta)
    entry["catalog_view"] = view
    led = [e for e in PL.load_ledger() if e["file"] != nnn] + [entry]
    json.dump(led, open(PL.ledger_path(), "w"), indent=1)
    return {k: entry[k] for k in ("file", "size", "form", "distance", "appearance")} | {"tasks": len(entry["tasks"]), "fields": len(fields)}


if __name__ == "__main__":
    step, nnn = sys.argv[1], sys.argv[2]
    fn = {"brief": step_brief, "render": step_render, "check": step_check, "pairs": step_pairs, "reconcile": step_reconcile}.get(step)
    if fn:
        print(json.dumps(fn(nnn), indent=1, default=str))
    elif step == "argus_write":
        step_argus_write(nnn, sys.argv[3]); print("written")
    elif step == "complete_merge":
        print(step_complete_merge(nnn))
    elif step == "negcheck":
        print(step_negcheck(nnn))
    elif step == "judge_queue":
        print(step_judge_queue(nnn))
    elif step == "judge_apply":
        print(step_judge_apply(nnn))
    elif step == "ledger":
        print(json.dumps(step_ledger(nnn, sys.argv[3]), indent=1))
    elif step == "emit":
        print(json.dumps(step_emit(nnn, sys.argv[3]), indent=1))
