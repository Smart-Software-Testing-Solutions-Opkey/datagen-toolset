# P-pass2: write the answer key from the file alone (adapter corpus, plan-blind)

You write the answer key (GT) of ONE file directly against the Absence Management catalog, **from the file's text alone**. A plan for this file
exists; you must not see it, and you must not guess at it. Your key is compared value by value with the plan; disagreements are reviewed
by a third reader. Missing a stated value or adding an unstated one both corrupt training data, so be exact in both directions.

## Inputs
- `docs/NNN_*`: the file - the only evidence. Read its text with `_generator/writers_v2.extract(path)` (the checks read the same text);
  look at PDFs and slides as images too if layout matters.
- `catalogs/Absence_Management.json` (2026-11-20 snapshot): Tasks -> SubtasksForFieldData -> Files (fileId, isMultiLine) -> Fields (systemField,
  dataType, required, is_dropdown, isDynamicDropdown, options, mappingColumnDetails, description).
- `_generator/lib.py` (the GT builder; do not change it).
- **Do not read:** `plans/`, `written/` (the writer's blocks and intent), `reconcile/`, `ground_truth/`, other files' keys, anything
  outside this corpus folder (no other corpora, prompts, runs or scores).

## Output
- `pass2/NNN/gNNN.py` with `build()` -> list of `lib.GT` (one, Absence Management), constructed with `lib.GT("<file name>", "Absence Management", ...)`.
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

## MODULE: Absence Management (this prompt was generated from the Core HR prompt; the module rules below override any Core HR example above)

# CONVENTIONS: Absence Management, v1 (reviewer sign-off with amendments, 27 Nov 2026)

These rules come on top of CONVENTIONS.md. Everything follows the catalog's structure.

Catalog: `Absence_Management.json`, 2026-11-20 snapshot (25 tasks, 1,510 fields). Absence Plans has 29 sections, Absence Types 17, and Eligibility Profiles about 40 criteria sections.

## Objects and ownership

- **C-AB-01 Type vs plan vs reason vs category.**
  - **Absence Types** hold how an absence is recorded: duration, open-ended, attachments, approvals. A type links its plans and reasons in its own sections (Absence Plans, Absence Reasons).
  - **Absence Plans** hold entitlement: accrual, qualification band, limits, rollover, year end, rates, payroll integration.
  - **Absence Reasons** are names (Header).
  - **Absence Categories** group types (Associated Types).
  - A fact goes where its field is. "Sick leave lets you record a reason" is a type fact; "sick pay is 100% for 5 days" is a plan fact.
  - Twin pairs: Absence has none in `twins/absence-management.json` today. A new pair needs a ruling. If the shakedown's readers disagree on ownership between two Absence tasks, it goes to the reviewer as a twin-pair candidate (amendment 8).
- **C-AB-02 Plan type.** The Create Absence Plans "Plan Type" option (e.g. Accrual, Qualification, No entitlement, Compensatory) is a value only when the document states how the entitlement works:
  - accrues → Accrual;
  - paid bands by length of absence → Qualification;
  - record only → No entitlement.
  - Inferring it from the leave's usual name ("sick leave" → Qualification) is not stated.

## Formulas, eligibility, derived factors (references vs records)

- **C-AB-03 Fast formulas are references.**
  - A plan or type field that takes a formula holds the formula's NAME. The name is given when the document defines it, or uses it as a name.
  - A described rule ("accrual is prorated for part-timers") is NOT a formula name. It is a value only in a plan field that takes that option (e.g. a proration option).
  - Formula text is never a value.
  - Fast Formulas records exist only when the document states the formula's name and type (task fields).
- **C-AB-04 Eligibility profiles are records with criteria.**
  - The catalog's Eligibility Profiles task has criteria sections (Personal Gender, Person Type, Home Location, Postal Code Ranges, Employment Assignment Category, Grade, Job, Department, Legal Entities, Hire Date, Probation Period, and about 30 more).
  - A stated criterion ("only permanent full-time staff in the UK") is a value in its section, under the profile's name, when the document names the profile or says it is a profile.
  - A plan's Eligibility section holds the profile NAME (reference).
  - Criteria stated without a profile ("permanent staff only") are values of the plan's eligibility only if the catalog's plan Eligibility section has that field. Otherwise they are background.
- **C-AB-05 Derived factors** (length of service, age bands) are their own records when named with their bands. A plan's band matrix that uses them holds the derived factor's name.

## Bands and matrices (paired fields)

- **C-AB-06 Accrual matrix / qualification band matrix rows.**
  - One row per stated band. From/to (length of service, absence duration) are a pair: the slot rule applies.
  - "Up to 5 years: 20 days; 5 years or more: 25 days" gives rows (0-5: 20) and (5+: 25) only where the catalog has open-ended "to". Otherwise the open side stays empty.
  - A single undirected value never fills one side.
  - The row builder keeps band rows whole (rows.py rule).
- **C-AB-07 Units.** The unit of an accrual or entitlement (Days / Hours / Weeks) is a value when stated with the number. A number without a unit leaves the unit empty, and the number is a value only if the field has a single unit.

## Terms, limits, year end, carryover

- **C-AB-08 Plan term.** Calendar year / anniversary year / rolling period, and the term start (e.g. 1 January, hire date), are values when stated. "Leave year runs April to March" fixes the start month, and no year is needed (repeating).
  - When the field needs a day and month and the document states only the month, day 1 of that month is an IMPLIED value with the stated basis. When the field takes a month or an option, use that (amendment 5).
- **C-AB-09 Ceiling, carryover, vesting, disbursement.** The values are as stated. "Unused days are lost" fixes carryover = 0 / no carryover only where the catalog has the option. Otherwise it is background.
- **C-AB-10 Rates and payroll integration.** Rate definitions and the element / payroll link are values only when stated. "Payroll pays sick leave" without naming the element or rate is background (the GEA/Prefill scope rule applies: other modules' objects are negatives).

## Repeating periods, schedules, calendars

- **C-AB-11 Repeating Time Periods:** name, period type and start as stated. **Work schedules, shifts and patterns:** values only when the document states the pattern ("Mon-Fri 08:00-16:30"), not "standard hours".
- **C-AB-12 Calendar events / public holidays.**
  - A listed holiday with its date is a value of Manage Calendar Events. "Public holidays as per the state calendar" is background.
  - Holidays are the Absence module's here. In Core HR files they stay negatives.

## Certifications and documents

- **C-AB-13 Absence Certifications** (Header, 38 fields): the certification name, when it is required (e.g. "after 3 days"), and its due-date rule as stated. A document type for medical certificates belongs to Core HR's Document Types: a negative here unless the catalog field is in Absence.

## Type options and legislation

- **C-AB-15 Absence Type pattern / category options** (e.g. Generic absence, Illness or injury, Childbirth or placement):
  - a value when the document states the nature of the absence the type records ("for employees who are ill or injured");
  - the type's NAME alone ("Sick Leave") is not enough, as with C-AB-02 (amendment 6).
- **C-AB-16 Legislation / country on types and plans:**
  - from a stated country, or a state or legal suffix per country rule 4;
  - from a city or an indirect clue, mask (amendment 7).

## Out of module (negatives)

- **C-AB-14 Out-of-module content is a negative.** It is never an Absence value:
  - Core HR structures (legal entities, departments, jobs, document types);
  - GL accounts and costing;
  - payroll elements, except the absence element tasks in this catalog (Elements_Absences, Update Elements_Absences).

## Variation floors (per 100 Absence files)

- **Genres, at least 7:** leave policy handbook extract, absence plan design doc, accrual workbook (xlsx), HR circular / policy change notice, collective agreement extract, absence decision log, payroll / absence e-mail trail, country leave matrix (xlsx).
- **Record kinds:** types, plans (accrual / qualification / no-entitlement), reasons, categories, certifications, eligibility profiles with criteria, derived factors, repeating periods, schedules, calendar events. Each appears in at least 5 files.
- **Distinctive Absence traps:**
  - a superseded accrual rate;
  - a band stated once, with its other side undecided;
  - another country's statutory leave in a matrix;
  - a "TBC with payroll" rate;
  - a formula described but never named.
