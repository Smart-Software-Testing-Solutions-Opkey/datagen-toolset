"""hub ngram_report --texts GLOB [--texts GLOB ...] [--out report.json]: corpus-wide recurring 8-grams (reviewer-approved stop rule, 27 Nov).

Every file's extracted text (sessions' checks/*/extract.txt, accepted texts, batch 1's prior texts) -> folded word 8-grams -> document
frequency. STOP when any non-boilerplate 8-gram appears in more than 5% of the files (with at least 20 files; and in at least 3 files).
Boilerplate = an 8-gram made only of stopwords, numbers and punctuation-free filler (it carries no generated content). The report lists the
top recurring grams with their files so a monotony cause (a planner habit, a writer template) can be found and fixed between blocks."""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re

STOP = set("""a an and are as at be been but by can for from has have if in into is it its may must no not of on or our shall should so such
than that the their them then there these they this those to under up was we were what when where which while who will with within without
you your all any each every per via also only other more most than one two three four five six seven eight nine ten""".split())


def grams(text, n=8):
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}


def boilerplate(g):
    return all(t in STOP or t.isdigit() for t in g.split())


def report(paths, share=0.05, min_files=20, top=40):
    df = collections.Counter(); where = collections.defaultdict(list)
    for p in paths:
        key = os.path.relpath(p, os.path.dirname(os.path.dirname(os.path.dirname(p))))
        for g in grams(open(p, errors="replace").read()):
            if not boilerplate(g):
                df[g] += 1
                if len(where[g]) < 8:
                    where[g].append(key)
    n = len(paths)
    lim = max(3, share * n)
    over = [(g, c) for g, c in df.most_common() if c > lim]
    return {"files": n, "limit_files": round(lim, 1), "stop": n >= min_files and bool(over),
            "over_limit": [{"gram": g, "files": c, "examples": where[g]} for g, c in over[:top]],
            "top": [{"gram": g, "files": c} for g, c in df.most_common(top)]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub ngram_report")
    ap.add_argument("--texts", action="append", required=True); ap.add_argument("--out")
    a = ap.parse_args()
    ps = sorted({p for g in a.texts for p in glob.glob(os.path.expanduser(g))})
    r = report(ps)
    if a.out:
        json.dump(r, open(os.path.expanduser(a.out), "w"), indent=1)
    print(json.dumps({k: r[k] for k in ("files", "limit_files", "stop")}), "| over limit:", [(x["gram"], x["files"]) for x in r["over_limit"][:8]])
