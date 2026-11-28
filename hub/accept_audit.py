"""M3-hub steps 13-15 for skill hand-ins: the blind audit + coverage launchers, applying their results, and the batch bars.

No model calls here. Step 13 writes two sandboxes per hand-in and prints the launch prompts (the hub launches them, after its cost check):
  WORK/audit/<person>_<NNN>/precision/  document + hub text + catalog + key, sidecar (labels removed), negatives + the fixed packet + TASK.md
  WORK/audit/<person>_<NNN>/coverage/   document + hub text + catalog + 3 units + TASK.md (never any key)
  WORK/audit/<person>_<NNN>/private.json  packet id -> label (never in a sandbox)
Step 14 (`apply`) reads precision/audit.json + coverage/coverage_reader.json, applies the per-file bar (errors <= audit_n // 40; 2+ in 40 ->
REJECT, re-entry only in a later batch with a fresh audit, C-031), masks every confirmed error (a root cause is required per error), writes
the canonical accepted key (links filled by lib) and updates the ledger. Step 15 (`batch_bars`) pools the accepted files."""
from __future__ import annotations

import collections
import csv
import glob
import json
import math
import os
import random
import re
import shutil
import sys
import time

HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator")); sys.path.insert(0, HUB)
import kitpaths as KP  # noqa: E402
import forms as F  # noqa: E402
import skill_key as SK  # noqa: E402

RULINGS = ("ok", "wrong_value", "unsupported", "wrong_slot", "wrong_owner", "quote_issue")
SIDE_HIDDEN = ("label", "convention")                      # the auditor sees values + quotes, not how the value was reached

PRECISION_TASK = """You are an independent, skeptical auditor of an answer key. You did not write it; nothing about how it was made is available.
Work ONLY inside this folder: `{sb}`. No git, no network, no other folders.
- The file: `{doc}` (its text, as the hub extracted it: `document.txt`; that text is the evidence).
- The catalog: `{cat}` (query it with python: tasks, sections, fields, types, closed options, link fields).
- The conventions: {conv} - read them first. A value the key places by one of these conventions is right for that slot (rule it ok).
- The key: `key.json` (+ `sidecar.csv` with each value's quote, `negatives.csv` = values a correct key must NOT hold).
- Your sample is FIXED: `precision_packet.json` ({n} values). Rule EVERY item: ok / wrong_value (give the right one) / unsupported /
  wrong_slot / wrong_owner / quote_issue, each with a quote from the file and a one-line reason.
  ok only if the file states exactly this value for this task, record, section and field (final decisions only: superseded, rejected,
  example or undecided values are not ok), or its full basis leaves no other possibility. A value resting on a system rule rather than the
  file's text is unsupported. Standing convention: a field naming another object holds that object's NAME when the file defines the code it
  uses. Values the catalog copies from the record's header (link fields) are not in your sample.
Write `audit.json`: {{"rulings": {{"<id>": {{"ruling", "quote", "reason", "correct"}}}}, "notes": "..."}}.
Reply briefly: counts per ruling and every non-ok item."""

COVERAGE_TASK = """You are a coverage reader. You never see any answer key.
Work ONLY inside this folder: `{sb}`. No git, no network, no other folders.
- The file: `{doc}` (its text, as the hub extracted it: `document.txt`; that text is the evidence).
- The catalog: `{cat}` (query it with python: tasks, sections, fields, types, closed options).
- The conventions: {conv} - read them first and write values where they place them.
- Units: `coverage_units.json` (3 units, each {{unit, title}}; a unit is the part of the text under that heading until the next heading).
  Later parts of the file can change earlier ones: write what this unit states (the comparison handles reversals).
For each unit write EVERY {module} catalog value the unit's text states: {{task (the catalog task NAME), record (as the file names it),
section, row, field, value (catalog form: dates YYYY-MM-DD, closed options exactly), quote}}. Implied values only where the text leaves no
other possibility. A field naming another object holds that object's NAME when the file defines the code it uses. Never put a value in a
field the catalog fills by copying it from the record's header (a link field).
Write `coverage_reader.json`: {{"<unit id>": [ ... values ... ]}}.
Reply briefly: values per unit."""


def adir(person, nnn):
    return os.path.join(KP.WORK, "audit", f"{person}_{nnn}")


def _csv(p):
    return list(csv.DictReader(open(p))) if p and os.path.exists(p) else []


def _write_csv(p, rows, cols=None):
    cols = cols or (list(rows[0].keys()) if rows else ["empty"])
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def _key_paths(d):
    k = glob.glob(os.path.join(d, "key", f"*__{KP.SUFFIX}.json"))[0]
    s = k[:-5]
    return {"key": k, "sidecar": s + "_sidecar.csv", "negatives": s + "_negatives.csv", "masked": s + "_masked.csv"}


def links(cat):
    out = set()
    for t in cat.tasks.values():
        for fid, f in t["files"].items():
            for sf, x in f["fields"].items():
                if x.get("mappingColumnDetails"):
                    out.add((t["name"], fid, sf))
    return out


# ------------------------------------------------------------------------------------------------ step 13
def audit_size(cshare, any_hold, contributor_accepted):
    why = [w for w, c in (("confirmed_share < 0.85", cshare < 0.85), ("a HOLD in steps 2-12", any_hold),
                          ("contributor's first 2 files", contributor_accepted < 2)) if c]
    return (80 if why else 40), (why or ["default"])


def precision_packet(side, n, cshare, seed):
    rnd = random.Random(seed)
    strata = collections.defaultdict(list)
    for r in side:
        strata[(r.get("label"), r["task"])].append(r)
    for k in sorted(strata):
        rnd.shuffle(strata[k])
    pick = []
    if cshare < 0.85:                                         # weighted (C-031): at least half from reviewed values when available
        rv = [r for k in sorted(strata) if k[0] in ("reviewed_kept", "pass2_only", "plan_only") for r in strata[k]]
        pick += rv[: n // 2]
        for r in pick:
            strata[(r.get("label"), r["task"])].remove(r)
    keys = sorted(strata); i = 0
    while len(pick) < min(n, len(side)) and any(strata.values()):
        k = keys[i % len(keys)]
        if strata[k]:
            pick.append(strata[k].pop())
        i += 1
    return pick


def coverage_units(plan, k, seed):
    with_facts = {f.get("section") or f.get("sid") for f in plan.get("facts") or []}
    secs = [s for s in plan["sections"] if s.get("title") and (s["id"] in with_facts or not with_facts)]
    rnd = random.Random(seed)
    pick = sorted(rnd.sample(secs, min(k, len(secs))), key=lambda s: plan["sections"].index(s))
    return [{"unit": s["id"], "title": s["title"]} for s in pick]


def prepare(d, side, hub_text, doc, person, nnn, n, why, cshare):
    base = adir(person, nnn)
    if os.path.isdir(base) and glob.glob(os.path.join(base, "*", "audit.json")) + glob.glob(os.path.join(base, "*", "coverage_reader.json")):
        raise SystemExit(f"{base} already holds audit results; refusing to overwrite (move them first)")
    shutil.rmtree(base, ignore_errors=True)
    kp = _key_paths(d)
    cat = SK.lib.catalog(KP.MODULE); lk = links(cat)
    side_nl = [r for r in side if (r["task"], r["file_id"], r["field"]) not in lk]
    seed = f"hub:{person}:{nnn}"
    reentry = os.environ.get("HUB_REENTRY_TAG", "").strip()      # 27 Nov (307 re-entry): a FRESH audit draws a new sample (reviewer)
    if reentry:
        seed += f":reentry:{reentry}"
    pick = precision_packet(side_nl, n, cshare, seed)
    pkt = [{"id": f"A{j:03d}", "task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": r.get("row", "0"),
            "field": r["field"], "value": r["value"]} for j, r in enumerate(pick)]
    priv = {p["id"]: {"label": r.get("label"), "value_kind": r.get("value_kind")} for p, r in zip(pkt, pick)}
    plan = json.load(open(os.path.join(d, "plan.json")))
    units = coverage_units(plan, 3, seed + ":units")
    out = {}
    for kind in ("precision", "coverage"):
        sb = os.path.join(base, kind); os.makedirs(sb)
        shutil.copy(doc, sb); open(os.path.join(sb, "document.txt"), "w").write(hub_text)
        shutil.copy(os.path.join(KP.CATALOGS, KP.CAT_FILE), os.path.join(sb, KP.CAT_FILE))
        # reviewer ruling 27 Nov: auditors carry the conventions (shared + the module's), as the readers do
        convs = [os.path.join(KP.CONVENTIONS_DIR, "CONVENTIONS.md")] + ([KP.MODULE_CONVENTIONS] if KP.MODULE_CONVENTIONS else [])
        for cp_ in convs:
            shutil.copy(cp_, sb)
        conv_s = " and ".join(f"`{os.path.basename(c)}`" for c in convs)
        if kind == "precision":
            shutil.copy(kp["key"], os.path.join(sb, "key.json"))
            _write_csv(os.path.join(sb, "sidecar.csv"), [{k: v for k, v in r.items() if k not in SIDE_HIDDEN} for r in side])
            if os.path.exists(kp["negatives"]):
                shutil.copy(kp["negatives"], os.path.join(sb, "negatives.csv"))
            json.dump(pkt, open(os.path.join(sb, "precision_packet.json"), "w"), indent=1, ensure_ascii=False)
            task = PRECISION_TASK.format(sb=sb, doc=os.path.basename(doc), n=len(pkt), cat=KP.CAT_FILE, conv=conv_s)
        else:
            json.dump(units, open(os.path.join(sb, "coverage_units.json"), "w"), indent=1, ensure_ascii=False)
            task = COVERAGE_TASK.format(sb=sb, doc=os.path.basename(doc), cat=KP.CAT_FILE, conv=conv_s, module=KP.MODULE)
        task += ("\n\nWrite any helper script or scratch file ONLY inside your audit folder ({sb}), never in a temp or scratch folder "
                 "elsewhere (reviewer ruling 27 Nov: shared scratch places are a channel between agents; reads outside your folder are "
                 "audited).").format(sb=sb)
        open(os.path.join(sb, "TASK.md"), "w").write(task + "\n")
        est = json.load(open(os.path.join(KP.CONFIG, "stage_estimates.json")))["stages"]
        stage = ("audit_80" if len(pkt) > 40 else "audit_40") if kind == "precision" else "coverage"
        out[kind] = {"sandbox": sb, "launch_prompt": f"Read {os.path.join(sb, 'TASK.md')} and do exactly what it says.",
                     "est_tokens": est[stage]["estimate"], "est_basis": f"batch-1 p90 of {stage} (n={est[stage]['n']})"}
    json.dump({"packet": priv, "units": units, "audit_n": len(pkt), "audit_n_why": why, "confirmed_share": cshare,
               "prepared": time.strftime("%Y-%m-%d %H:%M")}, open(os.path.join(base, "private.json"), "w"), indent=1)
    return out


# ------------------------------------------------------------------------------------------------ step 14
def unit_text(text, title, next_titles):
    lt = text.lower(); i = lt.find(title.lower()[:40])
    if i < 0:
        return ""
    j = min([x for x in (lt.find(t.lower()[:40], i + 1) for t in next_titles if t) if x > 0] or [len(text)])
    return text[i:j]


def coverage(reader, units, plan, side, negs, masked, lk):
    titles = [s.get("title", "") for s in plan["sections"]]
    nonlink = [r for r in side if (r["task"], r["file_id"], r["field"]) not in lk]
    all_key = {(r["task"], r["field"], F.fold(r["value"])) for r in nonlink}
    by_tf = collections.defaultdict(set)
    for r in nonlink:
        by_tf[(r["task"], r["field"])].add(F.fold(r["value"]))
    link_tf = {(t, f) for t, _s, f in lk}
    neg_tf, neg_surf = set(), collections.defaultdict(str)
    for r in negs:
        neg_tf.add((r.get("task"), r.get("field"))); neg_surf[(r.get("task"), r.get("field"))] += " " + F.fold(r.get("wrong_value_or_surface") or "")
    msk = set()
    for r in masked:
        msk |= {(r["task"], r["field"], F.fold(r.get("plan_value") or "")), (r["task"], r["field"], F.fold(r.get("pass2_value") or ""))}
        msk.add((r["task"], r["field"], "*"))
    out = {}; num = den = rnum = rden = 0
    for u in units:
        rv = {(x.get("task"), x.get("field"), F.fold(str(x.get("value")))) for x in reader.get(u["unit"]) or reader.get(u["title"]) or []}
        both = rv & all_key; gaps = []
        for t, f, v in sorted(rv - all_key):
            held = by_tf.get((t, f), set())
            cls = ("masked" if (t, f, v) in msk or (t, f, "*") in msk and not held else "reader_wrong_slot_link" if (t, f) in link_tf else
                   "trap_field" if (t, f) in neg_tf and (held or (v and v in neg_surf[(t, f)])) else "held_other_form" if held else "candidate")
            gaps.append({"task": t, "field": f, "value": v, "class": cls, "key_values_same_field": sorted(held)[:6]})
        c = collections.Counter(g["class"] for g in gaps)
        dd = len(rv) - c["masked"] - c["trap_field"] - c["reader_wrong_slot_link"]; nn = len(both) + c["held_other_form"]
        out[u["unit"]] = {"title": u["title"], "reader_values": len(rv), "both": len(both), "gaps": gaps,
                          "coverage_raw": round(len(both) / len(rv), 4) if rv else None, "coverage_adj": round(nn / dd, 4) if dd > 0 else None}
        num += nn; den += max(0, dd); rnum += len(both); rden += len(rv)
    out["_pooled"] = {"num": num, "den": den, "rnum": rnum, "rden": rden, "coverage_adj": round(num / den, 4) if den else None,
                      "coverage_raw": round(rnum / rden, 4) if rden else None}
    return out


def _drop_cells(key, cells):
    """cells: {(task, record, section, row, field)} -> the key without those values (empty rows / records removed)."""
    k = json.loads(json.dumps(key))
    for c in k.get("categories") or []:
        for t in c.get("tasks") or []:
            for r in t.get("records") or []:
                for sec, rows in list((r.get("files") or {}).items()):
                    new = []
                    for i, row in enumerate(rows):
                        row = {f: v for f, v in row.items() if (t.get("TaskName"), r["record_key"], sec, str(i), f) not in cells}
                        if row:
                            new.append(row)
                    if new:
                        r["files"][sec] = new
                    else:
                        del r["files"][sec]
            t["records"] = [r for r in t.get("records") or [] if r.get("files")]
        c["tasks"] = [t for t in c.get("tasks") or [] if t.get("records")]
    return k


AUDIT_FORBIDDEN = ("/hub/accepted/", "/datagen/", "/ground_truth/", "/work/", "/reconcile/", "/written/", "/plans/")


def audit_scan(base):
    """Reviewer ruling 27 Nov: the precision and coverage audit agents are scanned with the kit's marks. base/agents.json names their agent
    ids. A READ outside the agent's own audit folder (temp / harness places, the corpus, other audits) is a leak - for the key-blind coverage
    reader it REJECTs, for the precision reader it HOLDs; a Write/Edit outside is noted only (ruled for 127). Own tool-results are allowed."""
    import provenance as PV
    ap = os.path.join(base, "agents.json")
    if not os.path.exists(ap):
        return {"scanned": False}
    out = {"scanned": True}
    for role, aid in json.load(open(ap)).items():
        T = KP.find_transcript(aid)
        if T is None:
            out[role] = {"error": "no transcript"}; continue
        root = os.path.join(base, role)
        hits = PV.leakage_transcript(T, AUDIT_FORBIDDEN, allow_root=root) + PV.harness_reads(T)
        hits = [h for h in hits if h.get("tool") != "SubagentHandback"]
        writes, own = [], set()
        for line in open(T, errors="replace"):
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            for part in ((ev.get("message") or {}).get("content") or []) if isinstance((ev.get("message") or {}).get("content"), list) else []:
                if isinstance(part, dict) and part.get("type") == "tool_use":
                    s = json.dumps(part.get("input"), ensure_ascii=False)
                    for m in re.finditer(r"(?:cat\s*>|>>?|tee\s+(?:-a\s+)?)\s*((?:/private)?/tmp/[^\s\"'<>|;&]+)", s):
                        own.add(m.group(1)); writes.append(m.group(1))       # a file the agent writes itself (Bash heredoc / redirect)
                    if part.get("name") in ("Write", "Edit"):
                        fp = str((part.get("input") or {}).get("file_path") or "")
                        if fp and not fp.startswith(root):
                            writes.append(fp); own.add(fp)
        def foreign(h):                                   # a temp path the agent did not write itself, or any corpus path
            s = h.get("input") or ""
            if any(f in s for f in AUDIT_FORBIDDEN):
                return True
            tmp = re.findall(r"(?:/private)?/tmp/[^\s\"'<>|;&]+", s)
            return any(t.rstrip("/") not in own and not any(o.startswith(t.rstrip("/") + "/") for o in own) for t in tmp) or "/.claude/" in s
        reads = [h for h in hits if h.get("tool") not in ("Write", "Edit", "NotebookEdit") and foreign(h)]
        out[role] = {"read_hits": len(reads), "examples": [h["input"][:160] for h in reads[:3]], "writes_outside_noted": writes[:5]}
    return out


REPLAYABLE_RULES = ("", "C-031")          # masks the hand-in or this apply writes; any other rule is a post-accept ruling mask


def _cell(r):
    return (r["task"], r["record_key"], r["file_id"], str(r.get("row") or "0"), r["field"])


def post_accept_edits(out, base):
    """Logged post-accept edits on an accepted key (reviewer ruling 27 Nov, 139): ruling masks (rule other than ''/C-031), coverage-review
    adds (coverage_review_applied.json with applied items), and manual edits (a .bak file in the accepted folder)."""
    r = {"rule_masks": [], "coverage_review": False, "manual": []}
    if os.path.isdir(out):
        for m in glob.glob(os.path.join(out, "*_masked.csv")):
            if not m.endswith("_masked.csv"):
                continue
            r["rule_masks"] = [x for x in csv.DictReader(open(m)) if (x.get("rule") or "") not in REPLAYABLE_RULES]
        r["manual"] = sorted({os.path.basename(p).split(".bak", 1)[1].lstrip("-_") or "bak" for p in glob.glob(os.path.join(out, "*.bak*"))})
    ap = os.path.join(base, "coverage_review_applied.json")
    r["coverage_review"] = bool(os.path.exists(ap) and (json.load(open(ap)).get("applied") or []))
    r["any"] = bool(r["rule_masks"] or r["coverage_review"] or r["manual"])
    r["summary"] = {"rule_masks": sorted({x.get("rule") for x in r["rule_masks"]}), "coverage_review": r["coverage_review"], "manual": r["manual"]}
    return r


def apply(folder, person, root_causes=None, holds_cleared_by=None, batch="batch2", replay=False, manual_replayed_by=None):
    d = os.path.abspath(folder); nnn = os.path.basename(d); base = adir(person, nnn)
    rep_p = os.path.join(KP.WORK, "reports", f"{person}_{nnn}.json")
    pre = json.load(open(rep_p))
    findings = []
    if pre["verdict"] == "REFUSED":                       # step 0 (28 Nov): the hand-in did not match its pushed metadata
        return _final(person, nnn, "REFUSED", ["step 0 refused the hand-in: it does not match its pushed metadata"], {})
    if pre["verdict"] == "REJECT":
        return _final(person, nnn, "REJECT", ["steps 1-12 rejected the hand-in; see its report"], {})
    if pre["verdict"] == "HOLD" and not holds_cleared_by:
        return _final(person, nnn, "HOLD", ["steps 1-12 HOLDs are not cleared (pass --holds-cleared-by NAME)"], {})
    priv = json.load(open(os.path.join(base, "private.json")))
    ap, cp = os.path.join(base, "precision", "audit.json"), os.path.join(base, "coverage", "coverage_reader.json")
    if not (os.path.exists(ap) and os.path.exists(cp)):
        return _final(person, nnn, "HOLD", [f"audit results missing: {[p for p in (ap, cp) if not os.path.exists(p)]}"], {})
    pkt = {p["id"]: p for p in json.load(open(os.path.join(base, "precision", "precision_packet.json")))}
    rul = json.load(open(ap)).get("rulings") or {}
    miss = sorted(set(pkt) - set(rul)); bad = {i: r for i, r in rul.items() if r.get("ruling") not in RULINGS}
    if miss or bad:
        return _final(person, nnn, "HOLD", [f"audit incomplete: {len(miss)} items unruled, {len(bad)} rulings not in {RULINGS}"], {})
    errs = {i: r for i, r in rul.items() if r["ruling"] != "ok"}
    # reviewer ruling (i) (26-27 Nov): a quote_issue whose root cause is the CITATION TOOL (value right) is not an error and is never masked
    # the root cause must be MACHINE-set: the hand-in sidecar row's citation_flag, written by the citation tool (reviewer, 27 Nov)
    _kp0 = _key_paths(d)
    _flags = {(r["task"], r["record_key"], r["file_id"], str(r.get("row") or 0), r["field"]): (r.get("citation_flag") or "").strip()
              for r in csv.DictReader(open(_kp0["sidecar"]))} if os.path.exists(_kp0["sidecar"]) else {}
    reclassified = {}
    for i in list(errs):
        if errs[i]["ruling"] != "quote_issue":
            continue
        fl = _flags.get((pkt[i]["task"], pkt[i]["record"], pkt[i]["section"], str(pkt[i]["row"]), pkt[i]["field"]), "")
        if fl:
            reclassified[i] = f"citation defect (tool): {fl}"; errs.pop(i)
    # reviewer ruling 27 Nov (155): a finding against a standing convention the reader applied correctly is root-caused
    # "convention-applied": not an error and never masked
    rc = json.load(open(root_causes)) if root_causes else {}
    convention = {}
    for i in list(errs):
        if (rc.get(i) or "").strip().lower().startswith("convention-applied"):
            convention[i] = rc[i]; errs.pop(i)
    n = len(pkt); allowed = max(1, n // 40)
    facts = {"_handin": d, "audit_n": n, "precision_ok": n - len(errs), "precision_errors": len(errs), "errors_allowed": allowed,
             "reclassified_citation_defects": reclassified, "convention_applied": convention,
             "errors_by_label": dict(collections.Counter(priv["packet"][i]["label"] for i in errs)),
             "error_rate": round(len(errs) / n, 4) if n else None, "holds_cleared_by": holds_cleared_by}
    kp = _key_paths(d); key = json.load(open(kp["key"])); side = _csv(kp["sidecar"]); negs = _csv(kp["negatives"]); masked = _csv(kp["masked"])
    plan = json.load(open(os.path.join(d, "plan.json")))
    cat = SK.lib.catalog(KP.MODULE); lk = links(cat)
    cov = coverage(json.load(open(cp)), priv["units"], plan, side, negs, masked, lk)
    facts["coverage_adj"] = cov["_pooled"]["coverage_adj"]; facts["coverage_raw"] = cov["_pooled"]["coverage_raw"]
    facts["units_below_97"] = [(u, v["coverage_adj"]) for u, v in cov.items() if u != "_pooled" and v["coverage_adj"] is not None and v["coverage_adj"] < 0.97]
    facts["coverage_candidates"] = [dict(g, unit=u) for u, v in cov.items() if u != "_pooled" for g in v["gaps"] if g["class"] == "candidate"]
    facts["audit_scan"] = scan = audit_scan(base)
    if (scan.get("coverage") or {}).get("read_hits"):
        findings.append(f"coverage reader read outside its audit folder ({scan['coverage']['read_hits']} calls): a leak - REJECT")
    if (scan.get("precision") or {}).get("read_hits"):
        findings.append(f"precision auditor read outside its audit folder ({scan['precision']['read_hits']} calls): HOLD for the reviewer")
    if (scan.get("coverage") or {}).get("read_hits"):
        return _final(person, nnn, "REJECT", findings, facts)
    if (scan.get("precision") or {}).get("read_hits") and not holds_cleared_by:
        return _final(person, nnn, "HOLD", findings, facts)
    json.dump({"coverage": cov, "rulings": rul}, open(os.path.join(base, "result_detail.json"), "w"), indent=1, ensure_ascii=False)
    # reviewer ruling 2 (26 Nov): candidates count as misses; listed in their own file for a later hub ruling (no reader re-run needed)
    json.dump(facts["coverage_candidates"], open(os.path.join(base, "coverage_candidates.json"), "w"), indent=1, ensure_ascii=False)
    if len(errs) > allowed:
        findings.append(f"{len(errs)} audit errors in {n} (allowed {allowed}): rejected; re-entry only in a later batch with a fresh audit (C-031)")
        _ledger(person, nnn, plan, facts, "REJECT", batch, cov)
        return _final(person, nnn, "REJECT", findings, facts)
    no_rc = [i for i in errs if not (rc.get(i) or "").strip()]
    if no_rc:
        findings.append(f"root cause required for each audit error before it is masked: {no_rc}")
        return _final(person, nnn, "HOLD", findings, facts)
    if facts["coverage_candidates"]:
        findings.append(f"{len(facts['coverage_candidates'])} coverage gaps are candidates (reported; they count as misses in the batch bar)")
    # masks for the confirmed errors, then the canonical key with link copies filled by lib
    # reviewer ruling 27 Nov: a quote_issue is a citation defect with the value right (quote-only): counted, never masked
    vals = {i: r for i, r in errs.items() if r["ruling"] != "quote_issue"}
    facts["quote_only_kept"] = sorted(set(errs) - set(vals))
    # reviewer ruling 27 Nov (139): a re-run never silently overwrites logged post-accept edits
    out = os.path.join(KP.WORK, "accepted", f"{person}_{nnn}")
    pe = post_accept_edits(out, base)
    _hand = {_cell(x) for x in masked}                       # the hand-in's own masks are not post-accept edits
    pe["rule_masks"] = [m for m in pe["rule_masks"] if _cell(m) not in _hand]
    pe["any"] = bool(pe["rule_masks"] or pe["coverage_review"] or pe["manual"])
    pe["summary"]["rule_masks"] = sorted({x.get("rule") for x in pe["rule_masks"]})
    if pe["any"] and not replay:
        findings.append(f"the accepted key has logged post-accept edits {pe['summary']}: a re-run would overwrite them; pass "
                        "--replay-post-accept (replays ruling masks and coverage-review adds; manual edits must be redone by hand first and "
                        "named with --manual-replayed-by)")
        return _final(person, nnn, "HOLD", findings, facts)
    if pe["manual"] and not manual_replayed_by:
        findings.append(f"manual post-accept edits {pe['manual']} cannot be replayed automatically: redo them by hand after this run, then "
                        "re-run with --manual-replayed-by NAME")
        return _final(person, nnn, "HOLD", findings, facts)
    cells = {(pkt[i]["task"], pkt[i]["record"], pkt[i]["section"], str(pkt[i]["row"]), pkt[i]["field"]) for i in vals}
    carried = pe["rule_masks"]
    cells |= {_cell(m) for m in carried}
    facts["post_accept_replayed"] = {"rule_masks": len(carried), "coverage_review": pe["coverage_review"], "manual": pe["manual"],
                                     "manual_replayed_by": manual_replayed_by}
    key2 = _drop_cells(key, cells)
    side2 = [r for r in side if (r["task"], r["record_key"], r["file_id"], str(r.get("row", "0")), r["field"]) not in cells]
    gt, gerrs = SK.to_gt(key2, side2, os.path.basename(kp["key"]).replace(f"__{KP.SUFFIX}.json", ""))
    if gerrs or gt is None:
        findings.append(f"canonical key failed re-validation after masking: {gerrs[:5]}")
        return _final(person, nnn, "HOLD", findings, facts)
    os.makedirs(out, exist_ok=True)
    stem = os.path.basename(kp["key"])[:-5]
    canon = gt.to_json(); have = {(r["task"], r["record_key"], r["file_id"], str(r.get("row", "0")), r["field"]) for r in side2}
    copies = [{"task": t, "record_key": rk, "file_id": sec, "row": str(i), "field": f, "value": v, "label": "key_copy", "key_copy": "Y"}
              for t, rk, sec, i, f, v in SK.key_cells(canon) if (t, rk, sec, str(i), f) not in have]
    cols = (list(side[0].keys()) if side else ["task", "record_key", "file_id", "row", "field", "value", "label"])
    cols += [c for c in ("key_copy",) if c not in cols]
    _write_csv(os.path.join(out, stem + "_sidecar.csv"), side2 + copies, cols)
    facts["link_copies"] = len(copies)
    json.dump(canon, open(os.path.join(out, stem + ".json"), "w"), indent=1, ensure_ascii=False)
    if os.path.exists(kp["negatives"]):
        shutil.copy(kp["negatives"], os.path.join(out, stem + "_negatives.csv"))
    mcols = ["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value", "reason", "rule"]
    added = [{"task": pkt[i]["task"], "record_key": pkt[i]["record"], "file_id": pkt[i]["section"], "row": pkt[i]["row"],
              "field": pkt[i]["field"], "plan_value": pkt[i]["value"], "pass2_value": "",
              "reason": f"hub audit {i}: {errs[i]['ruling']}: {errs[i].get('reason', '')} | root cause: {rc[i]}", "rule": "C-031"} for i in vals]
    _write_csv(os.path.join(out, stem + "_masked.csv"), masked + added + [{c: m.get(c, "") for c in mcols} for m in carried], mcols)
    if pe["coverage_review"]:
        import coverage_review as CR
        skip = {(m["task"], m["record_key"], m["file_id"], m["field"]) for m in pe["rule_masks"]}
        facts["post_accept_replayed"]["coverage_review_applied"] = CR.apply(f"{person}_{nnn}", skip)[0]
    for f in glob.glob(os.path.join(d, "key", "*_datacard.json")):
        dc = json.load(open(f)); dc["hub"] = {"accepted": time.strftime("%Y-%m-%d"), **{k: facts[k] for k in ("audit_n", "precision_errors", "coverage_adj")}}
        json.dump(dc, open(os.path.join(out, os.path.basename(f)), "w"), indent=1)
    os.makedirs(os.path.join(KP.WORK, "accepted_texts"), exist_ok=True)
    shutil.copy(os.path.join(base, "precision", "document.txt"), os.path.join(KP.WORK, "accepted_texts", f"{person}_{nnn}.txt"))
    facts["values"] = len(side2); facts["masked"] = len(masked) + len(added); facts["accepted_dir"] = out
    _ledger(person, nnn, plan, facts, "ACCEPT", batch, cov)
    return _final(person, nnn, "ACCEPT", findings, facts)


def _ledger(person, nnn, plan, facts, verdict, batch, cov):
    p = os.path.join(KP.WORK, "accepted_ledger.json")
    led = json.load(open(p)) if os.path.exists(p) else []
    led = [e for e in led if not (e["person"] == person and e["file"] == nnn and e["batch"] == batch)]
    cl = plan.get("client") or {}
    asg = {}
    hp = facts.get("_handin")
    if hp and os.path.exists(os.path.join(hp, "assignment.json")):
        asg = json.load(open(os.path.join(hp, "assignment.json")))
    led.append({"person": person, "file": nnn, "batch": batch, "verdict": verdict, "client": cl.get("name"), "industry": cl.get("industry"),
                "handin": hp, "catalog_view": asg.get("catalog_view") or "full", "mix_tasks": asg.get("mix_tasks") or [],
                "source_type": asg.get("source_type"), "genre": asg.get("genre"), "format": asg.get("format"), "writer": asg.get("writer"),
                "tester_style": bool(asg.get("tester_style")), "density": asg.get("density"), "countries": asg.get("countries"),
                "audit_n": facts["audit_n"], "precision_ok": facts["precision_ok"], "precision_errors": facts["precision_errors"],
                "cov_num": cov["_pooled"]["num"], "cov_den": cov["_pooled"]["den"], "cov_rnum": cov["_pooled"]["rnum"], "cov_rden": cov["_pooled"]["rden"],
                "values": facts.get("values"), "masked": facts.get("masked"), "date": time.strftime("%Y-%m-%d")})
    json.dump(led, open(p, "w"), indent=1, ensure_ascii=False)


def _final(person, nnn, verdict, findings, facts):
    out = os.path.join(KP.WORK, "reports"); os.makedirs(out, exist_ok=True)
    r = {"verdict": verdict, "findings": findings, "facts": facts}
    json.dump(r, open(os.path.join(out, f"{person}_{nnn}_final.json"), "w"), indent=1, ensure_ascii=False, default=str)
    open(os.path.join(out, f"{person}_{nnn}_final.md"), "w").write(
        f"# hub accept (final): {person} / {nnn}: **{verdict}**\n\n" + "".join(f"- {x}\n" for x in findings) + "\nFacts: " + json.dumps(facts, default=str) + "\n")
    return r


# ------------------------------------------------------------------------------------------------ step 15
def wilson_lb(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def batch_bars(batch="batch2"):
    p = os.path.join(KP.WORK, "accepted_ledger.json")
    led = [e for e in (json.load(open(p)) if os.path.exists(p) else []) if e["batch"] == batch]
    acc = [e for e in led if e["verdict"] == "ACCEPT"]

    def pool(es):
        ok = sum(e["precision_ok"] for e in es); n = sum(e["audit_n"] for e in es)
        num = sum(e["cov_num"] for e in es); den = sum(e["cov_den"] for e in es)
        rn = sum(e["cov_rnum"] for e in es); rd = sum(e["cov_rden"] for e in es)
        v = sum(e.get("values") or 0 for e in es); m = sum(e.get("masked") or 0 for e in es)
        lb = wilson_lb(ok, n)
        return {"files": len(es), "precision": f"{ok}/{n}", "precision_rate": round(ok / n, 4) if n else None, "wilson_lb": round(lb, 4) if lb else None,
                "coverage_adj": round(num / den, 4) if den else None, "coverage_raw": round(rn / rd, 4) if rd else None,
                "masked_share": round(m / (v + m), 4) if v + m else None}

    a = pool(acc)
    passes = {"precision >= 0.990": a["precision_rate"] is not None and a["precision_rate"] >= 0.990,
              "coverage_adj >= 0.97": a["coverage_adj"] is not None and a["coverage_adj"] >= 0.97}
    rep = {"batch": batch, "accepted": a, "all_audited (reported)": pool(led), "rejected_files": [(e["person"], e["file"]) for e in led if e["verdict"] == "REJECT"],
           "bars": passes, "result": "PASS" if all(passes.values()) and acc else "FAIL",
           "per_contributor": {pp: pool([e for e in acc if e["person"] == pp]) for pp in sorted({e["person"] for e in acc})}}
    os.makedirs(os.path.join(KP.WORK, "reports"), exist_ok=True)
    json.dump(rep, open(os.path.join(KP.WORK, "reports", f"{batch}_bars.json"), "w"), indent=1)
    return rep
