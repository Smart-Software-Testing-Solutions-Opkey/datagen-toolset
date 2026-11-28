import os, sys
pass  # kit: sys.path is set in conftest.py
import rows as RB


def test_bullet_glyphs_equivalent():
    lines = [("Document", 0, "- Curatorial & Conservation (BNC)"), ("Document", 1, "• Learning & Volunteering (SBM)")]
    assert RB.find_lines("▪          – Curatorial & Conservation (BNC)", lines) == [0]
    assert RB.find_lines("▪ Learning & Volunteering (SBM)", lines) == [1]
    assert RB.find_lines("Learning & Volunteering", lines) == [1]

