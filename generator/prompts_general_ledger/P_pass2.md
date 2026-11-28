# P-pass2: write the answer key from the file alone (adapter corpus, plan-blind)

You write the answer key (GT) of ONE file directly against the General Ledger catalog, **from the file's text alone**. A plan for this file
exists; you must not see it, and you must not guess at it. Your key is compared value by value with the plan; disagreements are reviewed
by a third reader. Missing a stated value or adding an unstated one both corrupt training data, so be exact in both directions.

## Inputs
- `docs/NNN_*`: the file - the only evidence. Read its text with `_generator/writers_v2.extract(path)` (the checks read the same text);
  look at PDFs and slides as images too if layout matters.
- `catalogs/General_Ledger.json` (2026-11-20 snapshot): Tasks -> SubtasksForFieldData -> Files (fileId, isMultiLine) -> Fields (systemField,
  dataType, required, is_dropdown, isDynamicDropdown, options, mappingColumnDetails, description).
- `_generator/lib.py` (the GT builder; do not change it).
- **Do not read:** `plans/`, `written/` (the writer's blocks and intent), `reconcile/`, `ground_truth/`, other files' keys, anything
  outside this corpus folder (no other corpora, prompts, runs or scores).

## Output
- `pass2/NNN/gNNN.py` with `build()` -> list of `lib.GT` (one, General Ledger), constructed with `lib.GT("<file name>", "General Ledger", ...)`.
- Run `.venv/bin/python _generator/run_pass2.py NNN docs/<file>`: it finalizes, writes the key into `pass2/NNN/` and lists every quote not
  found in the text. Fix until 0 quotes are missing and lib raises nothing.
- `pass2/NNN/notes.md`: judgment calls, look-alike decisions, catalog defects, facts with no catalog field.

## The GT rules

1. **Catalog-valid, mechanically.**
   - Every value conforms to its field: type (Date YYYY-MM-DD, Time HH:MM, Integer, Decimal), static dropdown options
     exactly, single-line files one row. `lib` raises otherwise.
   - A stated value the field cannot hold (37.5 in an Integer field, an option the catalog lacks) is **not** coerced and
     **not** put in the GT. Log it with `gt.defect(task, file, field, stated, reason, loc, quote)`.
   - Dynamic dropdowns (references to other objects) hold the referenced object's name or code as the document writes
     it.
2. **Every value has its evidence.**
   - `loc` = unit + paragraph, table row or line: "§4.2 para 3", "Sheet 'Positions' row 37", "p.6 table 3 row 'Nairobi
     HQ'", "e-mail 4 (12 Sep, R. Achieng) para 2".
   - The quote is document text, checked to be in the document. Join several quotes with ` || `.
3. **Value kinds** (use the helpers):
   - `lit(text)`: written as is; `quote=` may give the fuller line;
   - `norm(text, value)`: converted, e.g. words to number, time or date, a unit, or the option meant by the person's
     words ("yes, from day one" -> Y);
   - `ref(text)`: names or codes another task's record;
   - `implied(value, quote)`: the quoted line(s) leave **no other possibility**;
   - `rule(value, quote)` (kind composed, scope creates-records): a record or structure created by a rule the document
     states explicitly;
   - `group(value, quote, kind=..., scope='group'|'all', applies_to='...')`: stated once for a set; applies_to names
     the set as the document does.
   - A value with no stated basis (a default, a guess, "usually it would be...") is **not** in the GT.
   - Implied and composed values only where the document states the basis.
   - **Composed values: the mechanical presence test.** A record or value created by a rule (`rule(...)`, kind
     composed, scope creates-records) enters the GT only if it passes all five tests below. They are checks of what is
     written, not judgements.
     - (i) **Rule quoted.** The sentence stating the rule is quoted.
     - (ii) **Closed inputs.** Every set the rule ranges over is a closed list the document enumerates, each member
       named: "the seven grades in table 4", "the five country sets in §2.3". Not "our divisions", or a set the reader
       must assemble.
     - (iii) **Explicit combination.** The rule says how the sets combine: "one per combination", "each X under each Y",
       "for every X". Exceptions are either absent or enumerated by name.
     - (iv) **No naming choice.** Each attribute of a created element is a member's name or code as written, a value
       stated in the rule, or the result of a stated formula ("code = grade code + '-' + country code").
     - (v) **Determined placement.** Each created element's parent, level and record grouping is fixed by the rule. No
       optional or unnamed level is involved.
   - Pass: a fully deterministic matrix counts even when the combinations aren't spelled out one by one. Example: "one
     grade rate per grade and country set, no exceptions" over 7 named grades × 5 named sets gives 35 records. Quote the
     rule and both lists: `rule || list A || list B`.
   - Fail: inferred organisation trees stay out. "group, then company, then division, then department" fails (ii) and (v) when
     the document never says which divisions sit under which companies, fails (v) when it's unclear whether the holding
     company is a level, and fails (iv) when registered names vs codes are open.
   - An element that fails any test is not in the GT. List it in readme_parts under "excluded composed elements", with
     the test it failed.
   - Likewise, a company or group default goes onto a record only where the document ties it to that record ("applies
     to every depot position").

4. **Scope.** A group statement fills each record it covers, and only those. A rule creates exactly the records it
   names.
5. **Ownership and look-alikes.**
   - One owner per fact, following the catalog task definitions (task names, descriptions, files).
   - When a document uses one task of a look-alike pair, record the decision with
     `gt.lookalike(task, other_task, quote, loc)`, citing the document's deciding sentence.
   - With no deciding sentence, call `gt.lookalike(task, other_task)` without a quote. That marks the owner as a
     convention. Never fill both tasks with the same fact.
6. **Link fields (convention C1).** Child-section fields with `mappingColumnDetails` repeat their record's header
   key; `finalize()` copies them from the header, and the sidecar flags them `key_copy=Y`. Give the header key; don't
   invent link values.
7. **Record grouping** follows the catalog's links.
   - A header/line task is one record per header instance, with its line rows.
   - For trees, follow the catalog's files: one record per tree when the tree is a header with node rows.
   - Where the catalog leaves grouping open, choose the document's natural unit and say so in readme_parts.
8. **Traps** (must-not-fill):
   - `gt.neg(task, record_key, file, field, wrong_value, trap_kind, reason, loc, quote)` with trap_kind one of
     superseded / open / lookalike / removed / other-record / example / not-allowed.
   - The quote is the document text stating the wrong value. A trap is a concrete value a careless reading would put in
     that slot.
   - Every trap you find goes in.
9. **Dates and conventions.** Dates are ISO in the GT. If the document writes DD/MM/YYYY, say so in readme_parts
   (`--dayfirst` for scoring).
10. **Lessons from the 24 Nov audit of the previous corpus.** These are the mistakes found there; don't repeat them.
    - **Unstated sequence or ordering numbers** (Sequence = 1, bands numbered in the order listed) are **not** values
      unless the document writes them.
    - **A rule scoped to one section** ("all holidays in this section...") applies only to that section's records.
      Check applies_to against the section's own list.
    - **Consistency:** when the document's statement makes a value the only reading, fill it on **every** record it
      covers ("every public holiday blocks the whole day" -> the whole-day / half-day fields on all of them), or on
      none if it isn't certain. Never make that same value a trap.
    - **Traps** are values a careless reader would actually produce from text near the slot. Never use a value that
      appears nowhere in the document, and never a value the document's own default or inheritance supports.
    - **Repeats:** a field that just repeats a parent's name on every child row with no catalog link is noted in
      readme_parts. Don't add it beyond what the catalog requires. If the catalog marks the field REQUIRED and the
      document gives the only possible value (a tree version name on each node), add it as a literal with its quote.
    - **Required single-option dropdowns** (a required field whose catalog options hold exactly one value, not stated in
      the document) are NOT added. List them in readme_parts: their convention is open.
    - **Link chains:** finalize() follows catalog link chains through empty middle files (Work Terms -> Funding
      Positions -> Budget Details -> header), so link copies appear even when the middle files have no rows.
    - **Field choice:** where two catalog fields could hold a stated value and the document doesn't say which, use the
      catalog field descriptions to decide. If they don't decide it, record the choice in readme_parts as a
      convention.
    - **Before writing "no catalog field"** for a stated fact, search EVERY task's files and fields in the module
      catalog (systemField names and descriptions), not only the obvious task. A ledger's average-balance setting is
      in Specify Ledger Options. A BU's default set is in Manage Business Unit.
    - **"Everything uses X except Y" statements** often map onto a single field of another task (the BU's default
      set), even when they can't create the per-group records. Check for that field.
    - **Records with no identifying field:** where a record type is described only in words, without its code (profile
      options, segments), and two records would be identical apart from the key, note them in readme_parts as
      unpairable. Do not invent codes.
12. **Pilot lessons (24 Nov, both pilot audits passed: 0 errors in 466 sampled values).**
    - **Traps on a catalog parent/child pair:** where one task is the catalog parent of the other (its child carries
      the parent's facts through mappingColumnDetails, e.g. Manage Chart of Accounts Value Sets -> Manage Value Sets),
      a look-alike trap on that pair is allowed only where the document's own text rules the other task out. Quote it.
    - **Convention-strength calls, per value:** tag every value whose correctness rests on a convention, not on the
      document alone, with `lib.conv(value, 'reason')` or `row(..., convention='reason')`. Examples: a field choice
      between two plausible fields, an address split, a name-vs-code form, an owner chosen without a deciding
      sentence (gt.lookalike without a quote is tagged automatically). The sidecar's `convention` column lets a scorer
      drop them.
    - **Required single-option dropdowns:** finalize lists them in `_catalog_defects.csv` mechanically (reviewer
      ruling: not GT values, a catalog-completeness question). Don't add them.
    - **Fan-out share:** in readme_parts, give the share of the GT's non-link values that come from group / all /
      creates-records statements, and name the 3 statements with the largest fan-out and their value counts.
    - **Never add a GT value or a trap to clear a release check.** If a parser hazard is genuine document text (a
      Break column whose cells say "None"), declare the line substrings in `_generator/hazard_allow.json` under the
      GT stem, and give the reason in readme_parts.
13. **Coverage.** No target. Record every value the document supports. Never pad, never invent attributes the
    document doesn't state.


## Adapter-corpus convention (reviewer ruling, 24 Nov): reference fields
A dynamic dropdown that names another object (location, legal employer, set, business unit, legal entity ...) holds the referenced
object's NAME whenever the file defines the code it uses (a register, legend or glossary line with code and name). Use the code itself only
when the file never gives the name. Quote both the record's line and the defining line (`quote=... || ...`), kind `ref`.

## Done when
- run_pass2 reports 0 quotes not in text; lib raised nothing.
- Report: values / records / tasks / traps; value_kind and scope counts; look-alike decisions and basis; the calls you are least sure of.
- Work only inside the corpus folder; no git, no network.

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
- [C-045, amended 27 Nov] Address lines: where the address section has a dedicated Floor/Level or Building field, the level goes to Floor and the building name to Building and Address Line 1 holds the street (with unit number) only; otherwise unit/level goes on Address Line 1 with the street; the suburb goes in Address Line 2 when a city follows, else it is the City; the city is written as the file writes it ('Dublin 24' -> City 'Dublin 24'); a 'Co. X' / 'County X' form is the County, never the City.
- [C-046] a statement that something applies to all, or that only one X exists ('we only have one set', 'everything goes into COMMON'), fills the fields of the objects it names, or of the objects its section is about; it fills other objects' fields only when it names them or states it applies across the enterprise ('for every object', 'for all reference data'). Where its scope is unclear, the other objects' fields are MASKED, not filled and not left as absent.
- [C-047] a legal entity's "Payroll Statutory Units" field names the SEPARATE payroll statutory unit a legal employer reports to. An entity that is itself a PSU ("Payroll statutory unit" = Yes) carries that fact in the flag; its "Payroll Statutory Units" field is MASKED, never filled with its own name. Where a legal employer is NOT its own PSU and the text names its PSU, that PSU's name IS the value.
- [C-048] a file may name an object or a value the way its people do - an Oracle Fusion term, an older Oracle (EBS) or other-ERP (SAP, Workday, PeopleSoft) term or column header, a client's own wording, or an abbreviation. The key always holds the catalog's canonical value; an alternative name counts only when it means exactly that object or value, never a different Oracle object.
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
