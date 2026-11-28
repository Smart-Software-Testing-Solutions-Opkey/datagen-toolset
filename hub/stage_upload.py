"""Stage a finished batch file for the user's manual RAG upload (profile a5aa18de only): UPLOAD_STAGING.md + .json, plus a human-read
note for any file whose judge trap sensitivity is below 0.8."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'generator'))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import glob, json, os, sys
ROOT = _KP.WORK
PROFILE = "https://qa1.perf-eks.opkeyone.com/studio/profile/a5aa18de-c49f-47ff-b3a2-4253f40862af/documents/all"


def stage(n):
    path = os.path.join(ROOT, "UPLOAD_STAGING.json")
    st = json.load(open(path)) if os.path.exists(path) else {"profile": PROFILE, "files": {}}
    doc = glob.glob(os.path.join(ROOT, "docs", f"{n}_*"))[0]
    sm = json.load(open(os.path.join(ROOT, "reconcile", n, "summary.json")))
    j = json.load(open(os.path.join(ROOT, "checks", n, "judge.json")))
    cal = j["summary"].get("calibration") or {}
    missed = [f'{r["field"]} = {r["value"]} ({r["trap_kind"]})' for r in j.get("calibration_results", []) if r["judge"] == "SUPPORTED"]
    a = json.load(open(glob.glob(os.path.join(ROOT, "audit", f"{n}_precision", f"{n}_audit.json"))[0]))["rulings"]
    cov = json.load(open(os.path.join(ROOT, "audit", "pilot", f"{n}_coverage_compare.json")))["adjusted"]["_pooled"]["coverage_adj"]
    st["files"][n] = {"path": doc, "format": os.path.splitext(doc)[1][1:], "chars": len(open(os.path.join(ROOT, "checks", n, "extract.txt")).read()),
                      "confirmed_share": sm.get("confirmed_share"), "confirmed_share_strict": sm.get("confirmed_share_strict"),
                      "masked_share": sm.get("masked_share"), "precision": f'{sum(v["ruling"] == "ok" for v in a.values())}/{len(a)}',
                      "coverage_adj": cov, "judge_trap_sensitivity": f'{cal.get("caught")}/{cal.get("traps")}',
                      "human_note": (f"judge sensitivity below 0.8; traps the judge called SUPPORTED: {'; '.join(missed)} "
                                     "(all are correctly traps in the key; the judge is a second opinion only)") if cal.get("traps") and cal["caught"] / cal["traps"] < 0.8 else None}
    # masked share is an indicator (reviewer 25 Nov): > 0.05 gets a human note with the masks by class and the rows lost
    if (sm.get("masked_share") or 0) > 0.05:
        import csv as _csv, collections as _c
        mrows = list(_csv.DictReader(open(glob.glob(os.path.join(ROOT, "ground_truth", f"{n}_*__{_KP.SUFFIX}_masked.csv"))[0])))
        by = _c.Counter(f'{r["task"]} / {r["field"]}' for r in mrows)
        st["files"][n]["masked_note"] = {"masked_share": sm["masked_share"], "masks_by_class": dict(by),
                                         "rows_lost": "counted after the teacher run (rows touching a masked cell are excluded)"}
    json.dump(st, open(path, "w"), indent=1)
    lines = ["# Batch 1: files staged for RAG upload", "", f"Upload ONLY to profile: {PROFILE}", "", "| file | format | chars | path |", "|---|---|---|---|"]
    for k, v in sorted(st["files"].items()):
        lines.append(f'| {k} | {v["format"]} | {v["chars"]:,} | `{v["path"]}` |')
    lines += ["", "## Quality per file", ""]
    for k, v in sorted(st["files"].items()):
        lines.append(f'- **{k}**: confirmed {v["confirmed_share"]} (strict {v["confirmed_share_strict"]}), masked {v["masked_share"]}, precision {v["precision"]}, coverage {v["coverage_adj"]}, judge traps {v["judge_trap_sensitivity"]}'
                     + (f'. Note: {v["human_note"]}' if v["human_note"] else "")
                     + (f'. MASKED > 0.05: {v["masked_note"]["masks_by_class"]}' if v.get("masked_note") else ""))
    open(os.path.join(ROOT, "UPLOAD_STAGING.md"), "w").write("\n".join(lines) + "\n")
    return st["files"][n]


if __name__ == "__main__":
    print(json.dumps(stage(sys.argv[1]), indent=1))
