"""C6 runner: import pass2/NNN/gNNN.py (written by the plan-blind pass-2 agent), build -> finalize -> write into pass2/NNN, and check
mechanically that every quote is in the file's extracted text and every value is catalog-valid (lib raises). argv: NNN docs/<file>"""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import importlib.util, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import forms as F, lib, writers_v2 as W


def run(nnn, doc_path):
    out = os.path.join(ROOT, "pass2", nnn)
    spec = importlib.util.spec_from_file_location(f"g{nnn}", os.path.join(out, f"g{nnn}.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    text = F.fold(W.extract(doc_path))
    gts = m.build()
    lib.GTDIR = out
    report = []
    for gt in gts:
        gt.finalize()
        bad = []
        for (task, key), r in gt.records.items():
            for fid, rows in r.files.items():
                for row in rows:
                    for sf, v in row.items():
                        for q in (v.quote or v.text or "").split(lib.SEP):
                            if q.strip() and not F.present(q, text):
                                bad.append((gt.cat.tasks[task]["name"], key, fid, sf, q[:80]))
        for n in gt.negs:
            for q in (n.get("quote") or "").split(lib.SEP):
                if q.strip() and not F.present(q, text):
                    bad.append(("TRAP", n.get("record_key"), n.get("file_id"), n.get("system_field"), q[:80]))
        nv, nn = gt.write()
        report.append({"stem": gt.stem(), "values": nv, "traps": nn, "quotes_not_in_text": len(bad), "examples": bad[:10]})
    json.dump(report, open(os.path.join(out, "run_report.json"), "w"), indent=1)
    return report


if __name__ == "__main__":
    print(json.dumps(run(sys.argv[1], sys.argv[2]), indent=1))
