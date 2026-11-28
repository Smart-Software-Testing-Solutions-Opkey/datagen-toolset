import ast
import os
import re
import sys

import pytest

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator")
sys.path.insert(0, HERE)
import writers_v2 as W  # noqa: E402

HELDOUT_WRITERS = os.path.expanduser("~/benchmark_data/Tester_Style_Heldout_claude-opus-2026-11-h/_generator/writers.py")

FACTS = ["Harlow Ridge Distribution Ltd", "HRD_UK_LE", "22,00,000", "fifteenth of March 2027", "5.30 pm", "Grade G7 - Senior Analyst"]
TABLE = {"t": "table", "caption": "Legal entities", "headers": ["Entity", "Code", "Registered"],
         "group": [["Statutory", 2], ["Dates", 1]],
         "rows": [["Harlow Ridge Distribution Ltd", "HRD_UK_LE", "fifteenth of March 2027"], ["Harlow Ridge Logistics BV", "HRD_NL_LE", "1 April 2026"],
                  ["Harlow Ridge Iberia SL", "HRD_ES_LE", "2 May 2026"]],
         "split_at": 2, "repeat_header": True}
BLOCKS = [{"t": "heading", "level": 1, "text": "Enterprise structure"},
          {"t": "para", "text": "Capital is 22,00,000 and the cut-off is 5.30 pm."},
          {"t": "list", "ordered": False, "items": ["Grade G7 - Senior Analyst", "Grade G8 - Lead Analyst"]},
          TABLE,
          {"t": "kv", "pairs": [["Owner", "Mira Okonjo-Vale"]]},
          {"t": "email", "from": "Mira Okonjo-Vale", "to": "Tomas Brecht", "date": "3 Nov 2026", "subject": "Codes",
           "blocks": [{"t": "para", "text": "Please keep HRD_UK_LE as the code."}]}]
META = {"client": "Harlow Ridge", "author": "Mira Okonjo-Vale", "version": "0.4", "date": "3 Nov 2026", "classification": "Internal"}


def docs():
    yield "docx", {"format": "docx", "title": "Handover", "meta": META, "blocks": BLOCKS}
    yield "pdf", {"format": "pdf", "title": "Handover", "meta": META, "blocks": BLOCKS}
    yield "txt", {"format": "txt", "title": "Handover", "meta": META, "blocks": BLOCKS}
    yield "xlsx", {"format": "xlsx", "title": "Register", "meta": META,
                   "sheets": [{"name": "Entities", "blocks": [TABLE, {"t": "para", "text": "Capital 22,00,000; cut-off 5.30 pm"}], "freeze": True,
                               "hidden_columns": [5], "comments": [[2, 1, "check code"]]},
                              {"name": "Grades", "blocks": [{"t": "list", "items": ["Grade G7 - Senior Analyst"]}]}]}
    yield "pptx", {"format": "pptx", "title": "Steering", "meta": META,
                   "slides": [{"title": "Entities", "blocks": [TABLE]},
                              {"title": "Decisions", "blocks": [{"t": "list", "items": ["Capital 22,00,000", "Cut-off 5.30 pm",
                                                                                         "Grade G7 - Senior Analyst"]}], "notes": "n"}]}
    yield "eml", {"format": "eml", "title": "", "meta": META,
                  "messages": [{"from": "a@x.test", "to": "b@x.test", "date": "1 Nov 2026", "subject": "Entities",
                                "blocks": [TABLE]},
                               {"from": "b@x.test", "to": "a@x.test", "date": "2 Nov 2026", "subject": "RE: Entities",
                                "blocks": [{"t": "para", "text": "Agreed: capital 22,00,000, cut-off 5.30 pm, Grade G7 - Senior Analyst."}]}]}


@pytest.mark.parametrize("fmt,doc", list(docs()))
def test_render_extract_keeps_facts_and_rows(tmp_path, fmt, doc):
    p = str(tmp_path / f"f.{fmt}")
    W.render(doc, p, seed="test-seed-1")
    text = W.extract(p)
    flat = re.sub(r"\s+", " ", text)
    for f in FACTS:
        assert f in flat, (fmt, f)
    # a table row stays one line: entity and its code on the same line (pdf wraps cells, so check the code line only there)
    lines = text.split("\n")
    if fmt not in ("pdf",):
        assert any("HRD_UK_LE" in ln and "Harlow Ridge Distribution Ltd" in ln for ln in lines), fmt
    assert any("HRD_ES_LE" in ln for ln in lines)


def test_split_table_repeats_header_docx(tmp_path):
    p = str(tmp_path / "s.docx")
    W.render({"format": "docx", "title": "T", "meta": META, "blocks": [TABLE]}, p, seed="s")
    text = W.extract(p)
    assert text.count("Entity | Code | Registered") == 2          # header repeated after the page break
    assert "Statutory" in text                                  # merged group row survives


def test_styles_vary_by_seed():
    styles = {tuple(sorted((k, str(v)) for k, v in W.style_for(f"seed{i}").items())) for i in range(30)}
    assert len(styles) >= 25
    assert W.style_for("x") == W.style_for("x")


def _literals(path):
    tree = ast.parse(open(path).read())
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and len(n.value.strip()) >= 6}


@pytest.mark.skipif(not os.path.exists(HELDOUT_WRITERS), reason="held-out writers not present (owner machine only)")
def test_no_template_or_import_shared_with_heldout_writers():
    src = open(os.path.join(HERE, "writers_v2.py")).read()
    assert "import writers" not in src and "from writers " not in src
    shared = {s for s in _literals(os.path.join(HERE, "writers_v2.py")) & _literals(HELDOUT_WRITERS)
              if not re.fullmatch(r"[A-Za-z_.:/ ]+", s) or " " in s.strip()}
    # library API names (e.g. 'Table Grid', 'List Bullet') are python-docx built-ins, not templates
    allowed = {"List Bullet", "List Number", "Table Grid", "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"}
    assert not (shared - allowed), shared - allowed
