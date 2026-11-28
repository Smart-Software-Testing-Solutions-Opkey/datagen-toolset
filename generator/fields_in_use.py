"""C1: fields in use (design §7b.2). A field is "in use" when it carries a value in an existing Core HR reference of a CLEAN-TRAIN
document (evaluation documents are left out, so training coverage is not steered by held-out content), or is a required field of a
section that is in use. Marks: section order (late = 3rd section onwards), '|' in the name, C1 link (mappingColumnDetails to another
file of the same task), look-alike groups."""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import json, os, sys, collections
B = _KP.HUB.get("benchmark_root", "")   # hub-only
sys.path.insert(0, f"{B}/_finetune_preflight_20261124")
import registry as R                                   # preflight registry: GT readers for all formats, split rules
# 28 Nov: the source-document lists (contaminated, Tier 1, evaluation) are hub-only and live beside the registry, so the kit names no
# held-out or evaluation document: <benchmark_root>/_finetune_preflight_20261124/fields_in_use_sources.json, or [hub] fields_in_use_sources.
_SRC_PATH = _KP.HUB.get("fields_in_use_sources") or f"{B}/_finetune_preflight_20261124/fields_in_use_sources.json"
_SRC = json.load(open(os.path.expanduser(_SRC_PATH)))
CONTAM = {tuple(x) for x in _SRC["CONTAM"]}
LOOKALIKES = [["Manage Legal Entity", "Manage Legal Entity HCM Information", "Manage Legal Reporting Unit"],
              ["Manage Job", "Manage Job Families", "Manage Positions"],
              ["Manage Departments", "Manage Department Trees", "Manage Organization Trees"],
              ["Checklist Templates", "Checklist Templates Redwood"]]


def catalog_index(path):
    raw = json.load(open(path))
    out = collections.OrderedDict()
    for c in raw["categoriesSchema"]:
        for t in c["Tasks"]:
            files = [f for s in t.get("SubtasksForFieldData") or [] for f in s["Files"]]
            fids = {str(f.get("fileId") or "").strip() for f in files}
            secs = collections.OrderedDict()
            for i, f in enumerate(files):
                name = str(f.get("fileName") or f.get("fileId") or "").strip()
                flds = collections.OrderedDict()
                for x in f["Fields"]:
                    sf = str(x.get("systemField") or "").strip()
                    if not sf: continue
                    link = any(str(d.get("fileID") or "").strip() in fids and str(d.get("fileID") or "").strip() != str(f.get("fileId")).strip()
                               for d in x.get("mappingColumnDetails") or [])
                    flds[sf] = {"required": bool(x.get("required")), "type": x.get("dataType"), "link": link, "pipe": "|" in sf}
                secs[name] = {"file_id": str(f.get("fileId") or "").strip(), "order": i, "late": i >= 2, "multi": bool(f.get("isMultiLine")), "fields": flds}
            out[str(t["TaskName"]).strip()] = {"task_id": t["TaskID"], "sections": secs}
    return out


# reviewer rulings 24 Nov: (a) a catalog-coverage test document is out of Tier 1; (item 8) Tier 1 from NON-evaluation sources only
# (the real-usage tester keys, one triples reference read by single-section field names, and the clean-TRAIN Core HR references).
# reviewer ruling 24 Nov (final): Tier 1 = the closest-to-real-usage keys (>= 3 mentions); the other clean-TRAIN reference fields are
# Tier 2 (>= 1 mention, soft: realism wins), with the required fields of used sections; the rest Tier 3.
TIER1_REAL = _SRC["TIER1_REAL"]
TIER1_DOCS = _SRC["TIER1_DOCS"]
EVALUATION = set(_SRC["EVALUATION"])
assert not EVALUATION & set(TIER1_DOCS)


def tier1_fields(cat):
    """Reviewer ruling (24 Nov): Tier 1 = fields that carry a value in the real-world (tester) keys. FIELD NAMES ONLY are read; no value
    or content leaves this function. A triples reference (task, field, value) counts: a field counts only where its name maps to exactly one section of the task."""
    names = set()
    for e in R.registry():
        if e["module"] != "Core HR" or e["doc"] not in TIER1_DOCS or not e["gt"]:
            continue
        cs, _ = R.catalog_sections(f"{B}/Core HR/{e['doc']}/catalog.json")
        recs, _ = R.load_gt(*e["gt"], cs)
        for tn, rs in recs.items():
            for r in rs:
                for s, rows in r["files"].items():
                    for row in rows:
                        for f, v in row.items():
                            if not str(v).strip():
                                continue
                            if s == "?":                # triples reference: count the field only where it names exactly ONE section of its task
                                hits = [sec for sec, meta in (cat.get(tn) or {}).get("sections", {}).items() if f in meta["fields"]]
                                if len(hits) == 1:
                                    names.add((tn, hits[0], f))
                            else:
                                names.add((tn, s, f))
    return names


def build(catalog_path, out_path):
    cat = catalog_index(catalog_path)
    used = collections.defaultdict(collections.Counter)          # (task, section) -> field -> documents using it
    docs = []
    for e in R.registry():
        if e["module"] != "Core HR" or not e["gt"] or e["split"] != "TRAIN" or ("Core HR", e["doc"]) in CONTAM:
            continue
        if e["gt"][0] == "triples":
            continue
        cs, _ = R.catalog_sections(f"{B}/Core HR/{e['doc']}/catalog.json")
        recs, _ = R.load_gt(*e["gt"], cs)
        seen = set()
        for tn, rs in recs.items():
            for r in rs:
                for s, rows in r["files"].items():
                    for row in rows:
                        for f, v in row.items():
                            if str(v).strip(): seen.add((tn, s, f))
        for tn, s, f in seen: used[(tn, s)][f] += 1
        docs.append(e["doc"])
    global TIER1_DOCS
    all_clean = TIER1_DOCS
    TIER1_DOCS = TIER1_REAL
    t1 = tier1_fields(cat)
    TIER1_DOCS = all_clean
    t2_soft = tier1_fields(cat) - t1
    used_secs = {(t, s) for t, s, _ in t1 | t2_soft}
    res, unknown = [], 0
    for tn, t in cat.items():
        for s, sec in t["sections"].items():
            u = used.get((tn, s), {})
            sec_used = bool(u)
            for f, meta in sec["fields"].items():
                why = "value" if u.get(f) else ("required in a used section" if sec_used and meta["required"] else None)
                tier = 1 if (tn, s, f) in t1 else 2 if ((tn, s, f) in t2_soft or ((tn, s) in used_secs and meta["required"] and not meta["link"])) else 3
                res.append({"task": tn, "task_id": t["task_id"], "section": s, "file_id": sec["file_id"], "field": f, "tier": tier,
                            "min_mentions": {1: 3, 2: 1, 3: 0}[tier], "tier2_soft": tier == 2, "in_use": bool(why), "why": why,
                            "docs_with_value": u.get(f, 0), "required": meta["required"], "late_section": sec["late"], "multi": sec["multi"],
                            "pipe": meta["pipe"], "link": meta["link"], "type": meta["type"]})
    names = set(cat)
    look = [[x for x in g if x in names] for g in LOOKALIKES]
    summary = {"catalog_fields": len(res), "tier1": sum(r["tier"] == 1 for r in res), "tier2": sum(r["tier"] == 2 for r in res),
               "tier3": sum(r["tier"] == 3 for r in res), "tier1_tasks": len({r["task"] for r in res if r["tier"] == 1}),
               "tier1_late": sum(r["tier"] == 1 and r["late_section"] for r in res), "tier1_pipe": sum(r["tier"] == 1 and r["pipe"] for r in res),
               "tier1_link": sum(r["tier"] == 1 and r["link"] for r in res), "tier_rule": "reviewer 24 Nov final: T1 (three real-usage references) >=3; T2 (other clean-TRAIN ref fields + required of used sections) >=1 soft; T3 optional",
               "in_use": sum(r["in_use"] for r in res),
               "in_use_late": sum(r["in_use"] and r["late_section"] for r in res), "in_use_pipe": sum(r["in_use"] and r["pipe"] for r in res),
               "in_use_link": sum(r["in_use"] and r["link"] for r in res),
               "tasks_in_use": len({r["task"] for r in res if r["in_use"]}), "tasks": len(cat), "source_documents_n": len(docs),
               "lookalike_groups": look, "lookalike_missing": [x for g in LOOKALIKES for x in g if x not in names]}
    json.dump({"summary": summary, "fields": res}, open(out_path, "w"), indent=1)
    return summary


if __name__ == "__main__":
    print(json.dumps(build(sys.argv[1], sys.argv[2]), indent=1))
