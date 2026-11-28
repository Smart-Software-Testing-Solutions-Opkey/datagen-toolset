"""Reviewer ruling 27 Nov (file 123, option A): for an xlsx document a ' | '-joined quote part also passes when it equals a WHOLE CELL of the
workbook exactly (after whitespace trim), read from the rendered xlsx with openpyxl - never from the text extract. Partial-cell parts fail.
One function for hub step 7 and the kit-side review checks."""
from __future__ import annotations

import functools
from typing import FrozenSet, Optional


def _norm(s: str) -> str:
    return " ".join(str(s).split())


@functools.lru_cache(maxsize=16)
def workbook_cells(path: str) -> FrozenSet[str]:
    if not path or not str(path).lower().endswith(".xlsx"):
        return frozenset()
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    out = set()
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            for v in row:
                if v is not None and _norm(v):
                    out.add(_norm(v))
    wb.close()
    return frozenset(out)


def cell_parts_ok(q: Optional[str], xlsx_path: Optional[str]) -> bool:
    """True when q joins >= 2 parts with ' | ' and EACH part is exactly a whole cell of this workbook."""
    cells = workbook_cells(xlsx_path or "")
    parts = [_norm(x) for x in (q or "").split(" | ")]
    return bool(cells) and len(parts) > 1 and all(p and p in cells for p in parts)
