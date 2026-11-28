"""Inputs for the planner agent of file NNN: deficits.json (from the ledger), file_spec.json, catalog_compact.json (all Core HR tasks:
sections, fields, type, required, link, tier, closed options). argv: NNN source_type format writer genre_hint"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
import kitpaths as _KP  # kit: machine paths come from config
ROOT = _KP.WORK
sys.path.insert(0, HERE)
import planner as PL   # kit: fields_in_use (hub-only builder) is not imported; tiers come from config/fields_in_use.json


def compact_catalog():
    raw = json.load(open(os.path.join(_KP.CATALOGS, _KP.CAT_FILE)))
    tiers = {(r["task"], r["section"], r["field"]): r["tier"] for r in json.load(open(os.path.join(_KP.CONFIG, _KP.cfg("fields_in_use.json"))))["fields"]}
    out = {}
    for c in raw["categoriesSchema"]:
        for t in c["Tasks"]:
            tn = t["TaskName"].strip(); secs = {}
            files = [f for s in t.get("SubtasksForFieldData") or [] for f in s["Files"]]
            fids = {str(f["fileId"]).strip() for f in files}
            for f in files:
                name = str(f.get("fileName") or f["fileId"]).strip(); flds = {}
                for x in f["Fields"]:
                    sf = str(x.get("systemField") or "").strip()
                    if not sf: continue
                    link = any(str(d.get("fileID") or "").strip() in fids and str(d.get("fileID")).strip() != str(f["fileId"]).strip()
                               for d in x.get("mappingColumnDetails") or [])
                    e = {"type": x.get("dataType"), "req": bool(x.get("required")), "tier": tiers.get((tn, name, sf), 3)}
                    if link: e["link"] = True
                    if x.get("is_dropdown") and not x.get("isDynamicDropdown") and x.get("options"):
                        o = x["options"]
                        e["options"] = o if len(o) <= 40 else o[:40] + [f"... {len(o) - 40} more (any exact catalog option; the validator checks)"]
                    if x.get("field_description"): e["desc"] = x["field_description"][:160]
                    flds[sf] = e
                secs[name] = {"multi": bool(f.get("isMultiLine")), "fields": flds}
            out[tn] = {"category": c["CategoryName"], "sections": secs}
    return out


def main(nnn, source_type, fmt, writer, genre_hint):
    d = os.path.join(ROOT, "plans", f"{nnn}.inputs"); os.makedirs(d, exist_ok=True)
    q = json.load(open(os.path.join(_KP.CONFIG, "quotas.json")))
    fiu = json.load(open(os.path.join(_KP.CONFIG, _KP.cfg("fields_in_use.json"))))["fields"]
    json.dump(PL.deficits(PL.load_ledger(), q, fiu), open(os.path.join(d, "deficits.json"), "w"), indent=1)
    json.dump({"file_no": nnn, "seed": _KP.seed(nnn), "source_type": source_type, "format": fmt, "writer": writer,
               "genre_hint": genre_hint}, open(os.path.join(d, "file_spec.json"), "w"), indent=1)
    p = os.path.join(_KP.CONFIG, _KP.cfg("catalog_compact.json"))
    if not os.path.exists(p):
        json.dump(compact_catalog(), open(p, "w"), indent=0, ensure_ascii=False)
    print(d)


if __name__ == "__main__":
    main(*sys.argv[1:6])
