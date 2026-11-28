"""hub client_stems --out config/client_stems.json PLAN_DIR...: the corpus-wide client-stem registry (reviewer ruling j, 27 Nov).
Salted hashes (the banned list's salt) -> the seeds of the files that use the stem; the planner and hub step 11 refuse a repeat."""
import argparse, glob, json, os, sys
HUB = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HUB), "generator"))
import banned_hash as BH  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("dirs", nargs="+"); a = ap.parse_args()
    salt = BH.load()["salt"]; stems = {}
    for d in a.dirs:
        for p in sorted(glob.glob(os.path.join(os.path.expanduser(d), "[0-9][0-9][0-9].plan.json"))):
            pl = json.load(open(p)); st = BH.client_stem((pl.get("client") or {}).get("name"))
            if st:
                stems.setdefault(BH.h(salt, st), []).append(str(pl.get("seed") or os.path.basename(p)[:3]))
    json.dump({"about": "client-name stems in use (salted sha256)", "salt": salt, "stems": stems}, open(a.out, "w"), indent=1)
    print(len(stems), "stems,", sum(len(v) for v in stems.values()), "files; repeats:", sum(1 for v in stems.values() if len(v) > 1))
