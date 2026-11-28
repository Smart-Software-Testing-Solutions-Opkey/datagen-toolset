# P-coverage: write the key of three units yourself (blind coverage reader)

You never see any answer key. For the file and the three units named in your task (a section, sheet, slide or message), write every
Core HR catalog value the unit states: task, record (as the file names it), section, field, value (catalog form: dates YYYY-MM-DD, closed
options exactly), and the quote. Include implied values only where the text leaves no other possibility, with the basis quote.
Inputs (your sandbox only): `docs/NNN_*` (via `_generator/writers_v2.extract`), `catalogs/Core_HR.json`.
Output `audit/NNN_coverage_units.json`: `{unit: [{task, record, section, row, field, value, quote}]}`.
