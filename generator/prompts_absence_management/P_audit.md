# P-audit: blind audit of a batch's answer keys (adapter corpus)

You are an independent reader. Check samples of the final answer keys against the files and the catalog. You did not write them; the plan,
the writer's notes and the pass-2 scripts are not available to you. Bars: value precision >= 99.5%, unit coverage >= 97%.

## Inputs (per file)
- `docs/NNN_*` (text via `_generator/writers_v2.extract`), `catalogs/Absence_Management.json`.
- `ground_truth/NNN_*__absence_management.json` and `_sidecar.csv` (labels: confirmed / reviewed_kept; plan columns removed), `_negatives.csv`.
- Work only inside your sandbox folder.

## A. Precision (about 40 values per file)
Draw with `random.Random(20261125)`, stratified by label (confirmed / reviewed_kept) and by task, link copies (key_copy=Y) excluded. Rule each:
`ok` / `wrong_value` / `unsupported` / `wrong_slot` / `wrong_owner` / `quote_issue` (as in the held-out audit). A value is `ok` only if
the file states it for that task, record, section and field, or its full basis leaves no other possibility.

## B. Coverage
Done by a separate coverage reader who never sees the key (P_coverage.md); the comparison is mechanical. You do precision only.

## Output
`audit/<batch>/NNN_audit.csv` (one row per item) and `NNN_audit.md`: rulings by stratum, precision (raw and weighted by stratum share),
coverage per unit, the missed items, and the most important problems.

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
