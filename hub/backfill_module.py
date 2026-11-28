"""hub backfill_module <hub kit.toml> [--dry-run]  (28 Nov, owner only)

Adds the top-level "module" (that hub's module) to every assignment copy in that hub's assignments folder that lacks it, keeping the old
file as <name>.json.bak (or .bak.N when that exists). An assignment that already names a module is left alone; one that names ANOTHER
module is reported and left alone. Nothing else in the file changes. Teammates whose copy has no "module" keep working through their
kit.toml (old assignments fall back to it); send them the new copy when convenient (the hub's assignment_sha_matches_hub fact is False until
they use it; it is a fact, not a finding)."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hubcli as HC  # noqa: E402  (the same hub-folder resolution as hub/hub)


def backfill(toml_path, dry_run=False):
    h = HC.Hub(os.path.abspath(os.path.expanduser(toml_path)), [], HC._read_toml(os.path.abspath(os.path.expanduser(toml_path))))
    out = {"module": h.module, "assignments_dir": h.assignments_dir, "added": [], "kept": [], "mismatch": []}
    if not os.path.isdir(h.assignments_dir):
        raise SystemExit(f"no assignments folder at {h.assignments_dir}")
    for fn in sorted(os.listdir(h.assignments_dir)):
        if not fn.endswith(".json"):
            continue
        p = os.path.join(h.assignments_dir, fn)
        try:
            a = json.load(open(p))
        except ValueError:
            continue
        if not isinstance(a, dict) or "files" not in a:
            continue
        if a.get("module"):
            (out["kept"] if a["module"] == h.module else out["mismatch"]).append(fn); continue
        if not dry_run:
            bak = p + ".bak"; i = 1
            while os.path.exists(bak):
                bak = f"{p}.bak.{i}"; i += 1
            shutil.copy2(p, bak)
            new = {}
            for k, v in a.items():
                if k == "files" and "module" not in new:
                    new["module"] = h.module
                new[k] = v
            with open(p, "w") as fh:
                json.dump(new, fh, indent=1, ensure_ascii=False)
        out["added"].append(fn)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="hub backfill_module")
    ap.add_argument("toml", help="the hub's kit.toml"); ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    r = backfill(a.toml, a.dry_run)
    print(f"{r['module']}: {'would add' if a.dry_run else 'added'} module to {len(r['added'])} {r['added']}; already set {len(r['kept'])}; "
          f"OTHER module (left alone) {r['mismatch']}")
