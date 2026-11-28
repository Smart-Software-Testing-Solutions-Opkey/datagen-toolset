"""Skill hand-in -> batch-1 structures, so the hub re-runs the batch-1 code on code-free skill output (M3-hub).

to_gt(key_json, sidecar_rows, doc_name) -> (lib.GT finalized or None, [errors]): every value is validated against the catalog one by one
(unknown task/section/field, type, options, single-row sections), then the GT is finalized (link copies filled, ambiguous link copies
reported). content_md_to_blocks(md) -> a blocks document plancheck.units() can read (paragraphs, list items, table rows per section)."""
from __future__ import annotations

import os
import re
import sys
from typing import Any, Dict, List, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import lib  # noqa: E402
import kitpaths as _KPM  # noqa: E402  (module, 27 Nov)

KIND = {"literal": "literal", "normalised": "normalised", "reference": "reference", "implied": "implied", "composed": "composed"}


def _task_id(cat, name_or_id: str) -> str | None:
    if name_or_id in cat.tasks:
        return name_or_id
    for tid, t in cat.tasks.items():
        if t["name"].strip() == (name_or_id or "").strip():
            return tid
    return None


def to_gt(key: Dict[str, Any], sidecar: List[Dict[str, str]], doc_name: str) -> Tuple[Any, List[str]]:
    gt = lib.GT(doc_name, _KPM.MODULE, "skill", "skill", "training")
    cat = gt.cat
    errs: List[str] = []
    side = {(r["task"], r["record_key"], r["file_id"], str(r.get("row", "0")), r["field"]): r for r in sidecar}
    for c in key.get("categories") or []:
        for t in c.get("tasks") or []:
            tid = _task_id(cat, t.get("TaskID") or "") or _task_id(cat, t.get("TaskName") or "")
            if not tid:
                errs.append(f"unknown task {t.get('TaskName')!r}"); continue
            tname = cat.tasks[tid]["name"]
            for r in t.get("records") or []:
                rec = gt.rec(tid, r["record_key"])
                for fid, rows in (r.get("files") or {}).items():
                    fdef = cat.tasks[tid]["files"].get(fid)
                    if fdef is None:
                        errs.append(f"{tname}: unknown section {fid!r}"); continue
                    if not fdef["multi"] and len(rows) > 1:
                        errs.append(f"{tname} {r['record_key']}/{fid}: single-row section has {len(rows)} rows")
                    for i, row in enumerate(rows):
                        fields = {}
                        for sf, val in row.items():
                            x = fdef["fields"].get(sf)
                            if x is None:
                                errs.append(f"{tname} {r['record_key']}/{fid}: unknown field {sf!r}"); continue
                            if x.get("mappingColumnDetails"):
                                pv = {str(pr.get(m["columnName"])) for m in x["mappingColumnDetails"]
                                      for pr in (r.get("files") or {}).get(m["fileID"]) or [] if pr.get(m["columnName"]) not in (None, "")}
                                if not (len(pv) > 1 and str(val) in pv):     # reviewer ruling 27 Nov (file 110)
                                    errs.append(f"{tname} {r['record_key']}/{fid}.{sf}: link field written (the hub fills links)"); continue
                            try:
                                lib.check_format(x, str(val), tname, fid, sf)
                            except ValueError as e:
                                errs.append(str(e)); continue
                            s = side.get((tname, r["record_key"], fid, str(i), sf)) or {}
                            kind = KIND.get(s.get("value_kind") or "", "literal" if True else None)
                            scope = s.get("scope") or "record"
                            if scope not in lib.SCOPES:
                                scope = "record"
                            v = lib.V(s.get("surface") or str(val), str(val), loc=s.get("loc") or "skill hand-in", kind=kind,
                                      quote=s.get("quote") or s.get("surface") or str(val), scope=scope, applies_to=s.get("applies_to") or None)
                            fields[sf] = v
                        try:
                            rec.row(fid, fields)
                        except (KeyError, ValueError) as e:
                            errs.append(str(e))
    try:
        gt.finalize()
    except (KeyError, ValueError) as e:
        errs.append(f"finalize: {e}")
        return None, errs
    return gt, errs


def key_cells(key: Dict[str, Any]):
    """(task name, record, section, row, field, value) for every value of a skill key."""
    for c in key.get("categories") or []:
        for t in c.get("tasks") or []:
            for r in t.get("records") or []:
                for fid, rows in (r.get("files") or {}).items():
                    for i, row in enumerate(rows):
                        for sf, v in row.items():
                            yield (t.get("TaskName"), r["record_key"], fid, i, sf, str(v))


def content_md_to_blocks(md: str) -> Dict[str, Any]:
    blocks: List[Dict[str, Any]] = []
    sid, table = None, None
    for line in md.splitlines():
        m = re.match(r"^#\s*\[(S[\w.]+)\]\s*(.*)$", line)
        if m:
            sid, table = m.group(1), None
            blocks.append({"t": "heading", "text": m.group(2), "sid": sid}); continue
        s = line.strip()
        if not s:
            table = None; continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue
            if table is None:
                table = {"t": "table", "headers": cells, "rows": [], "sid": sid}; blocks.append(table)
            else:
                table["rows"].append(cells)
            continue
        table = None
        if re.match(r"^([-*•▪]|\d+[.)])\s+", s):
            blocks.append({"t": "list", "items": [re.sub(r"^([-*•▪]|\d+[.)])\s+", "", s)], "sid": sid})
        else:
            blocks.append({"t": "para", "text": re.sub(r"^#+\s*", "", s), "sid": sid})
    return {"blocks": blocks}
