# Prefill training documents: teammate guide

## What this is

This kit generates training documents for one of three modules (Core HR, General Ledger, Absence Management), each with an answer key, one file number at a time. Each file goes through a fixed sequence of steps (plan, write, render, blind readings, reviews, judge), and the kit, not you, decides which step comes next. Your project owner checks every hand-in centrally (`hub accept`).

**Do not change the method.** `KIT.lock` holds the sha256 of every prompt, script, catalog and config file. Every kit command first runs `kit verify`, and it refuses if anything changed (`kit/steps.py:116-120`). The hub compares each blind stage's prompt byte for byte, so a changed prompt or a hand-edited key gets the file rejected after you have already spent the tokens on it.

## Prerequisites

- macOS or Linux. On Windows, use WSL: the kit needs `os.getuid` and `fcntl`.
- **Python 3.12 exactly** (`kit doctor` checks this), plus git.
- **LibreOffice is REQUIRED** (the kit renders each docx to pages with it). Install it with `brew install --cask libreoffice`, or from the download at https://www.libreoffice.org/download/. `kit doctor` FAILs if `soffice` is neither on PATH nor at `/Applications/LibreOffice.app/Contents/MacOS/soffice`, and prints its version when present (`KIT_SOFFICE=<path>` overrides the search).
- Claude Code, signed in on an Ultra-class plan, using the model your owner names.
- From the project owner: the repo URL (`https://github.com/ayush0x01/datagen-toolset.git`), your **module**, your **person id**, your **assignment file** (`assignment.json`), and the three `.env` values. The `.env` values come over a private channel. Never put them in git or in chat.
- **Assignments come only from the owner.** The owner runs `hub/assign.py` and sends you `assignment.json`; you copy it to `work/assignment.json`, where the kit reads it (`generator/kitpaths.py` `assignment()`). Never create or edit an assignment yourself.
- **Push access:** the owner adds your GitHub account as a collaborator on the repo. `kit submit` pushes a small metadata file to your branch `datagen/<person-id>`; without access it still finishes (see Hand-in).
- Network access to the 27B endpoint in your `.env`. The writer and judge steps call it.

## Setup (once)

Clone the kit under your home folder, never under `/tmp`. Then run the following from the kit folder:

```sh
git clone https://github.com/ayush0x01/datagen-toolset.git prefill-datagen-kit && cd prefill-datagen-kit
python3.12 -m venv .venv          # or, with uv: uv venv --python 3.12 .venv
.venv/bin/pip install -r requirements.txt    # or: uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env              # fill in PREFILL_27B_URL, PREFILL_27B_KEY, PREFILL_27B_MODEL; leave the cap lines commented
mkdir -p work && cp <your assignment file> work/assignment.json   # it names your module (see Modules)
kit/kit doctor                    # every line must be "ok" and the last line "doctor: OK"
```

`kit doctor` checks Python, every pinned package (installed version vs the pin in `requirements.txt`; `openpyxl` and `pdfplumber` must be pinned and match), LibreOffice, `.env` (it never shows the values), that `.env` is git-ignored, the paths, `kit verify`, and that a Claude Code transcript folder exists. If it reports a FAIL, send the FAIL line to the owner. Do not work around it.

## Modules

The kit is one code base for three modules. **The module comes from your assignment**: `work/assignment.json` names it (`"module"`), so you need no `kit.toml`. Each assignment is for one module.

| Module | `"module"` in the assignment | Warm-up (`W00`) | Conventions | Prompts | Alias forms |
|---|---|---|---|---|---|
| Core HR | `"Core HR"` | `config/warmup/` | `conventions/CONVENTIONS.md` | `generator/prompts/` | ON (`config/alias_lexicon_corehr.json`) |
| General Ledger | `"General Ledger"` | `config/warmup_general_ledger/` | `CONVENTIONS.md` + `conventions/CONVENTIONS_GL.md` | `generator/prompts_general_ledger/` | OFF until a GL lexicon exists |
| Absence Management | `"Absence Management"` | `config/warmup_absence_management/` | `CONVENTIONS.md` + `conventions/CONVENTIONS_AB.md` | `generator/prompts_absence_management/` | OFF until an Absence lexicon exists |

- **Selecting the module.** The assignment decides (`generator/kitpaths.py`). `kit.toml` (`[kit]` / `module = "<name>"`, not a locked file) and `KIT_MODULE="<name>"` are optional local overrides that must AGREE with the assignment: if they disagree, every kit command stops with `assignment says X, kit.toml says Y`. With no source at all (no assignment module, no `kit.toml`, no `KIT_MODULE`) the kit stops and asks for the assignment; there is no default module. An older assignment without `"module"` still works through `kit.toml`. An unknown name stops the kit with the list of valid ones. Keep one module per kit folder and per `work/`: do not switch the module while any file is part-way through.
- **Warm-up per module.** `W00` uses the module's warm-up folder above, and the owner scores it once per person and module. A PASS for one module does not open another.
- **Module config.** The catalog (`catalogs/<Module>.json`) and the config files with the module suffix (for example `config/fields_in_use_general_ledger.json`) are picked automatically. Never copy or rename them.
- **Alias forms.** Core HR plans include alias/synonym forms from `config/alias_lexicon_corehr.json`. General Ledger and Absence Management have no lexicon yet, so alias forms are OFF there. That is expected, not a fault.
- **Writers.** Your assignment names each file's writer. `argus-base` (the 27B endpoint) writes only prose genres (policy, handbook, circular, manual, minutes, solution design, handover, e-mail, memo, letter), never spreadsheets (xlsx) or decks, with tables of at most 4 rows, on 10-20% of an assignment (`hub/assign.py` `ARGUS_GENRES` / `argus_writers`). Every other file is written by Claude. Do not change a file's writer.

## The run loop

Start `claude` in the kit folder and say: *"Run my assigned prefill training files."* The kit's skill (`.claude/skills/prefill-datagen/SKILL.md`) holds the runbook. Do the warm-up `W00` first, then the files in the order of your assignment. For each file, Claude repeats:

```sh
kit/kit next NNN
```

Always type `kit/kit`. The kit prints `kit ...` but there is no `kit` on PATH. `kit next` prints exactly one of these (`kit/kitcli.py:135-147`):

| Printed | What to do |
|---|---|
| `SCRIPT  kit run NNN <step>` | Run `kit/kit run NNN <step>`, then `kit/kit next NNN` again. |
| `DONE  {...}` | Run `kit/kit next NNN`. |
| `AGENT` + `label ...: launch ONE sub-agent whose prompt is the full text of <file>` | Launch one fresh **general-purpose** sub-agent per label (not a fork). Its prompt is the whole file, verbatim, with nothing added. Then run `kit/kit done NNN <step> --agent-id <id> --tokens <total_tokens>`. |
| The agent refused, hit a safety classifier, or stopped partway | Run `kit/kit done NNN <step> --agent-id <id> --tokens <n> --stopped "<what happened>"`. This HALTs the file. Never relaunch the agent. |
| `WAIT  {"reason": "all steps done: ready to submit"}` | Run `kit/kit submit NNN` (for the warm-up: `kit/kit submit W00`; file 1 opens once it is submitted). See Hand-in. |
| `WAIT` after `kit run`, with "the endpoint did not answer" | Run the same `kit run` command again later. |
| `WAIT` with "spend stop" | Report it to the owner and go to the next file. |
| `HALT  {...}`, or `REFUSED  HALT: ...` | Stop this file. Send the owner the line word for word. Only the owner clears a HALT. |
| `REFUSED  <reason>` | Do exactly what it says (for example, relaunch the agent with the task text unchanged). For `kit verify failed` or `KIT ERROR`, stop and report. |
| `FAILED  {...}` | A validator re-opened an earlier step. Run `kit/kit next NNN`. If the line says `"kept"`, report it to the owner and move on to the next file. |

`kit/kit status NNN` shows a file's state. When the owner sends a `kit/kit clear ...` or `kit/kit raise-budget ...` command, run exactly that command and nothing else.

## Hand-in

The repo is **public**, so your documents and answer keys never go into git. A hand-in travels as a zip, to the owner, by any channel. Only a small metadata file of hashes is pushed.

`kit/kit submit NNN` does all of it:

1. Writes the hand-in folder `work/datagen/NNN/`, as before. It refuses if that folder already exists.
2. Zips it to `work/handin/<person>_<NNN>.zip`. The zip is deterministic: sorted entries, fixed timestamps.
3. Writes `submissions/<person>/<NNN>.json` at the kit root. This is the public metadata: person, file number, batch, assignment id and the sha256 of your `assignment.json`, module, catalog view, kit version, UTC time, total token spend, steps passed, warm-up status, the zip's sha256, and the sha256 of every file in the zip. File names carrying the document title or the client's name are replaced by roles (`doc/document.docx`, `key/<NNN>__core_hr.json`, `blind/review/review_verdicts.json`, ...). It holds no document text, no values, no title and no client name.
4. Runs git for that ONE file only. It commits `submissions/<person>/<NNN>.json` in a temporary worktree and pushes it to the branch `datagen/<person>` (`git push origin HEAD:refs/heads/datagen/<person>`). It never stages anything else (never `work/`, never `.env`), never uses `git add -A`, and never touches `main` or your checkout.

For the warm-up, `kit/kit submit W00` works the same way: a zip of `work/warmup/pass2_values.csv` (`work/handin/<person>_W00.zip`) plus `submissions/<person>/W00.json`. Send the zip. `kit next` opens file 1 as soon as both exist; the owner scores the warm-up and tells you to continue or to stop, and no file of yours is accepted at the hub until your W00 has passed there.

**Then send the zip** (`work/handin/<person>_<NNN>.zip`) to the owner by any channel the owner names (chat, mail, shared drive). The owner checks it against the pushed metadata; a zip that differs from its metadata in any byte is REFUSED.

**If the push fails** (no network, no access, no remote, or the Claude Code sandbox blocks it), `kit submit` prints `NOT PUSHED`, the reason, and the exact retry commands, and still exits 0 with `zip is valid; send it to the owner`. The zip and the metadata stay valid. Send the zip anyway, and run the printed retry from your own terminal when you can, normally:

```sh
kit/kit submit NNN --push-only
```

You need push access: ask the owner to add you as a collaborator on the repo. Never push anything else, and never `git add` `work/` or `.env`. Leave `submissions/` untracked in your checkout; `kit submit` handles it.

Kit updates: merge `origin/main` only when the owner says so, and only when none of your files is part-way through.

## Hard rules

- Never edit, move or delete locked files: `generator/`, `kit/`, `hub/`, `catalogs/`, `config/`, `conventions/`, `KIT.lock`, `.gitignore`, `.env.example`, `endpoints.toml`, `requirements.txt`, `.claude/settings.json` and `.claude/skills/`. Put personal Claude settings in `.claude/settings.local.json`.
- Never commit, print or paste `.env`. Do not raise the in-flight cap. The per-person cap is 2 calls.
- Only `kit submit` runs git (it commits and pushes only `submissions/<person>/<NNN>.json`). Claude never runs any other git command.
- Never hand-edit plans, documents, answer keys, verdicts or `work/assignment.json`. The kit snapshots them and HALTs on any change it did not make.
- Blind steps run as separate sub-agents, with the task text passed unchanged. Never give an agent extra context, and never open a sandbox yourself.

## Usage expectation

Expect roughly **4-5M weighted Claude tokens per document** on an Ultra-class plan. That allows at most about **100-150 documents a week per person**. Stop when the owner's batch is done or your plan's limit is near.

## Settings and open items

- **Repo:** `https://github.com/ayush0x01/datagen-toolset.git` (open).
- **`.claude/settings.json` ships NARROW (user decision 28 Nov).** It is a locked file. It allows, without a prompt, only the kit's own commands (`kit/kit doctor|verify|status|next|run|done|submit` and the same through `.venv/bin/python kit/kitcli.py`), the named helper scripts the steps print (`run_pass2.py`, `intent_check.py`, and the exact `writers_v2` extract / render and `planner.validate` one-liners), and Read/Edit in the sandbox folder. There is no `.venv/bin/python *` wildcard, and `autoAllowBashIfSandboxed` is off, so any other command asks you first. Answer "no" to anything outside the kit's own commands, and never add allow rules to `.claude/settings.json`. If you need personal rules, put them in `.claude/settings.local.json`, which is not locked. See `teammate/PROPOSED_settings_NOTES.md`.
