"""Batch runner helpers: planner inputs per file (deficits from the ledger, the batch spec, a summary of every earlier plan) and the fixed
planner task text (one standard prompt per batch, prompt sha logged at launch)."""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import collections, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import prep_plan_inputs as PP, provenance as PV

SIZE = {"lt10k": "under 10k characters", "10k_30k": "10k-30k characters", "30k_60k": "30k-60k characters", "gt60k": "60k-90k characters"}


def prep(spec, earlier):
    n = spec["file_no"]
    PP.main(n, spec["source_type"], spec["format"], spec["writer"], spec["genre"])
    d = os.path.join(ROOT, "plans", f"{n}.inputs")
    fs = json.load(open(os.path.join(d, "file_spec.json")))
    fs.update(industry=spec["industry"], countries=spec["countries"], size=SIZE[spec["size"]], density=spec["density"])
    json.dump(fs, open(os.path.join(d, "file_spec.json"), "w"), indent=1)
    prev = {}
    for m in earlier:
        p = os.path.join(ROOT, "plans", f"{m}.plan.json")
        if os.path.exists(p):
            q = json.load(open(p))
            prev[m] = {"industry": q["client"].get("industry"), "countries": q["client"].get("countries"),
                       "tasks": dict(collections.Counter(r["task"] for r in q["records"]))}
    json.dump(prev, open(os.path.join(d, "previous_files.json"), "w"), indent=1)
    PV.log_stage(n, "plan", "P_plan.md", "claude-opus (subagent)")


OTHER_MODULES = {"Core HR": "Absence or GL", "General Ledger": "Core HR or Absence", "Absence Management": "Core HR or GL"}   # 27 Nov


def task_text(spec):
    n = spec["file_no"]
    R = ROOT
    return f"""You are the PLANNER for one training file of a synthetic {_KP.MODULE} corpus. Your full instructions are in
`{R}/_generator/prompts/P_plan.md` - read it first and follow it exactly (rules 4 and 9: every distant fact verifiably linked; reference
fields hold the referenced object's name, with code + definition; every basis item exact text).

Corpus root (ROOT): `{R}`
Read ONLY: ROOT/_generator/prompts/P_plan.md; ROOT/plans/{n}.inputs/file_spec.json, deficits.json, previous_files.json;
ROOT/config/{_KP.cfg('catalog_compact.json')} (query with python; large); ROOT/config/quotas.json; ROOT/config/{_KP.cfg('fields_in_use.json')}
(tier 1 fields: at least 3 mentions corpus-wide - prefer them where realistic); ROOT/_generator/planner.py and forms.py (only to understand
the validator; do not edit code). Read nothing else in the kit's work folder or the kit repository (not other plans). Where P_plan.md says
catalog_slice.json, use {_KP.cfg('catalog_compact.json')}.

Output: ROOT/plans/{n}.plan.json, "file_no": "{n}", "seed": "{_KP.seed(n)}".
This file (file_spec.json): source type {spec['source_type']}; genre "{spec['genre']}"; format {spec['format']}; writer {spec['writer']};
client industry {spec['industry']} in {', '.join(spec['countries'])}; size {SIZE[spec['size']]}; density {spec['density']}.
- Plan the file a real organisation of that kind would produce in that genre: realistic sections, people, background (catalog-absent
  material ~15% of facts, never configuration facts about the client's objects beyond those planned), and the {_KP.MODULE} tasks such a file
  really covers. Avoid tasks and industries previous_files.json already used heavily; lean to the deficits.
- Statement forms toward quota (literal at most 40%; normalised, option synonyms, group with applies_to, exceptions, superseded with the
  earlier value as a negative, negations, code lookups with definitions, implied with basis). Distances: about 40% row; the rest named
  section / other_section / other_source / lookup - every distant fact NAMES its record where it sits or uses a verifiable unnamed form.
- Each section may carry "verbatim_sentences" (exact text the writer copies); every basis item must be exact text the file will contain.
- Personal data (reviewer, 25 Nov): people only where a catalog field needs one (Core HR org setup rarely does); contacts as role
  mailboxes (e.g. payroll.ops@<fictional domain>); where a person is named: no personal phone numbers, home addresses, dates of birth or
  national IDs; any phone number is a switchboard number in a reserved/fictional range. Keep the plan compact: no long people lists, and never enumerate long candidate-name lists in your replies; screen names and codes with planner.validate instead of by hand. Names, codes and industries are screened by the validator against a hashed list; you cannot read it. Never enumerate long name lists [C-029].
- At least 10 negatives across kinds (genre-appropriate), and {OTHER_MODULES[_KP.MODULE]} content as negatives where natural.
{"- The writer is argus-base, a smaller model writing section by section: keep each section's brief clear and self-contained (2k-5k characters each)." if spec['writer']=='argus-base' else ""}
{"- System export: give a top-level 'layout' grid {sid: [header row, rows...]} for each tabular sheet (rendered as is); the analyst's notes sheet is written by the writer." if spec['source_type']=='system_export' else ""}
Validate until 0 errors:
  cd ROOT/_generator && .venv/bin/python -c "import json, planner; e=planner.validate(json.load(open('../plans/{n}.plan.json'))); print(len(e)); print('\\n'.join(e[:80]))"
Reply briefly: client, sections, counts by form / distance / appearance, records per task, negatives by kind, anything bent.
Write no other file in ROOT (a scratch builder outside ROOT is fine). No git, no network."""
