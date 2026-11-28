import os
import sys

pass  # kit: sys.path is set in conftest.py
import brief as BR  # noqa: E402
import dryrun  # noqa: E402


def test_brief_names_every_fact_surface_and_sid_contract():
    p = dict(dryrun.PLAN, file_no="D01")
    b = BR.file_brief(p)
    for f in p["facts"]:
        assert f'"{f["surface"]}"' in b
    assert '"sid"' in b and "Heywood" in b and "Manage Locations" not in b      # the writer never sees task names


def test_route_share_and_stratification():
    files = [{"file_no": f"{i:03d}", "source_type": st, "format": fm} for i, (st, fm) in
             enumerate([(s, f) for s in ("project_artefact", "everyday_business", "system_export", "bundle") for f in ("docx", "pdf", "xlsx")] * 4)]
    r = BR.route(files)
    share = sum(v == "argus-base" for v in r.values()) / len(r)
    assert 0.35 <= share <= 0.45
    for st in ("project_artefact", "bundle"):
        sub = [r[f["file_no"]] for f in files if f["source_type"] == st]
        assert 0.25 <= sum(v == "argus-base" for v in sub) / len(sub) <= 0.55
