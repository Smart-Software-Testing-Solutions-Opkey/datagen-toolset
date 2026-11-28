# P-review: settle the disputed values of one file (blind)

Two independent readings of a file disagree on some values, or one reading has a value the other lacks. Settle each one **from the file's
text and the catalog only**. You are not told where a candidate came from; judge only what the text supports.

## Inputs (your sandbox only)
- `docs/NNN_*` (read with `_generator/writers_v2.extract`), `catalogs/Absence_Management.json`.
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
this tracker") is never a reason to drop or mask a value the file states for a Absence Management catalog task. Scope is the catalog's, not the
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
