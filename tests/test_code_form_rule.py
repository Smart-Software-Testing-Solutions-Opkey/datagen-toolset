"""Reviewer 27 Nov (307, 312): an object defined as 'code = long name' and referenced by its long name fails the plan unless the code
itself is planned as a value (a Code / Key field), since C-GL-20 would give the object's Name the code form (two forms)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "generator"))
import kitpaths as KP
import planner as P


def _plan(extra=()):
    facts = [{"fid": "F1", "rid": "R1", "field": "Primary Ledger", "value": "Kasuku Kenya Ledger", "form": "code_defined", "code": "L-KE",
              "surface": "L-KE", "basis": ["L-KE = Kasuku Kenya Ledger"]},
             {"fid": "F2", "rid": "R2", "value": "Asset", "form": "code_defined", "code": "A", "surface": "A", "basis": ["TYPE", "A", "Asset"]}]
    return {"facts": facts + list(extra), "records": [{"rid": "R1", "task": "Manage Reporting Currencies"},
                                                      {"rid": "R2", "task": "Manage Chart of Accounts Value Set Values"}]}


def _gl(monkeypatch):
    monkeypatch.setattr(P._KP, "MODULE", "General Ledger")
    monkeypatch.setattr(P, "_closed_options", lambda: {"asset", "y"})       # catalog-independent
    monkeypatch.setattr(P, "_has_code_field", lambda task: {"Manage Primary Ledgers": False, "Manage Legal Entity": True}.get(task))


def test_long_name_reference_without_planned_code_fails(monkeypatch):
    _gl(monkeypatch)
    e = P.code_form_errors(_plan())
    assert len(e) == 1 and "'L-KE'" in e[0] and "C-GL-20" in e[0]       # the option code A = Asset is not an object reference


def test_planned_code_field_passes(monkeypatch):
    _gl(monkeypatch)
    assert P.code_form_errors(_plan([{"fid": "F3", "rid": "R3", "value": "L-KE", "form": "literal", "surface": "L-KE"}])) == []


def test_task_with_a_code_field_follows_c015(monkeypatch):
    """Narrowed 27 Nov: a legal entity (has Legal Entity Identifier) referenced by its long name is C-015, not an error."""
    _gl(monkeypatch)
    plan = {"facts": [{"fid": "F9", "rid": "R9", "field": "Legal Entity", "value": "Tuasline Rail Holdings Pte. Ltd.", "form": "code_defined",
                       "code": "TRH", "surface": "TRH", "basis": ["TRH = Tuasline Rail Holdings Pte. Ltd."]}],
            "records": [{"rid": "R9", "task": "Assign Balancing Segment Values to Legal Entities"}]}
    assert P.code_form_errors(plan) == []


def test_other_modules_are_not_checked(monkeypatch):
    monkeypatch.setattr(P._KP, "MODULE", "Core HR")
    assert P.code_form_errors(_plan()) == []


def test_validate_calls_the_rule():
    assert "errs += code_form_errors(plan)" in open(P.__file__).read()
