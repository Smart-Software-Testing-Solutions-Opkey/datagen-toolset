# P-sweep: does the file's text decide each closed-option value? (option-choice sweep)

You check answer-key cells whose catalog field has CLOSED options (a dropdown). For each cell in your packet you get: task, record,
section, row, field, the key's value, the field's full list of catalog options, and the quote the key cites (it may be empty or partial -
never trust it; read the file yourself).

For EVERY cell decide one verdict:
- `decided`: the file's text picks THIS option over every other option in the list - quote the deciding words (exact text from the file).
  Wording that decides counts even when it is not the option's literal label ("only staff in the UK" decides Country; "Yes, two may be held"
  decides Allow multiple occurrences = Yes). A Yes/No flag is decided when the text states the setting or its negation for this record.
- `not_decided`: the text fits two or more options and nothing in it decides between them (a modelling preference, a system default, or a
  generic reading); or the text gives no basis for this cell at all.
- `wrong`: the text decides a DIFFERENT option (name it).
- `other_concept`: the value comes from text about a DIFFERENT concept than the one this field means (slot-meaning rule below), even if it matches an option word.

Rules: final decisions only (later messages / versions change earlier ones). An ownership statement never removes a value. A single
undirected value never decides one side of a paired min/max, from/to field. Judge only the cell's own record, section and field.

Write `SB/sweep/NNN_sweep.json`: {"verdicts": {id: {"verdict", "quote", "reason", "other_option"?}}, "notes": "..."} with EVERY packet id.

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
