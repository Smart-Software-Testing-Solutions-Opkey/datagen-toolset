"""hub build_lexicon (27 Nov, user decision via the reviewer): assemble config/alias_lexicon_corehr.json from the drafts and the verdicts.

Verdict precedence per entry:
  1. the independent reviewer's ruling (review/reviewer_*_verdicts.json) where it ruled - it signs off the lexicon;
  2. else the blind reviewer's round-2 verdict (review/*_verdicts_round2.json), else its round-1 verdict (review/*_verdicts.json);
  3. no verdict -> not in the lexicon.
"narrow" = keep within the recorded scope (copied to "scope"; a scope naming a legacy system becomes context legacy_system:<name>).
List-wide option entries (empty task) are expanded to one entry per field using that option list (ids <id>.<n>).
Then the distinct-objects test runs; any hit is rejected automatically and listed. Output entries carry verdict "keep" only.

  python hub/build_lexicon.py <lexicon_work dir> <out json>"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

HUB = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(os.path.dirname(HUB), "generator"))
import lexicon as LX  # noqa: E402

SYSTEMS = ("Workday", "PeopleSoft", "SAP", "EBS")


def _load(p):
    return json.load(open(p)) if os.path.exists(p) else {}


def build(lw: str):
    drafts = []
    for part in ("objects", "fields", "options"):
        drafts += json.load(open(os.path.join(lw, "drafts", f"{part}.json")))
    add = os.path.join(lw, "review", "objects_addendum_packet.json")
    if os.path.exists(add):
        drafts += json.load(open(add))
    blind, blind2, rev = {}, {}, {}
    for p in glob.glob(os.path.join(lw, "review", "*_verdicts.json")):
        (rev if os.path.basename(p).startswith("reviewer_") else blind).update(_load(p))
    for p in glob.glob(os.path.join(lw, "review", "*_verdicts_round2.json")):
        blind2.update(_load(p))
    opt_lists = json.load(open(os.path.join(lw, "inputs", "option_lists_tier12.json")))
    kept, log = [], {"rejected": [], "no_verdict": [], "distinct_auto_reject": [], "disagreements": []}
    for e in drafts:
        r, b = rev.get(e["id"]), blind2.get(e["id"]) or blind.get(e["id"])
        v = r or b
        if r and b and r.get("verdict") != b.get("verdict"):
            log["disagreements"].append({"id": e["id"], "reviewer": r.get("verdict"), "blind": b.get("verdict"), "blind_reason": b.get("reason")})
            if "reject" in (r.get("verdict"), b.get("verdict")):      # reviewer ruling 27 Nov: any keep/reject disagreement -> reject
                v = {"verdict": "reject", "reason": "keep/reject disagreement between reviewers: the conservative side wins"}
        if not v:
            log["no_verdict"].append(e["id"]); continue
        if v.get("verdict") == "reject":
            log["rejected"].append({"id": e["id"], "alias": e.get("alias"), "reason": v.get("reason")}); continue
        x = dict(e, verdict="keep", reviewer="independent-reviewer" if r else "blind-reviewer")
        scope = v.get("scope") or v.get("note") or ""
        if v.get("context"):
            x["context"] = v["context"]
        elif v.get("verdict") == "narrow" and scope:
            x["scope"] = scope
            m = next((s for s in SYSTEMS if re.search(rf"\b{s}\b", scope, re.I)), None)
            if m and re.search(r"(only|context|documents? from)", scope, re.I):
                x["context"] = f"legacy_system:{m}"
        if e.get("level") == "option" and not str(e.get("task") or "").strip():
            i = int(str(e.get("option_list", "OPT-0")).split("-")[-1]) - 1
            used = opt_lists[i]["used_by"] if 0 <= i < len(opt_lists) else []
            for k, u in enumerate(used, 1):
                t, s_, f_ = [z.strip() for z in u.split(" / ")]
                kept.append(dict(x, id=f"{e['id']}.{k}", task=t, section=s_, field=f_))
            continue
        kept.append(x)
    tasks = json.load(open(os.path.join(lw, "inputs", "tasks.json")))
    canon = {}
    for e in kept:
        if e["level"] == "object":
            canon.setdefault(e["task"], set()).add(e["canonical"])
    to = {t["task"]: sorted(canon.get(t["task"], set()) | {re.sub(r"^Manage ", "", t["task"])}) for t in tasks}
    dist = json.load(open(os.path.join(lw, "drafts", "distinct_objects.json")))
    bad = LX.distinct_object_errors(kept, to, dist)
    # reviewer ruling 27 Nov (b): a FIELD alias is exempt when the field is a reference field and the alias names exactly the object it
    # references - its canonical name or one of its KEPT object aliases; the catalog does not mark targets, so the object-noun rule
    # applies: the field name carries the referenced object's noun.
    names = {}
    for t, ns in to.items():
        for nm in ns:
            names.setdefault(LX.F.fold(nm), set()).add(t)
    for e in kept:
        if e["level"] == "object":
            names.setdefault(LX.F.fold(e["alias"]), set()).add(e["task"])
    exempt = []
    for msg in list(bad):
        eid = msg.split(":")[0]
        e = next((x for x in kept if x["id"] == eid), None)
        if not e or e["level"] != "field":
            continue
        targets = names.get(LX.F.fold(e["alias"]), set())
        nouns = {LX.F.fold(n) for t in targets for n in to.get(t, [])}
        fld = LX.F.fold(e.get("field", ""))
        if targets and any(n and n.rstrip("s") in fld for n in nouns):
            exempt.append({"id": eid, "field": e.get("task", "") + " / " + e.get("field", ""), "alias": e["alias"], "references": sorted(targets)})
            bad.remove(msg)
    log["distinct_exempt_reference_fields"] = exempt
    bad_ids = {b.split(":")[0] for b in bad}
    log["distinct_auto_reject"] = bad
    kept = [e for e in kept if e["id"] not in bad_ids]
    return kept, log


if __name__ == "__main__":
    kept, log = build(sys.argv[1])
    json.dump(kept, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    json.dump(log, open(os.path.splitext(sys.argv[2])[0] + "_build_log.json", "w"), indent=1, ensure_ascii=False)
    import collections
    print(f"{sys.argv[2]}: {len(kept)} kept entries", dict(collections.Counter(e["level"] for e in kept)),
          {k: len(v) for k, v in log.items()})
