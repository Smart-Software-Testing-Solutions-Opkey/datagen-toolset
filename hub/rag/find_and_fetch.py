"""Read-only: find the uploaded files' RAG ids by unfiltered RAG search on body sentences, then fetch their chunk text.
argv: queries.json (file stem -> [sentences]) out_dir. Run with the GEA venv and .env (secrets sourced, never printed)."""
import json, os, sys
from generic_extractor_agent.gl_prefill import rag
from generic_extractor_agent.benchmark import run as brun
Q = json.load(open(sys.argv[1])); out_dir = sys.argv[2]; os.makedirs(out_dir, exist_ok=True)
client, base, domain = rag._client(None)
found = {}
for stem, qs in Q.items():
    hits = {}
    for q in qs:
        body = {"query": q, "domain_name": domain, "limit": 20, "threshold": 0.0, "stream": False, "get_source_chunks": True,
                "use_reranker": True, "fetch_from_graph": False, "use_evidence_retrieval": False}
        try:
            data = client._post_json(f"{base}/api/v1/query/search", body)
        except Exception as e:
            print(stem, "ERROR", type(e).__name__); continue
        for it in (data.get("results") if isinstance(data, dict) else data) or []:
            md = it.get("metadata") or {}
            if md.get("file_id"):
                hits.setdefault(md["file_id"], md.get("file_name") or str(md.get("source"))[:120])
    found[stem] = {k: v for k, v in hits.items() if v and stem in v}
for stem, ids in found.items():
    for rid, name in ids.items():
        try:
            ch = brun.chunked_from_rag(rid)
            txt = ch if isinstance(ch, str) else json.dumps(ch, default=str, ensure_ascii=False)
        except Exception as e:
            txt = f"FETCH ERROR {type(e).__name__}: {e}"
        open(os.path.join(out_dir, f"{name}.{rid[:8]}.txt"), "w").write(txt)
json.dump(found, open(os.path.join(out_dir, "ids.json"), "w"), indent=1)
print(json.dumps(found, indent=1))
