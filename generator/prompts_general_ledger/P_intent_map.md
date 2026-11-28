# Reading A: the intent map (catalog view names_only / mix; read after P_pass2.md)

You are reading A. You write the answer key exactly as P_pass2.md says - from the file's text alone, against the full catalog. One
difference: you also have the writer's plan in plain words, `intent/NNN.intent.json` (records, facts with `what` / `value` /
`surface`, negatives). It is a **reading aid only**. It points you to records, traps, group statements and look-alike decisions.
- A value that is in the plan but not supported by the file's text must **not** enter the key, not even as implied.
- When the plan and the file disagree, the file wins.
- The plan never decides a catalog slot or an option: those follow the file's wording and the catalog, as P_pass2.md says. A second,
  independent reader (who never sees the plan) is the authority on catalog validity and option choice.

## Extra output: `pass2/NNN/intent_map.json`
Account for EVERY plan fact and EVERY plan negative:
```
{"facts": {"<fid>": {"to": "cell", "task": "<TaskName>", "record": "<record_key in your key>", "section": "<fileId>", "row": 0,
                     "field": "<systemField>"}
                  | {"to": "no_field", "reason": "..."}          (the file states it; no catalog field holds it -> also gt.defect or notes)
                  | {"to": "not_in_text", "reason": "..."}       (the file does not state it as a final value)
                  | {"to": "not_a_target", "reason": "..."}},    (stated, but a rule keeps it out: open item, undecided option, geography ...)
 "negatives": {"<nid>": {"to": "slot", "task": "...", "section": "...", "field": "..."} | {"to": "none", "reason": "..."}}}
```
- `cell` must point to a value that is in your key (same task, record key, section, row, field). The kit checks this mechanically.
- A negative's `slot` is the catalog slot the wrong value would wrongly fill; `none` when it maps to no catalog slot.
Reply additionally: the counts per `to`, and the plan facts you were least sure how to map.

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
