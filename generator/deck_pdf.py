"""Render a slides blocks.json as the deck exported to PDF (one landscape 16:9 page per slide; speaker notes as a notes page when present).
Reviewer ruling 25 Nov: 019 re-rendered pptx -> pdf because the artifact asset store does not accept .pptx. argv: NNN"""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import glob, json, os, shutil, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import writers_v2 as W


def render(doc, path, seed):
    from reportlab.lib.pagesizes import landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pdfmetrics.registerFont(TTFont("AU", "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"))   # bullets and dashes as written
    st = W.style_for(seed); meta = dict(doc.get("meta") or {}, title=doc.get("title", ""))
    size = (13.333 * inch, 7.5 * inch)
    title = ParagraphStyle("t", fontName="AU", fontSize=26, leading=30, spaceAfter=14)
    body = ParagraphStyle("b", fontName="AU", fontSize=14, leading=18, spaceAfter=6)
    head = ParagraphStyle("h", fontName="AU", fontSize=16, leading=20, spaceAfter=6)
    cell = ParagraphStyle("c", fontName="AU", fontSize=10, leading=12)
    def esc(s):            # keep leading indentation (the chart's nesting) as non-breaking spaces
        t = W._s(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return t.replace("  ", "&nbsp; ")
    story, pages = [], []
    for n, sl in enumerate(doc.get("slides") or [], 1):
        if n > 1:
            story.append(PageBreak())
        story.append(Paragraph(esc(sl.get("title")), title))
        for b in W.flatten_email(sl.get("blocks") or []):
            k = b.get("t")
            if k == "table":
                data = ([[Paragraph(esc(h), cell) for h in b.get("headers") or []]] if b.get("headers") else []) + \
                       [[Paragraph(esc(x), cell) for x in r] for r in b.get("rows") or []]
                if data:
                    t = Table(data); t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
                    story += [t, Spacer(1, 8)]
            elif k in ("para", "quote"):
                story.append(Paragraph(esc(b.get("text")), body))
            elif k == "heading":
                story.append(Paragraph(esc(b.get("text")), head))
            elif k == "list":
                for it in b.get("items") or []:
                    story.append(Paragraph(esc(st["bullet"] + " " + W._s(it)), body))
            elif k == "kv":
                for a, v in b.get("pairs") or []:
                    story.append(Paragraph(esc(f"{W._s(a)}: {W._s(v)}"), body))
        if sl.get("notes"):
            story += [PageBreak(), Paragraph(esc(f"Notes - slide {n}"), head), Paragraph(esc(sl["notes"]), body)]

    def on_page(c, d):
        f = W.fill(st["footer"], meta, st, page=d.page)
        if f:
            c.saveState(); c.setFont("AU", 8); c.drawString(0.5 * inch, 0.3 * inch, f); c.restoreState()
    dt = BaseDocTemplate(path, pagesize=size, title=doc.get("title", ""), author=meta.get("author", ""))
    dt.addPageTemplates([PageTemplate(frames=[Frame(0.5 * inch, 0.6 * inch, size[0] - inch, size[1] - 1.1 * inch)], onPage=on_page)])
    dt.build(story)


if __name__ == "__main__":
    n = sys.argv[1]
    doc = json.load(open(os.path.join(ROOT, "written", n, "blocks.json")))
    plan = json.load(open(os.path.join(ROOT, "plans", f"{n}.plan.json")))
    old = (glob.glob(os.path.join(ROOT, "docs", f"{n}_*.pptx")) or glob.glob(os.path.join(ROOT, "docs", f"{n}_*.pdf")))[0]
    os.makedirs(os.path.join(ROOT, "archive", "pptx_before_pdf"), exist_ok=True)
    new = old.rsplit(".", 1)[0] + ".pdf"
    render(doc, new + ".tmp", plan["seed"]); os.replace(new + ".tmp", new)
    if old.endswith(".pptx"):
        shutil.move(old, os.path.join(ROOT, "archive", "pptx_before_pdf", os.path.basename(old)))
    print(new)
