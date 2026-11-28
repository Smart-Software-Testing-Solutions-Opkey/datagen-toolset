import json
import os
import shutil
import sys

pass  # kit: sys.path is set in conftest.py
import run_pass2 as RP  # noqa: E402
import writers_v2 as W  # noqa: E402

SCRIPT = '''
import lib
def build():
    gt = lib.GT("T01_x.txt", "Core HR", "test", "txt", "test")
    tid = [t for t, v in gt.cat.tasks.items() if v["name"] == "Manage Locations"][0]
    r = gt.rec(tid, "Quorvane Mill 2")
    r.row("Location Details", {"Code": lib.lit("QM2"), "City": lib.lit("Rochdale"),
                               "Effective Start Date": lib.norm("15th March 2027", "2027-03-15")}, loc="Sites L2")
    r.row("Location Extra Information", {"Effective Start Date": lib.norm("1 Jan 2027", "2027-01-01", quote="extra info from 1 Jan 2027")},
          loc="Sites L3")
    gt.neg(tid, "Quorvane Mill 2", "Location Details", "City", "Heywood", "superseded", "dropped option", "Mail", "Heywood option")
    return [gt]
'''


def test_runner_writes_key_and_flags_quotes(tmp_path, monkeypatch):
    root = tmp_path
    (root / "pass2" / "T01").mkdir(parents=True)
    (root / "pass2" / "T01" / "gT01.py").write_text(SCRIPT)
    doc = root / "T01.txt"
    doc.write_text("Sites\nQuorvane Mill 2 | QM2 | Rochdale | opens 15th March 2027\nWe dropped the Heywood option.\n")
    monkeypatch.setattr(RP, "ROOT", str(root))
    rep = RP.run("T01", str(doc))
    assert rep[0]["quotes_not_in_text"] == 1 and "extra info" in rep[0]["examples"][0][4]
    d = json.load(open(root / "pass2" / "T01" / "T01_x__core_hr.json"))
    rows = d["categories"][0]["tasks"][0]["records"][0]["files"]["Location Extra Information"][0]
    assert rows["Code"] == "QM2"                       # link copy added by finalize (C1)
