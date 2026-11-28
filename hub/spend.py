"""Batch spend: Claude (paid) vs argus (endpoint) tokens for the batch's files, from ledger/tokens.jsonl."""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), 'generator'))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import json, os, sys, collections
ROOT = _KP.WORK
files = set(f["file_no"] for f in json.load(open(os.path.join(_KP.CONFIG, "batch1.json")))["files"])
agg = collections.Counter(); per = collections.defaultdict(collections.Counter)
for l in open(os.path.join(ROOT, "ledger", "tokens.jsonl")):
    r = json.loads(l)
    if r.get("file") not in files: continue
    k = "claude" if r["model"].startswith("claude") else "argus"
    t = (r.get("usage") or {}).get("total_tokens") or 0
    agg[k] += t; per[r["file"]][k] += t
print({"claude_paid": agg["claude"], "argus_endpoint": agg["argus"], "budget_claude": 15_000_000, "share": round(agg["claude"] / 15e6, 3)})
for f in sorted(per): print(f, dict(per[f]))
