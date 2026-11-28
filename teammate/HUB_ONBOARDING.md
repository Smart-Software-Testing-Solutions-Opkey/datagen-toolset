# Owner guide: handing out work and accepting it

You (the owner) hand out assignments and accept the zips teammates send you. The tool for both is `hub/hub`, run from your own clone of the repo. Teammates use `kit/kit` (see `teammate/README.md`) and never run `hub/hub`.

## The flow at a glance

```
hub/hub assign  →  send assignment.json  →  teammate runs W00 + files, kit/kit submit
                →  teammate sends <person>_<NNN>.zip  →  hub/hub accept <zip>  →  (hub/hub audit) → ACCEPTED
```

Documents and answer keys reach you only as zips. GitHub holds only each hand-in's metadata (hashes) on the branch `datagen/<person>`, and `hub/hub accept` checks every zip against it.

## Setup (once)

1. Clone the repo and set it up as in the teammate README: venv, `.env`, `kit/kit doctor`. You can generate files from the same clone.
2. Copy `hub.local.toml.example` to `hub.local.toml` at the kit root. It is git-ignored; never commit it.
3. Fill it in. Each module points at its hub's `kit.toml`; the hub folders, with their pool, assignments, accepted files and reports, live outside the repo:

```toml
owner = "<your name>"
remote = "origin"

[modules]
corehr = "/path/to/CoreHR hub/kit.toml"
core_hr = "/path/to/CoreHR hub/kit.toml"
gl = "/path/to/GL hub/kit.toml"
absence = "/path/to/Absence hub/kit.toml"
```

## The commands

### 1. Give out work: `hub/hub assign`

```sh
hub/hub assign <module> <person> <files> [--view full|names_only|mix] [--batch B] [--start N]
# e.g.  hub/hub assign gl tm-anna 5
```

It prints `ASSIGNED … / send it: save as work/assignment.json` and the file's path.

- **Defaults:**
  - the batch is `<person>-<YYYYMMDD>`;
  - numbers come from the next free block of 100 (200-299, 300-399, … up to 899) in that hub;
  - the catalog view follows the corpus 60:20:20 balance unless you pass `--view`.
- **A second batch for the same person needs a new id** (`tm-anna-2`), because an assignment file is never overwritten.
- The assignment names its module, so the teammate needs no `kit.toml`.

**Send the teammate:**
- the assignment file;
- the three `.env` values, privately;
- the model to use;
- the channel for zips.

Also add their GitHub account as a **collaborator** on the repo.

### 2. Accept a hand-in: `hub/hub accept`

```sh
hub/hub accept <path>/<person>_<NNN>.zip
```

From the zip name it finds the person, the file and the module. It fetches the metadata from `datagen/<person>`, checks the zip against it, unpacks the zip to the hub inbox and runs the checks. It always prints the report path, plus one of:

| Result | What to do |
|---|---|
| `W00 PASS p/r - tell <person> to continue` | Tell them to carry on. |
| `W00 FAIL p/r - tell <person> to stop; planted cases wrong: …` | Tell them to stop; look at the report before they spend more. |
| `REFUSED (zip does not match its pushed metadata)` | Ask them to re-send the zip `kit submit` wrote. Never accept a mismatched zip. |
| `REFUSED: no W00 PASS on record for <person> (<module>)` | Their warm-up hasn't passed at this module's hub yet. |
| `HOLD (reasons)` | Check the reasons; once cleared, run `hub/hub audit <person> <NNN> --holds-cleared-by <you>`. |
| `REJECT (reasons)` | The file is out. A fix needs a new hand-in and a fresh audit. |
| `READY_FOR_AUDIT -> needs audit: hub/hub audit <person> <NNN>` | Go to step 3. |

Options:
- `--module` when one person has assignments in two hubs;
- `--audit-n 80` for a contributor's first files (the larger sample).

### 3. Audit a file: `hub/hub audit`

It works like `kit/kit next`: run it, do what it prints, run it again. Easiest is to open Claude Code in your clone and say: *"Run `hub/hub audit <person> <NNN>` and do what it prints."*

```sh
hub/hub audit <person> <NNN>                                  # prints the precision + coverage agent tasks
hub/hub done <person> <NNN> precision --agent-id <id>         # after each agent
hub/hub done <person> <NNN> coverage --agent-id <id>
hub/hub audit <person> <NNN>                                  # applies the audit
```

- **Root causes:** if any audit errors need one, it asks you (or names the `root_causes.json` to write).
- **Coverage candidates:** it asks for their classes at `<hub>/coverage_classes/<person>_<NNN>.json`. Class-1 items get a review task: run it, then `hub/hub done … review`.
- **The result:**
  - `ACCEPTED (n errors in N, coverage c)` puts the file in `<hub>/accepted/`.
  - `REJECTED (n errors in N, rate x%)`: the bar is at most 1 error per 40 audited values.

### 4. See where things are: `hub/hub status`

```sh
hub/hub status [<person>]
```

Per person it shows the W00 state and every assigned file: not submitted, submitted, accepted, rejected or refused.

## When a teammate is stuck

The file state lives on the teammate's machine, so send them the exact command to run:
- **After a HALT:** `kit/kit clear NNN --by <you> [--reopen <step>]`.
- **After a spend stop:** `kit/kit raise-budget NNN --by <you>`.

**27B endpoint:** each person may have 2 calls in flight, and the shared total is 12. The total is not enforced across machines, so keep at most **6 people** (your own sessions included) generating at once.

## Publishing a new kit version (maintainer)

1. Cut it in the dev kit:
   - rebuild `config/accepted_shingles.json` with `hub/shingle_bank.py` over all accepted texts plus the held-out texts;
   - run `kit/kit lock`, `kit/kit verify` and the tests.
2. Copy the published file set into a clone of the repo. Never copy hub data, `lexicon_work/`, `hub/skill_versions/`, plain banned lists or anything with internal URLs or ids.
3. Verify and test in that clone, then push to `main`.
4. Register the version in each module's hub. Until you do, hand-ins made with it HOLD.
   ```sh
   KIT_TOML=<hub>/kit.toml .venv/bin/python hub/kit_version.py <hub>/skill_versions
   ```
5. Tell teammates to `git pull` when none of their files is part-way through.

## Advanced (direct scripts)

`hub/hub` wraps these scripts; call them directly only for what it doesn't expose. Prefix each with `KIT_TOML=<hub>/kit.toml`.

| Need | Command |
|---|---|
| assign with an argus share or batch-1 cells | `.venv/bin/python hub/assign.py --person P --files N --pool <hub>/pool.json --adir <hub>/assignments --argus-share 0.15 [--earlier cells.json]` (argus: 0.10-0.20, prose genres only) |
| accept with an explicit metadata file | `hub/hub accept <zip> --meta <file>` |
| score a warm-up by hand | `.venv/bin/python hub/warmup_score.py <pass2_values.csv> <[hub] warmup_key_dir> <[hub] warmup_catalog_slice>` |
| record a W00 result from an existing report | `hub/hub warmup-record <person> --module <m>` |
| add `"module"` to old assignments | `.venv/bin/python hub/backfill_module.py <hub>/kit.toml [--dry-run]` |
| apply an audit by hand | `.venv/bin/python hub/accept.py --apply-audit <folder> --person P [--root-causes rc.json] [--holds-cleared-by NAME]` |

The hub's own private settings go in that hub's `kit.toml` `[hub]` or in the environment, never in the repo:
- `studio_url` / `STUDIO_URL` and `rag_profile` / `RAG_PROFILE` (for the upload helpers);
- `warmup_key_dir` and `warmup_catalog_slice` (warm-up scoring).
