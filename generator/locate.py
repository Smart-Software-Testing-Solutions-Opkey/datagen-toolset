"""Where a value sits in the rendered file (user request via the reviewer, 27 Nov), from its char span in document.txt. Mechanical, no model.

  pdf   page      the page whose per-page text holds the span start (document.txt = the pages' texts joined by newlines)
  pptx  slide     the '## Slide N' block holding the span
  xlsx  sheet,cell  the '## <sheet>' block holding the span, and the A1 reference of the cell whose text holds the value on that row
  eml   email_no  1 + the number of message headers ('From:' at a line start) before the span, in thread order
  docx  page      27 Nov (user + reviewer): a headless LibreOffice render to PDF, then a word-level ALIGNMENT of document.txt to the
                  rendered words (difflib); the span start maps to the page of the nearest aligned word (robust to ligature junk and
                  wrapped cells). page_source = "libreoffice_render <version>"; page_flag says when the value text is not visible on
                  that rendered page, or why no page was given. The RAG's rag_page is added on top after upload. No model calls.
document.txt must be the extraction of this same file (writers_v2.extract): the offsets are recomputed here and checked against it."""
from __future__ import annotations

import bisect
import difflib
import os
import shutil
import subprocess
import tempfile
import unicodedata
from openpyxl.utils import get_column_letter
import re
from typing import Dict, List, Optional

COLS = ["page", "slide", "sheet", "cell", "email_no", "page_source", "page_flag"]
_W = re.compile(r"[A-Za-z0-9]+")
_key = lambda w: unicodedata.normalize("NFKC", w).lower()


def soffice() -> Optional[str]:
    """LibreOffice binary: $KIT_SOFFICE, else the macOS app, else `soffice` on PATH; None when absent."""
    for c in (os.environ.get("KIT_SOFFICE"), "/Applications/LibreOffice.app/Contents/MacOS/soffice", shutil.which("soffice")):
        if c and os.path.exists(c):
            return c
    return None


def soffice_version(binary: str) -> str:
    out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=120).stdout.split()
    return out[1] if len(out) > 1 else "unknown"


def render_pdf_words(docx_path: str, binary: str):
    """Render the docx to PDF headless (throwaway profile), return ([(word, page)], n_pages, [flat page text])."""
    import pdfplumber
    with tempfile.TemporaryDirectory() as t:
        subprocess.run([binary, "--headless", f"-env:UserInstallation=file://{t}/p", "--convert-to", "pdf", "--outdir", t, docx_path],
                       capture_output=True, timeout=300, check=True)
        pdf = os.path.join(t, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
        words, flat = [], []
        with pdfplumber.open(pdf) as p:
            for i, pg in enumerate(p.pages):
                tx = pg.extract_text() or ""
                words += [(_key(m.group()), i + 1) for m in _W.finditer(tx)]
                flat.append(re.sub(r"[^a-z0-9]", "", _key(tx)))
            return words, len(p.pages), flat


class Locator:
    def __init__(self, doc_path: str, text: str):
        self.path, self.text = doc_path, text
        self.ext = doc_path.rsplit(".", 1)[-1].lower()
        self.ok = True
        self.starts: List[int] = []
        if self.ext == "pdf":
            import pdfplumber
            with pdfplumber.open(doc_path) as pdf:
                pages = [(p.extract_text() or "") for p in pdf.pages]
            if "\n".join(pages) != text:
                self.ok = False                                   # document.txt is not this file's extraction: locate nothing
            pos = 0
            for p in pages:
                self.starts.append(pos); pos += len(p) + 1
        elif self.ext in ("pptx", "xlsx"):
            self.marks = [(m.start(), m.group(1)) for m in re.finditer(r"(?m)^## (.+)$", text)]
            if self.ext == "xlsx":
                self._xlsx_rows()
        elif self.ext == "eml":
            self.heads = [m.start() for m in re.finditer(r"(?m)^From:", text)]
        elif self.ext == "docx":
            self._docx()

    def _docx(self):
        self.render_info = {"renderer": "libreoffice", "version": None, "pages": 0, "aligned": 0.0}
        self.astarts, self.apages, self.flat, self.npages = [], [], [], 0
        b = soffice()
        if not b:
            self.render_info["error"] = "LibreOffice not available"; return
        try:
            self.render_info["version"] = soffice_version(b)
            pw, self.npages, self.flat = render_pdf_words(self.path, b)
        except Exception as e:                                        # a failed render leaves the page empty and flagged, never guessed
            self.render_info["error"] = f"render failed: {type(e).__name__}"; return
        dw = [(_key(m.group()), m.start()) for m in _W.finditer(self.text)]
        sm = difflib.SequenceMatcher(None, [w for w, _ in dw], [w for w, _ in pw], autojunk=False)
        for a, bb, n in sm.get_matching_blocks():
            for k in range(n):
                self.astarts.append(dw[a + k][1]); self.apages.append(pw[bb + k][1])
        self.render_info.update(pages=self.npages, aligned=round(len(self.astarts) / max(1, len(dw)), 4))

    def _docx_page(self, start, surface):
        if not self.astarts:
            return "", (self.render_info.get("error") or "no aligned word")
        i = bisect.bisect_right(self.astarts, start) - 1
        cands = [j for j in (i, i + 1) if 0 <= j < len(self.astarts)]
        j = min(cands, key=lambda j: abs(self.astarts[j] - start))
        pg = self.apages[j]
        if abs(self.astarts[j] - start) > 200:
            return str(pg), "nearest aligned word > 200 chars away"
        sv = re.sub(r"[^a-z0-9]", "", _key(surface or ""))
        if len(sv) >= 4:
            rx = re.compile("".join(re.escape(c) + "[a-z0-9]?" for c in sv))
            if not (rx.search(self.flat[pg - 1]) or (pg < self.npages and rx.search(self.flat[pg - 1] + self.flat[pg]))):
                return str(pg), "page from alignment; value text not visible on the rendered page (wide table or extraction)"
        return str(pg), ""

    def _xlsx_rows(self):
        """For each sheet: the document line of every non-empty row -> its worksheet row number (extract skips empty rows)."""
        from openpyxl import load_workbook
        wb = load_workbook(self.path)
        self.rows: Dict[str, List[tuple]] = {}
        for ws in wb.worksheets:
            lst = []
            for r in ws.iter_rows():
                vals = ["" if c.value is None else str(c.value) for c in r]
                while vals and vals[-1] == "":
                    vals.pop()
                if vals:
                    lst.append((r[0].row, [(get_column_letter(c.column), "" if c.value is None else str(c.value)) for c in r]))
            self.rows[ws.title] = lst

    def _mark(self, pos):
        i = bisect.bisect_right([m[0] for m in self.marks], pos) - 1
        return (i, self.marks[i]) if i >= 0 else (None, None)

    def at(self, start: Optional[int], surface: str = "", value: str = "") -> Dict[str, str]:
        out = {c: "" for c in COLS}
        if self.ext == "docx" and (start is None or not self.ok):
            out["page_flag"] = "no span (implied/composed without basis span, or no quote)"
        if start is None or not self.ok:
            return out
        if self.ext == "pdf" and self.starts:
            out["page"] = str(bisect.bisect_right(self.starts, start)); out["page_source"] = "pdf_text"
        elif self.ext == "docx":
            pg, flag = self._docx_page(start, surface)
            out["page"], out["page_flag"] = pg, flag
            out["page_source"] = f"libreoffice_render {self.render_info.get('version')}" if pg else ""
        elif self.ext == "pptx":
            _i, m = self._mark(start)
            if m and m[1].startswith("Slide "):
                out["slide"] = m[1].split()[1]
        elif self.ext == "xlsx":
            i, m = self._mark(start)
            if m:
                out["sheet"] = m[1]
                line_no = self.text.count("\n", m[0], start) - 1        # 0 = the first row line under the '## sheet' marker
                rows = self.rows.get(m[1]) or []
                if 0 <= line_no < len(rows):
                    rnum, cells = rows[line_no]
                    s = " ".join(str(surface or "").split()).lower()
                    hit = [col for col, v in cells if s and s in " ".join(v.split()).lower()]
                    if not hit and value:                            # a span over several cells (a whole row): the cell holding the value
                        vv = " ".join(str(value).split()).lower()      # (27 Nov, file 123: 32 of 87 rows had row-wide spans)
                        hit = ([col for col, v in cells if " ".join(v.split()).lower() == vv]
                               or [col for col, v in cells if vv and vv in " ".join(v.split()).lower()])
                    if hit:
                        out["cell"] = f"{hit[0]}{rnum}"
        elif self.ext == "eml":
            out["email_no"] = str(1 + bisect.bisect_right(self.heads, start) - (1 if self.heads and self.heads[0] == 0 else 0))
        return out
