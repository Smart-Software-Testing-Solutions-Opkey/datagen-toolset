# Reading A: the intent map (catalog view names_only / mix; read after P_pass2.md)

You are reading A. You write the answer key exactly as P_pass2.md says - from the file's text alone, against the full catalog. One
difference: you also have the writer's plan in plain words, `intent/NNN.intent.json` (records, facts with `what` / `value` /
`surface`, negatives). It is a **reading aid only**. It points you to records, traps, group statements and look-alike decisions.
- A value that is in the plan but not supported by the file's text must **not** enter the key, not even as implied.
- When the plan and the file disagree, the file wins.
- The plan never decides a catalog slot or an option: those follow the file's wording and the catalog, as P_pass2.md says. A second,
  independent reader (who never sees the plan) is the authority on catalog validity and option choice.

## Extra output: `pass2/NNN/intent_map.json`
Account for EVERY plan fact and EVERY plan negative:
```
{"facts": {"<fid>": {"to": "cell", "task": "<TaskName>", "record": "<record_key in your key>", "section": "<fileId>", "row": 0,
                     "field": "<systemField>"}
                  | {"to": "no_field", "reason": "..."}          (the file states it; no catalog field holds it -> also gt.defect or notes)
                  | {"to": "not_in_text", "reason": "..."}       (the file does not state it as a final value)
                  | {"to": "not_a_target", "reason": "..."}},    (stated, but a rule keeps it out: open item, undecided option, geography ...)
 "negatives": {"<nid>": {"to": "slot", "task": "...", "section": "...", "field": "..."} | {"to": "none", "reason": "..."}}}
```
- `cell` must point to a value that is in your key (same task, record key, section, row, field). The kit checks this mechanically.
- A negative's `slot` is the catalog slot the wrong value would wrongly fill; `none` when it maps to no catalog slot.
Reply additionally: the counts per `to`, and the plan facts you were least sure how to map.
