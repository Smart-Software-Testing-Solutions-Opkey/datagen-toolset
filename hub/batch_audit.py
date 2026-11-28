"""Pooled batch audit vs the bar (reviewer, 25 Nov): precision >= 99.5% with Wilson LB >= 98.5%, no file > 1 error in 40; coverage pooled
>= 97%, every unit < 97% gets its gaps supplied and reported."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'generator'))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import collections, glob, json, math, os
ROOT = _KP.WORK
files = [f["file_no"] for f in json.load(open(os.path.join(_KP.CONFIG, "batch1.json")))["files"]]


def wilson_lb(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


ok = tot = num = den = 0; per = {}; low_units = []; rnum_raw = [0, 0]; trap_excl = []
for n in files:
    a = glob.glob(os.path.join(ROOT, "audit", f"{n}_precision", f"{n}_audit.json"))
    c = os.path.join(ROOT, "audit", "pilot", f"{n}_coverage_compare.json")
    e = {}
    if a:
        r = json.load(open(a[0]))["rulings"]
        k = sum(v["ruling"] == "ok" for v in r.values()); ok += k; tot += len(r); e["precision_errors"] = len(r) - k
    if os.path.exists(c):
        adj = json.load(open(c)).get("adjusted") or {}
        if "_pooled" in adj:
            num += adj["_pooled"]["num"]; den += adj["_pooled"]["den"]; e["coverage"] = adj["_pooled"]["coverage_adj"]
            e["coverage_raw"] = adj["_pooled"].get("coverage_raw")
            cmp_ = json.load(open(c))["compare"]; rnum_raw[0] += sum(v["both"] for v in cmp_.values()); rnum_raw[1] += sum(v["reader_values"] for v in cmp_.values())
            trap_excl.extend((n, u, g["task"], g["field"], g["value"]) for u, gs in json.load(open(c))["gaps"].items() for g in gs if g["class"] == "trap_field")
            low_units += [(n, u, v["coverage_adj"]) for u, v in adj.items() if u != "_pooled" and v["coverage_adj"] is not None and v["coverage_adj"] < 0.97]
    if e:
        per[n] = e
lb = wilson_lb(ok, tot)
rep = {"precision": f"{ok}/{tot}", "precision_rate": round(ok / tot, 4) if tot else None, "wilson_lb": round(lb, 4) if lb else None,
       "files_over_1_error": [n for n, e in per.items() if e.get("precision_errors", 0) > 1],
       "coverage_pooled": round(num / den, 4) if den else None, "coverage_pooled_raw": round(rnum_raw[0] / rnum_raw[1], 4) if rnum_raw[1] else None,
       "trap_field_exclusions": len(trap_excl),
       "trap_field_check": "batch end: precision auditor checks a random 10 (seed batch1); >1 fail -> class returns to coverage", "units_below_97": low_units, "per_file": per,
       "bar": {"precision": ">= 0.995", "wilson_lb": ">= 0.985", "coverage_pooled": ">= 0.97"}}
json.dump(rep, open(os.path.join(ROOT, "audit", "batch1_pooled.json"), "w"), indent=1)
print(json.dumps(rep))
