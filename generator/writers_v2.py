"""C4 writers_v2: renders a writer's block JSON into docx / pdf / xlsx / pptx / eml / csv / txt, with a randomised house style per file.

Written from scratch for the adapter corpus. It shares no code, template or style string with the held-out corpus's writers.py (a test
enforces it): the adapter must not learn the held-out documents' rendering.

Block JSON (one document):
  {"format": "docx|pdf|xlsx|pptx|eml|csv|txt", "title": str, "meta": {"client", "author", "version", "date", "classification"},
   "blocks": [...]}                         docx / pdf / txt
   "sheets": [{"name", "blocks": [...], "hidden_columns": [int], "comments": [[row, col, text]], "freeze": bool}]   xlsx
   "slides": [{"title", "blocks": [...], "notes": str}]                                                                pptx
   "messages": [{"from", "to", "cc", "date", "subject", "blocks": [...]}]  (oldest first)                            eml
   "table": {"headers": [...], "rows": [[...]]}                                                                        csv
Blocks: heading{level,text} | para{text} | list{ordered,items} | table{caption,headers,rows,group,split_at,repeat_header,merge_first}
        | kv{pairs} | email{from,to,cc,date,subject,blocks} | page_break | quote{text}
"""
from __future__ import annotations

import email.message
import email.utils
import io
import random
import re
from typing import Any, Dict, List

# ----------------------------------------------------------------------------------------------------------- house style
HEADERS = ["{client} - {title}", "{title} | {classification}", "{client} / {version}", "{classification} :: {client}",
           "{title}", "", "{client} HR Systems Programme", "Document ref {ref}"]
FOOTERS = ["Pg {page}", "{classification} - page {page}", "{client} | printed {date}", "{ref} v{version}", "", "- {page} -",
           "Internal use", "{author} / {date}"]
CAPTIONS = ["Table {n}. {text}", "{text}", "Exhibit {letter}: {text}", "Tab. {n} - {text}", "Schedule {n} ({text})", "{text} (table {n})"]
NUMBERING = ["dotted", "none", "letters", "section-word", "roman"]
FONTS = ["Calibri", "Arial", "Cambria", "Georgia", "Segoe UI", "Verdana", "Garamond"]
HEAD_FILLS = ["D9E2F3", "E2EFDA", "FFF2CC", "EDEDED", "FCE4D6", None, "DCE6F0"]
SHEET_HEAD = ["bold", "caps", "plain", "fill"]



def kv_pairs(pairs):
    """27 Nov (148): a writer sometimes flattens two pairs into one 4-item list - split consecutive items into pairs (an odd tail joins
    the last value); a 1-item pair gets an empty value."""
    out = []
    for pr in pairs or []:
        it = list(pr) if isinstance(pr, (list, tuple)) else [pr]
        if len(it) == 1:
            it.append("")
        if len(it) % 2:
            it = it[:-2] + [f"{it[-2]} {it[-1]}"]
        out += [(it[k], it[k + 1]) for k in range(0, len(it), 2)]
    return out

def style_for(seed: str) -> Dict[str, Any]:
    r = random.Random("style:" + seed)
    return {"header": r.choice(HEADERS), "footer": r.choice(FOOTERS), "caption": r.choice(CAPTIONS), "numbering": r.choice(NUMBERING),
            "font": r.choice(FONTS), "fill": r.choice(HEAD_FILLS), "sheet_head": r.choice(SHEET_HEAD), "landscape": r.random() < 0.25,
            "ref": "".join(r.choice("ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(3)) + "-" + str(r.randint(100, 999)),
            "bullet": r.choice(["•", "-", "–", "▪"]), "font_size": r.choice([9, 9.5, 10, 10.5, 11]),
            "text_table": r.choice(["aligned", "pipes", "pipes", "keyvalue"])}


def fill(tpl: str, meta: Dict[str, Any], st: Dict[str, Any], page: Any = "") -> str:
    d = {"client": meta.get("client", ""), "title": meta.get("title", ""), "classification": meta.get("classification", "Confidential"),
         "version": meta.get("version", "1.0"), "date": meta.get("date", ""), "author": meta.get("author", ""), "ref": st["ref"], "page": page}
    tpl = no_doubled_client(tpl, d["client"], d["title"])
    return tpl.format(**d)


def no_doubled_client(tpl: str, client: str, title: str) -> str:
    """Reviewer ruling 27 Nov (165): a '{client} - {title}' header doubled the client when the title already starts with it
    ('Brennock Vale Group - Brennock Vale Group - ...'). Drop the client prefix in that case."""
    c, t = _s(client).strip().lower(), _s(title).strip().lower()
    if c and t.startswith(c) and "{client}" in tpl and "{title}" in tpl:
        return re.sub(r"\{client\}\s*[-|/:]+\s*(?=\{title\})", "", tpl)
    return tpl


class Numberer:
    """Heading numbers in the file's scheme."""
    ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX"]

    def __init__(self, scheme: str):
        self.scheme, self.c = scheme, [0, 0, 0]

    def __call__(self, level: int, text: str) -> str:
        lv = max(1, min(3, level)) - 1
        self.c[lv] += 1
        for i in range(lv + 1, 3):
            self.c[i] = 0
        if self.scheme == "none":
            return text
        if self.scheme == "dotted":
            return ".".join(str(x) for x in self.c[:lv + 1]) + " " + text
        if self.scheme == "letters":
            return (chr(64 + min(26, self.c[0])) + "." + "".join("." + str(x) for x in self.c[1:lv + 1]) + " " + text).replace("..", ".")
        if self.scheme == "roman":
            return (self.ROMAN[min(19, self.c[0] - 1)] + (("." + ".".join(str(x) for x in self.c[1:lv + 1])) if lv else "") + " " + text)
        return ("Section " + str(self.c[0]) + ": " + text) if lv == 0 else (".".join(str(x) for x in self.c[:lv + 1]) + "  " + text)


def caption(st: Dict[str, Any], n: int, text: str) -> str:
    if not text:
        return ""
    return st["caption"].format(n=n, text=text, letter=chr(64 + min(26, n)))


def _s(x: Any) -> str:
    return "" if x is None else str(x)


# ----------------------------------------------------------------------------------------------------------- docx
def render_docx(doc: Dict[str, Any], path: str, seed: str) -> None:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    st = style_for(seed)
    meta = dict(doc.get("meta") or {}, title=doc.get("title", ""))
    d = Document()
    base = d.styles["Normal"]
    base.font.name, base.font.size = st["font"], Pt(st["font_size"])
    sec = d.sections[0]
    if st["landscape"]:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    h = fill(st["header"], meta, st)
    if h:
        sec.header.paragraphs[0].text = h
    f = fill(st["footer"], meta, st, page="")
    if f:
        p = sec.footer.paragraphs[0]
        p.text = f.replace("  ", " ").strip()
    num = Numberer(st["numbering"])
    tcount = [0]

    def shade(cell, hexfill):
        if not hexfill:
            return
        tcpr = cell._tc.get_or_add_tcPr()
        e = OxmlElement("w:shd")
        e.set(qn("w:val"), "clear"); e.set(qn("w:color"), "auto"); e.set(qn("w:fill"), hexfill)
        tcpr.append(e)

    def mark_header(row):
        trpr = row._tr.get_or_add_trPr()
        e = OxmlElement("w:tblHeader"); e.set(qn("w:val"), "true"); trpr.append(e)

    def table(b):
        tcount[0] += 1
        cap = caption(st, tcount[0], b.get("caption", ""))
        if cap:
            d.add_paragraph(cap).runs[0].italic = True
        headers, rows = b.get("headers") or [], b.get("rows") or []
        split = b.get("split_at")
        parts = [rows[:split], rows[split:]] if split and 0 < split < len(rows) else [rows]
        for pi, part in enumerate(parts):
            if pi:
                d.add_page_break()
            show_head = pi == 0 or b.get("repeat_header", True)
            grp = b.get("group") if pi == 0 else None
            ncols = max([len(headers)] + [len(r) for r in part]) or 1
            t = d.add_table(rows=0, cols=ncols)
            t.style = "Table Grid"
            if grp:
                cells = t.add_row().cells
                c = 0
                for label, span in grp:
                    a = cells[c]
                    if span > 1:
                        a = a.merge(cells[min(ncols - 1, c + span - 1)])
                    a.text = _s(label)
                    c += span
            if headers and show_head:
                row = t.add_row()
                mark_header(row)
                for i, x in enumerate(headers):
                    row.cells[i].text = _s(x)
                    shade(row.cells[i], st["fill"])
                    for r in row.cells[i].paragraphs[0].runs:
                        r.bold = True
            prev0 = None
            for r in part:
                cells = t.add_row().cells
                for i, x in enumerate(r):
                    cells[i].text = _s(x)
                if b.get("merge_first") and prev0 is not None and _s(r[0]) == "":
                    pass
                prev0 = r[0] if r else None
        d.add_paragraph("")

    def blocks(bs):
        for b in bs:
            k = b.get("t")
            if k == "heading":
                d.add_heading(num(b.get("level", 1), b.get("text", "")), level=max(1, min(3, b.get("level", 1))))
            elif k == "para":
                d.add_paragraph(_s(b.get("text")))
            elif k == "quote":
                p = d.add_paragraph(_s(b.get("text")))
                p.paragraph_format.left_indent = Pt(24)
            elif k == "list":
                style = "List Number" if b.get("ordered") else "List Bullet"
                for it in b.get("items") or []:
                    d.add_paragraph(_s(it), style=style)
            elif k == "table":
                table(b)
            elif k == "kv":
                t = d.add_table(rows=0, cols=2)
                t.style = "Table Grid"
                for kk, vv in kv_pairs(b.get("pairs")):
                    c = t.add_row().cells
                    c[0].text, c[1].text = _s(kk), _s(vv)
                d.add_paragraph("")
            elif k == "email":
                for lab, key in (("From", "from"), ("To", "to"), ("Cc", "cc"), ("Sent", "date"), ("Subject", "subject")):
                    if b.get(key):
                        p = d.add_paragraph()
                        r = p.add_run(lab + ": "); r.bold = True
                        p.add_run(_s(b[key]))
                blocks(b.get("blocks") or [])
                d.add_paragraph("")
            elif k == "page_break":
                d.add_page_break()
    if doc.get("title"):
        d.add_heading(doc["title"], level=0)
    blocks(doc.get("blocks") or [])
    d.save(path)


# ----------------------------------------------------------------------------------------------------------- pdf
def render_pdf(doc: Dict[str, Any], path: str, seed: str) -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

    st = style_for(seed)
    meta = dict(doc.get("meta") or {}, title=doc.get("title", ""))
    size = landscape(A4) if st["landscape"] else A4
    fs = st["font_size"]
    body = ParagraphStyle("b2", fontName="Helvetica", fontSize=fs, leading=fs * 1.3, spaceAfter=4)
    cell = ParagraphStyle("c2", fontName="Helvetica", fontSize=fs - 1.5, leading=(fs - 1.5) * 1.2)
    hs = {1: ParagraphStyle("h1x", fontName="Helvetica-Bold", fontSize=fs + 4, spaceBefore=8, spaceAfter=5),
          2: ParagraphStyle("h2x", fontName="Helvetica-Bold", fontSize=fs + 2, spaceBefore=6, spaceAfter=4),
          3: ParagraphStyle("h3x", fontName="Helvetica-BoldOblique", fontSize=fs + 1, spaceBefore=4, spaceAfter=3)}
    cap_style = ParagraphStyle("capx", fontName="Helvetica-Oblique", fontSize=fs - 1, spaceAfter=2)
    num = Numberer(st["numbering"])
    tcount = [0]
    story: List[Any] = []

    def esc(s: Any) -> str:
        return _s(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    def tbl(headers, rows, repeat):
        data = ([[Paragraph(esc(h), cell) for h in headers]] if headers else []) + [[Paragraph(esc(x), cell) for x in r] for r in rows]
        if not data:
            return Spacer(1, 2)
        t = Table(data, repeatRows=1 if (headers and repeat) else 0)
        sty = [("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if headers and st["fill"]:
            sty.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + st["fill"])))
        t.setStyle(TableStyle(sty))
        return t

    def blocks(bs):
        for b in bs:
            k = b.get("t")
            if k == "heading":
                story.append(Paragraph(esc(num(b.get("level", 1), b.get("text", ""))), hs[max(1, min(3, b.get("level", 1)))]))
            elif k in ("para", "quote"):
                story.append(Paragraph(esc(b.get("text")), body))
            elif k == "list":
                for i, it in enumerate(b.get("items") or [], 1):
                    story.append(Paragraph(esc((f"{i}) " if b.get("ordered") else st["bullet"] + " ") + _s(it)), body))
            elif k == "table":
                tcount[0] += 1
                cap = caption(st, tcount[0], b.get("caption", ""))
                if cap:
                    story.append(Paragraph(esc(cap), cap_style))
                rows, split = b.get("rows") or [], b.get("split_at")
                if split and 0 < split < len(rows):
                    story.append(tbl(b.get("headers") or [], rows[:split], True))
                    story.append(PageBreak())
                    story.append(tbl(b.get("headers") if b.get("repeat_header", True) else [], rows[split:], True))
                else:
                    story.append(tbl(b.get("headers") or [], rows, b.get("repeat_header", True)))
                story.append(Spacer(1, 6))
            elif k == "kv":
                story.append(tbl([], [[kk, vv] for kk, vv in kv_pairs(b.get("pairs"))], False))
                story.append(Spacer(1, 6))
            elif k == "email":
                head = [f"<b>{lab}:</b> {esc(b[key])}" for lab, key in (("From", "from"), ("To", "to"), ("Cc", "cc"), ("Date", "date"),
                                                                       ("Subject", "subject")) if b.get(key)]
                story.append(KeepTogether([Paragraph(x, body) for x in head]))
                blocks(b.get("blocks") or [])
                story.append(Spacer(1, 8))
            elif k == "page_break":
                story.append(PageBreak())

    def on_page(canv, dd):
        canv.saveState()
        canv.setFont("Helvetica", 7.5)
        h = fill(st["header"], meta, st, page=dd.page)
        f = fill(st["footer"], meta, st, page=dd.page)
        if h:
            canv.drawString(15 * mm, size[1] - 10 * mm, h)
        if f:
            canv.drawRightString(size[0] - 15 * mm, 8 * mm, f)
        canv.restoreState()
    if doc.get("title"):
        story.append(Paragraph(esc(doc["title"]), ParagraphStyle("tx", fontName="Helvetica-Bold", fontSize=fs + 7, spaceAfter=10)))
    blocks(doc.get("blocks") or [])
    SimpleDocTemplate(path, pagesize=size, topMargin=16 * mm, bottomMargin=14 * mm, leftMargin=15 * mm, rightMargin=15 * mm,
                      title=doc.get("title", ""), author=meta.get("author", "")).build(story, onFirstPage=on_page, onLaterPages=on_page)


# ----------------------------------------------------------------------------------------------------------- xlsx
def flatten_email(bs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """An e-mail pasted into a sheet or slide (xlsx / pptx have no e-mail block): its header lines then its body blocks, as a mail
    client prints a forwarded message. Without this the renderers silently dropped e-mail blocks (012 Annex B, 25 Nov)."""
    out = []
    for b in bs or []:
        if b.get("t") != "email":
            out.append(b)
            continue
        for lab in ("from", "to", "cc", "date", "subject"):
            if b.get(lab):
                out.append({"t": "para", "text": f"{lab.capitalize()}: {_s(b[lab])}", "sid": b.get("sid")})
        out.extend(flatten_email(b.get("blocks") or []))
    return out


def render_xlsx(doc: Dict[str, Any], path: str, seed: str) -> None:
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill

    st = style_for(seed)
    wb = Workbook()
    wb.remove(wb.active)
    for sh in doc.get("sheets") or []:
        ws = wb.create_sheet(title=_s(sh.get("name") or "Sheet")[:31])
        r = 1
        for b in flatten_email(sh.get("blocks") or []):
            k = b.get("t")
            if k in ("para", "heading", "quote"):
                ws.cell(row=r, column=1, value=_s(b.get("text")))
                if k == "heading":
                    ws.cell(row=r, column=1).font = Font(bold=True, size=12)
                r += 1
            elif k == "list":
                for it in b.get("items") or []:
                    ws.cell(row=r, column=1, value=_s(it)); r += 1
            elif k == "kv":
                for kk, vv in kv_pairs(b.get("pairs")):
                    ws.cell(row=r, column=1, value=_s(kk)); ws.cell(row=r, column=2, value=vv); r += 1
            elif k == "table":
                if b.get("caption"):
                    ws.cell(row=r, column=1, value=_s(b["caption"])).font = Font(italic=True); r += 1
                if b.get("group"):
                    c = 1
                    for label, span in b["group"]:
                        ws.cell(row=r, column=c, value=_s(label)).font = Font(bold=True)
                        if span > 1:
                            ws.merge_cells(start_row=r, start_column=c, end_row=r, end_column=c + span - 1)
                        c += span
                    r += 1
                hd = b.get("headers") or []
                if hd:
                    for c, x in enumerate(hd, 1):
                        cl = ws.cell(row=r, column=c, value=_s(x).upper() if st["sheet_head"] == "caps" else _s(x))
                        if st["sheet_head"] in ("bold", "fill", "caps"):
                            cl.font = Font(bold=True)
                        if st["sheet_head"] == "fill" and st["fill"]:
                            cl.fill = PatternFill("solid", fgColor=st["fill"])
                    if sh.get("freeze") and r <= 5:
                        ws.freeze_panes = ws.cell(row=r + 1, column=1)
                    r += 1
                start = r
                for row in b.get("rows") or []:
                    for c, x in enumerate(row, 1):
                        ws.cell(row=r, column=c, value=x if isinstance(x, (int, float)) else _s(x))
                    r += 1
                if b.get("merge_first"):                       # a run of identical first-column values becomes one merged cell
                    rr = start
                    while rr < r:
                        v = ws.cell(row=rr, column=1).value
                        end = rr
                        while end + 1 < r and ws.cell(row=end + 1, column=1).value == v and v not in (None, ""):
                            end += 1
                        if end > rr:
                            for q in range(rr + 1, end + 1):
                                ws.cell(row=q, column=1).value = None
                            ws.merge_cells(start_row=rr, start_column=1, end_row=end, end_column=1)
                        rr = end + 1
            r += 1
        for c in sh.get("hidden_columns") or []:
            from openpyxl.utils import get_column_letter
            ws.column_dimensions[get_column_letter(c)].hidden = True
        for rr, cc, text in sh.get("comments") or []:
            ws.cell(row=rr, column=cc).comment = Comment(_s(text), "reviewer")
    wb.save(path)


# ----------------------------------------------------------------------------------------------------------- pptx
def render_pptx(doc: Dict[str, Any], path: str, seed: str) -> None:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    st = style_for(seed)
    meta = dict(doc.get("meta") or {}, title=doc.get("title", ""))
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    for n, sl in enumerate(doc.get("slides") or [], 1):
        s = prs.slides.add_slide(prs.slide_layouts[5])
        s.shapes.title.text = _s(sl.get("title"))
        top = Inches(1.4)
        for b in flatten_email(sl.get("blocks") or []):
            k = b.get("t")
            if k == "table":
                hd, rows = b.get("headers") or [], b.get("rows") or []
                nr, nc = len(rows) + (1 if hd else 0), max([len(hd)] + [len(r) for r in rows]) or 1
                h = Inches(min(5.6, 0.3 * nr + 0.2))
                gt = s.shapes.add_table(nr, nc, Inches(0.5), top, Inches(12.3), h).table
                i0 = 0
                if hd:
                    for c, x in enumerate(hd):
                        gt.cell(0, c).text = _s(x)
                    i0 = 1
                for ri, r in enumerate(rows):
                    for c, x in enumerate(r):
                        gt.cell(ri + i0, c).text = _s(x)
                for row in gt.rows:
                    for c in row.cells:
                        for p in c.text_frame.paragraphs:
                            for rn in p.runs:
                                rn.font.size = Pt(10)
                top += h + Inches(0.2)
            else:
                lines = ([_s(b.get("text"))] if k in ("para", "heading", "quote") else [_s(x) for x in b.get("items") or []]
                         if k == "list" else [f"{_s(a)}: {_s(v)}" for a, v in kv_pairs(b.get("pairs"))] if k == "kv" else [])
                if not lines:
                    continue
                tb = s.shapes.add_textbox(Inches(0.5), top, Inches(12.3), Inches(0.35 * len(lines) + 0.2)).text_frame
                tb.word_wrap = True
                for i, ln in enumerate(lines):
                    p = tb.paragraphs[0] if i == 0 else tb.add_paragraph()
                    p.text = (st["bullet"] + " " if k == "list" else "") + ln
                    p.font.size = Pt(14 if k == "heading" else 12)
                top += Inches(0.35 * len(lines) + 0.3)
        ft = fill(st["footer"], meta, st, page=n)
        if ft:
            foot_box = s.shapes.add_textbox(Inches(0.5), Inches(7.0), Inches(8), Inches(0.3)).text_frame
            foot_box.text = ft
            foot_box.paragraphs[0].font.size = Pt(8)
        if sl.get("notes"):
            s.notes_slide.notes_text_frame.text = _s(sl["notes"])
    prs.save(path)


# ----------------------------------------------------------------------------------------------------------- eml / csv / txt
def blocks_to_text(bs: List[Dict[str, Any]], num: Numberer | None = None, st: Dict[str, Any] | None = None) -> str:
    out, tn = [], 0
    for b in bs:
        k = b.get("t")
        if k == "heading":
            out.append(num(b.get("level", 1), b.get("text", "")) if num else _s(b.get("text")))
        elif k == "para":
            out.append(_s(b.get("text")))
        elif k == "quote":
            out.append("\n".join("> " + x for x in _s(b.get("text")).split("\n")))
        elif k == "list":
            for i, it in enumerate(b.get("items") or [], 1):
                out.append((f"{i}. " if b.get("ordered") else ((st or {}).get("bullet", "-") + " ")) + _s(it))
        elif k == "table":
            tn += 1
            if b.get("caption"):
                out.append(caption(st, tn, b["caption"]) if st else _s(b["caption"]))
            hd = b.get("headers") or []
            mode = (st or {}).get("text_table", "aligned")
            if mode == "keyvalue" and hd:                     # one row per paragraph: "Header: value; Header: value"
                for r in b.get("rows") or []:
                    out.append("; ".join(f"{h}: {_s(c)}" for h, c in zip(hd, r) if _s(c)))
            elif mode == "pipes":
                for j, r in enumerate(([hd] if hd else []) + list(b.get("rows") or [])):
                    out.append(" | ".join(_s(c) for c in r))
            else:
                rows = [hd] + list(b.get("rows") or []) if hd else list(b.get("rows") or [])
                widths = [max(len(_s(r[i])) if i < len(r) else 0 for r in rows) for i in range(max(len(r) for r in rows))] if rows else []
                for j, r in enumerate(rows):
                    out.append("  ".join(_s(r[i] if i < len(r) else "").ljust(widths[i]) for i in range(len(widths))).rstrip())
                    if hd and j == 0:
                        out.append("  ".join("-" * w for w in widths))
        elif k == "kv":
            for a, v in kv_pairs(b.get("pairs")):
                out.append(f"{_s(a)}: {_s(v)}")
        elif k == "email":
            for lab, key in (("From", "from"), ("Sent", "date"), ("To", "to"), ("Cc", "cc"), ("Subject", "subject")):
                if b.get(key):
                    out.append(f"{lab}: {_s(b[key])}")
            out.append(blocks_to_text(b.get("blocks") or [], num, st))
        elif k == "page_break":
            out.append("\f")
        out.append("")
    return "\n".join(out).strip() + "\n"


def render_eml(doc: Dict[str, Any], path: str, seed: str) -> None:
    """The newest message on top, earlier messages quoted below it (a forwarded / replied thread), as one .eml file."""
    st = style_for(seed)
    msgs = doc.get("messages") or []
    if not msgs:
        raise ValueError("eml needs messages")
    last = msgs[-1]
    body = [blocks_to_text(last.get("blocks") or [], None, st)]
    for m in reversed(msgs[:-1]):
        head = f"\n-----Original Message-----\nFrom: {m.get('from', '')}\nSent: {m.get('date', '')}\nTo: {m.get('to', '')}\n" + \
               (f"Cc: {m['cc']}\n" if m.get("cc") else "") + f"Subject: {m.get('subject', '')}\n\n"
        body.append(head + blocks_to_text(m.get("blocks") or [], None, st))
    msg = email.message.EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = last.get("from", ""), last.get("to", ""), last.get("subject", "")
    if last.get("cc"):
        msg["Cc"] = last["cc"]
    msg["Date"] = last.get("date_rfc") or email.utils.formatdate(localtime=False)
    msg.set_content("\n\n".join(b.rstrip() for b in body) + "\n")
    open(path, "wb").write(bytes(msg))


def render_csv(doc: Dict[str, Any], path: str, seed: str) -> None:
    import csv
    t = doc.get("table") or {}
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if t.get("headers"):
            w.writerow(t["headers"])
        for r in t.get("rows") or []:
            w.writerow(r)


def render_txt(doc: Dict[str, Any], path: str, seed: str) -> None:
    st = style_for(seed)
    meta = dict(doc.get("meta") or {}, title=doc.get("title", ""))
    head = fill(st["header"], meta, st)
    text = ((head + "\n\n") if head else "") + ((doc.get("title", "") + "\n\n") if doc.get("title") else "") + \
        blocks_to_text(doc.get("blocks") or [], Numberer(st["numbering"]), st)
    open(path, "w", encoding="utf-8").write(text)


RENDER = {"docx": render_docx, "pdf": render_pdf, "xlsx": render_xlsx, "pptx": render_pptx, "eml": render_eml, "csv": render_csv, "txt": render_txt}


def render(doc: Dict[str, Any], path: str, seed: str) -> None:
    RENDER[doc["format"]](doc, path, seed)


# ----------------------------------------------------------------------------------------------------------- extraction (independent of writers.py)
def extract(path: str) -> str:
    """Plain text of a rendered file, in reading order; table rows as ' | '-joined cells. A local stand-in for the RAG text."""
    ext = path.rsplit(".", 1)[-1].lower()
    if ext == "docx":
        from docx import Document
        d = Document(path)
        out = []
        for s in d.sections:
            out += [p.text for p in s.header.paragraphs if p.text.strip()]
        body = d.element.body
        for el in body.iterchildren():
            tag = el.tag.rsplit("}", 1)[-1]
            if tag == "p":
                out.append("".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")))
            elif tag == "tbl":
                for tr in el.iter():
                    if tr.tag.endswith("}tr"):
                        cells = []
                        for tc in tr:
                            if tc.tag.endswith("}tc"):
                                cells.append(" ".join("".join(t.text or "" for t in p.iter() if t.tag.endswith("}t"))
                                                      for p in tc if p.tag.endswith("}p")).strip())
                        out.append(" | ".join(cells))
        for s in d.sections:
            out += [p.text for p in s.footer.paragraphs if p.text.strip()]
        return "\n".join(out)
    if ext == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(path)
        out = []
        for ws in wb.worksheets:
            out.append(f"## {ws.title}")
            for row in ws.iter_rows(values_only=True):
                cells = ["" if v is None else str(v) for v in row]
                while cells and cells[-1] == "":
                    cells.pop()
                if cells:
                    out.append(" | ".join(cells))
        return "\n".join(out)
    if ext == "pdf":
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages)
    if ext == "pptx":
        from pptx import Presentation
        out = []
        for i, s in enumerate(Presentation(path).slides, 1):
            out.append(f"## Slide {i}")
            for sh in s.shapes:
                if sh.has_text_frame:
                    out += [p.text for p in sh.text_frame.paragraphs if p.text.strip()]
                if getattr(sh, "has_table", False) and sh.has_table:
                    for r in sh.table.rows:
                        out.append(" | ".join(c.text for c in r.cells))
            if s.has_notes_slide and s.notes_slide.notes_text_frame.text.strip():
                out.append(s.notes_slide.notes_text_frame.text)
        return "\n".join(out)
    if ext == "eml":
        import email as em
        from email import policy
        m = em.message_from_bytes(open(path, "rb").read(), policy=policy.default)
        head = "\n".join(f"{k}: {m[k]}" for k in ("From", "To", "Cc", "Subject", "Date") if m[k])
        return head + "\n\n" + m.get_body(preferencelist=("plain",)).get_content()
    return open(path, encoding="utf-8", errors="replace").read()
