"""C13 row builder, v2 (reviewer methodology audit, 24 Nov: blockers 1-2, items 5, 6, 9, 10, empty-row cap).

One training row per recorded extraction call: the deployed prompt -> a target in the deployed answer format.

Every key value is first LOCATED in the file's RAG text (the ChunkedDoc lines the pipeline reads, (unit, n, text)), independently of the
call: its own lines (value / surface, narrowed by its quote where one exists - quotes may span lines), its basis lines (code / implied /
group / exception / composed / parent-population forms) and the lines naming its record (key or identity variant).
Per call, each value of an asked section is exactly one of:
  target      the record is named in the context, all evidence is in the context, and the value is linked to its record (the record
              named on its evidence line, in the same unit, or on one of its basis lines). Short tokens (<= 3 characters, Yes/No) only
              when the record is named on the value's own line.
  invisible   none of its evidence is in the context: correctly not a target.
  ambiguous   visible but not linkable / partly outside the context / short token off the record's line / not matchable in the RAG text
              while its quote's chunk is in the context -> the WHOLE ROW is excluded (dropping a visible value would teach omission).
A record is emitted only with at least one target value, its identity written as the context writes it (key or variant).
Implied / group / exception / parent-population values carry "implied": the basis line number when the basis is in the record's unit,
else {"unit": u, "line": n}.
Production parity: system prompt sha c1715d52; every context line must equal the CURRENT RAG line, else the row is excluded."""
from __future__ import annotations

import collections
import csv
import hashlib
import json
import random
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import forms as F

IMPLIED_FORMS = {"implied", "group", "parent_population", "exception"}
BASIS_FORMS = IMPLIED_FORMS | {"composed"}
SYS_SHA = "c1715d52"
Line = Tuple[str, int, str]                          # (unit, n, text) - n restarts per unit


# ------------------------------------------------------------------------------------------------ parsing
def ctx_lines(user: str) -> List[Line]:
    out, unit = [], ""
    doc = user[user.index("DOCUMENT ("):] if "DOCUMENT (" in user else ""
    for line in doc.split("\n"):
        m = re.match(r"## UNIT: (.*)", line)
        if m:
            unit = m.group(1).strip(); continue
        m = re.match(r"L(\d+): (.*)", line)
        if m:
            out.append((unit, int(m.group(1)), m.group(2)))
    return out


def schema(user: str) -> Tuple[set, set]:
    head = user[:user.index("DOCUMENT (")] if "DOCUMENT (" in user else user
    head = head.split("\nCHECKLIST")[0]
    rep = set(re.findall(r'REPEATING SECTION "([^"]+)"', head))
    recs = set(re.findall(r"^- ([^|\n(]+)\|", head, re.M))
    return {r.strip() for r in recs} | rep, rep


def rag_lines_from_repr(text: str) -> List[Line]:
    """Lines of a ChunkedDoc repr (benchmark.run.chunked_from_rag). Python's repr quotes a string with double quotes when it holds an
    apostrophe, so both quote styles are parsed (and literal-evaluated, which also undoes escapes)."""
    import ast
    out = []
    q = r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")"""
    for m in re.finditer(r"Line\(unit=" + q + r", n=(\d+), text=" + q, text):
        out.append((ast.literal_eval(m.group(1)), int(m.group(2)), ast.literal_eval(m.group(3))))
    return out


def short(v: str) -> bool:
    f = F.fold(v)
    return len(f) <= 3 or f in ("yes", "no", "true", "false")


# ------------------------------------------------------------------------------------------------ the key
def load_key(stem: str):
    """task -> [records {key, variants, rows {(section, row): {field: value}}}]; sidecar per (task, key, section, row, field); masked."""
    raw = json.load(open(stem + ".json"))
    side = {}
    variants = collections.defaultdict(set)
    for x in csv.DictReader(open(stem + "_sidecar.csv")):
        side[(x["task"], x["record_key"], x["file_id"], str(x.get("row", "0")), x["field"])] = x
        for v in (x.get("identity_variants") or "").split(" || "):
            if v:
                variants[(x["task"], x["record_key"])].add(v)
    recs = collections.defaultdict(list)
    for c in raw["categories"]:
        for t in c["tasks"]:
            for r in t["records"]:
                rows = {}
                for sec, rs in r["files"].items():
                    for i, row in enumerate(rs):
                        rows[(sec, i)] = row
                recs[t["TaskName"]].append({"key": r["record_key"], "variants": sorted(variants[(t["TaskName"], r["record_key"])]), "rows": rows})
    masked = set()
    try:
        for x in csv.DictReader(open(stem + "_masked.csv")):
            masked.add((x["task"], x["file_id"]))
    except FileNotFoundError:
        pass
    return recs, side, masked


# ------------------------------------------------------------------------------------------------ locating values in the RAG text
_BULLET = re.compile(r"^(?:\s*[▪•\-*–—·◦●]\s*)+")


def unbullet(s: str) -> str:
    """Leading list-bullet glyphs ("▪", "•", "-", "*", "–" ...) are formatting, not text: the RAG rewrites them (019: "▪" -> "- ")."""
    return _BULLET.sub("", str(s or ""))


def find_lines(text: str, lines: Sequence[Line]) -> List[int]:
    """Indices of lines holding the text; a text spanning lines (a multi-line quote) matches a run of up to 6 consecutive lines of one unit.
    Leading bullet glyphs are ignored on both sides (reviewer ruling 25 Nov)."""
    text = unbullet(text)
    f = F.fold(text)
    if not f:
        return []
    hits = [i for i, l in enumerate(lines) if F.present(text, F.fold(unbullet(l[2])))]
    if hits:
        return hits
    for i in range(len(lines)):
        acc = ""
        for j in range(i, min(len(lines), i + 6)):
            if lines[j][0] != lines[i][0]:
                break
            acc = (acc + " " + F.fold(unbullet(lines[j][2]))).strip()
            if f in acc:
                return list(range(i, j + 1))
    return []


def locate(value: str, sc: Dict[str, str], ident: List[str], lines: Sequence[Line]) -> Dict[str, Any]:
    form = sc.get("plan_form") or "literal"
    surface = sc.get("surface") or value
    quote = sc.get("quote") or ""
    rec_lines = sorted({i for x in ident if x for i in find_lines(x, lines)})
    qlines = find_lines(quote, lines) if quote and F.fold(quote) != F.fold(surface) else []
    own = find_lines(surface, lines) or (find_lines(value, lines) if F.fold(value) != F.fold(surface) else [])
    if qlines:
        near = [i for i in own if i in qlines]
        own = near or own
    basis = []
    if form in BASIS_FORMS:
        for b in [x for x in (sc.get("basis") or "").split(" || ") if x]:
            basis.append(find_lines(b, lines))
    if form == "code_defined" and sc.get("code"):
        basis.append([i for i, l in enumerate(lines) if F.present(sc["code"], F.fold(l[2])) and F.present(surface, F.fold(l[2]))])
        basis.append([i for i, l in enumerate(lines) if F.present(sc["code"], F.fold(l[2])) and any(F.present(x, F.fold(l[2])) for x in ident if x)])
    located = bool(own) or (form in IMPLIED_FORMS and bool(basis) and all(basis))
    return {"form": form, "own": own, "basis": basis, "rec": rec_lines, "quote": qlines, "located": located}


def _ptr(rag, idxs, unit):
    i = min(idxs)
    u, n, _ = rag[i]
    return n if unit is not None and u == unit else {"unit": u, "line": n}


# ------------------------------------------------------------------------------------------------ per call
# C-GL-01 (C-VSV/AH count-once, reviewer amendment 27 Nov): a segment value's attributes are ONE fact accepted under either placement.
# A row asking the NON-owning placement while the key holds the attributes under the twin must not teach their absence.
CVSV_AH = {"Manage Chart of Accounts Value Set Values": ("Line", "Manage Account Hierarchies", "Header"),
           "Manage Account Hierarchies": ("Header", "Manage Chart of Accounts Value Set Values", "Line")}
CVSV_AH_ATTRS = {"Enabled", "Enabled Flag", "Start Date", "End Date", "Summary Flag", "Allow Posting", "Allow Posting Flag", "Allow Budgeting",
                 "Allow Budgeting Flag", "Account Type", "Third Party Control Account", "Reconcile", "Reconcile Flag", "Financial Category",
                 "Description", "Description US"}


def other_placement_holds(task, asked, recs, ctx_text):
    """True when `task` asks its C-VSV/AH attribute section and the key holds those attributes under the twin task for a value whose code
    is in the context."""
    if task not in CVSV_AH:
        return False
    my_sec, twin, twin_sec = CVSV_AH[task]
    if my_sec not in asked:
        return False
    for r in recs.get(twin, []):
        for (sec, _i), row in r["rows"].items():
            if sec == twin_sec and any(f in CVSV_AH_ATTRS and str(v).strip() for f, v in row.items()):
                val = str(row.get("Value") or "").strip()
                if val and re.search(r"(?<![A-Za-z0-9_])" + re.escape(val) + r"(?![A-Za-z0-9_])", ctx_text):
                    return True
    return False


def target_for(call: Dict[str, Any], recs, side, masked, rag: Sequence[Line]) -> Dict[str, Any]:
    st = collections.Counter()
    task = call["task"]
    msgs = call["messages"]
    if hashlib.sha1(msgs[0]["content"].encode()).hexdigest()[:8] != SYS_SHA and not call.get("_test_sys_ok"):
        st["row_excluded_system_prompt"] = 1
        return {"row": "excluded_system_prompt", "stats": st}
    user = msgs[-1]["content"]
    asked, rep = schema(user)
    ctx = ctx_lines(user)
    cur = {(u, n): t for u, n, t in rag}
    stale = [(u, n) for u, n, t in ctx if F.fold(cur.get((u, n), "\0")) != F.fold(t)]
    if stale:
        st["row_excluded_stale_context"] = 1; st["stale_lines"] = len(stale)
        return {"row": "excluded_stale_context", "stats": st}
    if any((task, s) in masked for s in asked):
        st["row_excluded_masked"] = 1
        return {"row": "excluded_masked", "stats": st}
    if other_placement_holds(task, asked, recs, "\n".join(t for _u, _n, t in ctx)):
        st["row_excluded_cvsv_ah_other_placement"] = 1                 # masked, never trained as absent (C-GL-01)
        return {"row": "excluded_cvsv_ah_other_placement", "stats": st}
    ctx_keys = {(c[0], c[1]) for c in ctx}
    in_ctx = {i for i, (u, n, _) in enumerate(rag) if (u, n) in ctx_keys}
    out, ambiguous = [], []
    for r in recs.get(task, []):
        ident = [r["key"]] + list(r.get("variants") or [])
        values, implied, lns = {}, {}, collections.OrderedDict()
        anchors: List[int] = []
        for (sec, i), row in r["rows"].items():
            if sec not in asked:
                st["other_part"] += sum(1 for v in row.values() if str(v).strip()); continue
            for f, v in row.items():
                v = str(v)
                if not v.strip():
                    continue
                sc = side.get((task, r["key"], sec, str(i), f)) or side.get((task, r["key"], sec, "0", f)) or {}
                if sc.get("key_copy") == "Y" or sc.get("label") == "link":
                    continue                                   # link copies (C1) follow their header
                ev = locate(v, sc, ident, rag)
                form = ev["form"]
                vis_own = [x for x in ev["own"] if x in in_ctx]
                vis_basis = [[x for x in b if x in in_ctx] for b in ev["basis"]]
                vis_quote = [x for x in ev["quote"] if x in in_ctx]
                rec_ctx = [x for x in ev["rec"] if x in in_ctx]
                if not ev["located"]:
                    # not matchable in the RAG text: unsafe when its quote's chunk, or its named record, is in the context
                    if vis_quote or rec_ctx:
                        ambiguous.append((r["key"], sec, f, "value not matched in the RAG text")); continue
                    st[f"invisible|{form}"] += 1; continue
                # reviewer ruling 24 Nov: a reference field defined by a code - the code at the record visible, its definition not ->
                # the target is the CODE as written (production's name_references resolves it); with the definition -> the name
                if form == "code_defined" and sc.get("code") and sc.get("ref_field") == "Y" and len(ev["basis"]) == 2:
                    defn, at_rec = [x for x in ev["basis"][0] if x in in_ctx], [x for x in ev["basis"][1] if x in in_ctx]
                    if at_rec and not defn:
                        v = sc["code"]
                        st["target|code_as_written"] += 1
                        anchors.append(at_rec[0])
                        if sec in rep:
                            lns.setdefault((sec, i), {"section": sec, "source": {"unit": rag[at_rec[0]][0], "line": rag[at_rec[0]][1]},
                                                      "values": {}})["values"][f] = v
                        else:
                            values[f"{sec}|{f}"] = v
                        continue
                # the value is visible when its own text is in the context (implied forms: any basis line)
                visible = bool(vis_own) if form not in IMPLIED_FORMS else any(vis_basis)
                if not visible:
                    st[f"invisible|{form}"] += 1; continue
                if ev["basis"] and not all(vis_basis):
                    st[f"invisible_partial_evidence|{form}"] += 1; continue      # the link or basis is outside: omission is correct
                if not rec_ctx:
                    ambiguous.append((r["key"], sec, f, "value visible, record not named in the context")); continue
                ev_lines = vis_own or [x for b in vis_basis for x in b]
                same_line = any(x in rec_ctx for x in ev_lines)
                same_unit = any(rag[x][0] == rag[y][0] for x in ev_lines for y in rec_ctx)
                basis_names = any(x in rec_ctx for b in vis_basis for x in b)
                if (short(v) or short(sc.get("surface") or v)) and form not in IMPLIED_FORMS and not same_line:
                    ambiguous.append((r["key"], sec, f, "short token off the record's own line")); continue
                if form not in IMPLIED_FORMS and not (same_line or same_unit or basis_names):
                    ambiguous.append((r["key"], sec, f, "not linked to its record")); continue
                st[f"target|{form}"] += 1
                anchor = min(ev_lines)
                anchors.append(anchor)
                if sec in rep:
                    e = lns.setdefault((sec, i), {"section": sec, "source": {"unit": rag[anchor][0], "line": rag[anchor][1]}, "values": {}})
                    e["values"][f] = v
                    if form in IMPLIED_FORMS:
                        e.setdefault("implied", {})[f] = _ptr(rag, [x for b in vis_basis for x in b] or ev_lines, rag[anchor][0])
                else:
                    values[f"{sec}|{f}"] = v
                    if form in IMPLIED_FORMS:
                        implied[f"{sec}|{f}"] = [x for b in vis_basis for x in b] or ev_lines
        if not values and not lns:
            continue
        rec_ctx_all = [x for x in sorted({i for xx in ident if xx for i in find_lines(xx, rag)}) if x in in_ctx]
        s = next((a for a in sorted(anchors) if a in rec_ctx_all), min(rec_ctx_all))
        shown = next((x for x in ident if x and F.present(x, F.fold(rag[s][2]))), r["key"])
        rec = {"identity": shown, "source": {"unit": rag[s][0], "line": rag[s][1]}, "values": values}
        if implied:
            rec["implied"] = {k: _ptr(rag, idx, rag[s][0]) for k, idx in implied.items()}
        if lns:
            rec["lines"] = list(lns.values())
        out.append(rec)
    if ambiguous:
        st["row_excluded_ambiguous"] = 1
        for a in ambiguous:
            st[f"ambiguous|{a[3]}"] += 1
        return {"row": "excluded_ambiguous", "stats": st, "ambiguous": ambiguous}
    st["row_positive" if out else "row_empty_target"] = 1
    return {"row": "positive" if out else "empty_target", "target": {"records": out}, "stats": st}


# ------------------------------------------------------------------------------------------------ answer text, reasoning, caps
def preamble(user: str, target: Dict[str, Any]) -> str:
    asked, rep = schema(user)
    used = collections.defaultdict(set)
    for r in target["records"]:
        for k in r["values"]:
            used[k.split("|", 1)[0]].add((r["source"]["unit"], r["source"]["line"]))
        for l in r.get("lines", []):
            used[l["section"]].add((l["source"]["unit"], l["source"]["line"]))
    if "\nCHECKLIST" in user.split("DOCUMENT (")[0]:
        return "\n".join(f"{s}: " + (", ".join(f'"{u}" L{n}' for u, n in sorted(used.get(s, ()))) or "none") for s in sorted(asked))
    units = list(dict.fromkeys(u for s in used.values() for u, _ in sorted(s)))
    return ("The task's values are in " + ", ".join(f'"{u}"' for u in units) + ".") if units else "none"


def answer_text(user: str, target: Dict[str, Any]) -> str:
    return preamble(user, target) + "\n\n" + json.dumps(target, ensure_ascii=False, separators=(",", ":"))


def _bag(d: Dict[str, Any]) -> collections.Counter:
    b = collections.Counter()
    for r in d.get("records") or []:
        for k, v in (r.get("values") or {}).items():
            b[(k.split("|", 1)[-1], F.fold(v))] += 1
        for l in r.get("lines") or []:
            for k, v in (l.get("values") or {}).items():
                b[(k, F.fold(v))] += 1
    return b


def reasoning_ok(reasoning: Optional[str], teacher_answer: Optional[Dict[str, Any]], target: Dict[str, Any], context_user: str,
                 max_tokens: int = 2000) -> Tuple[bool, str]:
    """Item 9: reasoning only when the teacher's parsed values EQUAL the target (F1 = 1.0, non-empty target), short enough, every quote in
    the context, and no value it asserts for a target field differs from the target."""
    if not reasoning:
        return False, "no reasoning"
    if not target.get("records"):
        return False, "empty target"
    if teacher_answer is None or _bag(teacher_answer) != _bag(target):
        return False, "teacher values differ from the target"
    if len(reasoning) / 3.62 > max_tokens:
        return False, "too long"
    ctx = F.fold(context_user)
    for q in re.findall(r'"([^"]{12,})"', reasoning):
        if F.fold(q) not in ctx:
            return False, "quote not in context"
    tvals = collections.defaultdict(set)
    for (f, v) in _bag(target):
        tvals[f].add(v)
    for f, vs in tvals.items():
        for m in re.finditer(re.escape(f) + r'\s*(?:is|=|:|->|→)\s*"?([^",.;\n]{1,60})', reasoning, re.I):
            said = F.fold(m.group(1)).strip()
            if said and not any(said == v or said.startswith(v) for v in vs):
                return False, f"reasoning asserts {f} = {said!r}"
    return True, "ok"


def cap_empty(rows: List[Dict[str, Any]], seed: str) -> List[Dict[str, Any]]:
    """Empty-target rows at most 1:1 with positive rows (design §7), chosen deterministically."""
    pos = [r for r in rows if r["row"] == "positive"]
    emp = [r for r in rows if r["row"] == "empty_target"]
    random.Random("empty:" + seed).shuffle(emp)
    return pos + emp[:len(pos)]
