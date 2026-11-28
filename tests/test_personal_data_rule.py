"""27 Nov reviewer protection rule: no plan may put a personal identifier in a document, named or unnamed, even as a trap."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import planner as P

BAD = ["a hypothetical example involving an employee born 1988-04-12", "HKID No. Z987654(3)", "numbers such as A123456(7)",
       "BVN 22100000000 held by treasury", "SSN 123-45-6789", "the ward manager's mobile 07700 900123", "Emirates ID 784-1987-1234567-1",
       "date of birth: 12/04/1988", "signatory's bank account 0123456789"]
GOOD = ["date of birth and ID details are held in the HR system, not here", "switchboard +27 11 555 0100", "account 2310 leave provision",
        "go-live 2027-01-01", "HKID numbers should never go on a leave form", "born in Nairobi, the founder", "10-000-3900-000"]


def test_bad_surfaces_are_rejected():
    for s in BAD:
        assert P.personal_data_errors({"negatives": [{"surface": s}]}), s


def test_value_less_wording_passes():
    for s in GOOD:
        assert not P.personal_data_errors({"negatives": [{"surface": s}], "sections": [{"verbatim_sentences": [s]}]}), s


ORG = ["company KRA PIN P051738294 on the invoice header", "employer PAYE reference 7012345678 for the company", "company registration number 2019/123456/07",
       "VAT number 4012345678 of the trading entity", "switchboard +254 20 555 0100", "EPF employer number 123456789"]


def test_organisation_identifiers_are_exempt():
    for s in ORG:
        assert not P.personal_data_errors({"negatives": [{"surface": s}]}), s


def test_personal_ids_still_caught_next_to_company_words():
    assert P.personal_data_errors({"negatives": [{"surface": "the company HR file shows the employee's mobile 0700 000 999"}]})
    assert P.personal_data_errors({"negatives": [{"surface": "HKID No. Z987654(3) on the sick note"}]})


def test_writer_check_flags_leaked_instruction():
    import writer_check as WC
    doc = {"format": "pdf", "blocks": [{"sid": "S1", "t": "para", "text": "The ledger set paragraph: the code line as a one-line bullet exactly."},
                                       {"sid": "S2", "t": "para", "text": "Month-end close runs on business day 3."}]}
    f = WC.content_flags({"sections": []}, doc)
    assert any(m.startswith("(f)") for m in f.get("S1", [])) and not any(m.startswith("(f)") for m in f.get("S2", []))
