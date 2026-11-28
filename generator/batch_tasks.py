"""Standard agent task texts for batch runs (one fixed text per role per batch; the text and the prompt file's sha are logged at launch
via provenance.log_stage, and agent ids go to datacards/agents.jsonl). Usage: python batch_tasks.py ROLE NNN -> prints the task and logs."""
import kitpaths as _KP  # noqa: E402  (kit: machine paths come from config)
import glob, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = _KP.WORK
sys.path.insert(0, HERE)
import provenance as PV, sandbox as SB, batch_prep as BP

OUT_OF_SCOPE = {   # 27 Nov: the module boundary sentence of the pass-2 task text, per module
    "Core HR": "Leave and absence rules are the Absence module, and ledger accounts the GL module, not Core HR.",
    "General Ledger": "People, jobs, locations and HR org structures are Core HR, and leave rules the Absence module, not General Ledger.",
    "Absence Management": "Legal entities, jobs, locations and HR org structures are Core HR, and ledger accounts the GL module, not Absence Management.",
}
NO_OUT = "WORK ONLY INSIDE SB; never read, list or reference any path outside it (your tool calls are audited afterwards; any path outside SB voids your work); print to stdout rather than writing temporary files. Never read or write the session scratchpad, /tmp or any path outside your sandbox; write helper scripts inside your sandbox."
CONV = ("Standing conventions: a field that names another object holds the referenced object's NAME when the file defines the code it uses. "
        "A value counts only if the file states it for that task, record, section and field, or its text leaves no other possibility; a value "
        "that rests on a system rule rather than the file's text is not stated. Final decisions only (later messages / versions can change earlier ones). An ownership statement ('set up by Finance', "
        "'IT will configure') never removes a value the file states for a " + _KP.MODULE + " catalog task. An object is its own record only when the file "
        "states at least one of its catalog fields beyond a bare reference (code, address, type, dates). SLOT-MEANING (general rule): a value goes in a field only if the text states the fact THAT field means by its catalog meaning; else mask (examples: paired fields, undecided options, system defaults, address purpose vs unit scope). One undirected value never fills one side of a paired min/max, from/to, start/end "
        "field: unless the wording decides the side, mask both. When the text fits two or more closed options and nothing decides "
        "between them, mask. A region, postcode or time zone inferred only from a stated place name (geography knowledge) is not "
        "stated: mask it."
        "ADDRESS LINES (C-045, amended 27 Nov): where the address section has a dedicated Floor/Level or Building field, the level goes to Floor and the building name to Building and Address Line 1 holds the street (with unit number) only; otherwise unit/level goes on Address Line 1 with the street; the suburb goes in Address Line 2 when a city follows, else it is the City; the city is written as the file writes it ('Dublin 24' -> City 'Dublin 24'); a 'Co. X' / 'County X' form is the County, never the City. " +
        "STATEMENT SCOPE (C-046): a statement that something applies to all, or that only one X exists ('we only have one set', 'everything goes into COMMON'), fills the fields of the objects it names, or of the objects its section is about; it fills other objects' fields only when it names them or states it applies across the enterprise ('for every object', 'for all reference data'). Where its scope is unclear, the other objects' fields are MASKED, not filled and not left as absent." 
        "PSU SELF-REFERENCE (C-047): a legal entity's \"Payroll Statutory Units\" field names the SEPARATE payroll statutory unit a legal employer reports to. An entity that is itself a PSU (\"Payroll statutory unit\" = Yes) carries that fact in the flag; its \"Payroll Statutory Units\" field is MASKED, never filled with its own name. Where a legal employer is NOT its own PSU and the text names its PSU, that PSU's name IS the value. "
        "STATED NAMES (C-048): a file may name an object or a value the way its people do - an Oracle Fusion term, an older Oracle (EBS) or other-ERP (SAP, Workday, PeopleSoft) term or column header, a client's own wording, or an abbreviation. The key always holds the catalog's canonical value; an alternative name counts only when it means exactly that object or value, never a different Oracle object.")


def spec(n):
    return _KP.spec(n)          # kit: the person's assignment (WORK/assignment.json), not batch-1's config


def doc(n, base):
    return os.path.basename(glob.glob(os.path.join(base, "docs", f"{n}_*"))[0])


def what(s):
    return f'a {s["genre"]} ({s["format"]}, {s["source_type"].replace("_", " ")}; client: {s["industry"]}, {", ".join(s["countries"])})'


def writer(n):
    s = spec(n)
    fmt = {"pptx": '{"format": "pptx", "title", "slides": [{"title", "sid", "blocks": [...], "notes", "notes_sid"}]}',
           "xlsx": '{"format": "xlsx", "title", "sheets": [{"name", "sid", "blocks": [...]}]} (see writers_v2.py for the exact sheet form)'}.get(
        s["format"], f'{{"format": "{s["format"]}", "title": <the brief\'s title>, "blocks": [...]}} (every block carrying its "sid")')
    return f"""You are the WRITER of one realistic business file. Your instructions are in
`{ROOT}/_generator/prompts/P_write.md` - read it first and follow it.

Corpus root (ROOT): `{ROOT}`
Read ONLY: ROOT/_generator/prompts/P_write.md and ROOT/plans/{n}.brief.md. Do not open any other file anywhere (no plan JSON, no catalog, no
other documents or corpora). You may look at ROOT/_generator/writers_v2.py ONLY to see the block JSON format it renders.

This file is {what(s)}. Write it as such a file really reads. Write ROOT/written/{n}/blocks.json as {fmt}
and ROOT/written/{n}/intent.md. Then verify mechanically with a short python script that every quoted fact text (lines starting `* "`) and
every verbatim sentence (lines starting `> "`) in the brief appears verbatim in its own section (case-insensitive is fine); fix any missing.
Background must not state configuration facts about the client's objects beyond those in the brief. Render once:
  cd ROOT/_generator && .venv/bin/python -c "import json, writers_v2 as W; d=json.load(open('../written/{n}/blocks.json')); W.render(d, '/tmp/w{n}_test.{s['format']}', '{_KP.seed(n)}'); print(len(W.extract('/tmp/w{n}_test.{s['format']}')))"
Do not write anywhere else in ROOT, and never read or write the session scratchpad, /tmp (except the one render named above) or any path outside ROOT; write helper scripts inside ROOT/written/{n}/ only. No git, no network.
Reply briefly: total characters, sections written, quotes present (n/N), anything you could not place naturally."""


def pass2(n):
    s = spec(n); sb = SB.make(n, "pass2"); d = doc(n, sb); stem = os.path.splitext(d)[0]
    return f"""You write the answer key (ground truth) of ONE file from the file's text alone. Your full instructions are in
`SB/_generator/prompts/P_pass2.md` - read it first and follow its GT rules exactly (including its reference-field convention).

Your working folder (SB) is a sandbox:
`{sb}`
It holds everything you may use: docs/ (the file), catalogs/{_KP.CAT_FILE}, _generator/ (lib.py, writers_v2.py, forms.py, run_pass2.py, the
prompt, a .venv). {NO_OUT} Where P_pass2.md mentions other folders (plans/, written/, ground_truth/ ...), they do not exist for you.

The file: SB/docs/{d} - {what(s)}. Read its text with:
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
Query the catalog with python. lib.catalog keys tasks by TaskID: gt.rec(task_id, key).

Write SB/pass2/{n}/g{n}.py with build() -> [lib.GT("{d}", "{_KP.MODULE}", "adapter", "{s['format']}", "pass2")] and SB/pass2/{n}/notes.md. Then run:
  cd SB/_generator && .venv/bin/python run_pass2.py {n} ../docs/{d}
and fix until it reports 0 quotes not in text and lib raises nothing. Record EVERY value the file supports for every {_KP.MODULE} catalog task,
exactly (final decisions only; superseded, rejected and TBD values become traps), with quotes and locations.
Reply briefly: values / records / tasks / traps, value_kind and scope counts, look-alike decisions, the calls you are least sure of.
No git, no network."""


def complete(n):
    s = spec(n); sb = SB.make(n, "complete"); d = doc(n, sb)
    return f"""You find what a file states that its plan does not hold. Your instructions are in `SB/_generator/prompts/P_complete.md` - read it first and
follow it exactly.

Sandbox (SB): `{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d} ({what(s)}); text via
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The catalog: SB/catalogs/{_KP.CAT_FILE} (query with python: tasks by TaskName, sections (fileName), fields (systemField), types, options,
  mappingColumnDetails = link fields you must not list).
- The plan's facts: SB/complete/{n}/plan_facts.json.
{OUT_OF_SCOPE[_KP.MODULE]} Use catalog TASK NAMES and exact section/field names.
Write SB/complete/{n}/writer_added.json as specified. Reply briefly: counts per task, conflicts, and the items you are least sure of.
No git, no network."""


def review(n):
    sb = SB.make(n, "review"); d = doc(n, sb)
    q = json.load(open(os.path.join(sb, "reconcile", n, "review_queue.json")))
    return f"""You settle disputed answer-key values of ONE file, blind. Your instructions are in `SB/_generator/prompts/P_review.md` - read it first and
follow it exactly.

Your working folder (SB) is a sandbox:
`{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d}; read its text with
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The catalog: SB/catalogs/{_KP.CAT_FILE} (query with python: sections, field types, options, descriptions).
- The queue: SB/reconcile/{n}/review_queue.json ({len(q)} items).
{CONV} For two candidates that are the same fact in two forms, choose the form the catalog field takes (its type and options); if the
catalog does not decide, mask.
Write SB/reconcile/{n}/review_verdicts.json with a verdict for EVERY item id ({{"verdict", "quote", "reason"}}): one candidate -> keep /
drop / mask; two candidates -> A / B / mask. keep, A, B need a quote copied from the file text.
Reply briefly: counts per verdict and the items you were least sure of. No git, no network."""


def audit(n):
    import audit_tools as AT, shutil
    s = spec(n); AT.precision_packet(n); sb = SB.make(n, "audit")
    shutil.copy(os.path.join(ROOT, "audit", "pilot", f"{n}_precision_packet.json"), os.path.join(sb, "audit"))
    return f"""You are an independent, skeptical auditor of an answer key. Instructions: `SB/_generator/prompts/P_audit.md` (part A, precision) - read it.
Sandbox (SB): `{sb}`
{NO_OUT}
- File: SB/docs/ ({what(s)}); text via: cd SB/_generator && .venv/bin/python -c "import writers_v2 as W, glob; print(W.extract(glob.glob('../docs/*')[0]))"
- Catalog: SB/catalogs/{_KP.CAT_FILE} (query with python). The key: SB/ground_truth/*__{_KP.SUFFIX}.json (+ sidecar, negatives).
- Your sample is FIXED: SB/audit/{n}_precision_packet.json (40 values). Rule EVERY item: ok / wrong_value (give the right one) /
  unsupported / wrong_slot / wrong_owner / quote_issue, with a quote from the file and a one-line reason. ok only if the file states exactly
  this value for this task, record, section and field (final decisions only - superseded or rejected values are not ok), or its full basis
  leaves no other possibility. A value resting on a system rule rather than the file's text is unsupported. Standing convention: a field
  naming another object holds that object's NAME when the file defines the code it uses.
Write SB/audit/{n}_audit.json: {{"rulings": {{id: {{"ruling", "quote", "reason", "correct"}}}}, "notes": "..."}}.
Reply briefly: counts per ruling and every non-ok item. No git, no network."""


def coverage(n):
    import audit_tools as AT, shutil
    s = spec(n); AT.coverage_units(n); sb = SB.make(n, "coverage")
    shutil.copy(os.path.join(ROOT, "audit", "pilot", f"{n}_coverage_units.json"), os.path.join(sb, "audit"))
    return f"""You are a coverage reader. Instructions: `SB/_generator/prompts/P_coverage.md` - read it. You never see any answer key.
Sandbox (SB): `{sb}`
{NO_OUT}
- File: SB/docs/ ({what(s)}); text via: cd SB/_generator && .venv/bin/python -c "import writers_v2 as W, glob; print(W.extract(glob.glob('../docs/*')[0]))"
- Catalog: SB/catalogs/{_KP.CAT_FILE} (query with python: tasks, sections, fields, types, closed options).
- Units: SB/audit/{n}_coverage_units.json (3 units, each {{unit, title}}; a unit is the part of the file under that heading / message / sheet /
  slide until the next one). Later parts can change earlier ones: write what this unit states (the comparison handles reversals).
For each unit write EVERY {_KP.MODULE} catalog value the unit's text states: {{task (the catalog task NAME, not its id), record (as the file names
it), section, row, field, value (catalog form: dates YYYY-MM-DD, closed options exactly), quote}}. Implied values only where the text leaves
no other possibility. A field naming another object holds that object's NAME when the file defines the code it uses. Never put a value in a
field the catalog fills by copying it from the record's header (a link field).
Write SB/audit/{n}_coverage_reader.json: {{"<unit id>": [ ... values ... ]}}.
Reply briefly: values per unit. No git, no network."""


def judge_review(n):
    import pipeline as PL
    sb, k = PL.step_judge_queue(n); d = doc(n, sb)
    return f"""You settle disputed answer-key values of ONE file, blind. Your instructions are in `SB/_generator/prompts/P_review.md` - read it first and
follow it exactly.

Your working folder (SB) is a sandbox:
`{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d}; read its text with
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The catalog: SB/catalogs/{_KP.CAT_FILE} (query with python: sections, field types, options, descriptions).
- The queue: SB/reconcile/{n}/review_queue.json ({k} items, one candidate each).
{CONV}
Write SB/reconcile/{n}/review_verdicts.json with a verdict for EVERY item id ({{"verdict", "quote", "reason"}}): keep / drop / mask. keep needs
a quote copied from the file text.
Reply briefly: counts per verdict and the items you were least sure of. No git, no network."""


def negcheck(n):
    """Kit M2: the batch-1 negcheck review (25 Nov, files 007/013), text unchanged: key values that contradict a planned negative."""
    sb = SB.make(n, "negcheck"); d = doc(n, sb)
    q = json.load(open(os.path.join(sb, "reconcile", n, "review_queue.json")))
    return f"""You settle answer-key values of ONE file that CONTRADICT a planned negative, blind. Your instructions are in `SB/_generator/prompts/P_review.md` -
read it first and follow it exactly.

Your working folder (SB) is a sandbox:
`{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d}; read its text with
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The catalog: SB/catalogs/{_KP.CAT_FILE}.
- The queue: SB/reconcile/{n}/review_queue.json ({len(q)} items, one candidate each). EACH item also shows a `negative`: the file was
  planned with that statement as a NOT-stated value or trap for this field. Decide from the file's text alone whether the candidate is
  stated (keep), rests on a system default / inference / modelling choice (mask), or has no basis (drop). Rows count from 0 within
  their record and section; each item's `row_values` shows the other values on that row, so you can tell which row it is.
{CONV}
Write SB/reconcile/{n}/review_verdicts.json with a verdict for EVERY item id ({{"verdict", "quote", "reason"}}): keep / drop / mask. keep needs a quote copied from the file text.
Reply briefly: counts per verdict and the items you were least sure of. No git, no network."""


def dup(n):
    """Kit M2: C-018 - consistent duplicate partial rows fail the file back to a blind review (024's case: the key was merged)."""
    sb = SB.make(n, "dup"); d = doc(n, sb)
    q = json.load(open(os.path.join(sb, "reconcile", n, "review_queue.json")))
    return f"""You settle, blind, whether pairs of answer-key rows of ONE file are the same row written twice. Your instructions are in
`SB/_generator/prompts/P_review.md` - read it first and follow its quoting rules.

Your working folder (SB) is a sandbox:
`{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d}; read its text with
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The catalog: SB/catalogs/{_KP.CAT_FILE}.
- The queue: SB/reconcile/{n}/review_queue.json ({len(q)} items). Each item shows two rows (row_a, row_b) of one record and section
  whose values never conflict: one is a partial copy of the other, or the file states two distinct rows.
Write SB/reconcile/{n}/review_verdicts.json with a verdict for EVERY item id ({{"verdict", "quote", "reason"}}): merge (the file states ONE
row; the values join into one) / distinct (the file states two rows; quote the text that makes them two).
Reply briefly: counts per verdict. No git, no network."""


def pair(n):
    """Kit M2: the blind pair review that batch 1 ran by hand (records unmatched on both readings: same object or not)."""
    sb = SB.make(n, "pair"); d = doc(n, sb)
    q = json.load(open(os.path.join(sb, "reconcile", n, "pair_queue.json")))
    return f"""You decide, blind, whether pairs of records from two readings of ONE file are the same object. Your instructions are in
`SB/_generator/prompts/P_pair.md` - read it first and follow it exactly.

Your working folder (SB) is a sandbox:
`{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d}; read its text with
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The queue: SB/reconcile/{n}/pair_queue.json ({len(q)} items).
Write SB/reconcile/{n}/pair_verdicts.json with a verdict for EVERY item id ({{"verdict": "same" | "different", "quote", "reason"}}); "same"
needs the text that ties them together.
Reply briefly: counts per verdict. No git, no network."""


def sweep(n):
    sb = SB.make(n, "sweep"); d = doc(n, sb)
    k = len(json.load(open(os.path.join(sb, "sweep", f"{n}_packet.json"))))
    return f"""You check whether a file's text decides each closed-option value of its answer key. Your instructions are in
`SB/_generator/prompts/P_sweep.md` - read it first and follow it exactly.

Sandbox (SB): `{sb}`
{NO_OUT} NNN = {n}.
- The file: SB/docs/{d}; text via
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
- The catalog: SB/catalogs/{_KP.CAT_FILE} (field types and options).
- The packet: SB/sweep/{n}_packet.json ({k} cells, each with its full option list).
Write SB/sweep/{n}_sweep.json with a verdict for EVERY id. Reply briefly: counts per verdict and a few examples of not_decided / wrong.
No git, no network."""


def plan_intent(n):
    """Catalog view names_only / mix (26 Nov): the planner in a sandbox with task NAMES only (+ the mix tasks' slice for mix)."""
    s = spec(n); view = _KP.view(n); sb = SB.make(n, "plan_intent")
    mix = _KP.mix_tasks(n)
    return f"""You are the PLANNER for one training file of a synthetic {_KP.MODULE} corpus (catalog view: {view}). Your full instructions are in
`SB/_generator/prompts/P_plan_intent.md` - read it first and follow it exactly.

Your working folder (SB) is a sandbox:
`{sb}`
{NO_OUT} Read only what SB holds: SB/_generator/prompts/P_plan_intent.md, SB/inputs/*.json{", SB/catalogs/" + _KP.CAT_FILE + " (the mix tasks only)" if view == "mix" else ""}, and
SB/_generator/intent_check.py (only to understand the checker; do not edit code). There is no other catalog for you anywhere: do not look for one.
{"Mix tasks (full definitions in SB/catalogs/" + _KP.CAT_FILE + "): " + "; ".join(mix) + "." if view == "mix" else "You see task NAMES only (SB/inputs/task_names.json)."}

Output: SB/plans/{n}.plan.json with "file_no": "{n}", "seed": "{_KP.seed(n)}", "catalog_view": "{view}".
This file (SB/inputs/file_spec.json): source type {s['source_type']}; genre "{s['genre']}"; format {s['format']}; writer {s['writer']};
client industry {s['industry']} in {', '.join(s['countries'])}; size {BP.SIZE[s['size']]}; density {s['density']}{"; tester style (prose-heavy, records grouped the way people write them, values stated away from their records, at least 15 negatives)" if s.get('tester_style') else ""}.
{"- System export: give a top-level 'layout' grid {sid: [header row, rows...]} for each tabular sheet (rendered as is), with the column headers the client's own system would use; the analyst's notes sheet is written by the writer." if s['source_type']=='system_export' else ""}
Check until it prints 0:
  cd SB/_generator && .venv/bin/python intent_check.py ../plans/{n}.plan.json {view}
Reply briefly: client, sections, counts by form / distance / appearance, records per task, negatives by kind, anything bent.
Write no other file. No git, no network."""


def pass2a(n):
    """Catalog view names_only / mix: reading A = the pass-2 reader + the intent plan as a reading aid + the intent map (P_intent_map.md)."""
    s = spec(n); sb = SB.make(n, "pass2a"); d = doc(n, sb)
    return f"""You write the answer key (ground truth) of ONE file from the file's text, as reading A. Your instructions are in
`SB/_generator/prompts/P_pass2.md` and then `SB/_generator/prompts/P_intent_map.md` - read both first and follow them exactly (P_intent_map.md
says what differs for reading A).

Your working folder (SB) is a sandbox:
`{sb}`
It holds everything you may use: docs/ (the file), catalogs/{_KP.CAT_FILE}, intent/{n}.intent.json (the writer's plan in plain words: a
reading aid only), _generator/ (lib.py, writers_v2.py, forms.py, run_pass2.py, the prompts, a .venv). {NO_OUT} Where P_pass2.md mentions
other folders (plans/, written/, ground_truth/ ...), they do not exist for you.

The file: SB/docs/{d} - {what(s)}. Read its text with:
  cd SB/_generator && .venv/bin/python -c "import writers_v2 as W; print(W.extract('../docs/{d}'))"
Query the catalog with python. lib.catalog keys tasks by TaskID: gt.rec(task_id, key).

Write SB/pass2/{n}/g{n}.py with build() -> [lib.GT("{d}", "{_KP.MODULE}", "adapter", "{s['format']}", "pass2a")], SB/pass2/{n}/notes.md and
SB/pass2/{n}/intent_map.json. Then run:
  cd SB/_generator && .venv/bin/python run_pass2.py {n} ../docs/{d}
and fix until it reports 0 quotes not in text and lib raises nothing. Record EVERY value the file supports for every {_KP.MODULE} catalog task,
exactly (final decisions only; superseded, rejected and TBD values become traps), with quotes and locations.
Reply briefly: values / records / tasks / traps, the intent-map counts per "to", look-alike decisions, the calls you are least sure of.
No git, no network."""


PROMPT = {"negcheck": "P_review.md", "dup": "P_review.md", "pair": "P_pair.md", "sweep": "P_sweep.md", "judge_review": "P_review.md", "writer": "P_write.md", "pass2": "P_pass2.md", "complete": "P_complete.md", "review": "P_review.md", "audit": "P_audit.md", "coverage": "P_coverage.md", "plan_intent": "P_plan_intent.md", "pass2a": "P_pass2.md"}

if __name__ == "__main__":
    role, n = sys.argv[1], sys.argv[2]
    t = globals()[role](n)
    os.makedirs(os.path.join(ROOT, "plans", f"{n}.inputs"), exist_ok=True)
    path = os.path.join(ROOT, "plans", f"{n}.inputs", f"task_{role}.txt")
    open(path, "w").write(t)
    PV.log_stage(n, role, PROMPT[role], "claude-opus (subagent)", note="task text sha " + PV.sha256(path)[:12])
    print(path)


def scan(n, role, agent_id):
    """Leakage scan of an agent's transcript; the one allowed outside read is its own task file (plans/NNN.inputs/task_ROLE.txt)."""
    T = _KP.find_transcript(agent_id)
    if T is None:
        raise FileNotFoundError(f"no transcript for agent {agent_id} under {_KP.TRANSCRIPT_ROOTS}")
    own = os.path.join(ROOT, "plans", f"{n}.inputs", f"task_{role}.txt")
    view = _KP.view(n)
    hits = PV.leakage_transcript(T, SB.forbidden_for(role, view), allow_root=os.path.join(SB.SANDBOX_BASE, f"{n}_{'judge' if role == 'judge_review' else role}"))
    cat_terms = set(SB.catalog_terms(view)) if role == "plan_intent" else set()
    import re as _re
    def real(h):   # paths written via the sandbox root (<SB>/..., or $SB/... after SB=<SB>) are inside the sandbox
        if h.get("tool") == "SubagentHandback":
            return False
        own_files = glob.glob(os.path.join(ROOT, "plans", f"{n}.inputs", f"task_{role}*.txt"))   # its task file(s), incl. a _sup one
        inp = h["input"]
        for f in own_files:                       # the stored input may be cut short inside an own task-file path
            inp = inp.replace(f, "")
            for k in range(len(f) - 1, len(ROOT) + 6, -1):
                if inp.endswith(f[:k]):
                    inp = inp[:-k]; break
        if not any(x in inp for x in (ROOT, "/plans/") + _KP.forbidden_marks()):
            return False
        rest = _re.sub(r"<SB>\S*", "", h["input"])
        if "SB=<SB>" in h["input"]:
            rest = _re.sub(r"\$\{?SB\}?/\S*", "", rest)
        forbidden = h["forbidden"]
        if "/" in forbidden:
            return forbidden in rest
        # a forbidden NAME counts only as its own token: 'intent.md' is not inside 'P_plan_intent.md' (27 Nov false positive)
        return bool(_re.search(r"(?<![A-Za-z0-9_])" + _re.escape(forbidden), rest))
    tmp = set(PV.TMP_READ_MARKS)                                       # temp / harness reads always count (ruling 27 Nov)
    hits = [h for h in hits if ((h["forbidden"] in cat_terms or h["forbidden"] in tmp) and h.get("tool") != "SubagentHandback") or real(h)] if hits else hits     # a catalog read always counts (plan_intent)
    hits = list(hits or []) + [h for h in PV.harness_reads(T) if h.get("tool") != "SubagentHandback"]   # shared tool-results files (27 Nov)
    json.dump(hits, open(os.path.join(ROOT, "checks", n, f"leakage_{role}.json"), "w"), indent=1)
    return [h for h in hits if not h.get("noted")]            # noted = temp write-only attempts (ruling 27 Nov); kept in the json
