"""Reviewer ruling 27 Nov (Absence 406): a drop whose reason says 'duplicate row / copy' is valid only when the IDENTICAL value of the
same field is kept on another row of the same record and section in the final key; otherwise it is a mask (C-004 holds)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import dropcheck as DC

Q = [{"id": "I5", "task": "Absence Types", "record": "Vacation", "record_names": ["Vacation"], "section": "Duration Rules", "row": 10000,
      "field": "Partial Day Rule", "candidates": ["Unlimited"]}]
V = {"I5": {"verdict": "drop", "quote": "", "reason": "Duplicate of the Vacation Duration Rules row 0 (same fact, kept there)."}}
CELLS = [("Absence Types", "Vacation", "Partial Day Rule", "Unlimited")]


def test_duplicate_drop_passes_when_identical_value_kept_on_another_row():
    rows = [("Absence Types", "Vacation", "Duration Rules", "0", "Partial Day Rule", "Unlimited")]
    log = []
    assert DC.check(Q, V, CELLS, key_rows=rows, log=log) == [] and "duplicate-row" in log[0]


def test_duplicate_drop_fails_when_value_differs_or_section_differs():
    for rows in ([("Absence Types", "Vacation", "Duration Rules", "0", "Partial Day Rule", "Not allowed")],
                 [("Absence Types", "Vacation", "General Attributes", "0", "Partial Day Rule", "Unlimited")],
                 [("Absence Types", "Sick Leave", "Duration Rules", "0", "Partial Day Rule", "Unlimited")]):
        assert DC.check(Q, V, CELLS, key_rows=rows), rows


def test_duplicate_drop_fails_without_key_rows():
    assert DC.check(Q, V, CELLS)


def test_accept_c018_ignores_fully_masked_rows():
    """27 Nov (403): rows emptied by masks ({}) are placeholders and never count as C-018 duplicate partial rows."""
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub", "accept.py")).read()
    assert "if row and any(kr and all(kr.get(f) in (None, v) for f, v in row.items()) for kr in keep)" in src   # 28 Nov: {} kept rows skipped too


def test_duplicate_row_key_cell_passes_when_record_section_keeps_a_row():
    q = [{"id": "I6", "task": "Absence Types", "record": "Vacation", "record_names": ["Vacation"], "section": "Duration Rules", "row": 10000,
          "field": "Name", "candidates": ["Vacation"]}]
    v = {"I6": {"verdict": "drop", "quote": "", "reason": "Key of a duplicate second Duration Rules row for Vacation."}}
    rows = [("Absence Types", "Vacation", "Duration Rules", "0", "Partial Day Rule", "Unlimited")]
    assert DC.check(q, v, [], key_rows=rows) == []
    assert DC.check(q, v, [], key_rows=[("Absence Types", "Vacation", "Other", "0", "X", "Y")])


def test_reentry_tag_changes_the_audit_seed():
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub", "accept_audit.py")).read()
    assert 'HUB_REENTRY_TAG' in src and 'seed += f":reentry:{reentry}"' in src


def test_bare_reference_reason_variants_are_recognised():
    import dropcheck as DC
    for r in ["'Spot' is named only as the rate type that month-end translation uses (a reference). The file states no field of the rate type beyond its name, so it is not a Manage Conversion Rate Types record.",
              "The file states no catalog field of the rate type beyond its name, so it is not a Manage Conversion Rate Types record."]:
        assert DC.BARE_REF.search(r), r
    assert not DC.BARE_REF.search("the value rests on a system default")
