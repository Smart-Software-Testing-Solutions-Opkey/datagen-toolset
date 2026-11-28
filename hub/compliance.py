"""hub compliance <person>_<NNN> [--work DIR]: one PASS/FAIL line per hand-in that the 27 Nov changes are followed (user instruction via
the reviewer). Mechanical, read-only; the hub's own report and audit folders are read where they exist.

Items: kit version | plan validator (names whole-word + compound, skeleton marks, generic codes) | writer (unlisted person-like names,
domain-made names) | rendered-text name screen | argus retries | emit (drop rules, removed-negative vs key, link-field rule) | judge sandbox
| leak scan | citations (fill, verbatim, span=surface) | page/slide/sheet/cell/email_no fill | coverage (candidates classified, added)."""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import sys

HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator")); sys.path.insert(0, HUB)
import kitpaths as KP  # noqa: E402


def _norm(s):
    return " ".join(str(s or "").split())


def person_like(text, allowed):
    """Titlecase word pairs that look like person names, absent from the brief and plan (allowed): candidates only, for a human look."""
    import banned_hash as BH
    out = set()
    for m in re.finditer(r"\b([A-Z][a-z]{2,})[ ]+([A-Z][a-z]{2,})\b", text):
        a, b = m.group(1), m.group(2)
        if BH.is_common(a) or BH.is_common(b):
            continue
        if m.group(0).lower() in allowed:
            continue
        out.add(m.group(0))
    return sorted(out)


def domain_made(text, allowed=""):
    """A Titlecase name built from an e-mail domain label ('Tallowmere Line' from tallowmereline.example)."""
    labels = {m.group(1).lower() for m in re.finditer(r"@([a-z0-9-]+)\.", text)}
    hits = []
    for lab in labels:
        core = lab.replace("-", "")
        for m in re.finditer(r"\b([A-Z][a-z]+)\s+([A-Z][a-z]+)\b", text):
            if (m.group(1) + m.group(2)).lower() == core and m.group(0).lower() not in allowed:
                hits.append(m.group(0))
    return sorted(set(hits))


def line(fid, work):
    person, nnn = fid.rsplit("_", 1)
    d = os.path.join(work, "datagen", nnn); hubw = KP.WORK
    items = []
    dc = glob.glob(os.path.join(d, "key", "*_datacard.json"))
    items.append(("kit", json.load(open(dc[0])).get("skill_version", "?") if dc else "?"))
    import planner as PL, banned_hash as BH, overlap as O
    plan = json.load(open(os.path.join(work, "plans", f"{nnn}.plan.json")))
    if (plan.get("catalog_view") or "full") in ("names_only", "mix"):      # intent arms (27 Nov): their own identity + layout screens
        import intent as I
        errs = I.IC.identity_errors(plan, set(I.places())) + [f"held-out layout mark {sk!r}" for _k, sk in O.plan_skeleton_hits(plan)]
    else:
        errs = PL.validate(plan)
    nm = [e for e in errs if "name" in e]; sk = [e for e in errs if "layout mark" in e]; gc = [e for e in errs if "code" in e]
    items.append(("plan", f"{'PASS' if not errs else 'FAIL'} names {len(nm)} / skeleton {len(sk)} / codes {len(gc)}"))
    text = open(os.path.join(work, "checks", nnn, "extract.txt")).read()
    allowed = (open(os.path.join(work, "plans", f"{nnn}.brief.md")).read() + json.dumps(plan)).lower()
    pl = person_like(text, allowed); dm = domain_made(text, allowed)
    items.append(("writer", f"{'PASS' if not dm else 'FAIL'} domain-made {len(dm)} {dm[:2]} / person-like (look) {len(pl)} {pl[:3]}"))
    ew, cw = BH.earlier_in_text(text), BH.compound_in_text(text)
    items.append(("name screen", f"{'PASS' if not ew and not cw else 'FAIL'} whole-word {len(ew)} / compound {len(cw)}"))
    wl = os.path.join(work, "written", nnn, "writer.log")
    if os.path.exists(wl):
        att = [json.loads(l).get("attempts", 1) for l in open(wl) if l.strip().startswith("{")]
        items.append(("argus", f"sections {len(att)} / retries {sum(a - 1 for a in att)} / max {max(att) if att else 0}"))
    st = json.load(open(os.path.join(work, "state", f"{nnn}.json")))
    rep = os.path.join(hubw, "reports", f"{fid}.json")
    fin = json.load(open(rep))["findings"] if os.path.exists(rep) else []
    s10 = [f for f in fin if f["step"] == 10]; s6 = [f for f in fin if f["step"] == 6]
    side0 = list(csv.DictReader(open(glob.glob(os.path.join(d, "key", "*_sidecar.csv"))[0])))
    negs = list(csv.DictReader(open(glob.glob(os.path.join(d, "key", "*_negatives.csv"))[0]))) if glob.glob(os.path.join(d, "key", "*_negatives.csv")) else []
    import lib
    tn = {tid: t["name"].strip() for tid, t in lib.catalog(KP.MODULE).tasks.items()}
    recs = {(r["task"], r["record_key"]) for r in side0}
    vals = {(r["task"], r["field"], r["value"]) : r["record_key"] for r in side0}
    rc = []
    for x in negs:
        if (x.get("kind") or "") != "removed":
            continue
        t = tn.get(x.get("task"), x.get("task"))
        if (t, x.get("field"), x.get("wrong_value_or_surface")) in vals:      # the key holds the removed value
            rc.append((t, x.get("record")))
    items.append(("emit", f"{'PASS' if not s10 and not s6 and not rc else 'FAIL'} drop-rules {len(s10)} / removed-vs-key {len(rc)} / link {len(s6)}"))
    jr = (st["steps"].get("judge_review") or {}).get("sandbox", "")
    items.append(("judge sandbox", "PASS" if (not jr or jr.endswith("_judge")) else f"FAIL {os.path.basename(jr)}"))
    leaks = [p for p in glob.glob(os.path.join(work, "checks", nnn, "leakage_*.json")) if json.load(open(p))]
    items.append(("leak scan", f"{'PASS' if not leaks else 'FAIL'} {len(leaks)} files with hits"))
    side = list(csv.DictReader(open(glob.glob(os.path.join(d, "key", "*_sidecar.csv"))[0])))
    tgt = [r for r in side if (r.get("value_kind") or "") != "composed" and str(r.get("key_copy") or "").lower() not in ("y", "yes", "true", "1")]
    have = [r for r in tgt if r.get("evidence_quote")]
    nt = _norm(text)
    verb = [r for r in have if _norm(r["evidence_quote"]) in nt]
    sp = [r for r in tgt if r.get("char_start")]
    eq = [r for r in sp if text[int(r["char_start"]):int(r["char_end"])] == r.get("surface")]
    pct = lambda a, b: f"{100 * a / b:.1f}%" if b else "-"
    items.append(("citations", f"fill {pct(len(have), len(tgt))} / verbatim {pct(len(verb), len(have))} / span=surface {pct(len(eq), len(sp))}"))
    ext = os.path.basename(glob.glob(os.path.join(work, "docs", f"{nnn}_*"))[0]).rsplit(".", 1)[-1]
    col = {"pdf": "page", "pptx": "slide", "xlsx": "cell", "eml": "email_no"}.get(ext)
    items.append(("location", f"{ext} {col} {pct(sum(1 for r in tgt if r.get(col)), len(tgt))}" if col else f"{ext} (page after upload)"))
    cc = os.path.join(KP.WORK, "coverage_classes", f"{fid}.json")
    fp = os.path.join(hubw, "reports", f"{fid}_final.json")
    cand = len(json.load(open(fp))["facts"].get("coverage_candidates") or []) if os.path.exists(fp) else None
    added = sum(1 for r in side if r.get("label") == "coverage_added")
    acc = os.path.join(hubw, "accepted", fid, f"{nnn}__{KP.SUFFIX}_sidecar.csv")
    if os.path.exists(acc):
        added = sum(1 for r in csv.DictReader(open(acc)) if r.get("label") == "coverage_added")
    items.append(("coverage", f"candidates {cand if cand is not None else '-'} / classified {'yes' if os.path.exists(cc) or not cand else 'NO'} / added {added}"))
    return f"{fid} | " + " | ".join(f"{k}: {v}" for k, v in items)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub compliance"); ap.add_argument("ids", nargs="+"); ap.add_argument("--work", required=True)
    a = ap.parse_args()
    for i in a.ids:
        print(line(i, os.path.expanduser(a.work)))
