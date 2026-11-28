"""Reviewer ruling 27 Nov (161/164/168/172): a C-045 placement drop passes only when the value is kept in another slot of the same record."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import dropcheck as DC  # noqa: E402

Q = [{"id": "I1", "task": "Manage Legal Addresses", "record": "Harbour Chambers", "record_names": ["Harbour Chambers"], "field": "Address line 2",
      "candidates": ["Dock Road"]}]
V = {"I1": {"verdict": "drop", "reason": "Dock Road is the street, so under C-045 it goes on Address line 1 with the building."}}


def test_kept_on_line1_passes():
    cells = [("Manage Legal Addresses", "Harbour Chambers", "Address line 1", "Harbour Chambers, Dock Road")]
    assert DC.check(Q, V, cells) == []


def test_not_kept_is_a_problem():
    cells = [("Manage Legal Addresses", "Harbour Chambers", "Address line 1", "Harbour Chambers")]
    assert DC.check(Q, V, cells)


def test_other_record_does_not_count():
    cells = [("Manage Legal Addresses", "Some Other Office", "Address line 1", "1 Dock Road")]
    assert DC.check(Q, V, cells)
