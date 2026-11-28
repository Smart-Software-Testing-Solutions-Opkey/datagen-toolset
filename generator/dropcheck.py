"""Review-drop reason check (C-004) with the bare-reference rule (reviewer ruling 27 Nov, file 106). Same function in the kit's emit step
and hub accept step 10.

A blind-review `drop` passes when its reason says the text has no basis for the value (REVIEW_DROP_OK). A drop whose reason says the
object is only a BARE REFERENCE (named as another record's value, never given a field of its own) passes only when
  1. it is RECORD-level: every queued item of that (task, record) was dropped and the final key holds no such record - a field-level drop
     phrased that way still fails (a stated value on its own record is never droppable for being "a reference"), and
  2. the record's name is still kept as a reference value somewhere else in the final key (e.g. Position -> Job = "Data Centre Technician");
     otherwise the drop would have removed stated values.
Anything else is an inference reason (should be a mask) -> the hub decides."""
from __future__ import annotations

import collections
import re
from typing import Any, Dict, Iterable, List, Tuple

REVIEW_DROP_OK = re.compile(r"no (stated )?basis|not (stated|in the (text|document|file))|nowhere in the|does not (state|appear)", re.I)
BARE_REF = re.compile(r"bare reference|bare mention|only (as )?(a |the )?(\w+ )?(reference|mention|name)|not its own record|own-record rule"
                      r"|\bnamed only\b|\bis not an? [\w ]{0,40}\brecord\b|no (other )?(catalog )?field[\w ]{0,30}beyond its name"
                      r"|\(a reference\b", re.I)          # 27 Nov (318): the record rule phrased in other words
# C-011 open items (reviewer ruling 27 Nov, file 116): the reason cites it AND the source line in the document carries an open marker
C011_REASON = re.compile(r"C-011|TBC|TBD|to be (validated|confirmed)|not (yet )?(validated|confirmed)|open item|pending|unconfirmed", re.I)
OPEN_MARK = re.compile(r"\bTBC\b|\bTBD\b|to be (validated|confirmed)|not (yet )?(validated|confirmed)|\bopen\b|\bpending\b|validated\W{0,3}N\b", re.I)
VERBS = ("manage ", "configure ", "set ", "define ", "maintain ")
# Reviewer ruling 27 Nov (142): an UNSTATED system default (class 2: a status / active / default / enabled flag the text never states,
# only dates or opens the record) is a valid DROP - not a target; leaving it unwritten is the behaviour trained. Scoped to such fields.
SYSDEFAULT_REASON = re.compile(r"no text states|never stat|not stated|system default|only an? (effective|opening|start)\W{0,3}(/\W{0,3}\w+\W{0,3})?dat", re.I)
# Reviewer ruling 27 Nov (144): a value the text states for ANOTHER record is a valid drop (a reading's placement error), when the reason
# NAMES the record it belongs to, or says the text gives THIS record a different value or none.
NONE_FOR_THIS = re.compile(r"no \w[\w ]{0,40} (is|was|are) stated for|states nothing (about|for)|gives (this|it) (a different value|no value)|only (added|given|stated) (on|for)", re.I)
DEFAULT_FIELD = re.compile(r"\b(status|active|default|enabled)\b", re.I)
# Reviewer ruling 27 Nov (161/164/168/172): a C-045 PLACEMENT drop (the value belongs on another address slot by the convention) is valid
# only when the SAME value text is kept in another field of the SAME record in the final key; otherwise it is a mask.
C045_REASON = re.compile(r"C-045|address line ?[12]|line 1|goes on (address )?line|floor|level .{0,20}line", re.I)


# Reviewer ruling 27 Nov (406): a DUPLICATE-ROW drop (the reason says the cell is a second copy / duplicate row of a fact) is valid only
# when the IDENTICAL value of the SAME field is present on another row of the same record and section in the final key; else a mask.
DUP_REASON = re.compile(r"duplicate|second (copy|row)|same (fact|row|value)|copy of|repeats? (the )?same", re.I)


def _dup_kept(item, key_rows) -> bool:
    """key_rows: the FINAL key's (task, record_key, section, row, field, value). The dropped cell itself is not in the final key, so an
    identical value under the same task / record / section / field is the copy kept on another row."""
    vals = {_f(c) for c in (item.get("candidates") or [item.get("value")]) if c}
    names = {_f(item.get("record"))} | {_f(n) for n in item.get("record_names") or []}
    task, sec, fld = item.get("task"), _f(item.get("section")), _f(item.get("field"))
    if not vals:
        return False
    if any(t == task and _f(r) in names and _f(s) == sec and _f(f) == fld and _f(v) in vals and str(i) != str(item.get("row"))
           for t, r, s, i, f, v in key_rows):
        return True
    # the duplicate row's KEY cell (its value is the record's own name, a link copy the hand-in strips): kept when the same record and
    # section still has another row in the final key (27 Nov, 406 at hub accept)
    return vals <= names and any(t == task and _f(r) in names and _f(s) == sec and str(i) != str(item.get("row"))
                                 for t, r, s, i, f, v in key_rows)


def _kept_in_slot(item, cells) -> bool:
    vals = [_f(c) for c in (item.get("candidates") or [item.get("value")]) if c]
    task, fld = item.get("task"), _f(item.get("field"))
    names = {_f(item.get("record"))} | {_f(n) for n in item.get("record_names") or []}
    return bool(vals) and any(t == task and _f(r) in names and _f(f) != fld and any(v and v in _f(val) for v in vals)
                              for t, r, f, val in cells)


def object_noun(task):
    """'Manage Legal Authorities' -> 'legal authorit'; 'Manage Job' -> 'job' (the stem a referencing field name carries)."""
    t = _f(task)
    for v in VERBS:
        if t.startswith(v):
            t = t[len(v):]
    t = re.sub(r"(ies|s)$", "", t) if not t.endswith("ss") else t
    return t


def referenced_tasks(catalog_raw):
    """Tasks that at least one catalog field refers to: a field (dynamic dropdown or plain) whose name carries the task's object noun,
    in ANOTHER task. Broader than dynamic dropdowns only, so condition 2 applies in more cases (stricter)."""
    tasks = [t["TaskName"].strip() for c in catalog_raw["categoriesSchema"] for t in c["Tasks"]]
    fields = [(t["TaskName"].strip(), _f(x.get("systemField"))) for c in catalog_raw["categoriesSchema"] for t in c["Tasks"]
              for s in t.get("SubtasksForFieldData") or [] for f in s["Files"] for x in f["Fields"]]
    out = set()
    for task in tasks:
        n = object_noun(task)
        if len(n) >= 3 and any(owner != task and re.search(r"(^|\s)" + re.escape(n), fname) for owner, fname in fields):
            out.add(task)
    return out


STATUS_COL = re.compile(r"validated|confirmed|status|approved", re.I)
OPEN_CELL = re.compile(r"^(n|no|open|tbc|tbd|pending|draft|proposed)$", re.I)


def _open_source(text, x, v):
    """Mechanical, on the document text only: the source line (the one holding the quote or the candidate value) is open when
    (a) it carries an open marker itself, or (b) its row's cell under a status-like column header (Validated / Confirmed / Status /
    Approved) is N / No / Open / TBC / TBD / Pending / Draft / Proposed, or (c) another line naming the row's id (its first cell, e.g.
    A-04) carries an open marker."""
    if not text:
        return False
    lines = text.split("\n")
    keys = [k for k in [v.get("quote")] + list(x.get("candidates") or []) if k and len(str(k).strip()) >= 3]
    for n, line in enumerate(lines):
        if not any(_f(k) in _f(line) for k in keys):
            continue
        if OPEN_MARK.search(line):
            return True
        cells = [c.strip() for c in line.split("|")]
        if len(cells) > 1:
            for h in range(n - 1, max(-1, n - 40), -1):          # the nearest header row above with the same column count
                hc = [c.strip() for c in lines[h].split("|")]
                if len(hc) == len(cells) and any(STATUS_COL.search(c) for c in hc):
                    if any(STATUS_COL.search(hcol) and OPEN_CELL.match(cell) for hcol, cell in zip(hc, cells)):
                        return True
                    break
            rid = cells[0]
            if re.match(r"^[A-Z]{1,4}-?\d{1,4}$", rid):
                for other in lines:
                    if other is not line and re.search(r"\b" + re.escape(rid) + r"\b", other) and OPEN_MARK.search(other):
                        return True
    return False


def _f(s):
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def check(queue: List[Dict[str, Any]], verdicts: Dict[str, Dict[str, Any]], key_cells: Iterable[Tuple[str, str, str, str]],
          text: str = "", ref_tasks=None, log=None, key_rows=None) -> List[str]:
    """queue: the blind review queue items {id, task, record, record_names, field, ...}; verdicts: {id: {verdict, reason}};
    key_cells: the FINAL key's (task, record_key, field, value). Returns the problems (empty = every drop is acceptable)."""
    q = {x["id"]: x for x in queue}
    cells = list(key_cells)
    recs_in_key = {(t, _f(r)) for t, r, _f_, _v in cells}
    by_rec = collections.defaultdict(list)
    for x in queue:
        by_rec[(x["task"], _f(x["record"]))].append(x["id"])
    probs, bare = [], {}
    for i, v in verdicts.items():
        if not isinstance(v, dict) or v.get("verdict") != "drop":
            continue
        reason = v.get("reason") or ""
        if REVIEW_DROP_OK.search(reason):
            continue
        if i in q:
            this = _f(q[i]["record"])
            others = {_f(x["record"]) for x in queue if x["task"] == q[i]["task"] and _f(x["record"]) != this and len(_f(x["record"])) > 3}
            if any(o in _f(reason) for o in others) or NONE_FOR_THIS.search(reason):
                if log is not None:
                    log.append(f"{i}: value belongs to another record / none for this record (ruling 27 Nov, 144)")
                continue
        if i in q and key_rows is not None and DUP_REASON.search(reason) and _dup_kept(q[i], key_rows):
            if log is not None:
                log.append(f"{i}: duplicate-row drop, the identical value is kept on another row of the same record and section (ruling 27 Nov, 406)")
            continue
        if i in q and C045_REASON.search(reason) and _kept_in_slot(q[i], cells):
            if log is not None:
                log.append(f"{i}: C-045 placement drop, the same value is kept on its convention slot of the same record (ruling 27 Nov)")
            continue
        if i in q and DEFAULT_FIELD.search(str(q[i].get("field") or "")) and SYSDEFAULT_REASON.search(reason):
            if log is not None:
                log.append(f"{i}: unstated system default dropped (class 2, ruling 27 Nov)")
            continue
        if i in q and C011_REASON.search(reason) and not BARE_REF.search(reason):
            if _open_source(text, q[i], v):
                if log is not None:
                    log.append(f"{i}: C-011 drop, open marker on the source line")
                continue
            probs.append(f"review drop {i} cites C-011 but its source line carries no open marker: {reason[:80]}")
            continue
        if not BARE_REF.search(reason) or i not in q:
            probs.append(f"review drop {i} with an inference reason (C-004: should be a mask): {reason[:80]}")
            continue
        x = q[i]; rk = (x["task"], _f(x["record"]))
        whole = all((verdicts.get(j) or {}).get("verdict") == "drop" for j in by_rec[rk]) and rk not in recs_in_key
        if not whole:
            probs.append(f"review drop {i} is a FIELD-level drop phrased as a bare reference ({x['task']} / {x['record']} / {x.get('field')}): "
                         "a stated value on its own record is never droppable for being a reference")
            continue
        bare[rk] = {_f(n) for n in [x["record"]] + list(x.get("record_names") or []) if n}
    for (task, rec), names in bare.items():
        if ref_tasks is not None and task not in ref_tasks:
            if log is not None:
                log.append(f"{task} / {rec}: bare-mention drop, no referencing field in catalog")
            continue
        refs = [c for c in cells if not (c[0] == task and _f(c[1]) == rec) and _f(c[3]) in names]
        if not refs:
            probs.append(f"bare-reference record {task} / {rec} was dropped but its name is not kept as a reference value anywhere in the key")
    return probs
