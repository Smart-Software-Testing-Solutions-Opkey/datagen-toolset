

def test_basis_across_page_break_and_wrapped_cell_in_joined_row():
    """27 Nov (138): a basis sentence split by a page footer/header, and a cell-joined basis whose cells wrap in the PDF table."""
    import plancheck as PC
    sent = "Every department we list should be effective from 1 March 2027, the day we go live."
    foot = ["ZANTREL | printed 20/11/2026", "Internal :: ZANTREL"]
    text = "\n".join(["intro"] + foot + ["Every department we list should be effective from", "1 March 2027, the day"] + foot
                     + ["we go live.", "more"] + foot
                     + ["DBN Durban Head 31 Riverhorse Valley", "Office Close"])
    plan = {"sections": [], "records": [{"rid": "R1", "key": "Durban"}],
            "facts": [{"fid": "F1", "rid": "R1", "surface": "1 March 2027", "value": "2027-03-01", "basis": [sent]},
                      {"fid": "F2", "rid": "R1", "surface": "Valley", "value": "Valley",
                       "basis": ["DBN | Durban Head Office | 31 Riverhorse Close | Valley"]}]}
    blocks = {"blocks": [{"t": "table", "headers": ["c", "n", "s", "x"], "rows": [["DBN", "Durban Head Office", "31 Riverhorse Close", "Valley"]]}]}
    r = PC.check(plan, blocks, text)
    assert {k["fid"] for k in r["facts_kept"]} == {"F1", "F2"}, r["facts_dropped"]
