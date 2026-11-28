# P-plan: plan one training file (adapter corpus, Absence Management)

You plan ONE realistic file that a customer might upload to an Oracle Fusion Absence Management setup assistant. A separate writer will turn your plan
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
   by genre: decisions and rejections in prose/threads/logs; TBD cells and other records' values in exports. Core HR or GL material may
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
