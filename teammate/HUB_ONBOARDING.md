# Hub onboarding: giving a teammate work and accepting it (owner only)

`<HUB>` is your hub folder, the one holding `kit.toml`, `assignments/`, `accepted/` and `reports/`. Run hub commands from a kit checkout, using the same environment as your s1-s3 hub runs. That environment is presumably `KIT_TOML=<HUB>/kit.toml KIT_WORK=<HUB>`: reports, `accepted/` and the ledger are written under `KP.WORK`, and they live in `<HUB>` today. Check this against your own notes. Below, that pair is written as `HUBENV`.

## Owner in 4 commands (28 Nov): `hub/hub`

`hub/hub` (the twin of `kit/kit`; code in `hub/hubcli.py`) wraps the steps below: it picks the hub from a local map, sets `KIT_TOML` / `KIT_WORK` itself, fetches the metadata from git and prints one plain line per result. It adds no acceptance rule except the W00 gate below. It is owner-only: the teammate kit's `.claude/settings.json` does not allow it.

**Setup once.** Copy `hub.local.toml.example` to `hub.local.toml` at the kit root (git-ignored, never in `KIT.lock`) and fill it in:

```toml
owner = "<your name>"
remote = "origin"          # the remote holding the datagen/<person> branches

[modules]                  # alias = path of that module's hub kit.toml; several aliases may name one hub
corehr = "/path/to/CoreHR hub/kit.toml"
core_hr = "/path/to/CoreHR hub/kit.toml"
gl = "/path/to/GL hub/kit.toml"
absence = "/path/to/Absence hub/kit.toml"
```

A missing file or an unknown alias prints one line saying what to add (exit 2). Each hub folder is the folder holding its `kit.toml`; its WORK is `[paths] work` (else the hub folder).

1. **`hub/hub assign <module> <person> <files> [--view V] [--batch B] [--start N]`** runs `hub/assign.py` with that hub's `pool.json` (`[hub] pool`, default `<hub>/pool.json`) and assignments folder. Defaults: batch `<person>-<YYYYMMDD>`; start = the next block of 100 (200-299, 300-399, ...) that no assignment and no accepted-ledger entry touches. It prints the assignment path; send that file and tell the teammate: save as `work/assignment.json`. The assignment names its module (`"module"`), so the teammate needs no `kit.toml`.
2. **`hub/hub accept <person>_<NNN>.zip [--module M] [--meta PATH]`** finds the module from the hub whose assignment of `<person>` covers NNN (for W00: the hub holding their assignment; `--module` when that is ambiguous), runs `git fetch <remote> datagen/<person>` and `git show FETCH_HEAD:submissions/<person>/<NNN>.json` in the kit folder (saved to `<hub>/inbox_meta/<person>_<NNN>.json`; skipped with `--meta`), then `accept_handin`. It prints:
   - `W00 PASS p/r - tell <person> to continue` or `W00 FAIL p/r - tell <person> to stop; planted cases wrong: ...`, and records the result in `<hub>/warmup_results/<person>.json`;
   - for a file: `REFUSED (reason)`, `REJECT (reasons)`, `HOLD (reasons)` or `READY_FOR_AUDIT -> needs audit: hub/hub audit <person> <NNN>`;
   - always `report: <path>`.
   **W00 gate.** A file is `REFUSED: no W00 PASS on record for <person> (<module>)`, before step 0 and with nothing unpacked, unless that module's hub has their W00 PASS (`warmup_results/<person>.json`; without that record, a PASS in `reports/<person>_W00.json` counts). `hub/hub warmup-record <person> --module M` writes the record from an existing W00 report.
   **Module check (step 1).** A hand-in whose `assignment.json` names another module than the hub's is REJECTed at step 1 (`module mismatch: ...`); accept it at its own module's hub. REJECT, not REFUSED: REFUSED stays reserved for a zip that does not match its pushed metadata.
3. **`hub/hub audit <person> <NNN>`** is a step machine like `kit next`. It prints the precision and coverage agent tasks (the `TASK.md` path and its text, verbatim) for your Claude; after each agent, `hub/hub done <person> <NNN> precision|coverage [--agent-id ID]` (the id feeds the audit leak scan). With both done, the next `hub/hub audit` applies the audit (same bar as `--apply-audit`; pass `--holds-cleared-by NAME` when steps 1-12 HOLD). If audit errors need root causes, it lists them and asks for them (or tells you to write `<hub WORK>/audit/<person>_<NNN>/root_causes.json`). When coverage candidates exist, it asks for your classification at `<hub>/coverage_classes/<person>_<NNN>.json` if it is missing, and with class-1 items it prints the coverage-review task (`hub/hub done ... review`) and applies the verdicts. It ends with `ACCEPTED (...)` or `REJECTED (n errors in N, rate x%)`.
4. **`hub/hub status [<person>]`** lists, per person, the W00 state and every assigned file: not submitted, submitted (metadata or inbox present, or the report's state), accepted, rejected or refused.

**Old assignments without `"module"`.** `hub/backfill_module.py <hub kit.toml> [--dry-run]` adds the hub's module to every assignment copy in that hub that lacks it, keeping `<name>.json.bak`. A teammate's old copy keeps working through their `kit.toml`; the hub's `assignment_sha_matches_hub` fact is False until they use the new copy (a fact, not a finding).

## 0. Publish a locked kit (before anyone starts)

1. Cut a snapshot that passes `kit/kit verify` and the tests. The dev kit fails verify today (GAPS.md G1).
2. Push it to `https://github.com/ayush0x01/datagen-toolset.git` `main` and tag it with its version (`kit-<sha12 of KIT.lock>`, `kit/submit.py:49-50`).
3. From that checkout, run `HUBENV .venv/bin/python hub/kit_version.py <HUB>/skill_versions`. It prints `kit-<sha12>` (`hub/kit_version.py:10-28`). Without this step, hub step 2 HOLDs every hand-in made with that version (`hub/accept.py:139-141`).

## Modules (28 Nov): Core HR, General Ledger, Absence Management

One kit serves all three modules. A person's module is fixed per kit folder and per WORK.

- **Selecting it.** `kit.toml` `[kit] module = "Core HR" | "General Ledger" | "Absence Management"` (default Core HR). `KIT_MODULE` in the environment overrides `kit.toml`; `KIT_TOML` points at another `kit.toml`. Code run from `WORK/_generator` reads `WORK/kit_module.txt`. Each module hub has its own `kit.toml` (for example `Adapter_GL_b1_20261127/hub/kit.toml`), and `HUBENV` must point at the hub of the module you are accepting.
- **Warm-ups.** `config/warmup/` (Core HR), `config/warmup_general_ledger/`, `config/warmup_absence_management/`. Score each person once per module with that module's `[hub] warmup_key_dir` and `warmup_catalog_slice` (§3); a PASS does not carry over to another module.
- **Conventions and prompts.** `conventions/CONVENTIONS.md` for every module, plus `conventions/CONVENTIONS_GL.md` (GL) or `conventions/CONVENTIONS_AB.md` (Absence). Module prompts are `generator/prompts/` (Core HR), `generator/prompts_general_ledger/` and `generator/prompts_absence_management/`. `hub/kit_version.py` builds the skill version from the module's prompt set and conventions, so run it once per module hub (`HUBENV` set to that hub) into that hub's `skill_versions/`.
- **Alias forms.** ON for Core HR (lexicon `config/alias_lexicon_corehr.json`). OFF for General Ledger and Absence Management until their lexicons exist (`MODULES[...]["lexicon"] = None`); their hubs keep `kind_floors` but no alias/synonym forms.
- **Argus writer rule (user rule 27 Nov).** `hub/assign.py` `ARGUS_GENRES` / `argus_writers`: `argus-base` writes only prose genres (policy, handbook, circular, manual, minutes, solution design, handover, e-mail, memo, letter), never xlsx or decks, tables at most 4 rows. Pass `--argus-share` between 0.10 and 0.20; it is a share of THIS draw (round(share x n) eligible files in draw order), never a corpus deficit. Everything else is Claude.

## 1. Person id and number range

- **Person id:** lowercase with no spaces, for example `tm-anna`. `hub assign` writes `<HUB>/assignments/<person>.json` and refuses to overwrite it (`hub/assign.py:101-103`). A teammate's second batch therefore needs a new id (`tm-anna-2`), following the s3a/s3b precedent. The id becomes `"person"` and `corpus_id = teamgen-<batch>-<person>` (`hub/assign.py:171`). `hub accept --person` must use the same id.
- **Numbers already taken:** `hub assign` never uses 001-099 or 900-999 (`hub/assign.py:41`), nor any number in an assignment under `--adir` (`hub/assign.py:105-106, 135`). Today `<HUB>/assignments` holds s1 101-121, s2 122-127, and s3/s3a/s3b 128-147.
- **Proposed scheme:** your own sessions keep 148-199. Each teammate gets a block of 100: the first teammate 200-299, the second 300-399, up to 800-899 (7 blocks). `--start` sets only the first number tried, and there is no upper bound, so keep `--files` within what is left in the block. At 100-150 documents a week per person, this space lasts only a few weeks (GAPS.md G15).

```sh
HUBENV .venv/bin/python hub/assign.py --person tm-anna --files 25 --pool <HUB>/pool.json \
    --batch b3 --start 200 --adir <HUB>/assignments [--earlier <HUB>/batch1_cells.json] [--argus-share 0.15]   # 0.10-0.20, prose genres only
```

The flags are verified at `hub/assign.py:179-185`. `--earlier` is needed only if you passed batch-1 cells for s1-s3. Check `files[-1].file_no` in the output so the last number stays inside the block.

## 2. Send the teammate

- `<HUB>/assignments/<person>.json`, which they copy to `work/assignment.json` (the kit reads it only there, `generator/kitpaths.py` `assignment()`). Only you create assignments.
- Their person id and branch name, `datagen/<person>`. Add their GitHub account as a **collaborator** on the repo so `kit submit` can push their metadata to that branch.
- The channel they send hand-in zips on (chat, mail, shared drive).
- The `.env` values (`PREFILL_27B_URL` is the full chat-completions URL, because the client posts to it as given, `generator/argus_client.py:81-87`). Send them only over a private channel.
- The model to run Claude Code with.

**27B caps.** Each person's kit allows `min(per-person, total)` in-flight calls, with a per-person default of 2. `endpoints.toml` sets `max_in_flight_total = 12`, or you can use `PREFILL_27B_MAX_IN_FLIGHT_PER_PERSON` / `_TOTAL` (`generator/endpoint.py:52-58`). The slots are lock files in each person's own `work/locks/endpoint` (`generator/endpoint.py:70-74`), so **the total is NOT enforced across machines.** Keep the number of active people (your own sessions included, since each WORK counts as one) times 2 at or below 12. That means at most 6 people at the default.

## 3. Warm-up (once per person and module)

After `W00`, the teammate runs `kit/kit submit W00`, sends you `<person>_W00.zip`, and the kit pushes `submissions/<person>/W00.json` to `datagen/<person>`. Accept it like any hand-in (§5): step 0 checks it against the metadata, unpacks it to `<inbox>/<person>/warmup/` (where step 4 of every later hand-in reads it), and scores it when `[hub] warmup_key_dir` and `warmup_catalog_slice` are set. With `hub/hub accept` (below) the result is also recorded in `<hub>/warmup_results/<person>.json`; tell the teammate to continue (PASS) or stop (FAIL). Their `kit next` opens file 1 once W00 is submitted, but `hub/hub accept` REFUSES every file of theirs until that module's hub has their W00 PASS. You can also score the unpacked labels by hand:

```sh
HUBENV .venv/bin/python hub/warmup_score.py <inbox>/<person>/warmup/blind/pass2/pass2_values.csv <[hub] warmup_key_dir> <[hub] warmup_catalog_slice>
```

The CLI takes `labels_csv key_dir catalog_slice`. Tell the teammate go or no-go.

## 4. HALTs and spend stops

The file state lives on the teammate's machine (`work/state/NNN.json`, `kit/steps.py:74-75`), so you cannot clear it from the hub. Send the exact command, which the teammate runs: `kit/kit clear NNN --by <you> [--reopen <step>]` or `kit/kit raise-budget NNN --by <you>` (`kit/kitcli.py:188-189`).

## 5. Accepting a hand-in

The repo is public (28 Nov): hand-ins never go into git. The teammate sends you `<person>_<NNN>.zip` by any channel; `kit submit` pushes only `submissions/<person>/<NNN>.json` (hashes, no content) to `datagen/<person>`. Take the metadata from the branch, never from the teammate's message:

```sh
git fetch origin datagen/<person>
git show FETCH_HEAD:submissions/<person>/<NNN>.json > <HUB>/meta/<person>_<NNN>.json
HUBENV .venv/bin/python hub/accept.py <path>/<person>_<NNN>.zip --person <person> --meta <HUB>/meta/<person>_<NNN>.json [--accepted-before N] [--audit-n 40|80]
```

Without `--meta`, `hub accept` looks for `submissions/<person>/<NNN>.json` in the kit checkout, then `<person>_<NNN>.json` or `submissions/<person>/<NNN>.json` next to the zip. Never merge `datagen/*` branches into `main`.

- **Step 0 (metadata check)** runs first. It checks the zip's sha256 and every file's sha256 against the metadata, mapping the role paths (`doc/document.<ext>`, `..._document...`, `redactedNNN...`) back to the real names with the same code the kit used (`kit/handin.py`), and checks entry names, the person and the file number. Any mismatch, or no metadata, gives the verdict **`REFUSED`** with the finding `step 0 REFUSED: REFUSED: hand-in does not match its pushed metadata` and the list of problems; nothing is unpacked, no later step runs, and `--apply-audit` also returns `REFUSED`. Ask the teammate to re-send the zip that `kit submit` wrote; never accept a zip that does not match.
- **Inbox.** A matching zip is unpacked into `[hub] inbox` from `kit.toml` (default `<HUB WORK>/inbox`), as `<inbox>/<person>/<NNN>/`, and steps 1-13 run unchanged on that folder. Its parent `<inbox>/<person>/` must hold `warmup/` from the W00 zip (§3). An inbox folder is never overwritten: if it exists and differs from the zip, move it away first. Keep the inbox where it is: the ledger stores the hand-in path (`hub/accept_audit.py`). An unpacked folder plus `--meta` is accepted the same way (the zip sha256 is then not checked).
- Verdicts are `REFUSED` (step 0), `REJECT`, `HOLD` or `READY_FOR_AUDIT`. The report goes to `<HUB>/reports/<person>_<NNN>.json` and `.md`.
- On `READY_FOR_AUDIT`, the command prints `LAUNCH precision|coverage ...` lines (`hub/accept.py:514-517`). Launch those audit agents yourself, against the approved spend.
- Step 14 (`--apply-audit`) produces ACCEPT. Accepted files go to `<HUB>/accepted/<person>_<NNN>/` (`hub/accept_audit.py:354`), the text goes to `<HUB>/accepted_texts/<person>_<NNN>.txt` (`hub/accept_audit.py:374-375`), and the ledger is `<HUB>/accepted_ledger.json` (`hub/accept_audit.py:381-382`).
- **Caution:** in my reproduction of the parser, the documented CLI form `hub/accept.py --apply-audit <folder> --person P` does not parse (GAPS.md G20). Run step 14 the way you did for s2, for example by calling `accept_audit.apply(folder, person, root_causes, holds_cleared_by, batch)` directly.

## Updates from the kit owner (27 Nov, after GAPS.md)

These replace the caveats above where they differ.

- **Warm-up gate (superseded 28 Nov, user).** There is no `kit/kit warmup-pass` any more. `kit/kit next` refuses every file except `W00` until W00 is SUBMITTED (`work/handin/<person>_W00.zip` and `submissions/<person>/W00.json` exist). The score gates at the hub: `hub/hub accept` REFUSES a file with `REFUSED: no W00 PASS on record for <person> (<module>)` unless `<hub>/warmup_results/<person>.json` says PASS (or, without that record, `reports/<person>_W00.json` holds a PASS). Hub-run persons set `[kit] warmup_gate = "off"` in their kit.toml; teammates keep the default (on).
- **HALT clearing and budget raises (G8).** Send the exact command; the kit logs `authorised_by: hub` in the file's state:
  `kit/kit clear NNN --by <your name> [--reopen <step>]` and `kit/kit raise-budget NNN --by <your name>`.
- **`--apply-audit` (G20) is fixed:** `hub/accept.py --apply-audit <folder> --person P [--root-causes rc.json] [--holds-cleared-by NAME]`.
- **Stage version check (G9):** hub step 2 now uses each stage's version stamp for every person; `person_snapshot` only fills unstamped stages.
- **Hand-in size (G3):** blind stage folders no longer carry the catalog copy. Measured on block-1 hand-ins: 7.4 MB → 0.8 MB (136), 8.3 → 1.6 MB (135), 10 → 1.6 MB (142).
- **Overlap before spend (G10):** each snapshot ships `config/accepted_shingles.json`, hashed 8-gram shingles (no plain text, no document names: opaque ids A0001.., H0001..) of the accepted texts of all three modules plus the held-out texts. Rebuild it inside the snapshot, before `kit lock`, at every snapshot (it is a locked config file):
  `.venv/bin/python hub/shingle_bank.py --accepted <CoreHR hub>/accepted_texts <CoreHR corpus>/s1/work/accepted_texts <GL hub>/work/accepted_texts <Absence hub>/work/accepted_texts [<CoreHR hub>/prior_texts] --heldout <[hub] eval_texts files the check step compares against> --out config/accepted_shingles.json`
  Never copy plain texts, `lexicon_work/`, `hub/skill_versions/` or the plain banned list into a snapshot.
- **Numbering (G15):** `hub/assign.py --start` must be in 101-899. `--end` defaults to the end of the start's block of 100. Teammates get blocks of 100 from 200 (200-299, 300-399, ...), at most 7.
- **Hand-ins in git (G2): superseded 28 Nov.** The repo is public, so `.gitignore` ignores all of `work/`; hand-ins come as zips and only `submissions/<person>/<NNN>.json` is pushed (§5).
- **Studio URL (28 Nov).** `hub/stage_upload.py` and `hub/upload_sheet.py` read the Studio profile URL from `STUDIO_URL` or `kit.toml` `[hub] studio_url` (empty default; they stop with an error when it is unset). Never commit it.
- **RAG profile (28 Nov).** `hub/upload_batch.py` and `hub/register_benchmark.py` read the RAG profile id from `RAG_PROFILE` or `kit.toml` `[hub] rag_profile` (empty default; they stop with an error when it is unset). Never commit it.

## Open items

- **Repo URL:** `https://github.com/ayush0x01/datagen-toolset.git`.
- **`.claude/settings.json`: decided NARROW (user, 28 Nov).** It ships in the snapshot and is in KIT.lock. The allow list covers the kit commands, the named helper scripts and the sandbox Read/Edit, with no broad wildcard; see `teammate/PROPOSED_settings_NOTES.md`. Any change to it needs a re-lock.
