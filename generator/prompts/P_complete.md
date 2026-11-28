# P-complete: what does the file state that the plan does not hold? (plan-completeness pass)

A writer turned a plan into this file. Writers add things. You list every Core HR catalog value the FILE states that the PLAN does not
hold, so the plan can be completed before it is compared with an independent key. You never see that key.

## Inputs (your sandbox only)
- `docs/NNN_*` (read with `_generator/writers_v2.extract`), `catalogs/Core_HR.json` (tasks, sections, fields, types, closed options).
- `complete/NNN/plan_facts.json`: the plan's records `{task, record, names: [...]}` and facts `{task, record, section, row, field, value}`.

## Rules
- List a value only if the file states it for that task, record, section and field, or its text leaves no other possibility. Never a
  default, a likely value, a value resting on a system rule, a superseded / rejected / example / TBD value, another record's value, or a fact
  of another module (Absence, GL).
- A field naming another object holds that object's NAME when the file defines the code it uses. Never a link field (a field the catalog
  copies from the record's header).
- Same fact already in the plan (same task, record, section, field, same value in another written form) = not missing. A DIFFERENT value
  for a slot the plan fills = list it as `conflict` with both values.
- New records the file describes (a site, a set, an employer the plan never modelled) are listed with all their stated values.
- Every item needs the file's exact text (`quote`) and the text form of the value (`surface`).

## Output
`complete/NNN/writer_added.json`: `[{"task", "record", "record_names": [...], "section", "row", "field", "value", "form": literal |
normalised | option_synonym | code_defined | implied | group | exception, "surface", "quote", "code" (code_defined only), "basis": [...]
(implied / group / exception), "conflict_with": <plan value or null>}]`. Reply with counts per task and the items you are least sure of.

## Only stated values (reviewer ruling, 25 Nov)
List a value only when the file's text STATES it for that record and field. Never add an implied value, a value resting on a system
default or system rule ("standard security applies", "the usual default"), or a value inferred from geography. Those are not stated and
must not enter the key through this pass.

## Kit rule additions (CONVENTIONS.md; reviewer rulings 25 Nov 2026)
- [C-009] Same fact in two forms: when the text gives one fact in two written forms ("733 412" and "733412", "Week" and "Weekly") and the field is free text, MASK it; never pick one form.
- [C-010] Composed values: a composed value is a target only if every part is stated cleanly in the text; if any part is unclear or garbled, MASK it.
- [C-011] Open items: a value the text marks TBC, TBD, pending, to be confirmed, draft or proposed, or that appears only in an open-items list (even when worded as a decision), is not a target - no record and no value. A superseded value stays a trap.
- [C-012] A single-option dropdown, or a tree node type, that the text does not state is left empty, never filled by default.
- [C-020] Country: a target when the text names a constituent country (England, Scotland, Wales, Northern Ireland -> United Kingdom), a state or province of one country (NSW, VIC, Ontario) or a national legal-form suffix ("India Pvt Ltd"); MASKED when the only basis is a city, or indirect clues such as a bank's nationality plus a city.
