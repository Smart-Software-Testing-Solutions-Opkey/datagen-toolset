"""Training rows for one registered adapter document from its teacher run (C13 + methodology guards).

For each recorded EXTRACTION call of the run (deployed system prompt c1715d52 only):
  target   = rows.target_for(call, final key, sidecar, masked, RAG lines)   (basis-in-context rule, ambiguous -> row excluded)
  answer   = rows.answer_text(...)            (the deployed JSON answer format)
  reasoning: the teacher's reasoning (usage.jsonl), kept only when rows.reasoning_ok(...) passes (values equal the target, quotes in context)
  provenance: every datacard field + run, call index, system prompt sha; a row missing any field is not exported.
Empty-target rows are capped at 1:1 with positive rows. Output: rows/NNN.jsonl and rows/NNN.stats.json.
argv: NNN [run=dmT1_C]"""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import collections, glob, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import provenance as PV, rows as RB

B = _KP.HUB.get("benchmark_root", "")   # hub-only


def rag_lines(nnn):
    rep = glob.glob(os.path.join(ROOT, "checks", "rag_pilot", f"*__{nnn}_*.txt")) or glob.glob(os.path.join(ROOT, "checks", "rag_batch1", f"*__{nnn}_*.txt"))
    raw = open(rep[0]).read()
    if raw.startswith('"'):                    # the fetch saved the ChunkedDoc repr as a JSON string
        raw = json.loads(raw)
    return RB.rag_lines_from_repr(raw)


def parse_answer(text):
    m = re.search(r'\{\s*"records"', text or "")
    j = (text or "").rfind("}")
    if not m or j < m.start():
        return None
    try:
        return json.loads(text[m.start():j + 1])
    except ValueError:
        return None


def build(nnn, run="dmT1_C"):
    dd = os.path.join(B, _KP.MODULE, f"adp_{nnn}")
    man = json.load(open(os.path.join(dd, "manifest.json")))
    stem = glob.glob(os.path.join(ROOT, "ground_truth", f"{nnn}_*__{_KP.SUFFIX}.json"))[0][:-5]
    recs, side, masked = RB.load_key(stem)
    rag = rag_lines(nnn)
    calls = [json.loads(l) for l in open(os.path.join(dd, "agent", f"{run}.calls.jsonl"))]
    usage = [json.loads(l) for l in open(os.path.join(dd, "agent", f"{run}.usage.jsonl"))] if os.path.exists(os.path.join(dd, "agent", f"{run}.usage.jsonl")) else []
    by_chars = collections.defaultdict(list)
    for u in usage:
        by_chars[u.get("content_chars")].append(u)
    card = PV.datacard(nnn, json.load(open(os.path.join(ROOT, "datacards", f"{nnn}.json")))["writer_model"],
                       rag_id=man["rag_id"], upload_date=man.get("upload_date"), search_log=f"{run}.searches.jsonl (live)",
                       teacher_model="argus-oracle", teacher_thinking="low", teacher_run=run)
    out, st = [], collections.Counter()
    for ci, c in enumerate(calls):
        if c.get("kind") != "extraction" or not c.get("messages"):
            continue
        st["extraction_calls"] += 1
        sys_sha = hashlib.sha1(c["messages"][0]["content"].encode()).hexdigest()[:8]
        t = RB.target_for(c, recs, side, masked, rag)
        st["row_" + t["row"]] += 1
        for k, v in (t.get("stats") or {}).items():
            if not k.startswith("row_"):
                st[k] += v
        if t["row"] not in ("positive", "empty_target"):
            continue
        u = by_chars.get(len(c.get("answer") or ""), [])
        reasoning = u[0].get("reasoning") if len(u) == 1 else None
        ok, why = RB.reasoning_ok(reasoning, parse_answer(c.get("answer")), t["target"], c["messages"][-1]["content"])
        st[f"reasoning|{why}"] += 1
        prov = {k: card.get(k) for k in PV.ROW_FIELDS}
        prov.update(system_prompt_sha=sys_sha, call_index=ci, task=c.get("task"))
        missing = PV.row_provenance_ok(prov)
        if missing:
            st["row_dropped_provenance"] += 1
            continue
        # reviewer ruling 25 Nov: rows STORE the teacher's trace with its match stats; the export decides (v1 = answer-only)
        ab = RB._bag(parse_answer(c.get("answer")) or {}); tb = RB._bag(t["target"])
        ctx = RB.F.fold(c["messages"][-1]["content"])
        quotes = re.findall(r'"([^"]{12,})"', reasoning or "")
        teacher = {"reasoning": reasoning, "item9_ok": ok, "item9_why": why,
                   "cell_recall": round(len(ab & tb) / len(tb), 4) if tb else None,
                   "cell_precision": round(len(ab & tb) / len(ab), 4) if ab else None,
                   "quotes": len(quotes), "quotes_in_context": sum(RB.F.fold(q) in ctx for q in quotes),
                   "tokens_est": round(len(reasoning) / 3.62) if reasoning else 0}
        out.append({"row": t["row"], "messages": c["messages"], "target": RB.answer_text(c["messages"][-1]["content"], t["target"]),
                    "teacher": teacher, "provenance": prov})
    final = RB.cap_empty(out, nnn)
    st["exported_positive"] = sum(r["row"] == "positive" for r in final)
    st["exported_empty"] = sum(r["row"] == "empty_target" for r in final)
    st["stored_teacher_traces"] = sum(1 for r in final if r["teacher"]["reasoning"])
    st["v2_rule_eligible"] = sum(1 for r in final if r["row"] == "positive" and r["teacher"]["cell_precision"] == 1.0
                                 and (r["teacher"]["cell_recall"] or 0) >= 0.9 and r["teacher"]["quotes"] == r["teacher"]["quotes_in_context"]
                                 and 0 < r["teacher"]["tokens_est"] <= 2000)
    if final:
        PV.one_prompt(final)
    os.makedirs(os.path.join(ROOT, "rows"), exist_ok=True)
    with open(os.path.join(ROOT, "rows", f"{nnn}.jsonl"), "w") as fh:
        for r in final:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    json.dump(dict(st), open(os.path.join(ROOT, "rows", f"{nnn}.stats.json"), "w"), indent=1)
    return dict(st)


def export_answer_only(files, out_path):
    """Adapter v1 export (reviewer ruling 25 Nov): answer-only SFT - messages + target, no reasoning; provenance kept."""
    n = 0
    with open(out_path, "w") as fh:
        for f in files:
            for line in open(os.path.join(ROOT, "rows", f"{f}.jsonl")):
                r = json.loads(line)
                fh.write(json.dumps({"messages": r["messages"] + [{"role": "assistant", "content": r["target"]}],
                                     "row": r["row"], "provenance": r["provenance"]}, ensure_ascii=False) + "\n")
                n += 1
    return n


if __name__ == "__main__":
    print(json.dumps(build(sys.argv[1], *(sys.argv[2:3] or [])), indent=1))
