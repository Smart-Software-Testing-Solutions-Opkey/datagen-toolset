# Prefill training documents: teammate guide

## What this is

This kit generates training documents for one of three modules (Core HR, General Ledger, Absence Management), each with an answer key, one file number at a time. Each file goes through a fixed sequence of steps (plan, write, render, blind readings, reviews, judge), and the kit, not you, decides which step comes next. Your project owner checks every hand-in centrally (`hub accept`).

**Do not change the method.** `KIT.lock` holds the sha256 of every prompt, script, catalog and config file. Every kit command first runs `kit verify`, and it refuses if anything changed (`kit/steps.py:116-120`). The hub compares each blind stage's prompt byte for byte, so a changed prompt or a hand-edited key gets the file rejected after you have already spent the tokens on it.

## Prerequisites

- macOS or Linux. On Windows, use WSL: the kit needs `os.getuid` and `fcntl`.
- **Python 3.12 exactly** (`kit doctor` checks this), plus git.
- **LibreOffice is REQUIRED** (the kit renders each docx to pages with it). Install it with `brew install --cask libreoffice`, or from the download at https://www.libreoffice.org/download/. `kit doctor` FAILs if `soffice` is neither on PATH nor at `/Applications/LibreOffice.app/Contents/MacOS/soffice`, and prints its version when present (`KIT_SOFFICE=<path>` overrides the search).
- Claude Code, signed in on an Ultra-class plan, using the model your owner names.
- From the project owner: the repo URL (`https://github.com/ayush0x01/datagen-toolset.git`), your **module**, your **person id**, your **assignment file**, and the three `.env` values. The `.env` values come over a private channel. Never put them in git or in chat.
- Network access to the 27B endpoint in your `.env`. The writer and judge steps call it.

## Setup (once)

Clone the kit under your home folder, never under `/tmp`. Then run the following from the kit folder:

```sh
git clone https://github.com/ayush0x01/datagen-toolset.git prefill-datagen-kit && cd prefill-datagen-kit
python3.12 -m venv .venv          # or, with uv: uv venv --python 3.12 .venv
.venv/bin/pip install -r requirements.txt    # or: uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env              # fill in PREFILL_27B_URL, PREFILL_27B_KEY, PREFILL_27B_MODEL; leave the cap lines commented
mkdir -p work && cp <your assignment file> work/assignment.json
printf '[kit]\nmodule = "General Ledger"\n' > kit.toml   # only if your module is not Core HR (see Modules)
kit/kit doctor                    # every line must be "ok" and the last line "doctor: OK"
```

`kit doctor` checks Python, every pinned package (installed version vs the pin in `requirements.txt`; `openpyxl` and `pdfplumber` must be pinned and match), LibreOffice, `.env` (it never shows the values), that `.env` is git-ignored, the paths, `kit verify`, and that a Claude Code transcript folder exists. If it reports a FAIL, send the FAIL line to the owner. Do not work around it.

## Modules

The kit is one code base for three modules. Your owner tells you which module you run; each assignment is for one module.

| Module | `kit.toml` `[kit] module =` | Warm-up (`W00`) | Conventions | Prompts | Alias forms |
|---|---|---|---|---|---|
| Core HR (default) | `"Core HR"` or no `kit.toml` | `config/warmup/` | `conventions/CONVENTIONS.md` | `generator/prompts/` | ON (`config/alias_lexicon_corehr.json`) |
| General Ledger | `"General Ledger"` | `config/warmup_general_ledger/` | `CONVENTIONS.md` + `conventions/CONVENTIONS_GL.md` | `generator/prompts_general_ledger/` | OFF until a GL lexicon exists |
| Absence Management | `"Absence Management"` | `config/warmup_absence_management/` | `CONVENTIONS.md` + `conventions/CONVENTIONS_AB.md` | `generator/prompts_absence_management/` | OFF until an Absence lexicon exists |

- **Selecting the module.** Put `[kit]` / `module = "<name>"` in `kit.toml` at the kit root (not a locked file). The environment variable `KIT_MODULE="<name>"` overrides `kit.toml` (`generator/kitpaths.py`). `KIT_TOML=<path>` points the kit at another `kit.toml`. An unknown name stops the kit with the list of valid ones. Keep one module per kit folder and per `work/`: do not switch the module while any file is part-way through.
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
| `WAIT  {"reason": "all steps done: ready to submit"}` | Run `kit/kit submit NNN`. For `W00` there is nothing to submit: push the warm-up instead (below) and wait for the owner's go. |
| `WAIT` after `kit run`, with "the endpoint did not answer" | Run the same `kit run` command again later. |
| `WAIT` with "spend stop" | Report it to the owner and go to the next file. |
| `HALT  {...}`, or `REFUSED  HALT: ...` | Stop this file. Send the owner the line word for word. Only the owner clears a HALT. |
| `REFUSED  <reason>` | Do exactly what it says (for example, relaunch the agent with the task text unchanged). For `kit verify failed` or `KIT ERROR`, stop and report. |
| `FAILED  {...}` | A validator re-opened an earlier step. Run `kit/kit next NNN`. If the line says `"kept"`, report it to the owner and move on to the next file. |

`kit/kit status NNN` shows a file's state. When the owner sends a `kit/kit clear ...` or `kit/kit raise-budget ...` command, run exactly that command and nothing else.

## Hand-in

`kit/kit submit NNN` writes `work/datagen/NNN/`. It refuses if that folder already exists. On the first submit it also writes `work/datagen/warmup/`. The `work/` folder is git-ignored, which is why the commands below use `add -f`. You run git yourself. Claude never does.

```sh
git checkout -b datagen/<person-id>            # once
git add -f work/warmup/pass2_values.csv        # after W00 only: lets the owner score your warm-up early
git add -f work/datagen                        # after each submit; never `git add work` or .env
git commit -m "<person-id>: hand-in NNN"
git push -u origin datagen/<person-id>
```

Kit updates: merge `origin/main` only when the owner says so, and only when none of your files is part-way through.

## Hard rules

- Never edit, move or delete locked files: `generator/`, `kit/`, `hub/`, `catalogs/`, `config/`, `conventions/`, `KIT.lock`, `.gitignore`, `.env.example`, `endpoints.toml`, `requirements.txt`, `.claude/settings.json` and `.claude/skills/`. Put personal Claude settings in `.claude/settings.local.json`.
- Never commit, print or paste `.env`. Do not raise the in-flight cap. The per-person cap is 2 calls.
- Never hand-edit plans, documents, answer keys, verdicts or `work/assignment.json`. The kit snapshots them and HALTs on any change it did not make.
- Blind steps run as separate sub-agents, with the task text passed unchanged. Never give an agent extra context, and never open a sandbox yourself.

## Usage expectation

Expect roughly **4-5M weighted Claude tokens per document** on an Ultra-class plan. That allows at most about **100-150 documents a week per person**. Stop when the owner's batch is done or your plan's limit is near.

## Settings and open items

- **Repo:** `https://github.com/ayush0x01/datagen-toolset.git` (open).
- **`.claude/settings.json` ships NARROW (user decision 28 Nov).** It is a locked file. It allows, without a prompt, only the kit's own commands (`kit/kit doctor|verify|status|next|run|done|submit` and the same through `.venv/bin/python kit/kitcli.py`), the named helper scripts the steps print (`run_pass2.py`, `intent_check.py`, and the exact `writers_v2` extract / render and `planner.validate` one-liners), and Read/Edit in the sandbox folder. There is no `.venv/bin/python *` wildcard, and `autoAllowBashIfSandboxed` is off, so any other command asks you first. Answer "no" to anything outside the kit's own commands, and never add allow rules to `.claude/settings.json`. If you need personal rules, put them in `.claude/settings.local.json`, which is not locked. See `teammate/PROPOSED_settings_NOTES.md`.
