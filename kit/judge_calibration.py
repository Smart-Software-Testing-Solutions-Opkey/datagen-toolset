"""kit judge_calibration ENVFILE OUT.json (27 Nov, GL + Absence first blocks): the module's 10 judge-calibration traps (+5 controls) on the
module warm-up document, judged on the shared perf endpoint exactly as run_judge does (temperature 0, max 400 tokens). Agreement = every
trap NOT_SUPPORTED and every control SUPPORTED. The module comes from KIT_TOML / KIT_MODULE; nothing is written but OUT.json."""
from __future__ import annotations

import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "generator"))
import kitpaths as KP  # noqa: E402
import argus_client as A  # noqa: E402
import judge as J  # noqa: E402


def main(envf: str, out: str) -> dict:
    spec = json.load(open(os.path.join(KP.CONFIG, f"judge_traps_{KP.SUFFIX}.json")))
    text = open(os.path.join(KP.CONFIG, KP.WARMUP_DIR, "document.txt")).read()
    env = A.load_env(envf)
    items = [dict(t, row=t.get("row", 0), expect="NOT_SUPPORTED") for t in spec["traps"]] + \
            [dict(t, row=t.get("row", 0), expect="SUPPORTED") for t in spec.get("controls") or []]
    res = J.judge([{k: v for k, v in it.items() if k != "expect"} for it in items], text,
                  lambda m: A.chat(m, env, stage="judge_calibration", file_no=f"cal_{KP.SHORT}", max_tokens=400, temperature=0.0))
    rows = []
    for it, r in zip(items, res):
        rows.append({"task": it["task"], "field": it["field"], "value": it["value"], "expect": it["expect"], "judge": r.get("judge"),
                     "agree": r.get("judge") == it["expect"], "kind": it.get("trap_kind")})
    s = {"module": KP.MODULE, "traps": sum(1 for x in rows if x["expect"] == "NOT_SUPPORTED"),
         "traps_caught": sum(1 for x in rows if x["expect"] == "NOT_SUPPORTED" and x["agree"]),
         "controls": sum(1 for x in rows if x["expect"] == "SUPPORTED"),
         "controls_kept": sum(1 for x in rows if x["expect"] == "SUPPORTED" and x["agree"]), "rows": rows}
    json.dump(s, open(out, "w"), indent=1, ensure_ascii=False)
    return s


if __name__ == "__main__":
    r = main(sys.argv[1], sys.argv[2])
    print(json.dumps({k: v for k, v in r.items() if k != "rows"}))
