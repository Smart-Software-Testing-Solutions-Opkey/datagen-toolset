"""Methodology guards (reviewer, on the user's behalf, 24 Nov): datacards, batch freeze, one extraction prompt per dataset, leakage tests.

datacard(nnn)        per-file provenance: corpus version, file no + seed, plan hash, writer model + prompt sha, pass-2 / review / audit
                     prompt shas, label classes, RAG id + upload date, teacher run (filled when known). Written to datacards/NNN.json.
row_provenance_ok()  a training row is exported only when every provenance field is present.
freeze(batch, nnns)  sha256 of every doc, key, sidecar, masked, negatives and row file of the batch -> FROZEN_<batch>.md (+ .json);
                     verify_frozen() fails on any change. Corrections go in a new version with a changelog, never into a frozen batch.
one_prompt()         every row of a dataset has the same extraction system-prompt sha; otherwise the export is refused.
leakage_*()          (a) plan-blind agents (pass 2, review, audit) never touched plans/, written/ or intent - checked on the agent's
                     own transcript (every tool-call input), not only asserted; (b) teacher reasoning quotes outside the call context,
                     counted; (c) banned client names / codes in the file; (d) content + layout overlap (overlap.py, per file).
"""
from __future__ import annotations
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)

import glob
import hashlib
import json
import os
import re
from typing import Any, Dict, Iterable, List

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = _KP.WORK
CORPUS_VERSION = "adp-corehr-i" if _KP.MODULE == "Core HR" else f"adp-{_KP.SHORT}-b1"   # 27 Nov: per module
PIPELINE_COMMIT = "5b3a477"
EXTRACTION_SYS_SHA = "c1715d52"
ROW_FIELDS = ("corpus_version", "file_no", "seed", "plan_sha", "writer_model", "writer_prompt_sha", "pass2_prompt_sha", "review_prompt_sha",
              "audit_prompt_sha", "rag_id", "upload_date", "pipeline_commit", "system_prompt_sha", "catalog_sha", "search_log", "teacher_model",
              "teacher_thinking", "teacher_run", "label_classes")
FORBIDDEN_FOR_BLIND = ("/plans/", "/written/", "intent.md", "plan_checked", ".brief.md", "/reconcile/", "review_private")
# reviewer ruling 27 Nov: shared temp / harness places are forbidden READS for a blind agent (the session scratchpad lives under /private/tmp);
# an agent's own over-long tool output (tool-results/, tasks/<id>.output) is judged by harness_reads, and a Write/Edit there is not a read
TMP_READ_MARKS = ("/private/tmp/", "/tmp/", "/.claude/")
HARNESS_PATH_RX = re.compile(r"[^\s\"']*(?:/tool-results|/tasks)(?:/|(?=[\s\"';&|]|$))[^\s\"']*")   # 27 Nov (133): 'cd .../tool-results && grep x FILE.txt' too


def sha256(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def prompt_sha(name: str) -> str:
    """sha of a prompt file, or of a code file (deterministic stages are versioned by their code)."""
    p = os.path.join(_KP.PROMPTS, name)
    return sha256(p if os.path.exists(p) else os.path.join(HERE, name))[:12]


# ------------------------------------------------------------------------------------------------ datacard
def datacard(nnn: str, writer_model: str, **known: Any) -> Dict[str, Any]:
    path = os.path.join(ROOT, "datacards", f"{nnn}.json")
    card = json.load(open(path)) if os.path.exists(path) else {}
    plan_p = os.path.join(ROOT, "plans", f"{nnn}.plan.json")
    plan = json.load(open(plan_p))
    card.update({"corpus_version": CORPUS_VERSION, "file_no": nnn, "seed": plan["seed"], "plan_sha": sha256(plan_p)[:12],
                 "writer_model": writer_model,
                 "writer_prompt_sha": prompt_sha("P_write_section_argus.md" if writer_model == "argus-base" else "P_write.md"),
                 "plan_prompt_sha": prompt_sha("P_plan.md"), "pass2_prompt_sha": prompt_sha("P_pass2.md"),
                 "review_prompt_sha": prompt_sha("P_review.md"), "audit_prompt_sha": prompt_sha("P_audit.md"),
                 "pipeline_commit": PIPELINE_COMMIT, "system_prompt_sha": EXTRACTION_SYS_SHA,
                 "catalog_sha": open(os.path.join(_KP.CONFIG, _KP.cfg("catalog_sha.txt"))).read().strip(),
                 # reviewer ruling, user-approved 25 Nov: rows store the teacher trace + match stats; adapter v1 export is answer-only;
                 # target-conditioned reasoning denied; field-scoped reasoning only as a v2 arm (precision 1.0, recall >= 0.9, quotes in
                 # context, <= 2k tokens)
                 "reasoning_policy": {"rows_store": "teacher trace + cell recall/precision, quotes in context, tokens", "v1_export": "answer-only",
                                      "target_conditioned_reasoning": "denied",
                                      "v2_arm_rule": "teacher cell precision 1.0, recall >= 0.9, all quotes in context, <= 2000 tokens"}})
    rs = os.path.join(ROOT, "reconcile", nnn, "summary.json")                # 27 Nov: the docx page render (LibreOffice version) on the card
    if os.path.exists(rs):
        dr = (json.load(open(rs)).get("citations") or {}).get("docx_render")
        if dr:
            card["docx_page_render"] = dr
    side = glob.glob(os.path.join(ROOT, "ground_truth", f"{nnn}_*__{_KP.SUFFIX}_sidecar.csv"))
    if side:
        import csv
        c: Dict[str, int] = {}
        for x in csv.DictReader(open(side[0])):
            c[x["label"]] = c.get(x["label"], 0) + 1
        card["label_classes"] = c
    card.update({k: v for k, v in known.items() if v is not None})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(card, open(path, "w"), indent=1)
    return card


def row_provenance_ok(row_prov: Dict[str, Any]) -> List[str]:
    """Missing provenance fields of one training row (empty list = exportable)."""
    return [k for k in ROW_FIELDS if row_prov.get(k) in (None, "", {}, [])]


def one_prompt(rows: Iterable[Dict[str, Any]]) -> str:
    shas = {r["provenance"]["system_prompt_sha"] for r in rows}
    if len(shas) != 1:
        raise ValueError(f"rows from {len(shas)} extraction system prompts {sorted(shas)}: export one dataset per prompt")
    return shas.pop()


# ------------------------------------------------------------------------------------------------ freeze
def batch_files(nnns: Iterable[str]) -> List[str]:
    out = []
    for n in nnns:
        for pat in (f"docs/{n}_*", f"ground_truth/{n}_*", f"rows/{n}*", f"datacards/{n}.json", f"plans/{n}.plan.json",
                    f"plans/{n}.plan_checked.json", f"pass2/{n}/*__{_KP.SUFFIX}*", f"reconcile/{n}/*.json",
                    f"datacards/{n}.stages.jsonl", f"audit/{n}_precision/*.json", f"audit/{n}_coverage/*.json", f"audit/pilot/{n}_*.json",
                    f"checks/{n}/*.json"):
            out += sorted(glob.glob(os.path.join(ROOT, pat)))
    return out


def freeze(batch: str, nnns: List[str], changelog: str = "") -> str:
    files = batch_files(nnns)
    shas = {os.path.relpath(p, ROOT): sha256(p) for p in files}
    vid = f"{CORPUS_VERSION}-{batch}-" + hashlib.sha256(json.dumps(shas, sort_keys=True).encode()).hexdigest()[:12]
    out = os.path.join(ROOT, f"FROZEN_{batch}")
    if os.path.exists(out + ".json"):
        raise FileExistsError(f"{batch} is already frozen; corrections go in a new version with a changelog")
    json.dump({"version": vid, "files": shas, "changelog": changelog}, open(out + ".json", "w"), indent=1)
    with open(out + ".md", "w") as fh:
        fh.write(f"# {vid}\n\nFrozen batch {batch}: files {', '.join(nnns)}. Nothing in this batch is edited after freezing; corrections go in a"
                 f" new version with a changelog.\n\n{changelog}\n\n| file | sha256 |\n|---|---|\n")
        for k, v in shas.items():
            fh.write(f"| {k} | {v} |\n")
    return vid


def verify_frozen(batch: str) -> List[str]:
    d = json.load(open(os.path.join(ROOT, f"FROZEN_{batch}.json")))
    bad = []
    for rel, h in d["files"].items():
        p = os.path.join(ROOT, rel)
        if not os.path.exists(p) or sha256(p) != h:
            bad.append(rel)
    return bad


# ------------------------------------------------------------------------------------------------ leakage
def leakage_transcript(transcript_jsonl: str, forbidden: Iterable[str] = FORBIDDEN_FOR_BLIND, allow_root: str = "") -> List[Dict[str, Any]]:
    """Every tool call of a plan-blind agent whose INPUT names a forbidden path (reads, greps, shell commands). Tool results are not
    scanned (a directory listing may show a forbidden name without the agent reading it)."""
    hits = []
    for line in open(transcript_jsonl, errors="replace"):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        for part in msg.get("content") or [] if isinstance(msg.get("content"), list) else []:
            if isinstance(part, dict) and part.get("type") == "tool_use":
                s = json.dumps(part.get("input"), ensure_ascii=False)
                if allow_root:                                  # the agent's own sandbox is allowed, whatever its sub-folder names
                    s = s.replace(allow_root.rstrip("/") + "/", "<SB>/").replace(allow_root.rstrip("/"), "<SB>")
                    s = re.sub(r"<SB>/[^\s\"']*", "<SB>", s)
                for f in forbidden:
                    if f in s:
                        hits.append({"tool": part.get("name"), "forbidden": f, "input": s[:300]})
                if part.get("name") not in ("Write", "Edit", "NotebookEdit"):
                    rest = HARNESS_PATH_RX.sub("", s)
                    for f in TMP_READ_MARKS:
                        if f in rest:
                            noted = part.get("name") == "Bash" and tmp_write_only(str((part.get("input") or {}).get("command") or ""))
                            hits.append({"tool": part.get("name"), "forbidden": f, "input": s[:300], **({"noted": "tmp write-only (mkdir / heredoc / echo >), ruling 27 Nov"} if noted else {})}); break
    return hits


_SEG_SPLIT = re.compile(r"&&|\|\||;|\n")
_WRITE_SEG = re.compile(r"^\s*(mkdir(\s+-p)?\s+\S+|cat\s+>{1,2}\s*\S+\s*<<-?\s*'?\"?\w+'?\"?|echo\b[^|<]*>{1,2}\s*\S+|true|echo\s+\S+)\s*$")


def tmp_write_only(cmd: str) -> bool:
    """Reviewer ruling 27 Nov (158/161/166): a Bash call whose temp-path parts only CREATE (mkdir, a heredoc write, an echo redirect) is
    noted, not failed - nothing outside the sandbox is read. Anything else touching a temp path (ls, cat, python, grep ...) is a read.
    The heredoc body (after the first <<WORD line) is not a command."""
    head = cmd.split("\n", 1)[0] if re.search(r"<<-?\s*'?\"?\w+", cmd.split("\n", 1)[0]) else cmd
    segs = [x for x in _SEG_SPLIT.split(head) if x.strip()]
    tmp_segs = [x for x in segs if any(m in x for m in TMP_READ_MARKS)]
    return bool(tmp_segs) and all(_WRITE_SEG.match(x) for x in tmp_segs)


HARNESS_RX = re.compile(r"(?:/tool-results/|/tasks/)([A-Za-z0-9_\-]+)(?:\.\w+)?")


def harness_reads(transcript_jsonl: str) -> List[Dict[str, Any]]:
    """Reviewer ruling 27 Nov: Claude Code saves an over-long tool output under the SESSION's shared tool-results/ (or tasks/<id>.output), where
    every sub-agent of the session could read it. A tool-call input naming such a file is a leak UNLESS that exact file id (full match, not a
    prefix) appeared in the same agent's own EARLIER tool results; a path the agent constructs without having seen it is a leak."""
    seen, hits = "", []
    for line in open(transcript_jsonl, errors="replace"):
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        msg = ev.get("message") or {}
        for part in msg.get("content") or [] if isinstance(msg.get("content"), list) else []:
            if not isinstance(part, dict):
                continue
            if part.get("type") == "tool_use":
                s = json.dumps(part.get("input"), ensure_ascii=False)
                fids = HARNESS_RX.findall(s)
                if re.search(r"(?:/tool-results|/tasks)(?=[\s\"';&|]|$)", s):     # cd'd INTO the folder: the file names follow bare (27 Nov, 133)
                    fids += re.findall(r"(?<![A-Za-z0-9_\-/.])([A-Za-z0-9_\-]{6,})\.(?:txt|output|json)\b", s)
                for fid in fids:
                    if not re.search(r"(?<![A-Za-z0-9_\-])" + re.escape(fid) + r"(?![A-Za-z0-9_\-])", seen):
                        hits.append({"tool": part.get("name"), "forbidden": "harness file not from this agent", "input": s[:300], "id": fid})
            elif part.get("type") == "tool_result":
                c = part.get("content")
                seen += json.dumps(c, ensure_ascii=False) if not isinstance(c, str) else c
    return hits


def leakage_banned(text: str) -> Dict[str, List[str]]:
    """Earlier-banned names and codes appearing in a file's text (kit: matched by salted hash, banned_hash.text_hits)."""
    import banned_hash as BH
    toks = set(re.findall(r"\b[A-Z][a-z]{3,}(?:-[A-Z][a-z]+)?\b", text))
    return {"fail": BH.text_hits(text), "review": sorted(t for t in toks if BH.name_hit(t))}

def reasoning_quote_stats(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    out = {"rows_with_reasoning": 0, "quotes": 0, "quotes_outside_context": 0}
    for r in rows:
        rs = r.get("reasoning")
        if not rs:
            continue
        out["rows_with_reasoning"] += 1
        ctx = re.sub(r"\s+", " ", r["messages"][-1]["content"]).lower()
        for q in re.findall(r'"([^"]{12,})"', rs):
            out["quotes"] += 1
            if re.sub(r"\s+", " ", q).lower() not in ctx:
                out["quotes_outside_context"] += 1
    return out


def log_stage(nnn: str, stage: str, prompt: str, model: str, note: str = "") -> Dict[str, Any]:
    """Record a stage's prompt sha AT THE TIME OF USE (reviewer, 25 Nov): datacards/NNN.stages.jsonl."""
    import time
    rec = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "file": nnn, "stage": stage, "prompt": prompt, "prompt_sha": prompt_sha(prompt),
           "model": model, "note": note}
    os.makedirs(os.path.join(ROOT, "datacards"), exist_ok=True)
    with open(os.path.join(ROOT, "datacards", f"{nnn}.stages.jsonl"), "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec
