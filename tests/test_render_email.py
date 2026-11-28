import os, sys, tempfile
pass  # kit: sys.path is set in conftest.py
import writers_v2 as W

EM = {"t": "email", "from": "A Person", "to": "B Person", "date": "3 November 2026", "subject": "Hours",
      "blocks": [{"t": "para", "text": "TFK Uganda works 48 hours per week."}]}


def test_email_block_renders_in_pptx_and_xlsx():
    for fmt, doc in (("pptx", {"format": "pptx", "title": "T", "slides": [{"title": "Annex", "sid": "S1", "blocks": [EM]}]}),
                     ("xlsx", {"format": "xlsx", "title": "T", "sheets": [{"name": "Annex", "sid": "S1", "blocks": [EM]}]})):
        p = os.path.join(tempfile.mkdtemp(), "t." + fmt)
        W.render(doc, p, "seed")
        t = W.extract(p)
        assert "48 hours per week" in t and "Subject: Hours" in t, fmt
