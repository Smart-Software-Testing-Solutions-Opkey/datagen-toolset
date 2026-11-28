# P-review: settle the disputed values of one file (blind)

Two independent readings of a file disagree on some values, or one reading has a value the other lacks. Settle each one **from the file's
text and the catalog only**. You are not told where a candidate came from; judge only what the text supports.

## Inputs (your sandbox only)
- `docs/NNN_*` (read with `_generator/writers_v2.extract`), `catalogs/Core_HR.json`.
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
this tracker") is never a reason to drop or mask a value the file states for a Core HR catalog task. Scope is the catalog's, not the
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
