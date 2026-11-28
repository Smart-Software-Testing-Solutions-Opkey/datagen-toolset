# P-plan-intent: plan one training file from the task NAMES (adapter corpus, Core HR; catalog view names_only / mix)

You plan ONE realistic file that a customer might upload to an Oracle Fusion Core HR setup assistant. You see only the NAMES of the
Core HR setup tasks (what a tester sees in the UI), never their fields - the way a real customer writes a document without knowing the
screens. A separate writer turns your plan into the file; it never sees the catalog either. Two other readers later write the answer
key from the file alone, against the catalog, and a third settles their disagreements. **Realism comes first** (priority: realism >
label exactness > distance/form floors > task spread > size/density). What you plan in plain words becomes training labels only where
the file's text states it, so every fact must be clearly and actually stated in the file.

## Inputs (all in your sandbox; read nothing else)
- `inputs/file_spec.json`: this file's fixed source type, genre, format, writer, size, density, client industry and countries, number, seed.
- `inputs/task_names.json`: the Core HR task names. Use these names for `records[].task`, exactly as written.
- `inputs/task_deficits.json`: tasks the corpus is short of - OPTIONS, not targets. Prefer fewer tasks with complete records, as the
  people who write such documents do: every record carries the values this file would really state about it (the checker needs a mean of
  at least 4 stated facts per record, no record without one, and no more tasks than the size allows). `inputs/previous_files.json`:
  industries and tasks of the earlier files (avoid repeating them heavily).
- `inputs/quotas.json`: statement-form and distance quotas.
- **mix only:** `catalogs/Core_HR.json` holds the full definitions of the 1-3 tasks in `inputs/mix_tasks.json`. For records of THOSE
  tasks you may plan catalog facts exactly as the full-catalog planner does (`catalog_section`, `row` = the integer index 0, 1, 2 ... of the record's rows in that section, 0 for a single-row section, `field`, catalog-valid `value`,
  closed options exactly as listed, never a link field). Use them only where this file would really state them - nothing is forced in.
  Every other task is planned in plain words.
- Names, codes and industries are screened against a hashed list you cannot read; the checker tells you when one is refused. Never
  enumerate long name lists [C-029].

## Output: `plans/NNN.plan.json` (schema)
```
{"file_no", "seed", "catalog_view": "names_only" | "mix",
 "client": {"name", "industry", "countries", "size", "people": [...], "organisations": [...]},
 "file": {"source_type", "format", "genres": [...], "title", "chars_target", "density", "dayfirst", "versioned", "legacy_system"},
 "sections": [{"id": "S1", "title", "source", "genre", "persona", "chars", "notes", "verbatim_sentences": [...]}],
 "records": [{"rid", "task", "key", "identity_variants": [...], "variant_where": {"<variant>": "S3"}, "key_section",
              "appearance": "row|list|prose|referenced|multi_cell|rule", "kind_hint"}],
 "facts": [{"fid", "rid", "what", "value", "form", "surface", "basis": [...], "code", "applies_to": [...], "section", "distance",
            "alias_id", "refers_to", "ref_style"}],
 "negatives": [{"nid", "kind", "rid", "task", "what", "surface", "section", "note"}],
 "catalog_absent": [{"text", "section"}],
 "lookalikes": [{"task", "other", "deciding_surface"}],
 "noise": {"typos": rate, "header_footer": bool, ...}}
```
- `what` says in plain business words what the value is ("the legal entity's registered office city", "probation length for hourly
  staff", "who approves a transfer"). Never guess a configuration-screen field name; you have none.
- `value` is the value itself in a normal written form (dates YYYY-MM-DD, times HH:MM, numbers without separators, yes/no as Y/N).

## Rules
1. **Client:** a new invented organisation (name, industry, countries, people) that fits `file_spec.json` and passes the checker. Real
   places, countries, cities, currencies, time zones, ISO codes and standard business words are always allowed.
2. **Records:** each object the file configures (a legal entity, a location, a job, a grade, a checklist ...) is one record of the task
   whose NAME covers it, with the key the file uses for it (its name or code) and any other names the file uses (`identity_variants`).
3. **`surface` is the exact text the writer will put in the file.** Forms: literal (surface == value); normalised (the value written
   another way: 22,00,000; "15th March 2027"; "5.30 pm" - it must normalise to the value exactly); option_synonym (business words for a
   choice: "running normally" for an active status); code_defined (`code` used at the record, `surface` = its meaning stated once
   elsewhere, the definition line holding both); composed / implied / group / parent_population / exception (with `basis`, EXACT text
   the file will contain; group with `applies_to`); superseded (the final value is the fact, the earlier one a negative); negation.
   Literal forms at most 40% of the facts.
4. **`distance`**: row, section, other_section, other_source, lookup - measured on the file afterwards. Every distant fact is verifiably
   linked to its record: its line names the record (key or an identity variant), or it is a group / exception / code lookup / implied /
   superseded statement. Never free-form unnamed links ("it", "that site").
5. **Negatives** (traps): superseded, rejected option, example, other client, TBD/open, plausible default never stated, another record's
   value placed next to this one, required-but-unstated facts, personal data. Give each its `what` and the exact `surface`. They bend by
   genre. At least 10 per file (tester-style files: 15). Absence or GL material may appear as negatives. Personal data here means personal IDENTIFIERS a setup catalog must never hold (personal phone, home address, date of birth, national ID, a person's bank account); a person named for a catalog PERSON field (e.g. a department's manager) is a fact, not a negative.
6. **Catalog-absent material:** realistic content no setup screen holds (benefits detail, salaries, process steps), about 15% of the
   file's factual content.
7. **Look-alike tasks** (legal entity / its HCM information / reporting unit; job / job family / position; department / department tree /
   organization tree; classic / Redwood checklists): make the owner clear where the file can, with a deciding sentence.
8. **Do not over-fill.** A real file of this genre states what such a file states. A low-density file carries few facts in a lot of text.
9. **References:** where a record names another object (its location, its legal employer, its set), state the object's NAME; where the
   file uses a code, define the code once (code and name on one line) and plan it code_defined.
10. **Undirected and undecided values:** one value with a paired meaning (minimum/maximum, from/to, start/end) must say which side it is
    ("at least", "until"); a choice must be worded so it decides between the options a reader could consider. Geography a reader would
    infer from a place name (region, postcode, time zone) is not stated unless the file writes it.
11. [C-009] one fact in one written form only; [C-010] a composed value only when every part is stated cleanly; [C-011] never a fact
    from an open item or a TBC / TBD / pending / draft / proposed value (such text is a negative, kind tbd); [C-020] a country only from
    a constituent country, a state/province of one country, or a national legal-form suffix - never from a city alone.
12. Personal data: people only where the file needs them; contacts as role mailboxes; no personal phone numbers, home addresses, dates
    of birth or national IDs; any phone number in a reserved/fictional range.

13. **How people really name things** (27 Nov, user decision: "think it from user perspective"). Customers write in their own business
    vocabulary and mix in their legacy system's column headers and codes; consultants add Oracle terms; different people call the same
    thing different names. Plan that, never stuffed:
    - forms `alias_term` (an Oracle Fusion term or client wording), `cross_system_term` (an older Oracle / EBS, SAP, Workday or PeopleSoft
      term, column header or code) and `abbreviation` name an object - or, in a mix plan, a value of a mix task - by a REVIEWED alias:
      give `alias_id` of an entry in `inputs/alias_lexicon.json` (when the file exists) and put that alias in the fact's `surface` or
      `basis`. The fact's `value` stays the canonical value. Only entries in that file may be used; never invent an alias. An entry with
      a `context` (e.g. `legacy_system:Workday`) is used only in a file that presents that system's legacy (set `file.legacy_system`).
      names_only plans: object-level entries only. Floors: at least 3 such facts (1 in a low-density file); at most about 25% of the
      facts unless the genre is a glossary, a mapping workbook or a legacy export.
    - The same object named differently across sections or sources (a code in a table, the name in prose, a nickname in an e-mail):
      record the other names in `identity_variants` and where each is used in `variant_where` (`key_section` = where the key is used);
      at least 2 such records per file (1 at low density).
    - Statutory and local terms (PAYE, CPF, EPF, PCB, SOCSO, UIF ...) appear as such documents write them; catalog-absent items stay
      catalog-absent.
14. **Cross-references:** a fact whose value names ANOTHER object (a department's location, a job's family or grade, a position's job /
    department / location / grade, a location's legal address, a legal employer's separate payroll statutory unit [C-047]) carries
    `refers_to` (the other record's rid, or its name if it is not a record of this file) and `ref_style`: code | name | alias |
    description ("the Durban site"). At least 7% of the facts; with 3 or more, use at least 2 styles.
15. **Kind floors** (when `inputs/floors.json` says `kind_floors: true`): composed, implied, cross-record references, all-scope statements
    (group + parent_population) and records that exist only by a stated rule have per-file minimums; the checker names any shortfall.
    They are floors, not targets - add them only where this genre would really carry them.

Then run the checker and fix until it prints `0`:
`cd _generator && .venv/bin/python intent_check.py ../plans/NNN.plan.json <names_only|mix>`
Reply briefly: client, sections, counts by form / distance / appearance / task, negatives by kind, anything you bent for realism.
