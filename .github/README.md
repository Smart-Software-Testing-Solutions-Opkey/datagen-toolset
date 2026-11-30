# Prefill data-generation toolset

Generates **synthetic customer documents with catalog-exact answer keys** for three Oracle Fusion modules: Core HR, General Ledger and Absence Management. The data trains and evaluates the prefill extraction model. Each document is a realistic file a customer would upload: design packs, policy handbooks, e-mail threads, decision logs, registers, exports. Its answer key ("ground truth") says which catalog task, record, section and field every stated value belongs to, with a citation.

This README is the **entry point and the handover document**. It has every command, how the pipeline works, the quality bars, what we learned and what we'd do next.

| Who | Read | Runs |
|---|---|---|
| **Teammate** (generates documents) | this page, then `teammate/README.md` | `kit/kit …` |
| **Owner** (hands out work, accepts it) | this page, then `teammate/HUB_ONBOARDING.md` | `hub/hub …` (and `kit/kit` if they also generate) |
| **Maintainer** (changes the kit) | this page, §8 | `kit/kit lock`, tests, publish |

> This file lives in `.github/` on purpose. A root `README.md` is a locked kit file (`kit verify` checks it), so editing it would change the kit version. Edit this one freely.

---

## 1. Status (30 Nov 2026)

| Module | Accepted | Target | Notes |
|---|---|---|---|
| Core HR | 103 | 100 | 100 audited, plus 3 teammate files accepted **unaudited** (ledger verdict `ACCEPT_UNAUDITED`) |
| General Ledger | 21 | 100 | block 3 (files 321-330) in progress |
| Absence Management | 20 | 100 | block 3 (files 421-430) in progress |

- **Pooled audited precision:** about 99.7% (bar 99%).
- **Catalog-view mix across audited files:** names-only ~50%, full ~34%, mix ~16%. The target is 60:20:20, so new assignments lean to names-only and mix (`hub/assign.py` draws by deficit).
- **Teammates:** when one person generates two modules, give them one person id per module (e.g. `tm-anna-gl`, `tm-anna-ab`) and one kit folder per module. W00 metadata is stored per person, so one id across two modules collides.
- **Upload folders** waiting for the RAG upload sit in each module hub's `upload/` folder (`batch_NN_<date>_<module>/`).
- **Kit version:** this repo is at **kit-2a0f118f46c8**, the same cut the hubs generate with. It includes:
  - `generator/pii.py` for names-only planners;
  - transcript lookup by agent id;
  - a real-place exemption in the glued-word name check;
  - plan-wide held-out flags.

---

## 2. How a document is made

One document = one file number. The kit decides every step; nobody chooses the method.

```
assignment (owner) → plan → brief → write → render → checks
   → blind readings (A + B) → reconcile → blind review → emit key → negatives check
   → sweep → 27B spot-check (judge) → ledger → submit (zip + metadata)
   → owner: hub accept → precision audit (40/80 values) + coverage check → ACCEPTED / REJECTED
```

| Stage | Who | What it does |
|---|---|---|
| **Assignment** | owner, `hub/hub assign` | Picks the cells: format, genre, size, density, client industry and countries, writer (Claude, or the 27B "argus" on prose genres only), catalog view (names-only / full / mix). Drawn by deficit, so the corpus stays balanced. |
| **Plan** | Claude sub-agent | Designs the client and the facts (values, traps, distances, cross-references) from the catalog view it was given. |
| **Brief → write** | sub-agent (or 27B) | Writes the document from a business-language brief. **The writer never sees the catalog.** |
| **Render + checks** | scripts | Renders docx/xlsx/pdf/eml; checks that planned facts appear, names are invented, no held-out overlap, realism. |
| **Blind readings** | 2 sub-agents | Each reads the finished document against the catalog and builds a key, without seeing the plan (reader A may use the intent plan as a reading aid; reader B is fully blind). |
| **Reconcile + review** | script + blind sub-agent | Disagreements go to a blind reviewer; every decision quotes the document. |
| **Negatives, sweep, judge** | scripts + sub-agents + 27B | Planted traps must not be in the key; a sweep looks for missed values; the plain 27B spot-checks 40 values. |
| **Submit** | `kit/kit submit` | Zips the hand-in. Pushes **only** a metadata file of hashes to `datagen/<person>`. |
| **Accept + audit** | owner, `hub/hub` | Re-validates everything, then a separate auditor checks a random sample of values and a coverage reader looks for misses. |

**What each accepted document has:**
- the document;
- `NNN__<module>.json` (the answer key);
- `_sidecar.csv` (one row per value, with its citation: quote, location, character span, page / sheet + cell / e-mail number);
- `_negatives.csv` (planted traps);
- `_masked.csv` (values deliberately left out);
- `NNN_datacard.json` (how it was made).

---

## 3. Teammate: commands

### One-time setup (~30 min)

You need macOS or Linux (Windows: WSL), Python 3.12, git, **LibreOffice** (`brew install --cask libreoffice`) and Claude Code. From the owner you need:
- your **assignment file**;
- the three **`.env` values** for the 27B endpoint (private channel only);
- **collaborator access** to this repo.

```sh
git clone https://github.com/ayush0x01/datagen-toolset.git prefill-datagen-kit && cd prefill-datagen-kit
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                       # fill PREFILL_27B_URL, PREFILL_27B_KEY, PREFILL_27B_MODEL
mkdir -p work && cp <assignment file> work/assignment.json
kit/kit doctor                             # must end with "doctor: OK"
```

The assignment names the module, so no `kit.toml` is needed.

### Run

Start `claude` in the kit folder and say: **"Run my assigned prefill training files."** Claude does the warm-up `W00` first, then each file, repeating `kit/kit next NNN` and doing what it prints:

| The kit prints | Do |
|---|---|
| `SCRIPT kit run NNN <step>` | `kit/kit run NNN <step>`, then `kit/kit next NNN` |
| `AGENT …` | Launch one fresh sub-agent per label with the task file **verbatim**, then `kit/kit done NNN <step> --agent-id <id> --tokens <n>` |
| `DONE` / `FAILED` | `kit/kit next NNN` again (a `FAILED … "kept"` goes to the owner) |
| `WAIT … ready to submit` | `kit/kit submit NNN` |
| `WAIT … endpoint did not answer` | Retry later |
| `HALT …` | Stop the file; send the line to the owner |
| `REFUSED <reason>` | Do what it says; `kit verify failed` → tell the owner |

Other teammate commands:

```sh
kit/kit status NNN                         # where a file is
kit/kit done NNN <step> --agent-id <id> --tokens <n> --stopped "<what happened>"   # an agent refused or stopped: HALTs the file
kit/kit submit NNN                         # or W00: writes work/handin/<person>_<NNN>.zip and pushes the metadata
kit/kit submit NNN --push-only             # retry only the metadata push (after "NOT PUSHED")
kit/kit clear NNN --by <owner> [--reopen <step>]     # ONLY when the owner sends this exact command
kit/kit raise-budget NNN --by <owner>                # ONLY when the owner sends this exact command
```

**Hand-in:** send `work/handin/<person>_<NNN>.zip` to the owner by any channel. Documents and answer keys never go into git; the repo is public.

**Warm-up:** after `kit/kit submit W00`, file 1 opens at once. The owner scores the warm-up and tells you to continue or stop.

**Rules:**
- Never edit locked files, plans, documents, keys or `work/assignment.json`.
- Blind steps run as separate sub-agents with the task text unchanged.
- Only `kit submit` runs git.
- Never commit or paste `.env`.

---

## 4. Owner: commands

### One-time setup

1. Clone and set up as above.
2. Keep the hub folders (one per module: pool, assignments, inbox, accepted, reports, upload, the private warm-up keys and held-out lists) **outside the repo**, on the owner's machine.
3. `cp hub.local.toml.example hub.local.toml` (git-ignored), then fill it in:

```toml
owner = "<your name>"
remote = "origin"
[modules]
corehr  = "/path/to/CoreHR hub/kit.toml"
core_hr = "/path/to/CoreHR hub/kit.toml"
gl      = "/path/to/GL hub/kit.toml"
absence = "/path/to/Absence hub/kit.toml"
```

### The four commands

```sh
hub/hub assign <module> <person> <files> [--view full|names_only|mix] [--batch B] [--start N]
                                   # e.g. hub/hub assign gl tm-anna 5 → send the printed assignment file
hub/hub accept <path>/<person>_<NNN>.zip      # fetches the metadata from datagen/<person>, checks, unpacks, runs checks
hub/hub audit <person> <NNN>                  # step machine: prints audit agent tasks; run, then:
hub/hub done <person> <NNN> precision|coverage|review --agent-id <id>
hub/hub audit <person> <NNN>                  # applies → ACCEPTED / REJECTED
hub/hub status [<person>]                     # W00 state + every assigned file's state
```

`hub/hub accept` prints one of the following, always with the report path:

| Result | Meaning / action |
|---|---|
| `W00 PASS p/r - tell <person> to continue` | warm-up passed |
| `W00 FAIL … planted cases wrong: …` | tell them to stop; read the report |
| `REFUSED (… metadata …)` | the zip doesn't match its pushed hashes; ask for the zip `kit submit` wrote |
| `REFUSED: no W00 PASS on record` | their warm-up hasn't passed for this module |
| `HOLD (reasons)` | check; then `hub/hub audit … --holds-cleared-by <you>` |
| `REJECT (reasons)` | out; a fix needs a new hand-in and a fresh audit |
| `READY_FOR_AUDIT` | run `hub/hub audit <person> <NNN>` |

Easiest: open Claude Code in the clone and say *"Run `hub/hub audit <person> <NNN>` and do what it prints."*

**Other owner commands:**

```sh
hub/hub accept <zip> --module <m>             # when a person has work in two hubs
hub/hub accept <zip> --audit-n 80             # larger sample (a contributor's first files)
hub/hub warmup-record <person> --module <m>   # record a W00 result from an existing report
KIT_TOML=<hub>/kit.toml .venv/bin/python hub/assign.py --person P --files N --pool <hub>/pool.json \
    --adir <hub>/assignments --argus-share 0.15          # argus writer share (0.10-0.20, prose genres only)
KIT_TOML=<hub>/kit.toml .venv/bin/python hub/backfill_module.py <hub>/kit.toml [--dry-run]   # add "module" to old assignments
KIT_TOML=<hub>/kit.toml .venv/bin/python hub/upload_batch.py …   # build an upload folder from accepted files
```

**Limits to respect:**
- **27B endpoint:** 2 calls in flight per person and 12 in total. The total is not enforced across machines, so keep **at most 6 people** generating at once.
- **Person ids:** lowercase, no spaces (`tm-anna`). A second batch for the same person gets a new id (`tm-anna-2`), because an assignment file is never overwritten.
- **File numbers:** teammates get blocks of 100 (200-299, 300-399, … up to 899).

---

## 5. Quality bars (the hub enforces these)

- **Precision audit:**
  - a random sample of 40 values per file (80 for a contributor's first files, new cell types or after a HOLD);
  - **at most 1 error per 40 audited values** per file, and **≥99% pooled**;
  - real audit errors are masked out of the key;
  - quote-only findings (right value, wrong citation) are counted and the citation fixed, never masked;
  - findings that apply a written convention don't count.
- **Coverage:**
  - a separate reader looks for stated values the key missed;
  - confirmed misses (class 1) go to a blind review and are added;
  - the corrected coverage bar is **0.97**.
- **A rejected file** re-enters only with a key fix **and a fresh audit** (a new seed).
- **Conventions:** `conventions/CONVENTIONS.md` (all modules), plus `CONVENTIONS_GL.md` / `CONVENTIONS_AB.md`. The essentials:
  - a value is in the key only if the document **states** it;
  - superseded decisions give way to the later dated one;
  - open, TBC or undecided requests are excluded;
  - a bare mention is not a record;
  - a country comes only from a stated country, state/province or legal suffix, never from a city;
  - a code defined with a name: the code goes to Code, the long name to Name.
- **Held-out protection:**
  - the held-out test documents' names and texts must never appear in training data;
  - the kit ships only **hashed** lists and shingles;
  - the hub re-checks with the plain lists, which are owner-only and never in this repo.

---

## 6. What we learned

**Cost and throughput**
- **About 1.0-1.1M Claude tokens per accepted file:**
  - ~0.8M to generate: plan 16%, write 11%, blind readings 42%, reconcile/review 13%, sweep/judge 18%;
  - ~0.25M for the hub audit.
  - **About three quarters of the cost is the answer key.**
- **Critical path: 70-90 min per file** with no fix rounds. Typical step times (median): plan 11 min, writer 9, readings 16, review 6, sweep 6, audits 3-5.
- **The 5-hour usage window is the real limit**, not only the weekly one.
  - One account's window held about 3-4M tokens of agent work, so ~3 files per window and **~12-15 files a day** for one account.
  - Running 9 agents at once burned the window and killed all 9 mid-run. **Keep ≤6 agents in flight.**
- **Orchestrator overhead is the biggest hidden cost.** In one measured window only ~1M of ~3-4M went to agents; the rest went to the orchestrating session's own long context and to agents killed by the limit. Restart the orchestrator from a handoff file when its context gets long.
- **Teammates are the throughput lever:** each brings their own usage window. 2 teammates ≈ 4 days for 160 files; 4 ≈ 2.5 days. The owner's audits (~0.25M per file) then become the bottleneck.

**Quality**
- **Blind readings are what make the key trustworthy.** Writers drop or reword planned facts on most files, so never use the plan as the answer key.
- **Names-only planners spread thin at first** (1-2 facts per record). A depth rule fixed it: no identity-only records, a mean of ≥4 facts per record.
- **The 27B writer truncates long tables.** It is used only on prose genres with tables of ≤4 rows, at 10-20% of a batch.
- **Warm-ups catch setup problems,** but a warm-up key can be wrong too. Our first one failed a teammate because of a key error; re-check the key before blaming the person.
- **Banned-name checks give false positives on glued text** (a signature line running into the next line, "MexicoTres"). Check list membership before reopening a file. Real places and common words are exempt.
- **Requests without a recorded decision** ("X asked that staff can upload…") are undecided. They must be planted as traps or masked, never kept as values. The sweep and the judge both missed one of these once.
- **Byte-verbatim agent launches matter.** One extra blank line made the kit refuse a planner's output. Check each launch's first message against its task file.

**Process**
- **Public repo:** hand-ins travel as zips and only hash metadata is pushed. Never put hub data, plain held-out lists, warm-up keys, internal URLs or ids into this repo.
- **Our own workers vs teammates:** the warm-up gate is for teammates. In-house workers satisfy it by submitting their passed warm-up (`kit submit W00`) instead of switching the gate off.
- **Unaudited intake** (files made outside the kit) can be accepted by owner decision as `ACCEPT_UNAUDITED`, after the model-free checks: re-extraction, closed options vs the catalog, literal values present in the text, held-out screen, renumbering. Keep them filterable.

---

## 7. Suggestions for the next owner

1. **Keep this repo on the generation cut.** Publish every new cut (§8) before handing out assignments made with it.
2. **Script the orchestration.** A small driver that launches agents with the task text byte-verbatim, collects them and advances `kit next` would recover most of the orchestrator overhead, with no quality risk. Highest value, lowest risk.
3. **Onboard 2-4 teammates** for GL and Absence (about 160 files remain). Plan the audit capacity on the owner's side, or let a second trusted person run audits.
4. **Test batched readings before adopting them.** One reader labelling ~5 documents would cut reading cost by an estimated 30-40% (10-15% of the total), but risks cross-document contamination. A/B on 5 documents; adopt only if audit precision and coverage hold.
5. **Plan screens before writing.** Catch banned or held-out tokens and thin plans at plan collect, where a fix costs ~5-10 minutes, not after the writer and the readings.
6. **Keep the bars.** Precision ≤1/40 per file and ≥99% pooled, coverage ≥0.97, fresh audits for re-entries. Don't skip blind readings to save tokens.
7. **After each RAG upload,** run the upload-dependent steps queued in each hub's `pending_upload.json`: chunk dump, linking RAG page/sheet/cell fields, the model-free row builder, teacher byte-checks. These turn accepted documents into training rows.

---

## 8. Maintainer: changing and publishing the kit

```sh
.venv/bin/python -m pytest -q                 # all tests must pass (hub-data tests skip on machines without the hub)
kit/kit lock                                  # writes KIT.lock (sha256 of every locked file)
kit/kit verify                                # must print "kit verify: OK"
```

1. **Rebuild the shingle bank** before locking (hashed 8-gram shingles of all accepted texts plus held-out texts):
   `.venv/bin/python hub/shingle_bank.py --accepted <accepted_texts dirs…> --heldout <held-out texts> --out config/accepted_shingles.json`
2. **Copy only the published file set** into a clone of this repo: `generator/`, `kit/`, `hub/*.py`, `catalogs/`, `config/`, `conventions/`, `teammate/`, `tests/`, `.claude/` and the root files. Never copy hub data, `lexicon_work/`, `hub/skill_versions/`, plain banned lists, or anything with internal URLs or ids.
3. **In that clone:** run `kit/kit verify` and the tests, then commit and push to `main`.
4. **Register the version in every module hub**, or hand-ins made with it HOLD:
   `KIT_TOML=<hub>/kit.toml .venv/bin/python hub/kit_version.py <hub>/skill_versions`
5. **Tell teammates** to `git pull` when none of their files is part-way through. Running agents always finish on the version they started with.

**Docs that are not locked** (edit without a new kit version): `.github/README.md` (this file), `teammate/README.md`, `teammate/HUB_ONBOARDING.md`, `teammate/GAPS.md`, `teammate/CLAUDE.md`.

## Repo map

```
kit/            kit/kit step machine (teammates)        hub/        hub/hub + accept, audit, assign, upload (owner)
generator/      pipeline stages + module prompts        catalogs/   the three module catalogs
config/         compact catalogs, lexicon, hashed lists, warm-up docs (no keys), quotas
conventions/    labelling conventions                   teammate/   teammate guide, owner guide, open gaps
tests/          test suite                              KIT.lock    sha256 of every locked file
```
