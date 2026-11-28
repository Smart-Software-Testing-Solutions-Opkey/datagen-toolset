# P-plan: plan one training file (adapter corpus, General Ledger)

You plan ONE realistic file that a customer might upload to an Oracle Fusion General Ledger setup assistant. A separate writer will turn your plan
into the file; it never sees the catalog. Another agent will later write the answer key from the file alone, and the two are compared.
**What you plan becomes training labels, so every fact must be exactly right, catalog-valid, and actually stated in the file.**

## Inputs (given in the task message)
- `deficits.json`: what the corpus is short of (positive numbers = under quota): source type, format, size, density, statement forms,
  linking distances, record appearance, tasks below 4 files, fields in use with fewer than 3 mentions. Lean the file towards the largest
  deficits, but **realism comes first** (priority: realism > label exactness > distance/form quotas > schema coverage > size/density).
- `file_spec.json`: this file's fixed source type, format and writer, and its file number and seed.
- `catalog_slice.json`: the catalog definitions of the tasks you may use (sections, fields, types, closed option lists, required flags,
  link fields marked). Use **only** these names, and only these options for closed dropdowns.
- Names, codes and industries are screened by the validator against a hashed list; you cannot read it. Never enumerate long name lists [C-029]. (They belong to evaluation documents; the validator tells you when a name, code or industry is refused.)
- `config/quotas.json`, `config/fields_in_use.json`.
- Do NOT read anything else in the kit's work folder or the kit repository (no other files, documents, keys, runs, prompts or scores).

## Output: `plans/NNN.plan.json` (schema)
```
{"file_no", "seed", "client": {"name", "industry", "countries", "size", "people": [...], "organisations": [...]},
 "file": {"source_type", "format", "genres": [...], "title", "chars_target", "density", "dayfirst", "versioned"},
 "sections": [{"id": "S1", "title", "source", "genre", "persona", "chars", "notes"}],
 "records": [{"rid", "task", "key", "identity_variants": [...], "appearance": "row|list|prose|referenced|multi_cell|rule", "kind_hint"}],
 "facts": [{"fid", "rid", "catalog_section", "row", "field", "value", "form", "surface", "basis": [...], "code", "applies_to": [...],
            "section", "distance"}],
 "negatives": [{"nid", "kind", "rid", "task", "field", "surface", "section", "note"}],
 "catalog_absent": [{"text", "section"}],
 "lookalikes": [{"task", "other", "deciding_surface"}],
 "noise": {"typos": rate, "header_footer": bool, ...}}
```

## Rules
1. **Client:** a new invented organisation (name, industry, countries, people) that the validator accepts. Names, codes and industries are screened by the validator against a hashed list; you cannot read it. Never enumerate long name lists [C-029].
   The screen applies ONLY to names you invent (the client, its companies and brands, people, coined site or project names, coined
   codes). Real places, countries, cities, currencies, time zones, ISO codes and standard business words are allowed (the hashed list
   was extracted mechanically from evaluation texts and contains such words; the validator ignores real places). Make the client coherent: its legal entities, sites, jobs and policies fit its industry and countries.
2. **Facts are catalog-valid:** `value` is what the field holds (dates YYYY-MM-DD, times HH:MM, integers, closed options exactly as listed).
   Single-row sections have row 0 only. Never plan a link field (marked `link: true`: it is copied from the record's header automatically).
3. **`surface` is the exact text the writer will put in the file.** forms:
   - literal: surface == value;  normalised: surface is the value in another written form (22,00,000; 1.080.000; "15th March 2027";
     "5.30 pm") and must normalise to it exactly;  option_synonym: the business words for a closed option ("running normally" -> Active);
   - code_defined: `code` is used at the record, `surface` is the code's meaning, stated once elsewhere (`basis` = the defining text);
   - composed: every part in `basis`;  implied: `basis` leaves no other possibility (a constituent country -> its sovereign state, see [C-020]);
   - group: one statement covering `applies_to` (every record listed);  parent_population: a company/country fact the field takes per
     record, only where the field is the record's own;  exception: "all X except Y" (basis = both parts);
   - EVERY basis item is EXACT TEXT the file will contain (the writer copies it verbatim), never a description such as "register row X"
     or "(change log)". For code_defined you need no basis text: the check looks for the code and its meaning on one line.
   - superseded: the final value is the fact; the earlier value is a negative (kind superseded);  negation: "no end date" etc.
   Literal forms must stay at most 40% of the file's facts.
4. **`distance`** = where the value sits relative to the line that names its record: row, section, other_section, other_source (another
   e-mail / bundle source / sheet), lookup (via a code). It is measured on the file afterwards, so plan it honestly.
   **Every distant fact must be VERIFIABLY linked to its record** (reviewer ruling, 24 Nov): either its line names the record (name,
   code or a listed identity variant), or it is one of the verifiable unnamed forms - a group / "all" statement with applies_to, a code
   lookup, an implied value with its basis, an exception, a superseded decision. Keep those forms at their quotas: they are how the
   hardest real case (the value's line does not name the record) is trained. Never plan free-form unnamed links ("it", "that site",
   "the new mill") - they cannot be verified and their rows are excluded.
5. **Negatives** (traps): superseded, rejected option, example, other client, TBD/open, plausible default never stated (N6), another
   record's value placed next to this one (N7), required-but-unstated fields (N5: just don't state them), personal data (N4; identifiers only: personal phone, home address, date of birth, national ID, a person's bank account - a person named for a catalog PERSON field is a fact). They bend
   by genre: decisions and rejections in prose/threads/logs; TBD cells and other records' values in exports. Core HR or Absence material may
   appear as negatives.
6. **Catalog-absent material**: realistic facts the catalog has no field for (benefits detail, salaries, process steps) - about 15% of
   the file's factual content.
7. **Look-alike tasks** (legal entity / LE HCM information / LRU; job / job family / position; department / department tree /
   organization tree; classic / Redwood checklists): the file must make the owner clear where it can (a deciding sentence).
8. **Do not over-fill.** A real file of this genre states what such a file states. Low-density files (handbooks) carry few facts in a lot
   of text.

9. **Reference fields** (dynamic dropdowns naming another object: a location, legal employer, set, business unit ...): the value is the
   referenced object's NAME (reviewer ruling 24 Nov). Where the file uses a code at the record, plan it as code_defined with "code" = the
   code and "surface"/"value" = the object's name, and make sure the code's definition (code and name on one line) is in the file.
Then run: `.venv/bin/python -c "import json, planner; print(planner.validate(json.load(open('plans/NNN.plan.json'))))"` and fix until it
prints `[]`. Report: the client, sections, counts by form / distance / appearance / task, negatives by kind, and anything you bent for
realism.

## Paired fields with one undirected value (reviewer ruling, 25 Nov)
When the text states ONE value and the catalog has a PAIRED field (minimum/maximum, earliest/latest, from/to, lower/upper, start/end
limit), put it on one side only if the wording decides it ("minimum", "at least", "no earlier than", "compulsory at", "up to", "from",
"until"...). Otherwise the value fills NEITHER side (mask both). A negative may never claim "the other side is never stated" when the text
gives an undirected value.

## Closed options the text does not decide (reviewer ruling, 25 Nov)
When the text fits two or more of a field's closed options and nothing in it decides between them (e.g. a seniority Attribute of
Enterprise vs Legal Employer for a single-employer group), the value is MASKED - not chosen by modelling preference. A planner plans a
closed-option value only with wording that decides it.

## Geography is not stated (reviewer ruling, 25 Nov)
A province/state/county, postcode or time zone that follows only from a stated place name through geography knowledge is NOT stated by the file: do not record it (pass 2, plan) / mask it (review).

## Slot-meaning rule (user via reviewer, 25 Nov) - the general rule
A value goes in a field only if the text states the fact THAT FIELD means, by its catalog meaning (the field's name in its task and section, and its option list). If the text states a different fact that only happens to match an option or a word, mask the cell (do not drop it). New cases are judged by this rule; there are no per-case rules beyond its examples:
1. Paired fields: one undirected value does not say which side (minimum/maximum, from/to, start/end) it belongs to.
2. Undecided options: closed options the text does not decide between.
3. System defaults: a value the system would apply is not a value the text states.
4. Address purpose: a unit's scope or use ("Payroll reporting (PAYE, UIF, SDL)" in a registration's Scope column) is not the purpose of the unit's ADDRESS; only text saying what the address is used for decides an address-purpose field.

## Kit rule additions (CONVENTIONS.md; reviewer rulings 25 Nov 2026)
- [C-009] Never plan one fact in two written forms for a free-text field ("733 412" and "733412"): write it in one form only.
- [C-010] Plan a composed value only when every part is stated cleanly in the text.
- [C-011] Never plan a fact from an open item or a TBC / TBD / pending / to-be-confirmed / draft / proposed value; such text may only be a negative (kind tbd). A superseded value stays a negative (kind superseded).
- [C-012] Never plan a single-option dropdown or a tree node type as a fact unless the text states it.
- [C-020] Country: plan it as a fact only from a constituent country (England, Scotland, Wales, Northern Ireland -> United Kingdom), a state or province of one country (NSW, VIC, Ontario) or a national legal-form suffix ("India Pvt Ltd"); never from a city alone or from indirect clues such as a bank's nationality plus a city.

---

## MODULE: General Ledger (this prompt was generated from the Core HR prompt; the module rules below override any Core HR example above)

# CONVENTIONS: General Ledger, v1 (reviewer sign-off with amendments, 27 Nov 2026)

These rules come on top of the module-independent rules in CONVENTIONS.md. Everything follows the catalog's structure: its tasks, sections (fileName), isMultiLine, fields and mappingColumnDetails links. Where the catalog leaves a choice open, the choice is not imposed ([[catalog-structure-only]]).

Catalog: `General_Ledger.json`, 2026-11-20 snapshot (56 tasks, 1,172 fields).

## Rules already ruled (cited, not new)

- **C-GL-01 Segment-value attributes count once (C-VSV/AH, final 24 Nov).**
  - A segment value's Enabled, Start/End Date, Summary, Posting, Budgeting, Account Type, Third Party, Reconcile, Financial Category and matched Description are ONE fact. It is keyed by (Value Set Code, Value), and is accepted under either Manage Chart of Accounts Value Set Values (Line) or Manage Account Hierarchies (Header).
  - In a generated key, the fact is written ONCE: under Value Set Values when the document lists values; under Account Hierarchies only when the document presents them as a hierarchy.
  - The row builder emits it once (rows.py rule). In the ROWS of the NON-owning task (e.g. an Account Hierarchies prompt when the document lists values), those attribute fields are MASKED, not trained as absent. Scoring accepts either placement, and the model must not be taught omission for a placement that counts as right (reviewer amendment 1).
  - Scoring keeps the equivalence map in `_scoring/equivalences.json`.
- **C-GL-02 Twin tasks.** The 8 GL twin pairs in `gl_prefill/data/twins/general_ledger.json` decide which task owns a fact when two tasks hold the same field. Examples: Manage Value Sets vs Manage Chart of Accounts Value Sets, and Manage Ledger Options vs Specify Ledger Options. A value goes to the owning twin; the other twin is a lookalike negative.
- **C-GL-03 Accounting Flexfield code.** Oracle's Accounting Flexfield code is `GL#` (agent field descriptions, 20 Nov). A document that states its own code keeps it. A document that states none gives no value: never copy a CoA instance code into the flexfield code. GL# is a system constant: with nothing stated it is a class-2 unstated default, never a target (amendment 4).

## Value sets and segment values

- **C-GL-04 Value set vs its values.**
  - Manage Chart of Accounts Value Sets (Header + Line) holds the value set's definition: code, validation type, format, max size, and so on.
  - Value Set Values (Line, multi-row) holds one row per stated value.
  - A segment's value set is a reference: the Value Set Code.
- **C-GL-05 Value ranges stated as a rule** (e.g. "cost centres 1000-1999 are operations"):
  - They are NOT expanded into rows.
  - Only values the document lists one by one are rows.
  - A range is background unless the catalog has a range field (cross-validation rules do).
  - A stated range rule DOES apply to individually listed values that fall inside it, as a group statement: implied with a stated basis, applies_to the listed values. Example: "all 1xxx accounts are Asset accounts" plus a listed 1150 gives Account Type = Asset for 1150 (amendment 2).
- **C-GL-06 Parent / summary values.**
  - A value the document calls a parent, summary or rollup has Summary Flag = Yes only if the document says it is a summary or parent value, or lists children under it.
  - Allow Posting = No only when stated.
  - The pairing "summary implies no posting" is a system rule, not stated: the slot rule applies.
- **C-GL-07 Account Type.** Account Type takes the catalog option (Asset, Liability, Owner's Equity, Revenue, Expense) when the document states the account's type, or a code whose meaning the document defines, or a stated range rule that covers the listed value (C-GL-05). Inferring a type from numbering with no stated rule is not stated.

## Hierarchies

- **C-GL-08 Tree, version and parent chain (Manage Account Hierarchies Line).**
  - Tree Code, Tree Version Name and Tree Version Start Date are values when stated.
  - Parent1-30 hold the stated ancestor chain of each value: **Parent1 = the immediate parent**, Parent2 = its parent, and so on up to the root at the highest-numbered Parent. A chain is written only as far as the document states it.
  - Evidence (amendment 3): the catalog gives no descriptions for Parent1-30. It lists them Parent30 … Parent1, then Value, which alone does not decide. The reviewed references fill them this way in every multi-level row: three references with 6, 21 and 81 rows (up to 4 levels, e.g. Value T1111 → Parent1 T1110, Parent2 T1100, Parent3 T1000, Parent4 T0000). Two further references have single-level hierarchies only (Parent1 = the root), consistent with this.
  - Hierarchy grouping, i.e. how many records a hierarchy makes, follows the catalog. Line links to Header by Value Set Code only, so there is no "one record per node" regrouping (ruling 19 Nov).
- **C-GL-09 Published hierarchies.** Publish Account Hierarchies takes the tree, version and value set the document says are published. "We will publish" without a version is not a value.

## Ledgers, legal entities, balancing segments

- **C-GL-10 Ledger.** Manage Primary Ledgers takes the ledger name, chart of accounts, accounting calendar, currency and accounting method when stated. Specify Ledger Options fields only when the document states the option, not the Oracle default.
- **C-GL-11 Legal entity to BSV.**
  - Assign Balancing Segment Values to Legal Entities is one row per stated (legal entity, BSV) pair.
  - "Each company has its own balancing segment" with the companies and codes listed makes rows (group statement, applies_to).
  - Without the codes, there are no rows.
- **C-GL-12 Secondary ledgers / reporting currencies.** Values only when the document decides them. "We are considering a secondary ledger for IFRS" is a negative (tbd).

## Calendars and periods

- **C-GL-13 Accounting calendar.**
  - Calendar name, period frequency, adjusting periods, start date, period name format and the number of periods per year are values.
  - Period rows (Line) are written only when the document lists the periods, or states a rule that fixes every period with no other possibility (e.g. "12 monthly periods, JAN-YY to DEC-YY, plus ADJ").
  - Fiscal-year start without a year is not a date value (the C-010 pattern).
- **C-GL-14 Open First Period.** The period name when stated. Not inferred from go-live.

## Currencies, rates, journals, security

- **C-GL-15 Conversion rate types / daily rates.**
  - Rate type names and their stated attributes are values.
  - Actual rate values only when the document lists them for dates.
  - "Rates come from the bank feed" is background.
- **C-GL-16 Journal sources / categories.** Names, and the flags the document states (e.g. "require journal approval", "freeze"), are values.
- **C-GL-17 Cross-validation rules.** A rule's name, condition filter and validation filter are values only as written. The condition text is copied verbatim, never re-expressed as segment ranges.
- **C-GL-18 Data access sets / segment value security.** The set name, ledger(s) and access level (Read only / Read and write) when stated. Users are never values (personal-data rule).

## Names and codes

- **C-GL-20 Code defined with a long name, no Code field (reviewer ruling 27 Nov, GL warm-up G6).** A document can define a code with a long name ('BT-FY = BT Fiscal Year') for an object whose task has NO Code field.
  - The Name takes the form the document uses when it refers to the object elsewhere: 'calendar BT-FY' gives Name = BT-FY, and the long name goes to Description.
  - If the document uses both forms in its references, MASK the Name and the references, since there are two forms.
  - Where the task HAS a Code field, the code goes to Code and the long name to Name (C-015).

## Out of module (negatives)

- **C-GL-19 Out-of-module content is a negative.** It is never a GL value:
  - Core HR objects (legal employers as HR objects, departments, positions);
  - Absence plans;
  - Payroll costing (unless the GL catalog has the field);
  - procurement and payables setups.
  - Legal entities and legal addresses ARE GL catalog tasks here (Manage Legal Entity, Manage Legal Addresses), so they are values in GL files.

## Variation floors (per 100 GL files)

- **Genres, at least 8:** CoA design doc, segment value extract (xlsx), hierarchy listing, finance steering pack, period-close / calendar memo, ledger setup decision log, e-mail thread with finance, legacy-to-Fusion account mapping workbook, controls / audit note.
- **Record kinds:** value sets, segment values, hierarchies, ledgers, legal entity / BSV, calendars, currencies / rates, journal sources / categories, cross-validation rules, data access sets. Each appears in at least 5 files.
- **Distinctive GL traps:**
  - a parent value listed with its children, where the children carry the values;
  - a superseded segment length;
  - a rejected secondary ledger;
  - another client's CoA in a pasted example;
  - a value range that must not be expanded.
