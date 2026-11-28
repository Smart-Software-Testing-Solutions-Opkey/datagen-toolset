"""hub assign --person P --files N --pool pool.json [--batch b2] [--argus-share 0.0] [--tester-style-share 0.5]

Writes WORK/assignments/<person>.json (plain JSON, reviewer simplification 26 Nov: no signing; the hub's copy is the reference that
`hub accept` step 1 compares each hand-in's assignment.json against). The contributor copies it to their WORK/assignment.json.

- File numbers are globally unique: never one used by batch 1 (001-099), by any assignment already in WORK/assignments, or 900-999
  (worked example, warm-up).
- Cells (source type, format, size, density, genre, writer, tester style) are drawn by the largest deficit against the corpus shares
  (config/quotas.json; skill variation.md), counting every assignment made so far, so contributors together keep the corpus balanced.
- Decks are assigned as PDF ("... deck saved as PDF"), never pptx (C-027).
- Client profile + industry come from the hub's pool (pool.json: [{"industry", "countries", "client_profile"}]) minus held-out industries
  (the hub's plain list) minus every industry already assigned or used in batch 1; one per file.
- budget_tokens = the per-file AGENT stage estimates (config/stage_estimates.json, batch-1 p90) x files + one warm-up."""
from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import re
import sys

HUB = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(HUB)
sys.path.insert(0, os.path.join(REPO, "generator"))
import kitpaths as KP  # noqa: E402

GENRES = {"project_artefact": ["solution design", "configuration workbook", "workshop minutes with action log", "steering-committee deck saved as PDF",
                               "decision log", "open-questions tracker", "RAID log", "handover pack", "data-migration mapping", "cut-over checklist",
                               "test plan", "e-mail thread between client HR, consultant and payroll"],
          "everyday_business": ["staff handbook", "policy extract", "offer-letter and contract templates", "intranet 'who we are' page",
                                "organisation chart as a list", "HR newsletter", "job-family guide", "grading and pay-scale circular", "onboarding guide",
                                "e-mail thread"],
          "system_export": ["HRIS register export", "payroll masterfile", "department and location listing", "partly filled load template",
                            "legacy code-table dump"],
          "bundle": ["e-mail thread + register", "policy + workbook", "minutes + action log", "several sheets from different owners"]}
GENRES_BY_MODULE = {   # 27 Nov (user priority GL + Absence): realistic genres per module; the Core HR set is unchanged
    "Core HR": GENRES,
    "General Ledger": {"project_artefact": ["finance solution design", "chart of accounts design workbook", "ledger and calendar setup workbook",
                                            "finance design workshop minutes with action log", "steering-committee deck saved as PDF", "decision log",
                                            "open-questions tracker", "RAID log", "finance handover pack", "chart of accounts mapping from the legacy ledger",
                                            "cut-over checklist", "e-mail thread between finance, consultant and the controller"],
                       "everyday_business": ["accounting manual extract", "month-end close procedure", "finance policy extract",
                                             "finance circular to budget holders", "e-mail thread"],
                       "system_export": ["legacy chart of accounts export", "trial balance with account list", "legacy GL code-table dump",
                                         "partly filled load template"],
                       "bundle": ["e-mail thread + account list", "policy + workbook", "minutes + action log", "several sheets from different owners"]},
    "Absence Management": {"project_artefact": ["absence solution design", "absence configuration workbook", "absence design workshop minutes with action log",
                                                "steering-committee deck saved as PDF", "decision log", "open-questions tracker", "RAID log",
                                                "absence handover pack", "leave-balance migration mapping", "test plan",
                                                "e-mail thread between client HR, consultant and payroll"],
                           "everyday_business": ["leave policy", "staff handbook (leave chapter)", "HR circular on leave changes",
                                                 "manager's guide to absence", "e-mail thread"],
                           "system_export": ["leave balance export", "legacy absence code-table dump", "partly filled load template"],
                           "bundle": ["e-mail thread + register", "policy + workbook", "minutes + action log", "several sheets from different owners"]},
}
GENRES = GENRES_BY_MODULE[KP.MODULE]
FORMATS = {"project_artefact": ["docx", "pdf", "xlsx", "pdf_deck", "eml"], "everyday_business": ["docx", "pdf", "eml"],
           "system_export": ["xlsx"], "bundle": ["docx", "pdf", "xlsx", "eml"]}
FORMAT_SHARE = {"docx": 0.35, "pdf": 0.25, "xlsx": 0.25, "pdf_deck": 0.10, "eml": 0.05}
TESTER_GENRES = re.compile(r"minutes|steering|decision|e-mail|RAID|handover|policy|handbook", re.I)
RESERVED = set(f"{i:03d}" for i in list(range(1, 100)) + list(range(900, 1000)))
# catalog view (user decision 26 Nov): 60:20:20 on the CORPUS total; batch 1 (20 files) is the full arm
VIEW_SHARE = {"names_only": 0.6, "full": 0.2, "mix": 0.2}
EARLIER_VIEWS = {"full": 20} if KP.MODULE == "Core HR" else {}   # 27 Nov: batch 1 (20 full) was Core HR only
MAX_PER_INDUSTRY = 8                                       # pool rule (reviewer ruling 26 Nov): cell = (industry, countries, profile)


def _words(s):
    return {w for w in re.split(r"[^a-z]+", (s or "").lower()) if len(w) > 3 and w not in ("and", "with", "services", "group", "company")}


def same_industry(a, b):
    """Batch-1 industries are free text: two industries are the same when half the content words of the shorter one are shared."""
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.5


def mix_task_deficits(prior_mix):
    """Tasks by field-coverage deficit (config/fields_in_use.json, tier 1/2 fields below their minimum), minus prior mix assignments."""
    d = collections.Counter()
    if KP.MODULE != "Core HR":                             # 27 Nov: no fields-in-use survey for GL/Absence yet: tasks by field count
        import lib as _lib
        for t in _lib.catalog(KP.MODULE).tasks.values():
            d[t["name"].strip()] = sum(len(f["fields"]) for f in t["files"].values()) if isinstance(t.get("files"), dict) else 1
        for t in prior_mix:
            d[t] -= 1000
        return sorted(d, key=lambda t: (-d[t], t))
    fiu = json.load(open(os.path.join(KP.CONFIG, KP.cfg("fields_in_use.json"))))["fields"]
    for r in fiu:
        if r.get("tier", 3) in (1, 2) and not r.get("link") and (r.get("docs_with_value") or 0) < r.get("min_mentions", 1):
            d[r["task"]] += r.get("min_mentions", 1) - (r.get("docs_with_value") or 0)
    for t in prior_mix:
        d[t] -= 3                                          # rotate: a task already offered to a mix planner loses priority
    return sorted(d, key=lambda t: (-d[t], t))


def _fold(s):
    return re.sub(r"[^a-z]+", " ", (s or "").lower()).strip()


def used(adir):
    out = []
    for p in glob.glob(os.path.join(adir, "*.json")):
        out += json.load(open(p)).get("files") or []
    return out


def pick(shares, counts, allowed=None):
    tot = sum(counts.values()) + 1
    cand = [k for k in shares if allowed is None or k in allowed]
    return max(cand, key=lambda k: (shares[k] - counts.get(k, 0) / tot, -sorted(shares).index(k)))


def heldout_industry(ind, plain):
    if not plain:
        return False
    b = json.load(open(os.path.expanduser(plain)))
    itok = set(re.split(r"[^a-z]+", (ind or "").lower()))     # whole words, as banned_hash.industry_hits and hub accept step 11
    return any(w in itok for h in b.get("heldout_industries") or [] for w in re.split(r"[^a-z]+", h.lower()) if len(w) > 4)



# user rule (27 Nov, reviewer-relayed): the argus writer only on prose genres (tables of 4 rows or fewer), at the given share of THIS draw,
# never by corpus deficit (the corpus starts at 0 argus, so a deficit pick gave 5/9). Spreadsheets, decks, workbooks, trackers, logs, exports: Claude.
ARGUS_GENRES = re.compile(r"(?i)polic|handbook|circular|manual|minutes|solution design|handover|e-mail|memo|letter")


def argus_writers(files, share):
    """set writer: Claude everywhere, argus-base on round(share x n) prose-genre, non-xlsx, non-deck files (in draw order)"""
    for f in files:
        f["writer"] = "claude"
    cap = int(share * len(files) + 0.5) if share > 0 else 0
    ok = [f for f in files if ARGUS_GENRES.search(f["genre"]) and f["format"] != "xlsx" and "deck" not in f["genre"]]
    for f in ok[:cap]:
        f["writer"] = "argus-base"
    return files


COUNTRY_SET_CAP = 0.10                      # soft: a cell over the cap is picked only when no other cell is usable

def assign(person, n, pool, batch="b2", argus_share=0.0, tester_share=0.5, adir=None, earlier_industries=(), view=None,
           earlier_cells=(), earlier_views=None, mix_n=2, start=101, end=None):
    adir = adir or os.path.join(KP.WORK, "assignments"); os.makedirs(adir, exist_ok=True)
    out = os.path.join(adir, f"{person}.json")
    if os.path.exists(out):
        raise SystemExit(f"{out} exists: an assignment is never rewritten (give the person a new batch name)")
    q = json.load(open(os.path.join(KP.CONFIG, "quotas.json")))["file"]
    prior = used(adir)
    taken = {f["file_no"] for f in prior} | RESERVED
    plain = KP.HUB.get("banned_plain", "")
    # pool rule: a cell is used once; an industry at most MAX_PER_INDUSTRY times (batch 1 + every assignment count)
    used_cells = {(_fold(f.get("industry")), tuple(f.get("countries") or []), _fold(f.get("client_profile"))) for f in prior}
    earlier = [dict(e) if isinstance(e, dict) else {"industry": e} for e in list(earlier_cells) + list(earlier_industries)]
    ind_uses = collections.Counter()
    for p_ in {p["industry"] for p in pool}:
        ind_uses[p_] = sum(1 for f in prior if same_industry(f.get("industry"), p_)) + sum(1 for e in earlier if same_industry(e.get("industry"), p_))
    earlier_pairs = {(_fold(e.get("industry")), tuple(e.get("countries") or [])) for e in earlier}
    free = [p for p in pool if (_fold(p["industry"]), tuple(p["countries"]), _fold(p["client_profile"])) not in used_cells
            and not any(same_industry(e[0], p["industry"]) and e[1] == tuple(p["countries"]) for e in earlier_pairs)
            and not heldout_industry(p["industry"], plain)]
    def avail():
        return [p for p in free if ind_uses[p["industry"]] < MAX_PER_INDUSTRY]
    if len({p["industry"] for p in avail()}) and len(avail()) < n:
        raise SystemExit(f"the pool has {len(avail())} usable cells for {n} files (held-out, used and 8-use industries removed): extend pool.json")
    VC = collections.Counter(earlier_views if earlier_views is not None else EARLIER_VIEWS)
    cs_uses = collections.Counter(tuple(f.get("countries") or []) for f in prior)
    cs_uses.update(tuple(e.get("countries") or []) for e in earlier if e.get("countries"))
    for f in prior:
        VC[f.get("catalog_view") or "full"] += 1
    prior_mix = [t for f in prior for t in f.get("mix_tasks") or []]
    C = {k: collections.Counter() for k in ("source_type", "format", "size", "density", "writer", "tester", "genre")}
    for f in prior:
        C["source_type"][f["source_type"]] += 1; C["size"][f["size"]] += 1; C["density"][f["density"]] += 1; C["genre"][f["genre"]] += 1
        C["format"]["pdf_deck" if "deck" in f["genre"] else f["format"]] += 1
        C["writer"][f["writer"]] += 1; C["tester"][bool(f.get("tester_style"))] += 1
    files, no = [], start
    for i in range(n):
        while f"{no:03d}" in taken:
            no += 1
        if end is not None and no > end:                                       # 27 Nov: a teammate's block of 100 (or 899) is the hard upper bound
            raise SystemExit(f"hub assign: file number {no:03d} is past the block end {end:03d}; give a new block (--start/--end)")
        st = pick(q["source_type"], C["source_type"])
        fm = pick(FORMAT_SHARE, C["format"], FORMATS[st])
        gs = [g for g in GENRES[st] if (("deck" in g) == (fm == "pdf_deck"))] or GENRES[st]
        if fm == "eml":
            gs = [g for g in gs if "e-mail" in g] or gs
        tester = pick({True: tester_share, False: 1 - tester_share}, C["tester"])
        if tester:
            gs = [g for g in gs if TESTER_GENRES.search(g)] or gs
        g = min(gs, key=lambda x: (C["genre"][x], gs.index(x)))
        size = pick(q["size"], C["size"]); dens = pick(q["density"], C["density"])
        wr = "claude"                                                           # writer set after the draw (argus_writers)
        cand = avail()
        if not cand:
            raise SystemExit("the pool ran out of usable cells: extend pool.json")
        # reviewer soft rule 27 Nov: no single country set above 10% of a module's files (batch 1 + prior + this draw)
        total = len(earlier) + len(prior) + len(files) + 1
        over = lambda p: (cs_uses[tuple(p["countries"])] + 1) / total > COUNTRY_SET_CAP
        cl = min(cand, key=lambda p: (over(p), ind_uses[p["industry"]], free.index(p)))
        free.remove(cl); ind_uses[cl["industry"]] += 1; cs_uses[tuple(cl["countries"])] += 1
        vw = view or pick(VIEW_SHARE, VC)
        VC[vw] += 1
        f = {"file_no": f"{no:03d}", "source_type": st, "genre": g, "format": "pdf" if fm == "pdf_deck" else fm, "writer": wr, "size": size,
             "density": dens, "industry": cl["industry"], "countries": cl["countries"], "client_profile": cl["client_profile"], "tester_style": bool(tester),
             "catalog_view": vw}
        if vw == "mix":
            f["mix_tasks"] = mix_task_deficits(prior_mix)[:mix_n]; prior_mix += f["mix_tasks"]
        files.append(f); taken.add(f["file_no"])
        for k, v in (("source_type", st), ("format", fm), ("size", size), ("density", dens), ("writer", wr), ("tester", tester), ("genre", g)):
            C[k][v] += 1
    argus_writers(files, argus_share)
    est = json.load(open(os.path.join(KP.CONFIG, "stage_estimates.json")))["stages"]
    g = lambda s, d: (est.get(s) or est[d])["estimate"]
    per = lambda f: (sum(est[s]["estimate"] for s in ("plan", "complete", "pass2", "review", "sweep", "judge_review")) if f["catalog_view"] == "full"
                     else g("plan_intent", "plan") + g("pass2a", "pass2") + sum(est[s]["estimate"] for s in ("pass2", "review", "sweep", "judge_review"))) + \
        (est["write"]["estimate"] if f["writer"] == "claude" else 0)
    a = {"corpus_id": f"teamgen-{batch}-{person}", "person": person, "batch": batch, "module": KP.MODULE, "files": files,   # 28 Nov: the module travels with the assignment
         "budget_tokens": sum(per(f) for f in files) + est["pass2"]["estimate"],
         "budget_basis": "batch-1 p90 per AGENT stage (config/stage_estimates.json) x files + one warm-up; conditional reviews included"}
    json.dump(a, open(out, "w"), indent=1, ensure_ascii=False)
    return a


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub assign")
    ap.add_argument("--person", required=True); ap.add_argument("--files", type=int, required=True); ap.add_argument("--pool", required=True)
    ap.add_argument("--batch", default="b2"); ap.add_argument("--argus-share", type=float, default=0.0); ap.add_argument("--tester-style-share", type=float, default=0.5)
    ap.add_argument("--earlier", help="a JSON list of cells {industry, countries} (or industry strings) used outside WORK/assignments (batch 1)")
    ap.add_argument("--view", choices=["full", "names_only", "mix"], help="fix the catalog view for every file (default: 60:20:20 deficit)")
    ap.add_argument("--start", type=int, default=101, help="first file number to try (101-899; teammates get blocks of 100 from 200: 200-299, 300-399, ...)")
    ap.add_argument("--end", type=int, help="last file number allowed (default: the end of --start's block of 100, at most 899)")
    ap.add_argument("--adir", help="the hub's assignments folder (default WORK/assignments)")
    a = ap.parse_args()
    if not 101 <= a.start <= 899:
        ap.error("--start must be in 101-899 (3-digit numbers; 001-099 and 900-999 are reserved)")
    end = a.end if a.end is not None else min(a.start - a.start % 100 + 99, 899)
    if not a.start <= end <= 899:
        ap.error("--end must be between --start and 899")
    r = assign(a.person, a.files, json.load(open(a.pool)), a.batch, a.argus_share, a.tester_style_share, adir=a.adir,
               earlier_cells=json.load(open(a.earlier)) if a.earlier else (), view=a.view, start=a.start, end=end)
    print(json.dumps(r, indent=1))
