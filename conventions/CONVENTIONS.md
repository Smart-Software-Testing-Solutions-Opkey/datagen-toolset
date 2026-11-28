# CONVENTIONS: every ruling the kit enforces (kit v1 draft, 26 Nov 2026)

These are the batch-1 method rules as they stand after all rulings up to 25–26 Nov.

- **Numbering:** each rule has a number (C-nnn), a one-line example, its source, and where it is enforced.
- **Prompt citations:** prompts cite rules by number, e.g. `[C-012]`.
- **Changes:** a rule changes only through the reviewer, as a new kit commit with a new KIT.lock.

**Enforcement codes:**

| Code | Meaning |
|---|---|
| **P** | stated in a prompt (file named) |
| **X** | a checker or validator (module.function) |
| **H** | checked by the hub at acceptance |
| **NONE → M2** | no enforcement yet; added in the milestone named |

**Sources:**
- `RC` = reference_conventions_20261124.md
- `R dd Nov` = an independent-reviewer ruling
- `U dd Nov` = a user decision (relayed by the reviewer)
- `PLAN §8` = plan_datagen_team_kit_20261125.md

## A. What counts as a value in the key

| # | Rule | Example | Source | Enforced |
|---|---|---|---|---|
| C-001 | **Target rule.** A value counts only if the file states it for that task, record, section and field, or its full basis in the text leaves no other possibility. | "Tax reporting unit: yes" → Tax Reporting Unit = Yes | RC C2; R 24 Nov | P: plan, pass2, review, complete, sweep; X: plancheck.check (surface in text); H: audit |
| C-002 | **Final decisions only.** Later messages or versions override earlier ones. The earlier value becomes a *superseded* trap, never a target. | the e-mail moves GB Annual Salary from Error to Warn → Warn | R 25 Nov | P: plan, pass2, complete, sweep; X: negcheck.hits; H: audit |
| C-003 | **System rule is not text.** A value that rests on a system rule or default, not the file's text, is not stated. | "Process" as a default pay status → mask | R 25 Nov (slot-meaning ex. 3) | P: plan, pass2, review, complete, sweep; H: audit |
| C-004 | **Mask, don't drop.** A value derived from stated text but rejected as an inference, default, undecided option or wrong concept is MASKED, i.e. excluded from scoring and rows. "Drop" is only for values with no basis in the text. | LRU Purpose from a registration's scope column → mask | R 25 Nov | P: review, sweep; **X: NONE → M2** (`validators.review_drop_reason`: flag any review "drop" whose reason isn't "no basis in the text"; the hub reviews) |
| C-005 | **Slot-meaning (general rule).** A value goes in a field only if the text states the fact THAT field means, by its catalog meaning (task, section, field name, options). Otherwise mask. New cases are judged by this rule. | "Payroll reporting (PAYE, UIF, SDL)" in a Scope column ≠ the address's purpose | U 25 Nov | P: plan, pass2, review, sweep (+ `other_concept` verdict); X: sweep.apply; H: audit |
| C-006 | **Paired fields** (slot-meaning ex. 1). One undirected value fills neither side of min/max, from/to or start/end unless the wording decides the side. Then mask both. | "retirement age 60" → mask Minimum and Maximum | R 25 Nov | P: plan, pass2, review, sweep; H: audit |
| C-007 | **Undecided closed options** (ex. 2). If the text fits two or more options and nothing decides, mask. A planner plans a closed option only with wording that decides it. | seniority Attribute Enterprise vs Legal Employer for a one-employer group → mask | R 25 Nov | P: plan, pass2, review, sweep; X: sweep.apply (not_decided → mask) |
| C-008 | **Address purpose** (ex. 4). Only text about what the ADDRESS is used for decides an address-purpose field. | "the branch office address is the payroll reporting address" → Payroll reporting ✓ | U 25 Nov | P: plan, pass2, review, sweep |
| C-009 | **Same fact in two forms → MASK.** This is the one exception to keeping the stated form in String fields (C-016). | Routing Number "733 412" vs "733412"; "Week" vs "Weekly" | R 25 Nov | P: kit additions (P_plan, P_pass2, P_review, P_complete, P_sweep) (review, pass2); X: reconcile (form conflict → review) |
| C-010 | **Composed values** are targets only if every part is stated cleanly. Otherwise mask. | a routing number from "0 + institution + transit" in a garbled note → mask | R 25 Nov | P: kit additions (P_plan, P_pass2, P_review, P_complete, P_sweep) (plan, pass2, review) |
| C-011 | **Open items, TBC, TBD, pending, to be confirmed, draft and proposed values are excluded** from the key, in batch keys and existing rows alike. Superseded values keep their trap. A value the text states as a decision inside an "open items" list is still excluded. | TB-ZQV-130 (an open item) → no record | R 25 Nov | P: kit additions (P_plan, P_pass2, P_review, P_complete, P_sweep) (plan, pass2, review, complete); X (hub rows): existing_v1_fix PEND filter |
| C-012 | **A single-option dropdown, or a node type the text doesn't decide, is omitted**, not filled by default. | tree Data Source (one option) not stated → omit | R 25 Nov (019 coverage) | P: pass2, review, complete, sweep (kit additions) |
| C-040 | **No silent deletion.** Plan-only and writer-dropped values go to blind review. A conflict resolves only to the plan value, the pass-2 value or MASK. Nothing leaves the key except through a review verdict. | a plan-only value → review queue, never dropped by reconcile | R 24–25 Nov | P: review; X: reconcile (plan_only/pass2_only/conflict → to_blind_review) |
| C-041 | **Distant facts name their record.** A fact stated away from its record must name it, except in the verifiable unnamed forms (group with applies_to, code_defined, implied, exception, superseded), which keep their quotas. Free-form unnamed links (pronouns, "it", "the latter") are not planned. | "Its minimum is 7 500" two paragraphs away → not planned | R 24 Nov | P: plan; X: planner.validate (distance/form checks), plancheck.measure |
| C-042 | **Completeness adds only STATED values.** No implied, default or geography values ever enter through it. | completeness proposing Country from a city → rejected | R 25 Nov | P: complete; **X: NONE → M2** (complete_merge rejects forms other than literal/normalised/code_defined/group-with-applies_to) |

## B. Records and references

| # | Rule | Example | Source | Enforced |
|---|---|---|---|---|
| C-013 | **Record rule.** An object is its own record only when the file states at least one of its catalog fields beyond a bare reference (code, address, type, dates). A code-key or legend row alone isn't a stated field. | "Merrowfield Main Campus" only as a union's Location → not a location record | R 25 Nov | P: review, sweep (CONV in every task); H: audit |
| C-014 | **Ownership never removes values.** "Set up by Finance" or "IT will configure" doesn't drop a value the file states for a Core HR task. | the payroll team owns LRUs → LRU values stay | R 25 Nov | P: pass2, review, sweep (CONV) |
| C-015 | **Reference fields hold the NAME** when the file defines the code. In rows, the target is the name when the defining line is in that call's context, else the code as written. Scope = fields pointing at another task by production `object_of`; the defining row has the code under a *Code* column. | Legal Employer "WTAPL" → "Wenlock Tarrant Architects Pty Ltd" | RC "reference fields"; R 25 Nov (scope b) | P: pass2, complete (CONV in every task); X: reconcile (convention resolution), hub rows |
| C-016 | **Free text.** A String field keeps the stated form. Extra text around the right answer counts as correct in scoring. The exception is C-009. | Description "Payroll funding bank (MX)" kept as stated | R 22 Nov | P: pass2; H: scorer |
| C-017 | **Link fields** (keys repeated on child rows) are copied by the library, not planned as values. A row's stated choice on an ambiguous link copy is a fact of its own. | Step Rate Values row → Grade Name "Technician Level 1" | RC C1; R 25 Nov (022) | X: lib.finalize, planner.validate, completeness.merge (`_ambiguous_link`) |
| C-018 | **Consistent duplicate partial rows are a defect.** Two rows of one record and section whose values never conflict fail the file back to review. | BFF US Check: row 1 a partial copy of row 0 | R 25 Nov (024) | **X: NONE → M2** (`validators.duplicate_rows` at emit) |

## C. Text, geography and synonyms

| # | Rule | Example | Source | Enforced |
|---|---|---|---|---|
| C-019 | **Geography.** A province, state, county, postcode or time zone that follows only from a place name is masked. Stated region text keeps the value. | "Mackay" → no State | R 25 Nov | P: plan, pass2, review, complete |
| C-020 | **Country (rule 4).** TARGET from a constituent country (England/Scotland/Wales/NI → UK), a sub-national state or province of one country (NSW, VIC, Ontario) or a national legal-form suffix ("India Pvt Ltd"). MASK from a city alone or indirect clues (a bank's nationality plus a city). | "Kahikatea Bank is a New Zealand bank" + Wellington → branch Country masked | R 25 Nov | P: kit additions (P_plan, P_pass2, P_review, P_complete, P_sweep) (plan, pass2, review, complete; replaces the earlier wording) |
| C-021 | **Synonym option labels.** When two closed options name the same entity, the key uses one fixed ISO name; scoring maps the class. | Great Britain ≡ United Kingdom → "United Kingdom" | R 25 Nov | P: plan, pass2, complete, audit; X: config value_equivalences (hub scorer) |
| C-022 | **Bullet glyphs are formatting.** Leading ▪ • - * – are equivalent when matching text. | "▪ Curatorial…" matches "- Curatorial…" | R 25 Nov | X: rows.find_lines (`unbullet`) |

## D. Generation and checking

| # | Rule | Example | Source | Enforced |
|---|---|---|---|---|
| C-023 | **Personal data.** Use role mailboxes on `.example` domains, reserved fictional phone ranges (Ofcom drama, ACMA 5550, NANP 555-01xx) and no real URLs. Fictional person names are allowed only where the genre needs them. | hr.team@wrenmoorheritage.example | R 25 Nov | P: plan (batch_prep guidance); **X: NONE → M2** (`text_screen` stage) |
| C-024 | **Held-out protection.** No client, industry, code or name of the held-out, selection or shadow sets. The contributor check is by salted hash; the hub re-checks in plain and is authoritative. No layout skeleton of the held-out template. | a held-out industry word → planner refuses | R 24 Nov; R 26 Nov (hash-only) | X: planner.validate (banned_hash), overlap.layout; H: plain list + 8-gram content overlap |
| C-025 | **Writer check.** A section under 50% of its target length gets one section-only re-write (27B writer only); a Claude-written short section is flagged. The text screen re-runs after a re-write. | 024 S19 at 25% → one re-write | R 25 Nov; R 26 Nov | X: writer_check.run |
| C-026 | **Layout transforms are not method.** An automated SCRIPT may only rename sheets and restyle captions or headings. A validator proves the extracted fact text is otherwise identical, and the datacard records it. Anything else goes to a section re-write or the hub. | sheet "Analyst_Notes" → "Analyst Notes" | R 26 Nov | **X: NONE → M2** (`layout_transform` stage + validator) |
| C-027 | **No pptx in assignments.** Decks are assigned and rendered as "deck saved as PDF" (the asset store refuses .pptx). | 019 → pdf | R 25 Nov | **X: NONE → M3** (hub assign), deck_pdf.render |
| C-028 | **Masked share is an indicator, not a gate.** Above 0.05: a note with the masks by class and the rows lost. | 020 masked 0.017 | R 25 Nov | X: reconcile summary; H: report |
| C-029 | **Classifier stops.** Any stop, partial or full, halts that person's run and goes to the hub. Swapping a client or industry is a hub decision. Planners never enumerate long name lists; names are screened with the validator. | 022 planner partial stop | R 25 Nov | **X: NONE → M2** (HALT state); P: plan (batch_prep: validator screening) |
| C-030 | **Blindness.** Pass 2, completeness, review, sweep and the audit/coverage agents run in a sandbox that holds only their inputs. Completeness is blind to pass 2; pass 2 is blind to the plan. The transcript is scanned for forbidden paths (best-effort: no transcript → flagged, and the hub doubles that file's audit sample to 80). | a review agent reading plans/ → leak | R 24–26 Nov | X: sandbox.make/forbidden_for, provenance.leakage_transcript, batch_tasks.scan; H: re-scan |

## E. Acceptance (hub)

| # | Rule | Source | Enforced |
|---|---|---|---|
| C-031 | **confirmed_share ≥ 0.85** counts convention-settled values; strict is reported. Below 0.85, acceptance rests on the weighted audit: ≥ 20 of the 40 drawn from reviewed_kept/pass2_only, or a supplementary sample, with ≤ 1 error across all audited values. 2+ errors → held out, not re-sampled; a held-out file may re-enter only in a LATER batch, after a fresh full audit (40 + supplementary) of its fixed key. | R 25 Nov (021, 024) | H: hub accept |
| C-032 | **Precision audit:** 40 values per file, hub-drawn, blind Claude auditor, full-context evidence; ≤ 1 error in 40 per file; pooled ≥ 99.0% as measured, Wilson LB reported. | U 25 Nov ("Resume at 99%") | H |
| C-033 | **Coverage:** a hub-run blind reader on 3 fact-bearing units; pooled adjusted ≥ 97%, raw ALWAYS reported beside adjusted. Gap classes: trap_field, masked, held_other_form, held_other_task, reader_wrong_slot_link. | R 25 Nov | H |
| C-043 | **Exclusion check:** each batch, the hub auditor checks a random 10 trap_field exclusions (pooled); if more than 1 of 10 fails, the class returns to coverage. | R 25 Nov | H: hub batch check |
| C-044 | **Hub-confirmed coverage gaps** are supplied as audit_supplied after their quotes are checked in the text, and reported per unit. A gap with no basis in the text is never supplied (e.g. an Annualization Factor the text doesn't state → mask). | R 24–25 Nov | H: supply step |
| C-045 | **Address lines (27 Nov ruling, block 1 on; amended 27 Nov from 168, applies from the GL/Absence cut).** Where the record's address section has a dedicated Floor/Level or Building field, the level goes to Floor and the building name to Building, and Address Line 1 holds the street (with unit number) only. Without such fields, unit/level stay on Address Line 1 with the street. Suburb in Address Line 2 when a city follows, else City; city as written ('Dublin 24' → City 'Dublin 24'); a 'Co. X' / 'County X' form → County, never City. | 122/126/168 |
| C-046 | **Statement scope (27 Nov ruling, 131).** A statement that something applies to all, or that only one X exists, fills the fields of the objects it names or its section is about; other objects' fields only when it names them or states it applies across the enterprise. Unclear scope -> the other objects' fields are MASKED. | 131 (location note 'we never had more than one set' -> Grade/Job Set masked) |
| C-047 | **PSU self-reference (27 Nov ruling, reviewer; corrects 112/135/141).** a legal entity's "Payroll Statutory Units" field names the SEPARATE payroll statutory unit a legal employer reports to. An entity that is itself a PSU ("Payroll statutory unit" = Yes) carries that fact in the flag; its "Payroll Statutory Units" field is MASKED, never filled with its own name. Where a legal employer is NOT its own PSU and the text names its PSU, that PSU's name IS the value. |
| C-048 | **Stated names (27 Nov, user decision via reviewer).** a file may name an object or a value the way its people do - an Oracle Fusion term, an older Oracle (EBS) or other-ERP (SAP, Workday, PeopleSoft) term or column header, a client's own wording, or an abbreviation. The key always holds the catalog's canonical value; an alternative name counts only when it means exactly that object or value, never a different Oracle object. |
| C-034 | **Judge (plain 27B):** 40 confirmed values + 10 traps from pass 2's negatives; disputes go to a blind Claude review; calibration is advisory, never a gate; trap sensitivity under 0.8 → a human-read note in the datacard. | R 24–25 Nov | X: run_judge, judge; **X: NONE → M2** (datacard note when caught/traps < 0.8) |
| C-035 | **Never re-run a failed audit until it passes**; never hand-edit a key. Corrections are hub masks with a recorded root cause. | PLAN §2 | H (stage log + key sha vs stage outputs) |

## F. Rows and export (hub only)

| # | Rule | Source | Enforced |
|---|---|---|---|
| C-036 | **v1 export:** answer-only (messages + target); the teacher trace is stored, not exported; empty-target rows are capped 1:1 per file. | R 25 Nov | X: build_rows, rows.cap_empty |
| C-037 | **A row is excluded (never guessed)** when its target is ambiguous: value not located, record not named, not linked, or a short token off the record's line. Masked cells exclude their rows. | R 24 Nov | X: rows.target_for |
| C-038 | **No teacher endpoint → hold** the teacher run and rows. No plain-27B substitute unless the user asks. | U 25 Nov | H |
| C-039 | **Frozen exports are never rewritten.** Changes are deltas or exclusion lists with manifests and shas. | R 25 Nov | H |

## Rules with no enforcement yet

Every item leaves this table when its checker lands. An M4 test fails while any rule here has a milestone at or below the current one.

| Rule | Gap | Milestone |
|---|---|---|
| C-004 | review-drop validator | M2 |
| C-042 | complete_merge form filter | M2 |
| C-034 | judge-sensitivity datacard note | M2 |
| C-018 | duplicate-rows validator | M2 |
| C-023 | text-screen stage | M2 |
| C-026 | layout-transform stage | M2 |
| C-029 | HALT state | M2 |
| C-027 | hub assign | M3 |
