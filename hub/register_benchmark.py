"""Register the adapter pilot files as benchmark documents (<hub benchmark_root>/Core HR/adp_NNN/): manifest, catalog, document_rag.txt (the RAG
text exactly as the agent reads it). TRAINING data (not held out). Run with the GEA venv + .env. argv: ids.json"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'generator'))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import glob, json, os, shutil, sys
B = _KP.HUB.get("benchmark_root", "")   # hub-only
ROOT = _KP.WORK
PROFILE = _KP.rag_profile()   # hub only: kit.toml [hub] rag_profile or RAG_PROFILE
from generic_extractor_agent.benchmark.run import chunked_from_rag
from generic_extractor_agent.gl_prefill.chunks import JOIN
ids = json.load(open(sys.argv[1]))
for stem, found in sorted(ids.items()):
    nnn = stem[:3]
    if len(found) != 1:
        print("SKIP", stem, found); continue
    rag_id = next(iter(found))
    doc = os.path.basename(glob.glob(os.path.join(ROOT, "docs", stem + ".*"))[0])
    gt = os.path.basename(glob.glob(os.path.join(ROOT, "ground_truth", stem + "__" + _KP.SUFFIX + ".json"))[0])
    plan = json.load(open(os.path.join(ROOT, "plans", f"{nnn}.plan.json")))
    dd = os.path.join(B, _KP.MODULE, f"adp_{nnn}")
    if os.path.exists(dd):
        print("exists, left alone:", dd); continue
    cd = chunked_from_rag(rag_id)
    chunks = list(cd.chunks)
    text = JOIN.join(chunks)
    os.makedirs(os.path.join(dd, "agent"))
    shutil.copy(os.path.join(_KP.CATALOGS, _KP.CAT_FILE), os.path.join(dd, "catalog.json"))
    open(os.path.join(dd, "document_rag.txt"), "w", encoding="utf-8").write(text)
    json.dump({"module": _KP.MODULE, "document": f"adp_{nnn}", "holdout": False, "split": "TRAIN (adapter corpus pilot)", "rag_id": rag_id,
               "file_name": doc, "dayfirst": bool(plan["file"].get("dayfirst")), "ground_truth": f"ground_truth/{gt}", "corpus": ROOT,
               "corpus_version": "adp-corehr-i-pilot", "profile": PROFILE, "uploaded_by": "user", "upload_date": "2026-11-24",
               "note": "Adapter training corpus (synthetic, approach C). TRAINING data: never an evaluation document."},
              open(os.path.join(dd, "manifest.json"), "w"), indent=1)
    print("created", dd, rag_id, f"{len(chunks)} chunks, {len(text)} chars")
