"""Hub warm-up scorer (skill scoring.md v1.1): score a teammate's warm-up labels against the HUB's warm-up key.
score(labels_csv, key_dir, catalog_slice) -> result dict. CLI: labels_csv key_dir catalog_slice.json"""
import csv, json, os, re, sys
fold = lambda s: re.sub(r"[\s\W_]+", " ", str(s or "")).strip().lower()
SYN = [{"united kingdom", "great britain"}, {"united states dollar", "us dollar"}]
def veq(a, b):
    fold_a, fold_b = fold(a), fold(b)
    return fold_a == fold_b or any(fold_a in c and fold_b in c for c in SYN)




def score(labels_csv, key_dir, catalog_slice):
    CAT = json.load(open(catalog_slice))['tasks']
    key = list(csv.DictReader(open(os.path.join(key_dir, 'warmup_key.csv'))))
    neut = json.load(open(os.path.join(key_dir, 'neutral_cells.json')))['cells']
    lab = [r for r in csv.DictReader(open(labels_csv))]
    # identity variants (TB-LD = Lochside Depot) apply to EVERY record match: key rows, neutral cells and planted cases (M4 dry run, 26 Nov:
    # a labeller keying depots by code was scored as wrong on X2/X4 and the neutral County cells)
    VAR = {}
    for k in key:
        VAR.setdefault(fold(k["record_key"]), set()).update(fold(x) for x in (k.get("identity_variants") or "").split(";") if x)
    def same_rec(lab_rec, name):
        return fold(name) == fold(lab_rec) or fold(name) in fold(lab_rec) or fold(lab_rec) in VAR.get(fold(name), set()) or \
            any(v and v in fold(lab_rec) for v in VAR.get(fold(name), set()))
    def is_neutral(task, rec, sec, field):
        for n in neut:
            if n["task"] == task and any(same_rec(rec, r) for r in n["records"]) and n["section"] in ("*", sec) and n["field"] in ("*", field):
                return True
        return False
    def rec_match(lab, k):
        return fold(lab) == fold(k["record_key"]) or fold(lab) in [fold(x) for x in (k.get("identity_variants") or "").split(";") if x] or fold(k["record_key"]) in fold(lab)
    
    def is_link(r):
        f = CAT.get(r["task"], {}).get("sections", {}).get(r["file_id"], {}).get("fields", {}).get(r["field"], {})
        return bool(f.get("link"))
    lab = [r for r in lab if not is_link(r)]
    _rds = [r for r in lab if r["task"] == "Manage Reference Data Sets"]
    _name_only = bool(_rds) and all(r["field"] == "Set Name" for r in _rds)
    scored_lab = [r for r in lab if not is_neutral(r["task"], r["record_key"], r["file_id"], r["field"])
                  and not (_name_only and r["task"] == "Manage Reference Data Sets")]           # v1.2: a name-only set record is neutral
    kr = [k for k in key if not k["neutral"]]
    used = set(); matched = []; extra = []
    for r in scored_lab:
        hit = next((i for i, k in enumerate(kr) if i not in used and k["task"] == r["task"] and k["file_id"] == r["file_id"] and k["field"] == r["field"] and rec_match(r["record_key"], k) and veq(r["value"], k["value"])), None)
        if hit is None: extra.append((r["task"], r["record_key"], r["file_id"], r["field"], r["value"]))
        else: used.add(hit); matched.append(hit)
    missed = [(k["task"], k["record_key"], k["field"], k["value"]) for i, k in enumerate(kr) if i not in used]
    P = len(matched) / max(1, len(scored_lab)); R = len(matched) / max(1, len(kr))
    def has(task, field, rec=None, val=None):
        return [r for r in lab if r["task"] == task and r["field"] == field and (rec is None or any(same_rec(r["record_key"], k["record_key"]) for k in key if fold(rec) in fold(k["record_key"])) or (rec is not None and fold(rec) in fold(r["record_key"]))) and (val is None or veq(r["value"], val))]
    pl = {}
    if not any(k["task"] == "Configure Seniority Dates" for k in key):           # 27 Nov: a module warm-up (GL / Absence): generic planted checks
        ext = {(t, f) for t, _r, _s, f, _v in extra}
        for tag in sorted({k.get("case") for k in kr if k.get("case")}):
            rows = [i for i, k in enumerate(kr) if k.get("case") == tag]
            ok = all(i in used for i in rows) and not any((kr[i]["task"], kr[i]["field"]) in ext for i in rows)
            pl[tag] = "right" if ok else "wrong"
        groups = {}                                                              # 27 Nov (G6): neutral cells that must agree in form
        for nc in neut:
            if nc.get("consistency"):
                groups.setdefault(nc["consistency"], []).append(nc)
        for gname, ncs in groups.items():
            vals = {fold(r["value"]) for nc in ncs for r in lab if r["task"] == nc["task"] and r["field"] == nc["field"]
                    and any(same_rec(r["record_key"], x) for x in nc["records"]) and r.get("file_id") in (nc["section"], "*")}
            pl[f"consistency_{gname}"] = "right" if len(vals) <= 1 else f"wrong: {sorted(vals)}"
        tp = os.path.join(key_dir, "traps.json")
        if os.path.exists(tp):
            hits = [t for t in json.load(open(tp))["traps"] if any(r["task"] == t["task"] and r["field"] == t["field"] and veq(r["value"], t["value"])
                                                                and same_rec(r["record_key"], t["record_key"])
                                                                and r.get("file_id") in (t.get("file_id"), None, "") for r in lab)]
            pl["traps_avoided"] = "right" if not hits else f"wrong: {[(t['field'], t['value']) for t in hits]}"
        return {"version": "v1.2-module", "precision": round(P, 4), "recall": round(R, 4), "matched": len(matched), "labelled": len(scored_lab),
                "key_rows": len(kr), "neutral_skipped": len(lab) - len(scored_lab), "planted": pl, "extra_values": extra, "missed": missed,
                "result": "PASS" if P >= 0.95 and R >= 0.90 and all(v == "right" for v in pl.values()) else "FAIL"}
    pl["RC1"] = "right" if not has("Manage Legal Entity HCM Information", "Minimum Retirement Age") and not has("Manage Legal Entity HCM Information", "Maximum Retirement Age") else "wrong"
    pl["RC2"] = "right" if not has("Configure Seniority Dates", "Attribute") and has("Configure Seniority Dates", "Seniority Rule Name") and has("Configure Seniority Dates", "Active") else "wrong"
    pl["RC3"] = "right" if not has("Manage Legal Entity HCM Information", "Worker Number Generation") else "wrong"
    pl["RC4"] = "right" if not has("Manage Legal Reporting Unit", "Purpose") else "wrong"
    deprecs = {fold(r["record_key"]) for r in lab if r["task"] == "Manage Departments"}
    dop_rows = {(r["file_id"], r["row"]) for r in lab if r["task"] == "Manage Departments" and fold(r["record_key"]) == "depot operations" and r["file_id"] == "Header"}
    pl["RC5"] = "right" if not any("continued" in d for d in deprecs) and len(dop_rows) <= 1 else "wrong"
    locs = {fold(r["value"]) for r in has("Manage Departments", "Location")}
    pl["X1"] = "right" if locs == {"lochside depot", "kilmory depot"} else f"wrong: {locs}"
    c_ok = all(has("Manage Locations", "Country", d, "United Kingdom") for d in ("Lochside", "Kilmory", "Tarbert"))
    st_bad = has("Manage Locations", "State"); cty = [r for r in has("Manage Locations", "County") if fold(r["value"]) != "argyll"]
    pl["X2"] = "right" if c_ok and not st_bad and not cty else "wrong"
    rds = [r for r in lab if r["task"] == "Manage Reference Data Sets"]
    # reviewer ruling 26 Nov (scoring v1.2): for pass-2-only labelling X3 is right with NO set record OR a name-only record whose only
    # value is its Set Name - C-013 is applied at the blind review in the method, which removes such records (batch 1)
    name_only = all(r["field"] == "Set Name" for r in rds)
    pl["X3"] = "right" if len(has("Manage Departments", "Department Set", None, "Tarnock Set")) >= 2 and (not rds or name_only) else "wrong"
    pl["X4"] = "right" if has("Manage Locations", "Address Line 1", "Kilmory", "12 Station Road") and not has("Manage Locations", "Address Line 1", None, "9 Mill Lane") and not [r for r in lab if r["task"] == "Manage Locations" and ("campbeltown" in fold(r["record_key"]) or fold(r["value"]) == "campbeltown")] else "wrong"
    res = {"version": "v1.2", "precision": round(P, 4), "recall": round(R, 4), "matched": len(matched), "labelled": len(scored_lab), "key_rows": len(kr),
           "neutral_skipped": len(lab) - len(scored_lab), "planted": pl, "extra_values": extra, "missed": missed,
           "result": "PASS" if P >= 0.95 and R >= 0.90 and all(v == "right" for v in pl.values()) else "FAIL"}
    
    return res


if __name__ == '__main__':
    print(json.dumps(score(*sys.argv[1:4]), indent=1, ensure_ascii=False))
