import copy
import json
import os
import sys

pass  # kit: sys.path is set in conftest.py
import planner as P  # noqa: E402

GOOD = {
    "seed": "claude-opus-2026-11-i:001",
    "client": {"name": "Quorvane Textiles plc", "industry": "technical textiles manufacturing", "people": ["Odile Quillanet-Fry"],
               "organisations": ["Quorvane Textiles plc"]},
    "file": {"source_type": "project_artefact", "format": "docx", "dayfirst": True},
    "sections": [{"id": "S1", "source": "pack"}, {"id": "S2", "source": "pack"}],
    "records": [{"rid": "R1", "task": "Manage Locations", "key": "Quorvane Mill 2", "identity_variants": ["QM2"], "appearance": "row"}],
    "facts": [
        {"fid": "F1", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "City", "value": "Rochdale", "form": "literal",
         "surface": "Rochdale", "section": "S1", "distance": "row"},
        {"fid": "F2", "rid": "R1", "catalog_section": "Location Details", "row": 0, "field": "Effective Start Date", "value": "2027-03-15",
         "form": "normalised", "surface": "15th March 2027", "section": "S2", "distance": "other_section"}],
    "negatives": [{"nid": "N1", "kind": "superseded", "rid": "R1", "field": "City", "surface": "Oldham"}]}


def test_good_plan_validates():
    assert P.validate(GOOD) == []


def test_validator_catches_problems(monkeypatch):
    import banned_hash as BH
    real = BH.name_hit                                               # 28 Nov: an invented banned name, so no held-out name is in the kit
    monkeypatch.setattr(BH, "name_hit", lambda t: t == "Zantrel" or real(t))
    p = copy.deepcopy(GOOD)
    p["client"]["name"] = "Zantrel Textiles"                         # banned (selection client)
    p["client"]["industry"] = "dairy processing"                     # held-out industry
    p["facts"][0]["field"] = "Town"                                  # unknown field
    p["facts"][1]["surface"] = "16th March 2027"                     # does not normalise to the value
    p["facts"].append(dict(GOOD["facts"][0], fid="F3", value="Bury", surface="Bury", field="City"))      # single-row conflict? same field again
    p["facts"].append(dict(GOOD["facts"][0], fid="F4", field="Status", value="Live", surface="Live"))      # not a catalog option
    p["facts"].append(dict(GOOD["facts"][0], fid="F5", form="implied", field="Country", value="United Kingdom", surface="United Kingdom"))
    p["facts"].append(dict(GOOD["facts"][0], fid="F6", value="Bolton", surface="Bolton"))           # conflicts with F3 (City)
    e = "\n".join(P.validate(p))
    for needle in ["banned name 'Zantrel'", "held-out industry", "unknown field 'Town'", "does not normalise", "not in options",
                   "needs its basis", "conflicting values"]:
        assert needle in e, needle


def test_single_row_section_rejects_second_row():
    p = copy.deepcopy(GOOD)
    p["facts"].append(dict(GOOD["facts"][0], fid="F9", row=1))
    assert any("single-row" in x for x in P.validate(p))


def test_deficits_point_at_under_quota():
    q = json.load(open(os.path.join(P.CONFIG, "quotas.json")))
    fiu = json.load(open(os.path.join(P.CONFIG, "fields_in_use.json")))["fields"]
    led = [{"file": "001", "source_type": "project_artefact", "format": "docx", "size": "10k_30k", "density": "high",
            "form": {"literal": 90, "normalised": 10}, "distance": {"row": 100}, "appearance": {"row": 10}, "tasks": ["Manage Locations"],
            "fields": [["Manage Locations", "Location Details", "City"]] * 3}]
    d = P.deficits(led, q, fiu)
    assert d["source_type"]["bundle"] > 0 and d["source_type"]["project_artefact"] < 0
    assert d["distance"]["other_source"] > 0 and d["form"]["literal"] < 0
    assert "Manage Locations" in d["tasks_below_min"] and d["fields_below_min"]["tier1"] > 100


def test_link_fields_are_not_planned():
    p = copy.deepcopy(GOOD)
    p["facts"].append({"fid": "F7", "rid": "R1", "catalog_section": "Location Extra Information", "row": 0, "field": "Code", "value": "QM2",
                       "form": "literal", "surface": "QM2", "section": "S1", "distance": "row"})
    assert any("link field" in x for x in P.validate(p))


def test_coined_codes_checked_against_evaluation_codes(monkeypatch):
    import banned_hash as BH                      # kit: the banned list ships hashed; inject a synthetic banned code
    d = dict(BH.load()); d["codes"] = set(d["codes"]) | {BH.h(d["salt"], "QZXV")}
    monkeypatch.setattr(BH, "load", lambda: d)
    p = copy.deepcopy(GOOD)
    code = "QZXV"
    p["records"][0]["identity_variants"] = [code]
    assert any("coined code" in x for x in P.validate(p))
    p["records"][0]["identity_variants"] = ["GBP"]                    # a generic code is allowed
    assert not any("coined code" in x for x in P.validate(p))


def test_invented_name_screen_exempts_single_common_words(monkeypatch):
    """Reviewer ruling 27 Nov: a common English word (Titlecase, config/common_words.txt) in an invented name never fails on its own;
    a distinctive token still does."""
    import copy, banned_hash as BH, planner as PL, dryrun as DR
    monkeypatch.setattr(BH, "name_hit", lambda t: t in {"Orchard", "Zantrel"})
    p = copy.deepcopy(DR.PLAN)
    p["client"]["organisations"] = ["Quorvane Orchard Supplies"]
    assert not any("banned name" in e for e in PL.validate(p))
    p["client"]["organisations"] = ["Zantrel Orchard Supplies"]
    assert any("Zantrel" in e for e in PL.validate(p))
    assert BH.is_common("Orchard") and not BH.is_common("Zantrel") and not BH.is_common("ORCHARD")


def test_common_words_include_british_variants_from_the_fixed_map():
    import banned_hash as BH
    base = {l.strip() for l in open(BH.os.path.join(BH._KP.CONFIG, "common_words.txt")) if l.strip() and not l.startswith("#")}
    for us, uk in (("center", "Centre"), ("fulfillment", "Fulfilment"), ("organization", "Organisation"), ("color", "Colour"), ("catalog", "Catalogue")):
        if us in base:
            assert BH.is_common(uk), uk
    assert not BH.is_common("Onboarding") and not BH.is_common("Zantrel")      # nothing hand-added


def _fake_banned(monkeypatch, earlier=("zantrel",), heldout=()):
    import banned_hash as BH
    d = {"salt": "t", "earlier": {BH.h("t", w) for w in earlier}, "names": {BH.h("t", w) for w in heldout}, "codes": set(),
         "earlier_codes": set(), "industry_words": set(), "seeds_used": set()}
    monkeypatch.setattr(BH, "load", lambda: d)
    return BH


def test_compound_stem_screen_finds_banned_stems_inside_longer_words(monkeypatch):
    """Reviewer ruling 27 Nov (files 103/116): 'Zantrelline' / 'zantrelkop' carry the banned stem Zantrel; whole-word screens miss them."""
    BH = _fake_banned(monkeypatch, earlier=("zantrel",), heldout=("quorvane", "countr", "vosk"))
    hits = BH.compound_in_text("Contact hcm.delivery@zantrelline.example or Zantrelkop Farms; QuorvaneTech is next; countryside and Voskaretta too.")
    stems = {(w, s, k) for w, s, k in hits}
    assert ("zantrelline", "Zantrel", "earlier") in stems and ("Zantrelkop", "Zantrel", "earlier") in stems
    assert ("QuorvaneTech", "Quorvane", "heldout") in stems and not any(s in ("Countr", "Vosk") for _w, s, k in stems)
    assert BH.compound_in_text("Zantrel alone is the whole-word screen's job") == []      # the word itself is not a compound
    assert BH.compound_in_text("Orcharding and Centreline") == []                         # nothing banned inside


def test_compound_stem_screen_ignores_common_word_parts(monkeypatch):
    BH = _fake_banned(monkeypatch, earlier=("orchard", "zantrel"))
    assert BH.is_common("Orchard")
    assert BH.compound_in_text("Orchardline Supplies") == []                              # a common-word stem never fails


def test_planner_fails_a_plan_with_a_compound_banned_stem(monkeypatch):
    import copy, planner as PL, dryrun as DR
    _fake_banned(monkeypatch, earlier=("zantrel",))
    p = copy.deepcopy(DR.PLAN)
    p["client"]["organisations"] = list(p["client"].get("organisations") or []) + ["Zantrelline Consulting"]
    assert any("banned name stem 'Zantrel' inside 'Zantrelline'" in e for e in PL.validate(p))


def test_compound_stems_count_only_in_name_uses(monkeypatch):
    """Reviewer ruling 27 Nov (h): Titlecase / CamelCase / ALL-CAPS tokens and e-mail addresses, domains, URLs only."""
    BH = _fake_banned(monkeypatch, earlier=("zantrel",), heldout=("vornela",))
    hits = {w for w, _s, _k in BH.compound_in_text("Zantrelline; hcm.delivery@zantrelline.example; Vornelatting; www.zantrelline.example")}
    assert {"Zantrelline", "zantrelline", "Vornelatting"} <= hits
    assert BH.compound_in_text("the vornelatting of the export") == []


def test_client_stem_may_not_repeat_across_the_corpus(monkeypatch, tmp_path):
    import json as _j, copy, planner as PL, dryrun as DR, banned_hash as BH
    assert BH.client_stem("Mwangaza Logistics Group") == "mwangaza" and BH.client_stem("Orchard Bakery Zantrelmoor") == "zantrelmoor"
    salt = BH.load()["salt"]
    cfg = tmp_path / "client_stems.json"
    cfg.write_text(_j.dumps({"salt": salt, "stems": {BH.h(salt, "mwangaza"): ["teamgen-b2-s1:112"]}}))
    monkeypatch.setattr(BH._KP, "CONFIG", str(tmp_path))
    p = copy.deepcopy(DR.PLAN); p["client"]["name"] = "Mwangaza Leisure Trust"; p["seed"] = "teamgen-b2-s1:120"
    assert any("client name stem 'mwangaza'" in e for e in PL.client_stem_errors(p))
    p["seed"] = "teamgen-b2-s1:112"                                        # the owner itself passes
    assert PL.client_stem_errors(p) == []


def test_heldout_name_list_is_complete_rebuild_equals_stored():
    """Reviewer ruling 27 Nov: the protected list is never capped or truncated - rebuilding it from its sources gives the stored set."""
    import importlib.util, json, os, pytest
    b1 = os.path.expanduser("~/benchmark_data/Adapter_CoreHR_claude-opus-2026-11-i")
    src = os.path.join(b1, "_generator", "banned.py")
    if not os.path.exists(src):
        pytest.skip("batch-1 corpus not on this machine")
    spec = importlib.util.spec_from_file_location("b1banned", src); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        d = m.build(os.path.join(td, "b.json"))
    stored = json.load(open(os.path.join(b1, "config", "banned.json")))
    assert not d["missing_sources"] and set(d["names"]) == set(stored["names"]) and set(d["codes"]) == set(stored["codes"])
    import banned_hash as BH
    h = BH.load()
    assert all(BH.h(h["salt"], BH.fold(n)) in h["names"] for n in stored["names"])     # the kit's hashed list holds every name
