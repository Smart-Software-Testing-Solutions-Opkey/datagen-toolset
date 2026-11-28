"""27 Nov user rule: argus writes only prose genres, at the requested share of the draw (not by corpus deficit)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import assign as A


def _f(g, fm="pdf"):
    return {"genre": g, "format": fm, "writer": "?"}


def test_share_caps_argus_and_only_prose_genres():
    files = [_f("finance policy extract"), _f("minutes + action log"), _f("ledger and calendar setup workbook", "docx"),
             _f("finance policy extract"), _f("decision log", "xlsx"), _f("minutes + action log", "docx"),
             _f("accounting manual extract"), _f("steering-committee deck saved as PDF"), _f("legacy GL code-table dump", "xlsx")]
    A.argus_writers(files, 0.2)
    ar = [f for f in files if f["writer"] == "argus-base"]
    assert len(ar) == 2 and all(A.ARGUS_GENRES.search(f["genre"]) for f in ar)
    assert all(f["writer"] == "claude" for f in files if f not in ar)


def test_no_argus_on_tables_decks_or_zero_share():
    files = [_f("steering-committee deck saved as PDF"), _f("open-questions tracker", "xlsx"), _f("leave policy", "xlsx")]
    A.argus_writers(files, 0.5)
    assert all(f["writer"] == "claude" for f in files)
    files = [_f("leave policy")]
    A.argus_writers(files, 0.0)
    assert files[0]["writer"] == "claude"
