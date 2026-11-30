"""Reviewer 28 Nov: (1) C-018 never treats a {} placeholder kept row as the original of a partial copy; (2) step 12 never matches a
re-entry against its own earlier (REJECT) ledger entry."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub"))
import accept as AC


class Rep:
    def __init__(self): self.f = []
    def add(self, step, tag, msg, **kw): self.f.append((step, tag, msg))


def _key(rows):
    return {"categories": [{"tasks": [{"TaskName": "Absence Plans", "records": [{"record_key": "P", "files": {"Accrual Matrix": rows}}]}]}]}


def test_c018_ignores_placeholder_kept_row(monkeypatch, tmp_path):
    monkeypatch.setattr(AC, "_key_paths", lambda d: {"sidecar": str(tmp_path / "x"), "masked": str(tmp_path / "y")}, raising=False)
    rep = Rep()
    try:
        AC.s10_dups_drops(str(tmp_path), _key([{"A": "1", "B": "2"}, {}, {"A": "3", "B": "4"}]), rep)
    except Exception:
        pass                                    # the later drop check needs a full hand-in; only the C-018 finding matters here
    assert not [f for f in rep.f if "C-018" in f[2]]


def test_c018_still_flags_real_partial_copy(tmp_path):
    rep = Rep()
    try:
        AC.s10_dups_drops(str(tmp_path), _key([{"A": "1", "B": "2"}, {"A": "1"}]), rep)
    except Exception:
        pass
    assert [f for f in rep.f if "C-018" in f[2]]


def test_step12_skips_own_entry(tmp_path, monkeypatch):
    work = tmp_path / "work"; work.mkdir()
    json.dump([{"person": "a1", "file": "413", "client": "Quill Co", "industry": "x", "verdict": "REJECT"},
               {"person": "b2", "file": "500", "client": "Other", "industry": "y"}], open(work / "accepted_ledger.json", "w"))
    d = tmp_path / "413"; d.mkdir(); json.dump({"client": {"name": "Quill Co", "industry": "x"}}, open(d / "plan.json", "w"))
    monkeypatch.setattr(AC.KP, "WORK", str(work))
    rep = Rep(); AC.s12_cross(str(d), rep, "a1")
    assert rep.f == []
    rep = Rep(); AC.s12_cross(str(d), rep, "c3")               # another contributor reusing the client is still held
    assert [f for f in rep.f if "client name reused" in f[2]]
