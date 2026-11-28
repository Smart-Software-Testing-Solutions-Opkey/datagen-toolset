# Prefill training documents: teammate guide

You generate training documents (each with an answer key) for one module: Core HR, General Ledger or Absence Management. The owner gives you an assignment. You run it with Claude Code, then hand each finished file to the owner as a zip. The kit decides every step; you never choose the method.

**Owner?** See `teammate/HUB_ONBOARDING.md`. Teammates never run `hub/hub`.

## The flow at a glance

```
owner sends assignment.json  →  you run W00 (warm-up), then each file  →  kit/kit submit NNN
                              →  you send work/handin/<person>_<NNN>.zip to the owner (any channel)
```

`kit/kit submit` also pushes a small metadata file of hashes to GitHub. Your documents and answer keys never go into git: the repo is public.

## What you need

- macOS or Linux (Windows: WSL), **Python 3.12**, git.
- **LibreOffice**: `brew install --cask libreoffice`, or https://www.libreoffice.org/download/.
- Claude Code on an Ultra-class plan, with the model the owner names.
- From the owner:
  - your **assignment file**;
  - the three **`.env` values** (over a private channel; never in git or chat);
  - **collaborator access** to the repo (so your metadata can be pushed);
  - the channel to send zips on.

## Setup (once, ~30 min)

Clone under your home folder (not `/tmp`), then from the kit folder:

```sh
git clone https://github.com/ayush0x01/datagen-toolset.git prefill-datagen-kit && cd prefill-datagen-kit
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env                 # fill PREFILL_27B_URL, PREFILL_27B_KEY, PREFILL_27B_MODEL
mkdir -p work && cp <assignment file> work/assignment.json
kit/kit doctor                       # must end with "doctor: OK"
```

The assignment names your module, so you don't need a `kit.toml`. If `doctor` prints a FAIL, send that line to the owner; don't work around it.

## Run

Start `claude` in the kit folder and say:

> *Run my assigned prefill training files.*

Claude does the warm-up `W00` first, then your files in order. For each one it repeats `kit/kit next NNN` and does what it prints:

| The kit prints | What happens |
|---|---|
| `SCRIPT kit run NNN <step>` | Claude runs it, then `kit/kit next NNN` again. |
| `AGENT …` | Claude launches one fresh sub-agent per label with the task file **verbatim**, then `kit/kit done NNN <step> --agent-id <id> --tokens <n>`. |
| `DONE` / `FAILED` | Run `kit/kit next NNN` again. A `FAILED … "kept"` goes to the owner; move to the next file. |
| `WAIT … ready to submit` | Run `kit/kit submit NNN` (see Hand-in). |
| `WAIT … endpoint did not answer` | Retry the same command later. |
| `WAIT … spend stop` | Tell the owner; move to the next file. |
| `HALT …` | Stop this file and send the owner the line word for word. |
| `REFUSED <reason>` | Do what it says. `kit verify failed` or `KIT ERROR`: stop and tell the owner. |

`kit/kit status NNN` shows where a file is. If an agent refuses or stops partway, record it with `--stopped "<what happened>"` on `kit/kit done`; never relaunch it.

## Hand-in

```sh
kit/kit submit NNN        # or W00 for the warm-up
```

It does four things:
1. Writes `work/datagen/NNN/`.
2. Zips it to `work/handin/<person>_<NNN>.zip`.
3. Writes the metadata file `submissions/<person>/<NNN>.json`: hashes and counts only, no text, values, titles or client names.
4. Pushes **only that metadata file** to your branch `datagen/<person>`.

**Then send the zip to the owner.** The owner checks it against the pushed hashes, so send exactly the zip the kit wrote.

- **Warm-up:** after `kit/kit submit W00`, file 1 opens straight away. The owner scores the warm-up and tells you to **continue** or **stop**. No file of yours is accepted until your warm-up has passed.
- **`NOT PUSHED`:** this means no network, no access, or Claude's sandbox blocked the push. The zip is still valid: send it anyway, then run `kit/kit submit NNN --push-only` from your own terminal.

## Commands from the owner

The owner may send you `kit/kit clear NNN --by <name> [--reopen <step>]` (after a HALT) or `kit/kit raise-budget NNN --by <name>` (after a spend stop). Run exactly that command, nothing else.

**Kit updates:** run `git pull` only when the owner says so, and only when no file is part-way through.

## Rules

- **Don't change locked files:** `generator/`, `kit/`, `hub/`, `catalogs/`, `config/`, `conventions/`, `KIT.lock`, `.gitignore`, `.env.example`, `endpoints.toml`, `requirements.txt`, `.claude/settings.json`, `.claude/skills/`.
  - Every kit command checks them, and the owner rejects a file made with a changed method.
  - Personal Claude settings go in `.claude/settings.local.json`.
- **Never hand-edit plans, documents, answer keys, verdicts or `work/assignment.json`.** The kit halts on any change it didn't make.
- **Blind steps run as separate sub-agents** with the task text unchanged. Never add context, and never open a sandbox.
- **Git:** only `kit/kit submit` runs it. Never `git add` `work/` or `.env`. Leave `submissions/` untracked.
- **`.env`:** never commit, print or paste it. Don't raise the 27B in-flight cap (2 calls per person).
- **`.claude/settings.json` is narrow:** it allows only the kit's own commands without asking. Say "no" to anything else Claude asks to run.

## Cost

About **4-5M weighted Claude tokens per document**: at most ~100-150 documents a week per person on an Ultra-class plan. Stop when your assignment is done or your plan's limit is near.

## Modules

| Module | Warm-up | Conventions | Prompts |
|---|---|---|---|
| Core HR | `config/warmup/` | `conventions/CONVENTIONS.md` | `generator/prompts/` |
| General Ledger | `config/warmup_general_ledger/` | + `conventions/CONVENTIONS_GL.md` | `generator/prompts_general_ledger/` |
| Absence Management | `config/warmup_absence_management/` | + `conventions/CONVENTIONS_AB.md` | `generator/prompts_absence_management/` |

- **The module:** the kit picks it, the catalog and the config from your assignment.
  - An optional `kit.toml` or `KIT_MODULE` must agree with the assignment, or the kit stops.
  - Keep one module per kit folder.
- **Warm-up:** passing it counts for one module only.
- **Alias forms:** on for Core HR only.
- **Writers:** the assignment names each file's writer (Claude, or `argus-base` for some prose files). Don't change it.
