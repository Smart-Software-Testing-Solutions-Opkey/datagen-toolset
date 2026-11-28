"""27 Nov (user + reviewer): docx pages at emit from a headless LibreOffice render + word alignment (locate.py docx branch)."""
import os
import pytest

import locate as LO

pytestmark = pytest.mark.skipif(LO.soffice() is None, reason="LibreOffice not installed")


def _docx(tmp_path):
    from docx import Document
    d = Document()
    d.add_paragraph("Ledger setup note for the finance team.")
    d.add_paragraph("The primary ledger currency is GBP - Pound Sterling.")
    d.add_page_break()
    d.add_paragraph("The accounting calendar is called BT Fiscal Year and starts on 1 April 2027.")
    p = tmp_path / "t.docx"; d.save(p)
    return str(p)


def test_docx_page_from_render_and_alignment(tmp_path):
    import writers_v2 as W
    path = _docx(tmp_path); text = W.extract(path)
    L = LO.Locator(path, text)
    assert L.render_info["version"] and L.render_info["pages"] == 2 and L.render_info["aligned"] > 0.9
    a = L.at(text.index("GBP"), "GBP - Pound Sterling", "GBP - Pound Sterling")
    b = L.at(text.index("BT Fiscal Year"), "BT Fiscal Year", "BT Fiscal Year")
    assert a["page"] == "1" and b["page"] == "2" and not a["page_flag"] and not b["page_flag"]
    assert a["page_source"].startswith("libreoffice_render ")


def test_docx_without_span_is_flagged(tmp_path):
    import writers_v2 as W
    path = _docx(tmp_path); L = LO.Locator(path, W.extract(path))
    r = L.at(None)
    assert r["page"] == "" and r["page_flag"]
