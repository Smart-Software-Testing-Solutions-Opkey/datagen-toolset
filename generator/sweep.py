"""Option-choice sweep (reviewer, 25 Nov): every closed-option cell of a final key goes to a sandboxed reader who decides whether the file's
text picks this option over the field's other catalog options. Not decided -> MASK. packet(nnn) / apply(nnn)."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import csv, glob, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK


def closed_options():
    """Closed options per (task NAME, section, field) - per task, since the same section/field name can be a dropdown in one task and a
    String in another (Legal Entity Registration Code: Manage Legal Jurisdictions vs Manage Legal Entity; sweep 25 Nov)."""
    import lib
    cat = lib.GT("t", _KP.MODULE, "t", "t", "t").cat
    out = {}
    for t in cat.tasks.values():
        for fid, fd in t["files"].items():
            for sf, x in fd["fields"].items():
                o = x.get("options")
                if o and len(o) >= 2:
                    out[(t["name"].strip(), fid, sf)] = o
    return out


def _stem(nnn):
    return glob.glob(os.path.join(ROOT, "ground_truth", f"{nnn}_*__{_KP.SUFFIX}.json"))[0][:-5]


def packet(nnn):
    opts = closed_options(); out = []
    for i, r in enumerate(csv.DictReader(open(_stem(nnn) + "_sidecar.csv"))):
        if r.get("key_copy") == "Y" or r["label"] == "masked" or (r["task"], r["file_id"], r["field"]) not in opts:
            continue
        out.append({"id": f"C{len(out):03d}", "task": r["task"], "record": r["record_key"], "section": r["file_id"], "row": r["row"],
                    "field": r["field"], "value": r["value"], "options": opts[(r["task"], r["file_id"], r["field"])], "key_quote": r.get("quote") or ""})
    os.makedirs(os.path.join(ROOT, "audit", "sweep_option_choice"), exist_ok=True)     # kit M4: never pre-created in a fresh WORK
    json.dump(out, open(os.path.join(ROOT, "audit", "sweep_option_choice", f"{nnn}_packet.json"), "w"), indent=1, ensure_ascii=False)
    return out


def apply(nnn):
    """Mask every cell the reader ruled not_decided (or wrong) in the key, sidecar and _masked.csv; update the summary shares."""
    pk = {p["id"]: p for p in json.load(open(os.path.join(ROOT, "audit", "sweep_option_choice", f"{nnn}_packet.json")))}
    v = json.load(open(os.path.join(ROOT, "audit", "sweep_option_choice", f"{nnn}_sweep.json")))
    v = v.get("verdicts", v)
    hits = [pk[k] for k, x in v.items() if k in pk and x.get("verdict") != "decided"]
    stem = _stem(nnn); k = json.load(open(stem + ".json")); masked = []
    for h in hits:
        for c in k["categories"]:
            for t in c["tasks"]:
                if t["TaskName"] != h["task"]:
                    continue
                for r in t["records"]:
                    if r["record_key"] != h["record"]:
                        continue
                    rows = r["files"].get(h["section"]) or []
                    ri = int(h["row"] or 0)
                    if ri < len(rows) and rows[ri].get(h["field"]) == h["value"]:
                        del rows[ri][h["field"]]
                        masked.append({"task": h["task"], "record_key": h["record"], "file_id": h["section"], "row": ri, "field": h["field"],
                                       "plan_value": h["value"], "pass2_value": h["value"]})
    json.dump(k, open(stem + ".json", "w"), indent=1, ensure_ascii=False)
    mp = stem + "_masked.csv"; cols = ["task", "record_key", "file_id", "row", "field", "plan_value", "pass2_value"]
    rows = list(csv.DictReader(open(mp))) if os.path.exists(mp) else []
    with open(mp, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader(); [w.writerow(r) for r in rows + masked]
    side = stem + "_sidecar.csv"; srows = list(csv.DictReader(open(side))); scols = list(srows[0].keys())
    keyset = {(m["task"], m["record_key"], m["file_id"], str(m["row"]), m["field"]) for m in masked}
    for r in srows:
        if (r["task"], r["record_key"], r["file_id"], str(r["row"]), r["field"]) in keyset and r.get("key_copy") != "Y":
            r["label"] = "masked"
    with open(side, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=scols); w.writeheader(); [w.writerow(r) for r in srows]
    sp = os.path.join(ROOT, "reconcile", nnn, "summary.json"); sm = json.load(open(sp)); f = sm["final"]
    for m in masked:
        lab = next((r["label"] for r in srows if (r["task"], r["record_key"], r["file_id"], str(r["row"]), r["field"]) ==
                    (m["task"], m["record_key"], m["file_id"], str(m["row"]), m["field"])), None)
    f["masked"] = f.get("masked", 0) + len(masked); f["confirmed"] = max(0, f["confirmed"] - len(masked))
    tot = sum(x for kk, x in f.items() if kk != "dropped")
    sm["confirmed_share"] = round((f["confirmed"] + f.get("convention", 0)) / tot, 4); sm["masked_share"] = round(f["masked"] / tot, 4)
    sm["option_sweep"] = {"cells": len(pk), "masked": len(masked), "items": masked}
    json.dump(sm, open(sp, "w"), indent=1)
    return {"cells": len(pk), "masked": len(masked), "examples": masked[:5]}
