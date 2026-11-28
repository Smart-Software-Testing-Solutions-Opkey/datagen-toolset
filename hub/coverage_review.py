"""hub coverage_review (reviewer ruling 27 Nov): coverage candidates that are real misses (class 1: stated, or implied with a stated basis)
go to a BLIND review in their own sandbox (document + catalog + candidate + quote); on "add" the value is applied to the accepted key
mechanically with sidecar label "coverage_added". Class 2 (unstated default) and class 3 (excluded by a convention) are not misses.

  make  <person>_<NNN> classes.json   -> hub/audit/<id>/coverage_review/{TASK.md, queue.json, document.txt, Core_HR.json}
  apply <person>_<NNN>                -> adds the "add" verdicts to hub/accepted/<id>/ (key json + sidecar), logs applied.json

classes.json: [{"unit", "task", "record", "section", "row", "field", "value", "quote", "class": 1|2|3, "why"}] - the hub's classification."""
from __future__ import annotations

import csv
import json
import os
import shutil
import sys

HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator")); sys.path.insert(0, HUB)
import kitpaths as KP  # noqa: E402

TASK = """You decide, blind, whether ONE file states values that its answer key may be missing. Work ONLY inside this folder:
`{sb}` (never read, list or reference any path outside it; print to stdout rather than writing temporary files).
- The file's text: document.txt. The catalog: {cat} (query with python: tasks, sections, field types, options). The conventions: {conv}.
- The queue: queue.json ({n} items). Each item names a task / record / section / row / field, a candidate value and the line a reader quoted.
Standing conventions: a value counts only if the file states it for that task, record, section and field, or its text leaves no other
possibility; a value that rests on a system rule or an unstated system default rather than the file's text is not stated. Final decisions
only. A field that names another object holds that object's NAME when the file defines the code. SLOT-MEANING: a value goes in a field only
if the text states the fact THAT field means by its catalog meaning. When the text fits two or more closed options and nothing decides
between them, it is not stated. A region, postcode, country or time zone inferred only from a place name is not stated. Open / TBC items are
not stated. The value must be a valid catalog value for the field (closed options exactly as the catalog spells them).
Write verdicts.json: {{"<id>": {{"verdict": "add" | "no", "value": <the exact catalog value to add, for add>, "quote": <text copied
verbatim from document.txt that states it>, "reason": <one line>}}}} for EVERY id. Reply briefly: counts and the items you were least sure of.
No git, no network.
"""


def _adir(fid):
    return os.path.join(KP.WORK, "audit", fid)


def make(fid, classes_path):
    person, nnn = fid.rsplit("_", 1)
    items = [x for x in json.load(open(classes_path)) if int(x.get("class", 0)) == 1]
    bad = [x for x in items if not str(x.get("section") or "").strip() or ";" in str(x.get("record") or "")
           or "(each" in str(x.get("record") or "").lower()]
    if bad:        # 27 Nov (132/144): a blank section was written to the key as a 'null' section; a grouped record became one bogus record
        raise SystemExit(f"class-1 items need one record and its catalog section each: {[(x.get('record'), x.get('field')) for x in bad]}")
    sb = os.path.join(_adir(fid), "coverage_review")
    if os.path.exists(os.path.join(sb, "verdicts.json")):
        raise SystemExit(f"{sb} already holds verdicts; refusing to rebuild")
    os.makedirs(sb, exist_ok=True)
    shutil.copy(classes_path, os.path.join(_adir(fid), "coverage_classes.json"))
    acc = os.path.join(KP.WORK, "accepted", fid)
    doc = os.path.join(acc, "document.txt") if os.path.exists(os.path.join(acc, "document.txt")) else None
    if doc is None:
        doc = os.path.join(_adir(fid), "coverage", "document.txt")
    shutil.copy(doc, os.path.join(sb, "document.txt"))
    shutil.copy(os.path.join(KP.CATALOGS, KP.CAT_FILE), os.path.join(sb, KP.CAT_FILE))
    q = [{"id": f"V{i:03d}", **{k: x.get(k) for k in ("task", "record", "section", "row", "field", "value", "quote")}} for i, x in enumerate(items)]
    json.dump(q, open(os.path.join(sb, "queue.json"), "w"), indent=1, ensure_ascii=False)
    convs = [os.path.join(KP.CONVENTIONS_DIR, "CONVENTIONS.md")] + ([KP.MODULE_CONVENTIONS] if KP.MODULE_CONVENTIONS else [])
    for cp_ in convs:
        shutil.copy(cp_, sb)
    open(os.path.join(sb, "TASK.md"), "w").write(TASK.format(sb=sb, n=len(q), cat=KP.CAT_FILE,
                                                            conv=" and ".join(os.path.basename(c) for c in convs)))
    print(f"LAUNCH coverage_review ({len(q)} items): Read {os.path.join(sb, 'TASK.md')} and do exactly what it says.")
    return sb


def apply(fid, skip_cells=None):
    """skip_cells: (task, record, section, field) a later ruling masked - never re-added on a replay (27 Nov)."""
    person, nnn = fid.rsplit("_", 1)
    sb = os.path.join(_adir(fid), "coverage_review")
    q = {x["id"]: x for x in json.load(open(os.path.join(sb, "queue.json")))}
    v = json.load(open(os.path.join(sb, "verdicts.json")))
    acc = os.path.join(KP.WORK, "accepted", fid)
    kp = os.path.join(acc, f"{nnn}__{KP.SUFFIX}.json"); sp = os.path.join(acc, f"{nnn}__{KP.SUFFIX}_sidecar.csv")
    key = json.load(open(kp)); side = list(csv.DictReader(open(sp))); cols = list(side[0].keys())
    text = open(os.path.join(sb, "document.txt")).read()
    norm = lambda s: " ".join(str(s or "").split())
    applied, skipped = [], []
    for i, x in q.items():
        r = v.get(i) or {}
        if r.get("verdict") != "add":
            continue
        if skip_cells and (x["task"], x["record"], x.get("section"), x["field"]) in skip_cells:
            skipped.append((i, "masked by a later ruling")); continue
        if not str(x.get("section") or "").strip():
            skipped.append((i, "no section")); continue
        if norm(r.get("quote")) not in norm(text):
            skipped.append((i, "quote not verbatim in document.txt")); continue
        task = next((t for c in key["categories"] for t in c["tasks"] if t["TaskName"] == x["task"]), None)
        if task is None:
            cat = key["categories"][0]; task = {"TaskName": x["task"], "records": []}; cat["tasks"].append(task)
        rec = next((rr for rr in task["records"] if rr["record_key"] == x["record"]), None)
        if rec is None:
            rec = {"record_key": x["record"], "files": {}}; task["records"].append(rec)
        rows = rec["files"].setdefault(x["section"], [])
        rname = str(x.get("row") or "").strip()
        if rname.isdigit() or not rname:
            ri = max(0, int(rname) - 1) if rname else 0
        else:                                                    # 27 Nov (153): a reader's row NAME resolves to the row carrying it
            hits = [j for j, rw in enumerate(rows) if any(norm(v).lower() == norm(rname).lower() for v in rw.values())]
            if not hits and len(rows) <= 1 and norm(rname).lower() == norm(x["record"]).lower():
                hits = [0]                                       # the reader named the record itself on a one-row section (s1_118)
            if len(hits) != 1:
                skipped.append((i, f"row name {rname!r} matches {len(hits)} rows")); continue
            ri = hits[0]
        while len(rows) <= ri:
            rows.append({})
        newv = r.get("value") or x["value"]
        if rows[ri].get(x["field"]) not in (None, ""):
            if norm(rows[ri][x["field"]]) == norm(newv):
                applied.append(i); continue                      # idempotent re-apply: already holds this value
            skipped.append((i, f"slot already holds {rows[ri][x['field']]!r}")); continue
        rows[ri][x["field"]] = r.get("value") or x["value"]
        row = {c: "" for c in cols}
        row.update(task=x["task"], record_key=x["record"], file_id=x["section"], row=str(ri), field=x["field"], value=rows[ri][x["field"]],
                   label="coverage_added", value_kind="literal", scope="record", quote=r.get("quote") or "", surface=r.get("value") or x["value"])
        side.append(row); applied.append(i)
    json.dump(key, open(kp, "w"), indent=1, ensure_ascii=False)
    with open(sp, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(side)
    json.dump({"applied": applied, "skipped": skipped}, open(os.path.join(_adir(fid), "coverage_review_applied.json"), "w"), indent=1)
    print(f"{fid}: applied {len(applied)}, skipped {len(skipped)} {skipped[:3]}")
    return applied, skipped


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "apply":
        apply(sys.argv[2])
