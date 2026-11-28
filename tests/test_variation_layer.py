"""27 Nov (user decision via reviewer): kind floors, the reviewed alias lexicon, cross-references, multi-naming, alias_equiv."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "generator"))

import intent_check as IC  # noqa: E402
import lexicon as LX  # noqa: E402
import reconcile as RC  # noqa: E402

LEXI = [{"id": "OBJ-1", "level": "object", "task": "Manage Locations", "canonical": "Location", "alias": "work location",
         "source_class": "client_wording", "verdict": "keep"},
        {"id": "OBJ-2", "level": "object", "task": "Manage Job", "canonical": "Job", "alias": "job profile",
         "source_class": "other_erp:Workday", "context": "legacy_system:Workday", "verdict": "keep"},
        {"id": "OPT-1", "level": "option", "task": "Manage Locations", "section": "Location Details", "field": "Status",
         "canonical": "Active", "alias": "in use", "source_class": "client_wording", "verdict": "keep"},
        {"id": "OBJ-3", "level": "object", "task": "Manage Grades", "canonical": "Grade", "alias": "job grade",
         "source_class": "client_wording", "verdict": "reject"}]


def plan(facts, records=None, density="medium", genre="policy"):
    return {"file": {"genre": genre, "density": density}, "sections": [{"id": "S1"}, {"id": "S2"}],
            "records": records or [{"rid": "R1", "task": "Manage Locations", "key": "Durban Office"}], "facts": facts}


def test_load_keeps_only_kept_and_view_slices():
    ents = [e for e in LEXI if e["verdict"] == "keep"]
    assert {e["id"] for e in LX.for_view(ents, "names_only")} == {"OBJ-1", "OBJ-2"}
    assert "OPT-1" in {e["id"] for e in LX.for_view(ents, "mix", ["Manage Locations"])}
    assert "OPT-1" not in {e["id"] for e in LX.for_view(ents, "mix", ["Manage Job"])}


def test_alias_fact_checks():
    by = {e["id"]: e for e in LEXI}
    rec = {"rid": "R1", "task": "Manage Locations"}
    ok = {"fid": "F1", "rid": "R1", "form": "alias_term", "alias_id": "OBJ-1", "surface": "our work location in Durban", "value": "Durban Office"}
    assert LX.fact_errors(ok, rec, by, "names_only") == []
    opt = {"fid": "F2", "rid": "R1", "form": "alias_term", "alias_id": "OPT-1", "surface": "still in use", "value": "Active"}
    assert any("object-level" in e for e in LX.fact_errors(opt, rec, by, "names_only"))
    assert LX.fact_errors(opt, rec, by, "mix", ["Manage Locations"]) == []
    wrongval = dict(opt, value="Inactive")
    assert any("canonical" in e for e in LX.fact_errors(wrongval, rec, by, "mix", ["Manage Locations"]))
    xs = {"fid": "F3", "rid": "R2", "form": "cross_system_term", "alias_id": "OBJ-2", "surface": "the Workday job profile", "value": "Welder"}
    assert any("legacy" in e for e in LX.fact_errors(xs, {"task": "Manage Job"}, by, "names_only"))
    assert LX.fact_errors(xs, {"task": "Manage Job"}, by, "names_only", legacy_system="Workday") == []
    assert any("needs a" in e for e in LX.fact_errors(dict(xs, form="abbreviation"), {"task": "Manage Job"}, by, "names_only", legacy_system="Workday"))


def test_alias_floor_and_cap():
    facts = [{"fid": f"F{i}", "form": "literal"} for i in range(10)]
    assert any(e.startswith("floor:") for e in LX.file_errors(plan(facts), "medium"))
    many = [{"fid": f"F{i}", "form": "alias_term"} for i in range(4)] + facts[:6]
    assert any(e.startswith("realism:") for e in LX.file_errors(plan(many), "medium"))
    assert not any(e.startswith("realism:") for e in LX.file_errors(plan(many, genre="legacy code-table dump"), "medium"))


def test_distinct_objects_rejects_cross_task_alias():
    ents = [{"id": "X1", "level": "object", "task": "Manage Legal Entity", "canonical": "Legal Entity", "alias": "legal employer"},
            {"id": "X2", "level": "object", "task": "Manage Locations", "canonical": "Location", "alias": "work location"}]
    to = {"Manage Legal Entity": ["Legal Entity"], "Manage Locations": ["Location"], "Manage Legal Employer": ["Legal Employer"]}
    errs = LX.distinct_object_errors(ents, to, [{"a": "Legal Entity", "b": "Legal Employer"}])
    assert any("X1" in e for e in errs) and not any("X2" in e for e in errs)


def test_kind_floors_and_references():
    facts = [{"fid": f"F{i}", "rid": "R1", "form": "literal"} for i in range(30)]
    errs = IC.kind_floor_errors(plan(facts), "medium")
    assert any("composed" in e for e in errs) and all(e.startswith("floor:") for e in errs)
    refs = [dict(f, refers_to="R2", ref_style="name") for f in facts[:3]]
    assert any("same way" in e for e in IC.reference_errors(plan(refs + facts[3:]), True))
    refs[0]["ref_style"] = "code"
    assert not any("same way" in e for e in IC.reference_errors(plan(refs + facts[3:]), True))
    assert any("ref_style" in e for e in IC.reference_errors(plan([dict(facts[0], refers_to="R2")]), False))


def test_naming_floor():
    recs = [{"rid": "R1", "task": "Manage Locations", "key": "Durban Office", "key_section": "S1", "variant_where": {"DBN": "S2"}}]
    assert any("1 records" in e for e in IC.naming_errors(plan([], recs), "medium"))
    assert IC.naming_errors(plan([], recs), "low") == []


def test_alias_equiv_resolves_only_option_entries():
    rec = {"items": [{"id": "I1", "cls": "conflict", "task": "Manage Locations", "cell": ["Location Details", 0, "Status"], "plan": "Active", "p2": "In use"},
                     {"id": "I2", "cls": "conflict", "task": "Manage Locations", "cell": ["Location Details", 0, "Name"], "plan": "Active", "p2": "in use"}]}
    out = RC.alias_verdicts(rec, LEXI)
    assert out["I1"]["verdict"] == "plan" and "alias_equiv" in out["I1"]["reason"] and "I2" not in out


def test_plan_keeps_the_rules_it_was_made_under(tmp_path, monkeypatch):
    import json as _j
    import pipeline as PLN
    monkeypatch.setattr(PLN._KP, "WORK", str(tmp_path))
    (tmp_path / "state").mkdir()
    sb = tmp_path / "sb"; (sb / "inputs").mkdir(parents=True)
    def st(rec):
        (tmp_path / "state" / "900.json").write_text(_j.dumps({"steps": {"plan_intent": rec}}))
    st({"status": "done"}); assert PLN.plan_made_with_floors("900") is False          # old plan: no stamp, no sandbox flag
    st({"status": "done", "floors": True}); assert PLN.plan_made_with_floors("900") is True
    (sb / "inputs" / "floors.json").write_text('{"kind_floors": true}')
    st({"status": "done", "sandbox": str(sb)}); assert PLN.plan_made_with_floors("900") is True
    st({"status": "done", "sandbox": str(sb), "floors": False}); assert PLN.plan_made_with_floors("900") is False
