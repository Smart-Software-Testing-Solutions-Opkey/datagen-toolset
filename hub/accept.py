"""hub accept <hand-in zip | folder> --person P [--meta <metadata.json>] [--skill-version v1.1]: acceptance of ONE skill hand-in
(datagen/<NNN>/) with the batch-1 code.

Step 0 (28 Nov, public repo): the hand-in arrives as <person>_<NNN>.zip by any channel; its metadata submissions/<person>/<NNN>.json is
on the branch datagen/<person>. The zip's sha256 and every file's sha256 must match the metadata (role paths mapped back to the real
names by kit/handin.py); any mismatch, or no metadata, gives the verdict REFUSED ("REFUSED: hand-in does not match its pushed
metadata") and nothing is unpacked. Otherwise the zip is unpacked into [hub] inbox (default <hub WORK>/inbox)/<person>/ and steps 1-13
run unchanged. W00 (the warm-up) is checked and unpacked the same way, then scored when the hub's warm-up key is configured.

Steps 1-12 run mechanically (design: docs/M3_hub_accept_design.md); step 13 writes the audit and coverage packets for the hub to launch
(no model calls here). Every finding is tagged REJECT or HOLD. Verdict: REJECT if any REJECT; HOLD if any HOLD; otherwise READY_FOR_AUDIT
(ACCEPT is given only after the audit and coverage results pass, step 14: `hub accept --apply-audit`).
Report: <hub work>/reports/<person>_<NNN>.json and .md."""
from __future__ import annotations

import argparse
import collections
import csv
import difflib
import glob
import hashlib
import json
import os
import random
import re
import sys
import time

HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator")); sys.path.insert(0, HUB); sys.path.append(os.path.join(REPO, "kit"))
import kitpaths as KP  # noqa: E402
import forms as F  # noqa: E402
import writers_v2 as W  # noqa: E402
import plancheck as PC  # noqa: E402
import overlap as O  # noqa: E402
import rows as RB  # noqa: E402
import skill_key as SK  # noqa: E402
import warmup_score as WS  # noqa: E402
import handin as H  # noqa: E402  (kit/handin.py: the role mapping and the metadata check, shared with `kit submit`)

STAGES = ["plan", "plan_checks", "brief", "write", "render", "completeness", "pass2", "reconcile", "review", "emit", "sweep", "datacard"]
BLIND = {"plan": "plan.md", "write": "write.md", "complete": "complete.md", "pass2": "pass2.md", "review": "review.md", "review2": "review.md", "sweep": "sweep.md"}
SHARED = ("CONVENTIONS.md", "formats.md", "checks.md")
REVIEW_DROP_OK = re.compile(r"no (stated )?basis|not (stated|in the (text|document|file))|nowhere in the|does not (state|appear)", re.I)


class Report:
    def __init__(self):
        self.findings = []; self.facts = {}

    def add(self, step, tag, msg, **kw):
        self.findings.append(dict(step=step, tag=tag, msg=msg, **kw))

    def verdict(self):
        tags = {f["tag"] for f in self.findings}
        return "REFUSED" if "REFUSED" in tags else "REJECT" if "REJECT" in tags else "HOLD" if "HOLD" in tags else "READY_FOR_AUDIT"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def fold(s):
    return F.fold(RB.unbullet(str(s or "")))


def read_csv(p):
    return list(csv.DictReader(open(p))) if os.path.exists(p) else None


# ------------------------------------------------------------------------------------------------ steps
def s1_structure(d, rep, person):
    need = ["assignment.json", "plan.json", "brief.md", "content.md", "document.txt", "stage_log.jsonl"]
    for f in need:
        if not os.path.exists(os.path.join(d, f)):
            rep.add(1, "HOLD", f"missing {f}")
    keys = glob.glob(os.path.join(d, "key", f"*__{KP.SUFFIX}.json"))
    docs = [p for p in glob.glob(os.path.join(d, "*")) if p.rsplit(".", 1)[-1].lower() in ("docx", "xlsx", "pdf", "eml", "pptx")]
    if len(keys) != 1:
        rep.add(1, "REJECT", f"expected one key/*__{KP.SUFFIX}.json, found {len(keys)}")
    if len(docs) != 1:
        rep.add(1, "REJECT", f"expected one rendered document (.docx/.xlsx/.pdf/.eml), found {len(docs)}")
    a = json.load(open(os.path.join(d, "assignment.json"))) if os.path.exists(os.path.join(d, "assignment.json")) else {}
    if a.get("module") and a["module"] != KP.MODULE:          # 28 Nov: the module comes from the assignment; another module's hand-in is REJECTed
        rep.add(1, "REJECT", f"module mismatch: the hand-in's assignment says {a['module']!r}, this hub is {KP.MODULE!r} (accept it at that module's hub)")
    hub_asg = os.path.join(KP.HUB.get("assignments_dir", os.path.join(KP.WORK, "assignments")), f"{person}.json")
    if os.path.exists(hub_asg):
        ent = next((x for x in json.load(open(hub_asg))["files"] if x["file_no"] == a.get("file_no")), None)
        if ent is None:
            rep.add(1, "REJECT", f"file {a.get('file_no')} is not in {person}'s hub assignment")
        else:
            diff = {k: (a.get(k), v) for k, v in ent.items() if a.get(k) != v}
            if diff:
                rep.add(1, "HOLD", "assignment entry differs from the hub's", diff=diff)
    else:
        rep.add(1, "HOLD", f"no hub assignment file for {person} ({hub_asg})")
    if a.get("format") == "pptx":
        rep.add(1, "HOLD", "pptx assigned/handed in (C-027: decks as PDF)")
    return (keys[0] if len(keys) == 1 else None), (docs[0] if len(docs) == 1 else None), a


# Reviewer ruling 27 Nov (step-2 windows): a block's kit is re-locked mid-block, so each blind stage is checked against the kit version that
# was CURRENT when that stage was prepared - its stage_log "kit" stamp when present, else the kit_versions.log window that holds its
# "prepared" time. A superseded prompt used after a cut fails; an edited prompt fails.
STAGE_STEPS = {"plan": ("plan_intent", "plan"), "write": ("write",), "complete": ("complete",), "pass2": ("pass2",), "review": ("review",),
               "review2": ("negcheck_review",), "sweep": ("sweep",)}
CHAIN_RX = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (?:(kit-\w{12}) -> (kit-\w{12}) \((\w+)|(\w+) snapshot cut .*?\((kit-\w{12}))")


def kit_windows(log_path, snapshot):
    """[(start time, version)] of one snapshot's lock chain, oldest first, from hub/kit_versions.log."""
    out = []
    for line in open(log_path) if os.path.exists(log_path) else []:
        m = CHAIN_RX.match(line)
        if not m:
            continue
        t, _old, new, snap, snap_cut, first = m.groups()
        if (snap or snap_cut) == snapshot:
            out.append((t, new or first))
    return out


def version_at(windows, t):
    cur = None
    for start, v in windows:
        if start <= t:
            cur = v
    return cur


def stage_versions(d, snapshot, log_path):
    """blind folder -> (version, how) from the hand-in's stage_log: the stamp, else the window at the prepared time."""
    wins = kit_windows(log_path, snapshot) if snapshot else []
    out = {}
    sl = os.path.join(d, "stage_log.jsonl")
    lines = [json.loads(l) for l in open(sl)] if os.path.exists(sl) else []
    for folder, steps in STAGE_STEPS.items():
        for x in lines:
            for k in steps:
                if (x.get("kit") or {}).get(k):
                    out[folder] = (x["kit"][k], "stamp")
                elif (x.get("prepared") or {}).get(k) and wins and folder not in out:
                    v = version_at(wins, x["prepared"][k])
                    if v:
                        out[folder] = (v, f"window at {x['prepared'][k]}")
    return out


def _revoked(vroot, version):
    """Reviewer 28 Nov: a revoked kit/skill version lives in skill_versions/_revoked/<version>/ (record kept, with REVOKED.json)."""
    p = os.path.join(vroot, "_revoked", str(version), "REVOKED.json")
    return json.load(open(p)) if os.path.exists(p) else None


def s2_prompt_shas(d, rep, version, person=None):
    vdir = os.path.join(os.path.expanduser(KP.HUB.get("skill_versions_dir") or os.path.join(HUB, "skill_versions")), version)
    _rv = _revoked(os.path.dirname(vdir), version)
    if _rv:
        rep.add(2, "REJECT", f"skill version {version!r} is REVOKED ({_rv.get('date')}: {_rv.get('reason')}): regenerate with the current kit"); return
    if not os.path.exists(os.path.join(vdir, "SKILL.lock")):
        rep.add(2, "HOLD", f"unknown skill version {version!r} (no {vdir}/SKILL.lock; for a kit hand-in run hub/kit_version.py)"); return
    lock = json.load(open(os.path.join(vdir, "SKILL.lock")))["files"]
    try:
        _ap = os.path.join(d, "assignment.json")             # the assignment names the writer; older plans carry it too
        argus = str(json.load(open(os.path.join(d, "plan.json"))).get("writer")
                    or (json.load(open(_ap)).get("writer") if os.path.exists(_ap) else "") or "").startswith("argus")
    except Exception:
        argus = False
    try:
        view = (json.load(open(os.path.join(d, "plan.json"))).get("catalog_view") or "full")
    except Exception:
        view = "full"
    vroot = os.path.expanduser(KP.HUB.get("skill_versions_dir") or os.path.join(HUB, "skill_versions"))
    snap = (KP.HUB.get("person_snapshot") or {}).get(person or "")
    # reviewer ruling 27 Nov (teammate kit, G9): per-stage STAMPS for everyone; the snapshot's version windows only fill unstamped stages
    per_stage = stage_versions(d, snap, os.path.join(os.path.dirname(vroot), "kit_versions.log"))
    matched = {}
    for stage, fname in BLIND.items():
        bdir = os.path.join(d, "blind", stage)
        lock = json.load(open(os.path.join(vroot, version, "SKILL.lock")))["files"]
        sv = version
        if stage in per_stage:
            sv = per_stage[stage][0]
            _rv = _revoked(vroot, sv)
            if _rv:
                rep.add(2, "REJECT", f"blind/{stage}/: its kit version {sv} is REVOKED ({_rv.get('date')}: {_rv.get('reason')})"); continue
            lp = os.path.join(vroot, sv, "SKILL.lock")
            if not os.path.exists(lp):
                rep.add(2, "HOLD", f"blind/{stage}/: its kit version {sv} ({per_stage[stage][1]}) is not registered"); continue
            lock = json.load(open(lp))["files"]
            matched[stage] = f"{sv} ({per_stage[stage][1]})"
        if stage == "plan" and view in ("names_only", "mix"):
            fname = "plan_intent.md"                          # the intent arms' planner (27 Nov): blind/plan/ holds P_plan_intent
        if stage == "write" and argus:                        # argus-written (27 Nov): the writer's call log replaces the Claude write record
            if not os.path.exists(os.path.join(bdir, "writer.log")):
                rep.add(2, "HOLD", "argus-written file without blind/write/writer.log")
            continue
        if not os.path.isdir(bdir):
            if stage != "review2":
                rep.add(2, "HOLD", f"missing blind/{stage}/")
            continue
        p = os.path.join(bdir, fname)
        if not os.path.exists(p):
            rep.add(2, "HOLD", f"blind/{stage}/ has no {fname}")
        elif sha(p) != lock.get(f"stages/{fname}"):
            rep.add(2, "HOLD", f"blind/{stage}/{fname} differs from skill {sv} (edited stage prompt)")
        for s in SHARED:
            q = os.path.join(bdir, s)
            if os.path.exists(q) and sha(q) != lock.get(s):
                rep.add(2, "HOLD", f"blind/{stage}/{s} differs from skill {version}")
        if not os.path.exists(os.path.join(bdir, "report.md")) and stage not in ("plan", "write"):
            rep.add(2, "HOLD", f"blind/{stage}/report.md missing (sub-agent report)")
    if matched:
        rep.facts["stage_prompt_versions"] = matched


def s3_stage_log(d, rep):
    p = os.path.join(d, "stage_log.jsonl")
    if not os.path.exists(p):
        return
    lines = [json.loads(l) for l in open(p) if l.strip()]
    seen = [l.get("stage") for l in lines]
    order = [s for s in STAGES if s in seen]
    missing = [s for s in STAGES if s not in seen]
    if missing:
        rep.add(3, "HOLD", f"stages missing from stage_log: {missing}")
    if [s for s in seen if s in STAGES] != sorted([s for s in seen if s in STAGES], key=STAGES.index):
        rep.add(3, "HOLD", "stages logged out of order", logged=seen)
    for l in lines:
        no = [k for k, v in (l.get("checks") or {}).items() if v is not True and str(v).lower() not in ("yes", "true")]
        if no and not (l.get("stage") == "render" and no == ["size_within_15pct"]):
            rep.add(3, "HOLD", f"stage {l.get('stage')}: checklist answers not 'yes': {no}")
        if l.get("stage") in STAGES and not l.get("checks"):
            rep.add(3, "HOLD", f"stage {l.get('stage')}: no checklist answers")
    rep.facts["stages_logged"] = order


def s4_warmup(datagen, rep, version):
    lab = os.path.join(datagen, "warmup", "blind", "pass2", "pass2_values.csv")
    if not os.path.exists(lab):
        rep.add(4, "HOLD", "warm-up labels missing (datagen/warmup/blind/pass2/pass2_values.csv)"); return
    kd = KP.HUB.get("warmup_key_dir")
    sl = KP.HUB.get("warmup_catalog_slice")
    if not kd or not sl:
        rep.add(4, "HOLD", "hub warm-up key not configured ([hub] warmup_key_dir, warmup_catalog_slice)"); return
    res = WS.score(lab, os.path.expanduser(kd), os.path.expanduser(sl))
    rep.facts["warmup_rescore"] = {k: res[k] for k in ("result", "precision", "recall", "planted")}
    if res["result"] != "PASS":
        rep.add(4, "REJECT", f"warm-up re-scored by the hub: FAIL (precision {res['precision']}, recall {res['recall']})", planted=res["planted"])
    own = os.path.join(datagen, "warmup_result.json")
    if os.path.exists(own) and json.load(open(own)).get("result") != res["result"]:
        rep.add(4, "HOLD", "the hand-in's own warmup_result disagrees with the hub's re-score")


def s5_extract(d, doc, rep):
    hub_text = W.extract(doc)
    sub = open(os.path.join(d, "document.txt")).read() if os.path.exists(os.path.join(d, "document.txt")) else ""
    a = {fold(l) for l in hub_text.splitlines() if l.strip()}; b = {fold(l) for l in sub.splitlines() if l.strip()}
    sim = len(a & b) / max(1, len(a | b))
    if sim < 0.98:
        sim2 = difflib.SequenceMatcher(None, F.fold(hub_text), F.fold(sub)).ratio()
        if sim2 < 0.98:
            rep.add(5, "HOLD", f"submitted document.txt differs from the hub's extraction (line-set {sim:.3f}, text {sim2:.3f}); the hub's text is the evidence")
    rep.facts["extract_similarity"] = round(sim, 4)
    return hub_text


def s6_catalog(key, side, doc, rep):
    gt, errs = SK.to_gt(key, side, os.path.basename(doc))
    for e in errs:
        tag = "HOLD" if "link field written" in e else "REJECT"
        rep.add(6, tag, e)
    rep.facts["key_values"] = sum(1 for _ in SK.key_cells(key))
    return gt


def reviewer_exceptions(d, step):
    """hub/exceptions.json: {"<person>_<NNN>": [{"step": 11, "stem": "Tallowmere", "by": ..., "why": ...}]} - one file, one step, logged."""
    p = os.path.join(KP.HUB.get("exceptions_dir") or KP.WORK, "exceptions.json")
    if not os.path.exists(p):
        return set()
    key = os.path.basename(os.path.normpath(d))
    allx = json.load(open(p))
    return {x["stem"] for k, xs in allx.items() if k.endswith("_" + key) for x in xs if x.get("step") == step}


def _corpus_repeat(stem, others, d, plan):
    """Reviewer ruling 27 Nov: a listed client-stem repeat is recorded in hub/corpus_repeats.json (one entry per repeat, idempotent)."""
    p = os.path.join(KP.HUB.get("exceptions_dir") or KP.WORK, "corpus_repeats.json")
    data = json.load(open(p)) if os.path.exists(p) else {"about": "corpus repeats the independent reviewer accepted and listed", "repeats": []}
    me = str(plan.get("seed") or os.path.basename(os.path.normpath(d)))
    for r in data["repeats"]:
        if r.get("kind") == "client_stem" and stem in r.get("stems", []):
            if me not in r["files"]:
                r["files"].append(me)
            break
    else:
        c = plan.get("client") or {}
        data["repeats"].append({"kind": "client_stem", "stems": [stem], "files": sorted(set(others) | {me}), "names": [c.get("name")],
                                "industries": [c.get("industry")], "ruling": "hub/exceptions.json (listed by the reviewer)",
                                "date": time.strftime("%Y-%m-%d")})
    json.dump(data, open(p, "w"), indent=1, ensure_ascii=False)


QUOTE_JOIN = re.compile(r" \.\.\. | / ")


def _quote_found_lines(q, lines):
    """Reviewer ruling 27 Nov (file 113): a quote pairing separate lines with ' | ' passes only when EACH part is a whole line of
    document.txt, matched exactly after whitespace trim (partial-line parts fail)."""
    parts = [" ".join(x.split()) for x in q.split(" | ")]
    return len(parts) > 1 and all(p and p in lines for p in parts)


def _quote_found(q, tf, tf2):
    """A quote is verbatim, or (27 Nov) a multi-part quote whose parts, joined by ' ... ' or ' / ' (the readers' join of two lines),
    are each verbatim and at least 8 characters."""
    ok = lambda s: F.present(RB.unbullet(s), tf) or F.present(RB.unbullet(s), tf2)
    if ok(q):
        return True
    parts = [x.strip() for x in QUOTE_JOIN.split(q) if x.strip()]
    return len(parts) > 1 and all(len(x) >= 8 and ok(x) for x in parts)


def s7_trace(side, text, rep, doc=None):
    import quote_cells as QC
    tf = F.fold(RB.unbullet(text)); bad = []
    tf2 = " ".join(F.fold(RB.unbullet(l)) for l in text.splitlines())
    lines = {" ".join(l.split()) for l in text.splitlines() if l.strip()}
    for r in side:
        for q in [x for x in (r.get("evidence_quote") or r.get("quote") or "").split(" || ") if x.strip()]:
            if not (_quote_found(q, tf, tf2) or _quote_found_lines(q, lines) or QC.cell_parts_ok(q, doc)):
                bad.append((r["task"], r["record_key"], r["field"], q[:80]))
    share = len(bad) / max(1, len(side))
    if bad:
        rep.add(7, "REJECT" if share > 0.01 else "HOLD", f"{len(bad)} quotes not found in the hub's text ({share:.1%})", examples=bad[:10])


def s8_plancheck(d, key, text, rep):
    plan = json.load(open(os.path.join(d, "plan.json")))
    blocks = SK.content_md_to_blocks(open(os.path.join(d, "content.md")).read()) if os.path.exists(os.path.join(d, "content.md")) else {"blocks": []}
    res = PC.check(plan, blocks, text, plan.get("file", {}).get("dayfirst", True))
    rep.facts["plancheck"] = res["summary"]
    recs = {r["rid"]: r for r in plan.get("records") or []}
    cells = {(t, fold(r), s, i, f): v for t, r, s, i, f, v in SK.key_cells(key)}
    byfid = {f["fid"]: f for f in plan.get("facts") or []}
    hits = []
    for dr in res["facts_dropped"]:
        f = byfid.get(dr["fid"]); r = recs.get(f["rid"], {}) if f else {}
        k = (r.get("task"), fold(r.get("key")), f.get("catalog_section"), int(f.get("row") or 0), f.get("field")) if f else None
        if k and k in cells:
            hits.append((dr["fid"], r.get("task"), r.get("key"), f.get("field"), cells[k]))
    if hits:
        rep.add(8, "HOLD", f"{len(hits)} writer-dropped plan facts are values in the key", facts=hits)
    if res["summary"]["dropped"] > 3:
        rep.add(8, "HOLD", f"{res['summary']['dropped']} planned facts not found in the document")


def s9_negcheck(d, key, rep):
    negs = read_csv(glob.glob(os.path.join(d, "key", f"*__{KP.SUFFIX}_negatives.csv"))[0]) if glob.glob(os.path.join(d, "key", f"*__{KP.SUFFIX}_negatives.csv")) else []
    cells = list(SK.key_cells(key)); hits = []
    for n in negs or []:
        wv = (n.get("wrong_value_or_surface") or "").strip()
        for t, r, s, i, f, v in cells:
            if t == n.get("task") and f == n.get("field") and fold(r) == fold(n.get("record")) and fold(v) == fold(wv) and wv:
                hits.append((t, r, f, v, n.get("kind")))
    if hits:
        rep.add(9, "HOLD", f"{len(hits)} key values equal a trap's wrong value", hits=hits)


def s10_dups_drops(d, key, rep):
    dups = []
    for c in key.get("categories") or []:
        for t in c.get("tasks") or []:
            for r in t.get("records") or []:
                for sec, rows in (r.get("files") or {}).items():
                    keep = []
                    for i, row in enumerate(rows):
                        if row and any(kr and all(kr.get(f) in (None, v) for f, v in row.items()) for kr in keep):   # 27 Nov (403): a fully
                            # masked row ({}: its cells are in _masked.csv) is a placeholder, not a partial copy of another row - neither as the
                            # candidate nor as the kept row it is compared with (reviewer 28 Nov, 413: all() over {} was vacuously true)
                            dups.append((t.get("TaskName"), r["record_key"], sec, i))
                        keep.append(row)
    if dups:
        rep.add(10, "HOLD", f"{len(dups)} consistent duplicate partial rows (C-018)", rows=dups)
    import dropcheck as DC                                    # the kit's emit rule, same function (27 Nov)
    bad = []
    cells = [(t, r, f, v) for t, r, _s, _i, f, v in SK.key_cells(key)]
    for p in glob.glob(os.path.join(d, "blind", "review*", "review_verdicts.json")):
        v = json.load(open(p)); v = v.get("verdicts", v)
        # the kit's copy of the queue these verdicts answer (blind/review/review_queue.json, 27 Nov) wins: the sandbox's own
        # reconcile/NNN/review_queue.json is overwritten by judge_review (J* items) when both ran in the NNN_review sandbox
        top = os.path.join(os.path.dirname(p), "review_queue.json")
        qs = [top] if os.path.exists(top) else glob.glob(os.path.join(os.path.dirname(p), "reconcile", "*", "review_queue.json"))
        queue = json.load(open(qs[0])) if qs else []
        if qs and not top == qs[0] and v and not set(v) & {x.get("id") for x in queue}:
            rep.add(10, "HOLD", f"{os.path.basename(os.path.dirname(p))}: the review queue in the hand-in does not hold the verdicts' ids (re-submit with kit >= 27 Nov)")
        raw = json.load(open(os.path.join(KP.CATALOGS, KP.CAT_FILE)))
        htext = open(os.path.join(d, "document.txt")).read() if os.path.exists(os.path.join(d, "document.txt")) else ""
        bad += [(os.path.basename(os.path.dirname(p)), x) for x in DC.check(queue, v, cells, text=htext, ref_tasks=DC.referenced_tasks(raw), key_rows=list(SK.key_cells(key)))]
    if bad:
        rep.add(10, "HOLD", f"{len(bad)} review drops fail the C-004 / bare-reference rule (should be masks or need a ruling)", drops=bad)


def s11_heldout(d, doc, text, rep):
    plain = KP.HUB.get("banned_plain")
    if not plain:
        rep.add(11, "HOLD", "hub plain held-out list not configured ([hub] banned_plain)")
    else:
        b = json.load(open(os.path.expanduser(plain)))
        plan = json.load(open(os.path.join(d, "plan.json")))
        cl = plan.get("client") or {}
        names = {x.lower() for x in b["names"]} | {x.lower() for x in b["earlier_banned"]}
        inv = [cl.get("name", "")] + list(cl.get("organisations") or []) + list(cl.get("people") or [])
        import banned_hash as BH                              # single common words are exempt, as in the kit (27 Nov)
        hit = sorted({t for s in inv for t in re.findall(r"[A-Z][a-z]{3,}(?:-[A-Z][a-z]+)?", s or "") if t.lower() in names and not BH.is_common(t)})
        places = set()
        try:
            import planner as PL
            places = PL._real_places()
        except Exception:
            pass
        hit = [h for h in hit if h.lower() not in places]
        if hit:
            rep.add(11, "REJECT", f"held-out names in the client's invented names: {hit}")
        ind = (cl.get("industry") or "").lower()
        itok = set(re.split(r"[^a-z]+", ind))                 # whole words, as the contributor's planner checks them (banned_hash.industry_hits)
        ih = [h for h in b["heldout_industries"] if any(w in itok for w in re.split(r"[^a-z]+", h.lower()) if len(w) > 4)]
        if ih:
            rep.add(11, "REJECT", "held-out industry", industries=ih)
        import banned_hash as BH                              # the same common-word rule as the kit (27 Nov)
        fail = sorted({n for n in b["earlier_banned"] if len(n) > 3 and not (" " not in n and BH.is_common(n)) and n not in BH.generic_codes()
                       and re.search(r"\b" + re.escape(n) + r"\b", text)})
        exc11 = reviewer_exceptions(d, 11)                    # 29 Nov ruling (d): a logged reviewer exception lifts an earlier-corpus name
        if exc11 and fail:
            rep.facts["reviewer_exceptions_11_earlier"] = sorted(n for n in fail if n in exc11)
            fail = [n for n in fail if n not in exc11]
        if fail:
            rep.add(11, "REJECT", f"earlier-corpus names in the document: {fail}")
        try:                                                  # held-out tokens anywhere in the plan: FLAG only (ruling c, 29 Nov)
            import planner as _PLN
            _hf = _PLN.heldout_plan_flags(plan)
            if _hf:
                rep.facts["heldout_plan_flags"] = _hf
                rep.add(11, "FLAG", f"held-out tokens in the plan (person/place/name uses; not a FAIL): {_hf[:12]}")
        except (ImportError, OSError, ValueError):
            pass
        try:                                                  # client name stem repeated across the corpus (ruling j, 27 Nov)
            _pl = json.load(open(os.path.join(d, "plan.json")))
            _st = BH.client_stem((_pl.get("client") or {}).get("name"))
            _ot = [o for o in BH.stem_owners(_st) if o != str(_pl.get("seed") or "")]
            if _ot and _st in {s.lower() for s in reviewer_exceptions(d, 11)}:   # 27 Nov (151): a reviewer-listed client-stem repeat
                rep.facts["client_stem_repeat_listed"] = {"stem": _st, "with": _ot[:4]}
                _corpus_repeat(_st, _ot, d, _pl)
            elif _ot:
                rep.add(11, "HOLD", f"client name stem {_st!r} already used by {_ot[:4]}")
        except (OSError, ValueError):
            pass
        comp = BH.compound_in_text(text)                      # banned stems glued into longer words: the kit's function (27 Nov)
        exc = reviewer_exceptions(d, 11)                      # stems the reviewer accepted for THIS file (hub/exceptions.json)
        if exc:
            rep.facts["reviewer_exceptions_11"] = sorted({s for _w, s, _k in comp if s in exc})
            comp = [c for c in comp if c[1] not in exc]
        if comp:
            rep.add(11, "HOLD", f"banned name stems inside longer words: {[(w, s) for w, s, _k in comp][:8]}", stems=comp)
    et = KP.HUB.get("eval_texts")
    if et and os.path.isdir(os.path.expanduser(et)):
        others = {os.path.basename(p): open(p, errors="replace").read() for p in glob.glob(os.path.join(os.path.expanduser(et), "*.txt"))}
        for p in glob.glob(os.path.join(KP.WORK, "accepted_texts", "*.txt")):
            others["accepted_" + os.path.basename(p)] = open(p, errors="replace").read()
        pt = KP.HUB.get("prior_texts")                       # earlier batches (batch 1) count as accepted texts (reviewer, 27 Nov)
        for p in glob.glob(os.path.join(os.path.expanduser(pt), "*.txt")) if pt else []:
            others["prior_" + os.path.basename(p)] = open(p, errors="replace").read()
        cont = O.content(text, others)
        mx = max(cont.values()) if cont else 0.0
        rep.facts["content_overlap_max"] = round(mx, 4)
        if mx >= 0.01:
            rep.add(11, "REJECT", f"8-gram content overlap {mx:.3f} with a protected or accepted document",
                    top=sorted(cont.items(), key=lambda x: -x[1])[:3])
    else:
        rep.add(11, "HOLD", "hub eval texts not configured ([hub] eval_texts): content overlap not checked")
    ph = O.plan_skeleton_hits(json.load(open(os.path.join(d, "plan.json")))) if os.path.exists(os.path.join(d, "plan.json")) else []
    if ph:                                                    # the same rule the kit's plan validator applies (27 Nov)
        rep.add(11, "HOLD", f"the plan carries held-out layout marks: {ph[:5]}")
    if not doc.endswith(".eml"):
        try:
            hits = O.template_hits(O.signature(doc), O.reference_skeletons(KP.CONFIG))
        except Exception as e:  # pragma: no cover
            hits = []; rep.add(11, "HOLD", f"layout check failed: {e}")
        if hits:
            rep.add(11, "HOLD" if O.layout_verdict(hits) != "fail" else "REJECT", f"layout skeleton hits: {hits[:5]}")


def s12_cross(d, rep, person):
    led = os.path.join(KP.WORK, "accepted_ledger.json")
    if not os.path.exists(led):
        return
    plan = json.load(open(os.path.join(d, "plan.json"))); cl = plan.get("client") or {}
    nnn = os.path.basename(os.path.normpath(d))
    for e in json.load(open(led)):
        if e.get("person") == person and str(e.get("file")) == nnn:
            continue                                          # reviewer 28 Nov: a re-entry never matches its own earlier (REJECT) entry
        if fold(e.get("client")) == fold(cl.get("name")):
            rep.add(12, "HOLD", f"client name reused (accepted file {e.get('file')} by {e.get('person')})")
        if fold(e.get("industry")) == fold(cl.get("industry")) and e.get("person") != person:
            rep.add(12, "HOLD", f"industry reused across contributors (file {e.get('file')})")


def s13_packets(d, side, rep, person, nnn, contributor_accepted, hub_text, doc, audit_n=None):
    import accept_audit as AA
    labels = collections.Counter(r.get("label") for r in side)
    conf = labels.get("confirmed", 0) + labels.get("convention", 0)
    masked = read_csv(glob.glob(os.path.join(d, "key", f"*__{KP.SUFFIX}_masked.csv"))[0]) if glob.glob(os.path.join(d, "key", f"*__{KP.SUFFIX}_masked.csv")) else []
    cshare = conf / max(1, len(side) + len(masked or []))
    rep.facts["confirmed_share"] = round(cshare, 4); rep.facts["masked"] = len(masked or [])
    holds = any(f["tag"] == "HOLD" for f in rep.findings if 2 <= f["step"] <= 12)
    n, why = AA.audit_size(cshare, holds, contributor_accepted)
    if audit_n and audit_n > n:                                # the reviewer may raise the sample, never lower it
        n, why = audit_n, why + [f"reviewer set audit_{audit_n}"]
    rep.facts["audit_n"] = n; rep.facts["audit_n_why"] = why
    if any(f["tag"] == "REJECT" for f in rep.findings):
        rep.facts["launch"] = "not prepared: the hand-in is rejected"; return
    rep.facts["launch"] = AA.prepare(d, side, hub_text, doc, person, nnn, n, why, cshare)
    rep.facts["audit_packet"] = os.path.join(rep.facts["launch"]["precision"]["sandbox"], "precision_packet.json")


def accept(folder, person, version=None, contributor_accepted=0, audit_n=None):
    d = os.path.abspath(folder); datagen = os.path.dirname(d); nnn = os.path.basename(d)
    if not version:                                         # from the hand-in's datacard: "v1.1 (26 Nov 2026)" -> v1.1; kit: kit-<sha12>
        dc = glob.glob(os.path.join(d, "key", "*_datacard.json"))
        version = (str(json.load(open(dc[0])).get("skill_version") or "").split() or ["v1.1"])[0] if dc else "v1.1"
    rep = Report(); rep.facts.update(folder=d, person=person, file=nnn, skill_version=version)
    keyp, doc, asg = s1_structure(d, rep, person)
    if keyp is None or doc is None:
        return finish(rep, person, nnn)
    key = json.load(open(keyp))
    side = read_csv(keyp[:-5] + "_sidecar.csv") or []
    if not side:
        rep.add(1, "REJECT", "sidecar missing or empty")
    s2_prompt_shas(d, rep, version, person); s3_stage_log(d, rep); s4_warmup(datagen, rep, version)
    text = s5_extract(d, doc, rep)
    s6_catalog(key, side, doc, rep); s7_trace(side, text, rep, doc); s8_plancheck(d, key, text, rep)
    s9_negcheck(d, key, rep); s10_dups_drops(d, key, rep); s11_heldout(d, doc, text, rep); s12_cross(d, rep, person)
    s13_packets(d, side, rep, person, nnn, contributor_accepted, text, doc, audit_n=audit_n)
    return finish(rep, person, nnn)


# ------------------------------------------------------------------------------------------------ step 0: the pushed metadata (28 Nov)
def inbox():
    return os.path.abspath(os.path.expanduser(str(KP.HUB.get("inbox") or os.path.join(KP.WORK, "inbox"))))


def _find_meta(path, person, nnn):
    for p in (os.path.join(REPO, "submissions", person, f"{nnn}.json"),
              os.path.join(os.path.dirname(os.path.abspath(path)), f"{person}_{nnn}.json"),
              os.path.join(os.path.dirname(os.path.abspath(path)), "submissions", person, f"{nnn}.json")):
        if os.path.exists(p):
            return p
    return None


def refused(person, nnn, problems, **facts):
    rep = Report(); rep.facts.update(person=person, file=nnn, **facts)
    rep.add(0, "REFUSED", H.REFUSED, problems=problems[:50])
    return finish(rep, person, nnn)


def accept_handin(path, person, meta=None, version=None, contributor_accepted=0, audit_n=None):
    """Step 0, then accept() unchanged. path: <person>_<NNN>.zip or an unpacked hand-in folder (<NNN>/ or warmup/)."""
    path = os.path.abspath(path); is_zip = path.lower().endswith(".zip") and os.path.isfile(path)
    base = os.path.basename(path)[:-4] if is_zip else os.path.basename(os.path.normpath(path))
    nnn = base[len(person) + 1:] if is_zip and base.startswith(person + "_") else ("W00" if base == "warmup" else base)
    mp = meta or _find_meta(path, person, nnn)
    if not mp or not os.path.exists(mp):
        return refused(person, nnn, ["no pushed metadata found (pass --meta <submissions/<person>/<NNN>.json from datagen/<person>>)"])
    try:
        m = json.load(open(mp))
    except ValueError:
        return refused(person, nnn, [f"metadata {mp} is not JSON"], metadata=mp)
    probs = []
    if m.get("person") != person:
        probs.append(f"metadata person {m.get('person')!r} is not {person!r}")
    if str(m.get("nnn")) != nnn:
        probs.append(f"metadata file {m.get('nnn')!r} is not {nnn!r}")
    probs += H.verify(m, zip_path=path if is_zip else None, folder=None if is_zip else path)
    facts = {"metadata": mp, "handin": path, "kit_version_meta": m.get("kit_version"), "submitted_utc": m.get("submitted_utc")}
    hub_asg = os.path.join(KP.HUB.get("assignments_dir", os.path.join(KP.WORK, "assignments")), f"{person}.json")
    if os.path.exists(hub_asg):
        facts["assignment_sha_matches_hub"] = H.sha_file(hub_asg) == m.get("assignment_sha256")
    if probs:
        return refused(person, nnn, probs, **facts)
    folder = path
    if is_zip:
        dest = os.path.join(inbox(), person); folder = os.path.join(dest, m["root"].rstrip("/"))
        if os.path.exists(folder):
            if H.verify(m, folder=folder):
                raise SystemExit(f"{folder} exists and differs from this zip: move it away first (an inbox hand-in is never overwritten)")
        else:
            H.extract(path, m["root"], dest)
    if nnn == "W00":
        return warmup_handin(folder, person, facts)
    r = accept(folder, person, version, contributor_accepted, audit_n=audit_n)
    r["facts"].update(step0_metadata="matched", **facts)
    os.makedirs(os.path.join(KP.WORK, "reports"), exist_ok=True)
    json.dump(r, open(os.path.join(KP.WORK, "reports", f"{person}_{nnn}.json"), "w"), indent=1, ensure_ascii=False, default=str)
    return r


def warmup_handin(folder, person, facts):
    """W00: verified and unpacked to <inbox>/<person>/warmup/ (where step 4 of every later hand-in reads it); scored when configured."""
    rep = Report(); rep.facts.update(person=person, file="W00", folder=folder, step0_metadata="matched", **facts)
    kd, sl = KP.HUB.get("warmup_key_dir"), KP.HUB.get("warmup_catalog_slice")
    if kd and sl:
        res = WS.score(os.path.join(folder, "blind", "pass2", "pass2_values.csv"), os.path.expanduser(kd), os.path.expanduser(sl))
        rep.facts["warmup_score"] = {k: res[k] for k in ("result", "precision", "recall", "planted")}
        if res["result"] != "PASS":
            rep.add(4, "REJECT", f"warm-up FAIL (precision {res['precision']}, recall {res['recall']})")
    else:
        rep.add(4, "HOLD", "hub warm-up key not configured ([hub] warmup_key_dir, warmup_catalog_slice): score it with hub/warmup_score.py")
    return finish(rep, person, "W00")


def finish(rep, person, nnn):
    out = os.path.join(KP.WORK, "reports"); os.makedirs(out, exist_ok=True)
    r = {"verdict": rep.verdict(), "facts": rep.facts, "findings": rep.findings}
    json.dump(r, open(os.path.join(out, f"{person}_{nnn}.json"), "w"), indent=1, ensure_ascii=False, default=str)
    md = [f"# hub accept: {person} / {nnn}: **{r['verdict']}**", ""] + [f"- step {f['step']} **{f['tag']}**: {f['msg']}" for f in rep.findings] + \
         ["", "Facts: " + json.dumps(rep.facts, default=str)]
    open(os.path.join(out, f"{person}_{nnn}.md"), "w").write("\n".join(md) + "\n")
    return r


if __name__ == "__main__":
    import accept_audit as AA
    if len(sys.argv) > 1 and sys.argv[1] == "--apply-audit":
        ap = argparse.ArgumentParser(prog="hub accept --apply-audit")
        ap.add_argument("folder"); ap.add_argument("--person", required=True)   # 27 Nov (G20): the flag itself is consumed before parsing
        ap.add_argument("--root-causes", help="JSON {audit id: root cause} for every non-ok ruling")
        ap.add_argument("--holds-cleared-by", help="reviewer who cleared the step 1-12 HOLDs"); ap.add_argument("--batch", default="batch2")
        ap.add_argument("--replay-post-accept", action="store_true", help="replay logged post-accept ruling masks and coverage-review adds")
        ap.add_argument("--manual-replayed-by", help="who redid the manual post-accept edits (.bak) by hand")
        a = ap.parse_args(sys.argv[2:])
        r = AA.apply(a.folder, a.person, a.root_causes, a.holds_cleared_by, a.batch, a.replay_post_accept, a.manual_replayed_by)
        print(r["verdict"]); [print(" -", x) for x in r["findings"]]; sys.exit(0)
    if len(sys.argv) > 1 and sys.argv[1] == "--batch-bars":
        b = sys.argv[2] if len(sys.argv) > 2 else "batch2"
        print(json.dumps(AA.batch_bars(b), indent=1)); sys.exit(0)
    ap = argparse.ArgumentParser(prog="hub accept")
    ap.add_argument("folder", help="<person>_<NNN>.zip (or an unpacked hand-in folder)"); ap.add_argument("--person", required=True)
    ap.add_argument("--meta", help="the pushed metadata (submissions/<person>/<NNN>.json from datagen/<person>); default: looked up")
    ap.add_argument("--skill-version", help="default: the hand-in datacard's skill_version")
    ap.add_argument("--accepted-before", type=int, default=0, help="how many of this contributor's files were already accepted cleanly")
    ap.add_argument("--audit-n", type=int, choices=(40, 80), help="reviewer-set precision sample size (logged as the reason)")
    a = ap.parse_args()
    r = accept_handin(a.folder, a.person, a.meta, a.skill_version, a.accepted_before, audit_n=a.audit_n)
    print(r["verdict"]); [print(f" - step {f['step']} {f['tag']}: {f['msg']}") for f in r["findings"]]
    for kind, L in (r["facts"].get("launch") or {}).items() if isinstance(r["facts"].get("launch"), dict) else []:
        print(f"LAUNCH {kind} (est. {L['est_tokens']:,} tokens, {L['est_basis']}; check against the approved spend first): {L['launch_prompt']}")
