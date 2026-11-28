# P-pair: are these two records the same object? (blind)

Two independent readings of one file each produced a record the other did not match. For each pair, decide from the file's text whether
both describe the SAME configured object (e.g. "Bury depot" and "Quorvane Depot" are the same site) or different objects.

Inputs (your sandbox only): `docs/NNN_*` (read with `_generator/writers_v2.extract`), `reconcile/NNN/pair_queue.json` (items
`{id, task, record_1: {name, values}, record_2: {names, values}}`).
Output `reconcile/NNN/pair_verdicts.json`: `{id: {"verdict": "same" | "different", "quote", "reason"}}` for every item. "same" needs the
text that ties them together.
