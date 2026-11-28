# P-review: settle the disputed values of one file (blind)

Two independent readings of a file disagree on some values, or one reading has a value the other lacks. Settle each one **from the file's
text and the catalog only**. You are not told where a candidate came from; judge only what the text supports.

## Inputs (your sandbox only)
- `docs/NNN_*` (read with `_generator/writers_v2.extract`), `catalogs/General_Ledger.json`.
- `reconcile/NNN/review_queue.json`: items `{id, task, record, record_names, section, row, field, candidates: [one or two values], quotes}`.
  An item may carry a `note` (catalog views names_only / mix, reviewer ruling 26 Nov): it names the candidate that comes from the
  independent catalog reading. On catalog validity and option choice that candidate is the authority unless the file's text decides
  otherwise; everything else is judged from the text as usual.
- Nothing else: work only inside this sandbox folder.

## Verdicts
- ONE candidate: `keep` (the text states exactly this value for this task, record, section and field, or its full basis leaves no other
  possibility - give the quote) / `drop` (the text does not support it in this slot: a guess, a default, a trap, another record's value,
  another task's fact) / `mask` (genuinely ambiguous, or the catalog leaves the slot's convention open - say why).
- TWO candidates: `A` / `B` (the one the text supports - give the quote) / `mask`. Never drop a two-candidate item: the file states a
  value there.
Output `reconcile/NNN/review_verdicts.json`: `{id: {"verdict", "quote", "reason"}}` for every item. `keep`, `A` and `B` need a quote a
reader would accept as stating the value. A quote from two places joins its verbatim parts with " || ".

## Ownership statements never remove stated values (reviewer ruling, 25 Nov)
A statement about WHO configures or owns something ("the legal entities are set up by Finance", "IT will configure the roles", "outside
this tracker") is never a reason to drop or mask a value the file states for a General Ledger catalog task. Scope is the catalog's, not the
document's account of responsibilities: keep such values when the file states them.

## When a referenced object is its own record (reviewer ruling, 25 Nov)
An object is a record of its own task only when the file states at least one of its catalog fields beyond a bare reference (a code, an
address, a type, dates). A name used only as another record's reference value stays a value on that record.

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
5. Statement scope [C-046]: a statement that something applies to all, or that only one X exists ('we only have one set', 'everything goes into COMMON'), fills the fields of the objects it names, or of the objects its section is about; it fills other objects' fields only when it names them or states it applies across the enterprise ('for every object', 'for all reference data'). Where its scope is unclear, the other objects' fields are MASKED, not filled and not left as absent.
6. PSU self-reference [C-047]: a legal entity's "Payroll Statutory Units" field names the SEPARATE payroll statutory unit a legal employer reports to. An entity that is itself a PSU ("Payroll statutory unit" = Yes) carries that fact in the flag; its "Payroll Statutory Units" field is MASKED, never filled with its own name. Where a legal employer is NOT its own PSU and the text names its PSU, that PSU's name IS the value.
7. Stated names [C-048]: a file may name an object or a value the way its people do - an Oracle Fusion term, an older Oracle (EBS) or other-ERP (SAP, Workday, PeopleSoft) term or column header, a client's own wording, or an abbreviation. The key always holds the catalog's canonical value; an alternative name counts only when it means exactly that object or value, never a different Oracle object.

## Kit rule additions (CONVENTIONS.md; reviewer rulings 25 Nov 2026)
- [C-009] Same fact in two forms: when the text gives one fact in two written forms ("733 412" and "733412", "Week" and "Weekly") and the field is free text, MASK it; never pick one form.
- [C-010] Composed values: a composed value is a target only if every part is stated cleanly in the text; if any part is unclear or garbled, MASK it.
- [C-011] Open items: a value the text marks TBC, TBD, pending, to be confirmed, draft or proposed, or that appears only in an open-items list (even when worded as a decision), is not a target - no record and no value. A superseded value stays a trap.
- [C-012] A single-option dropdown, or a tree node type, that the text does not state is left empty, never filled by default.
- [C-020] Country: a target when the text names a constituent country (England, Scotland, Wales, Northern Ireland -> United Kingdom), a state or province of one country (NSW, VIC, Ontario) or a national legal-form suffix ("India Pvt Ltd"); MASKED when the only basis is a city, or indirect clues such as a bank's nationality plus a city.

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
