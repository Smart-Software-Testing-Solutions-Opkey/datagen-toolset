import os
import sys

pass  # kit: sys.path is set in conftest.py
import dryrun  # noqa: E402


def test_dry_run_v2_counts_match_injected_faults_in_every_format():
    out = dryrun.main()
    assert set(out) == {"docx", "pdf", "xlsx", "pptx", "eml", "txt"}
    for fmt, rep in out.items():
        assert rep["plan_check"]["dropped"] == 1
        assert rep["rows"] == {"masked": "excluded_masked", "unmasked": "positive", "blocker1": "excluded_ambiguous",
                               "blocker2": "excluded_ambiguous"}, (fmt, rep["rows"])
        assert rep["reconcile"]["counts"] == {"confirmed": 4, "reviewed_kept": 2, "masked": 1, "dropped": 2}
        assert rep["layout"] in ("pass", "n/a")
