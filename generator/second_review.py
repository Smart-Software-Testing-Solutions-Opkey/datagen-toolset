"""Kit M2 (reviewer ruling 26 Nov): emit's two mechanical fails go to a SECOND blind review automatically, as batch 1 did by hand.

  duplicate partial rows (C-018)  -> reconcile/NNN/dup_queue.json -> blind review (merge / distinct) -> dup_apply
  key value = a planned negative  -> reconcile/NNN/negcheck_queue.json -> blind review (keep / drop / mask) -> negcheck_apply
An apply returns {"ok": True} or {"halt": why}: the file halts only when the review's OWN output fails (a missing verdict, an unknown verdict,
a keep / distinct without a quote found in the text, or duplicates the review did not settle)."""
from __future__ import annotations

import csv
import glob
import json
import os

import forms as F
import kitpaths as _KP

ROOT = _KP.WORK


def _stem(n):
    return glob.glob(os.path.join(ROOT, "ground_truth", f"{n}_*__{_KP.SUFFIX}.json"))[0][:-5]


def _text(n):
    return F.fold(open(os.path.join(ROOT, "checks", n, "extract.txt")).read())


def _doc_path(n):
    import glob as _g
    d = _g.glob(os.path.join(ROOT, "docs", f"{n}_*.xlsx"))
    return d[0] if d else None


def _quote_ok(q, tf, n=None):
    import re as _re          # a quote from two places: " || " or an ellipsis " ... " between verbatim parts (27 Nov, 123 negcheck)
    parts = [x for x in _re.split(r" \|\| | \.\.\. | … ", q or "") if x.strip()]
    if bool(parts) and all(F.present(x, tf) for x in parts):
        return True
    import quote_cells as QC                                 # xlsx: ' | ' parts that are each a whole cell (ruling 27 Nov, option A)
    return QC.cell_parts_ok(q, _doc_path(n)) if n else False


def _rows(p):
    return list(csv.DictReader(open(p))) if os.path.exists(p) else []


def _write(p, rows, cols):
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)


def duplicates(key, allowed=()):
    out = []
    for c in key["categories"]:
        for t in c["tasks"]:
            for r in t["records"]:
                for sec, rows in r["files"].items():
                    for b, rb in enumerate(rows):
                        for a in range(b):
                            ra = rows[a]
                            if all(ra.get(f) in (None, v) for f, v in rb.items()) or all(rb.get(f) in (None, v) for f, v in ra.items()):
                                k = (t["TaskName"], r["record_key"], sec, a, b)
                                if list(k) not in [list(x) for x in allowed]:
                                    out.append(k)
                                break
    return out


def dup_queue(n):
    key = json.load(open(_stem(n) + ".json"))
    rows_of = {(t["TaskName"], r["record_key"], s): rs for c in key["categories"] for t in c["tasks"] for r in t["records"] for s, rs in r["files"].items()}
    q = [{"id": f"D{i:03d}", "task": t, "record": rk, "section": s, "row_a": a, "row_b": b, "values_a": rows_of[(t, rk, s)][a],
          "values_b": rows_of[(t, rk, s)][b]} for i, (t, rk, s, a, b) in enumerate(duplicates(key))]
    json.dump(q, open(os.path.join(ROOT, "reconcile", n, "dup_queue.json"), "w"), indent=1, ensure_ascii=False)
    return len(q)


def _check_verdicts(q, v, allowed, tf, needs_quote, n=None):
    errs = []
    for it in q:
        x = v.get(it["id"])
        if not isinstance(x, dict) or x.get("verdict") not in allowed:
            errs.append(f"{it['id']}: verdict missing or not one of {allowed}")
        elif x["verdict"] in needs_quote and not _quote_ok(x.get("quote"), tf, n):
            errs.append(f"{it['id']}: '{x['verdict']}' needs a quote found in the text")
    return errs


def dup_apply(n):
    q = json.load(open(os.path.join(ROOT, "reconcile", n, "dup_queue.json")))
    v = json.load(open(os.path.join(ROOT, "reconcile", n, "dup_verdicts.json")))
    v = v.get("verdicts", v)
    errs = _check_verdicts(q, v, ("merge", "distinct"), _text(n), ("distinct",), n)
    if errs:
        return {"halt": "dup review output fails: " + "; ".join(errs[:5])}
    stem = _stem(n); key = json.load(open(stem + ".json")); side = _rows(stem + "_sidecar.csv")
    cols = list(side[0].keys()) if side else ["task", "record_key", "file_id", "row", "field", "value"]
    distinct = [[it["task"], it["record"], it["section"], it["row_a"], it["row_b"]] for it in q if v[it["id"]]["verdict"] == "distinct"]
    # merge from the highest row down, so earlier indexes stay valid
    for it in sorted([x for x in q if v[x["id"]]["verdict"] == "merge"], key=lambda x: -x["row_b"]):
        for c in key["categories"]:
            for t in c["tasks"]:
                if t["TaskName"] != it["task"]:
                    continue
                for r in t["records"]:
                    if r["record_key"] != it["record"]:
                        continue
                    rows = r["files"][it["section"]]; a, b = it["row_a"], it["row_b"]
                    for f, val in rows[b].items():
                        rows[a].setdefault(f, val)
                    del rows[b]
        new = []
        for s in side:
            if (s["task"], s["record_key"], s["file_id"]) == (it["task"], it["record"], it["section"]):
                ri = int(s.get("row") or 0)
                if ri == it["row_b"]:
                    if any(x for x in side if (x["task"], x["record_key"], x["file_id"], int(x.get("row") or 0), x["field"]) ==
                           (it["task"], it["record"], it["section"], it["row_a"], s["field"])):
                        continue                                  # the merged row already holds this field
                    s = dict(s, row=str(it["row_a"]))
                elif ri > it["row_b"]:
                    s = dict(s, row=str(ri - 1))
            new.append(s)
        side = new
    json.dump(key, open(stem + ".json", "w"), indent=1, ensure_ascii=False)
    _write(stem + "_sidecar.csv", side, cols)
    json.dump(distinct, open(os.path.join(ROOT, "reconcile", n, "dup_distinct.json"), "w"), indent=1)
    left = duplicates(key, distinct)
    if left:
        return {"halt": f"duplicate partial rows remain after the review: {left[:4]}"}
    return {"ok": True, "merged": sum(1 for it in q if v[it["id"]]["verdict"] == "merge"), "distinct": len(distinct)}


def negcheck_apply(n):
    q = json.load(open(os.path.join(ROOT, "reconcile", n, "negcheck_queue.json")))
    v = json.load(open(os.path.join(ROOT, "reconcile", n, "negcheck_verdicts.json")))
    v = v.get("verdicts", v)
    errs = _check_verdicts(q, v, ("keep", "drop", "mask"), _text(n), ("keep",), n)
    if errs:
        return {"halt": "negcheck review output fails: " + "; ".join(errs[:5])}
    hit = {(it["task"], it["record"], it["section"], str(it.get("row", 0)), it["field"]): (v[it["id"]]["verdict"], it, v[it["id"]])
           for it in q if v[it["id"]]["verdict"] != "keep"}
    stem = _stem(n)
    if hit:
        key = json.load(open(stem + ".json"))
        for c in key["categories"]:
            for t in c["tasks"]:
                for r in t["records"]:
                    for fid, rows in r["files"].items():
                        for i, row in enumerate(rows):
                            for f in list(row):
                                if (t["TaskName"], r["record_key"], fid, str(i), f) in hit:
                                    row.pop(f)
        json.dump(key, open(stem + ".json", "w"), indent=1, ensure_ascii=False)
        side = _rows(stem + "_sidecar.csv")
        _write(stem + "_sidecar.csv", [s for s in side if (s["task"], s["record_key"], s["file_id"], str(s.get("row") or 0), s["field"]) not in hit],
               list(side[0].keys()))
        m = _rows(stem + "_masked.csv")
        mcols = list(m[0].keys()) if m else ["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value"]
        for (t, rk, fid, row, f), (verdict, it, x) in hit.items():
            if verdict == "mask":
                m.append({"task": t, "record_key": rk, "file_id": fid, "row": row, "field": f, "plan_value": (it.get("candidates") or [""])[0],
                          "pass2_value": ""})
        _write(stem + "_masked.csv", m, mcols)
    c = {k: sum(1 for it in q if v[it["id"]]["verdict"] == k) for k in ("keep", "drop", "mask")}
    return {"ok": True, **c}
