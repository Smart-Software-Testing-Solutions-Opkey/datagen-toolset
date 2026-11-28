# P-audit: blind audit of a batch's answer keys (adapter corpus)

You are an independent reader. Check samples of the final answer keys against the files and the catalog. You did not write them; the plan,
the writer's notes and the pass-2 scripts are not available to you. Bars: value precision >= 99.5%, unit coverage >= 97%.

## Inputs (per file)
- `docs/NNN_*` (text via `_generator/writers_v2.extract`), `catalogs/Core_HR.json`.
- `ground_truth/NNN_*__core_hr.json` and `_sidecar.csv` (labels: confirmed / reviewed_kept; plan columns removed), `_negatives.csv`.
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
