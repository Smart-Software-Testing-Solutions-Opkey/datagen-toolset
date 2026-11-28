"""Run the argus-base judge (item 7) on one file's CONFIRMED values. argv: NNN ENVFILE [n=40]"""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import argus_client as A, judge as J
nnn, envf = sys.argv[1], sys.argv[2]
n = int(sys.argv[3]) if len(sys.argv) > 3 else 40
env = A.load_env(envf)
side = glob.glob(os.path.join(ROOT, "ground_truth", f"{nnn}_*__{_KP.SUFFIX}_sidecar.csv"))[0]
text = open(os.path.join(ROOT, "checks", nnn, "extract.txt")).read()
items = J.sample(side, n, nnn)
res = J.judge(items, text, lambda m: A.chat(m, env, stage="judge", file_no=nnn, max_tokens=400, temperature=0.0))
sm = J.summary(res)
# sensitivity calibration: up to 10 trap values (pass 2's negatives) must come back NOT_SUPPORTED
import csv, random
import planner as PL
names = {tid: t["name"] for tid, t in PL.cat().c.tasks.items()}
negp = glob.glob(os.path.join(ROOT, "pass2", nnn, f"*__{_KP.SUFFIX}_negatives.csv"))
traps = []
for x in (csv.DictReader(open(negp[0])) if negp else []):
    if x.get("wrong_value") and x.get("system_field"):
        traps.append({"task": names.get(x["task_id"], x["task_id"]), "record_key": x["record_key"], "file_id": x["file_id"], "row": 0,
                      "field": x["system_field"], "value": x["wrong_value"], "trap_kind": x.get("trap_kind")})
random.Random("cal:" + nnn).shuffle(traps)
cal = J.judge(traps[:10], text, lambda m: A.chat(m, env, stage="judge_calibration", file_no=nnn, max_tokens=400, temperature=0.0))
sm["calibration"] = {"traps": len(cal), "caught": sum(r["judge"] == "NOT_SUPPORTED" for r in cal)}
json.dump({"summary": sm, "results": res, "calibration_results": cal}, open(os.path.join(ROOT, "checks", nnn, "judge.json"), "w"), indent=1, ensure_ascii=False)
print(json.dumps({k: v for k, v in sm.items() if k != "to_claude_review"}), len(sm["to_claude_review"]))
