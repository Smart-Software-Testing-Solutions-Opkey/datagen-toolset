"""27 Nov (132/144): coverage_review make refuses class-1 items without a section or with a grouped record."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hub"))


def test_make_refuses_blank_section_and_grouped_record(tmp_path):
    import coverage_review as CR
    for item in ({"task": "T", "record": "A", "section": None, "field": "F", "value": "v", "class": 1},
                 {"task": "T", "record": "A; B", "section": "Header", "field": "F", "value": "v", "class": 1}):
        p = tmp_path / "c.json"; p.write_text(json.dumps([item]))
        with pytest.raises(SystemExit, match="one record and its catalog section"):
            CR.make("s9_999", str(p))
