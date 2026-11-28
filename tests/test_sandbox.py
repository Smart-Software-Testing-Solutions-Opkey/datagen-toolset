import csv
import json
import os
import sys

pass  # kit: sys.path is set in conftest.py
import sandbox as SB  # noqa: E402


def test_sandbox_roles_hold_only_their_inputs(tmp_path, monkeypatch):
    root = tmp_path / "Adapter_CoreHR_claude-opus-2026-11-i"
    for d in ("docs", "catalogs", "ground_truth", "reconcile/900", "plans", "written/900"):
        (root / d).mkdir(parents=True)
    (root / "docs" / "900_x.docx").write_text("d")
    (root / "catalogs" / "Core_HR.json").write_text("{}")
    (root / "plans" / "900.plan.json").write_text("{}")
    (root / "reconcile" / "900" / "review_queue.json").write_text("[]")
    (root / "ground_truth" / "900_x__core_hr.json").write_text("{}")
    with open(root / "ground_truth" / "900_x__core_hr_sidecar.csv", "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["task", "value", "label", "plan_form", "surface", "basis", "quote"]); w.writerow(["t", "v", "confirmed", "literal", "s", "b", "q"])
    monkeypatch.setattr(SB, "ROOT", str(root))
    monkeypatch.setattr(SB, "SANDBOX_BASE", str(tmp_path / "sbx"))
    for role in ("pass2", "review", "audit", "coverage"):
        sb = SB.make("900", role)
        files = {os.path.relpath(os.path.join(d, f), sb) for d, _, fs in os.walk(sb) for f in fs if ".venv" not in d}
        assert not any(f.startswith(("plans", "written")) for f in files), (role, files)
        assert "docs/900_x.docx" in files and "catalogs/Core_HR.json" in files
        if role == "audit":
            hdr = open(os.path.join(sb, "ground_truth", "900_x__core_hr_sidecar.csv")).readline().strip().split(",")
            assert hdr == ["task", "value", "label", "quote"]
        if role == "coverage":
            assert not any(f.startswith("ground_truth") for f in files)
        if role != "review":
            assert not any("review_queue" in f for f in files)
    import kitpaths as KP
    assert KP.WORK.rstrip("/") + "/" in SB.forbidden_for("pass2") and KP.REPO.rstrip("/") + "/" in SB.forbidden_for("pass2")
