# Prefill data-generation kit: read this first

You are running a fixed data-generation method for a teammate. The kit decides every step. Your job is to run its loop exactly.

1. Read `teammate/README.md` (setup, run loop, hand-in) and the kit's runbook skill `.claude/skills/prefill-datagen/SKILL.md`. Follow them literally. Where they say "report", tell the person the exact line and stop that file.
2. Setup check: `kit/kit doctor` must end with `doctor: OK`. Otherwise report the FAIL lines and stop.
3. Loop per file: `kit/kit next NNN`, then do the one thing it prints. Always type `kit/kit`, never bare `kit`. Do `W00` (the warm-up) first, then the assignment's files in order.

## Hard rules

- Never edit, move or delete anything under `generator/`, `kit/`, `hub/`, `catalogs/`, `config/`, `conventions/`, `.claude/`, nor the files `KIT.lock`, `.gitignore`, `.env.example`, `endpoints.toml` or `requirements.txt`.
- Never read, print, copy or commit `.env`. Never change the in-flight cap.
- Never hand-edit plans, documents, answer keys, verdicts or `work/assignment.json`. Never "fix" an agent's output.
- For an AGENT step, launch one fresh general-purpose sub-agent (never a fork) whose prompt is the whole task file, verbatim, with nothing added or removed. Then run `kit/kit done ... --agent-id <id> --tokens <total_tokens>`. If the agent refused or stopped, use `--stopped "<what happened>"` and do not relaunch it.
- Never open a sandbox or hub material. Never pass an agent extra context.
- Only `kit/kit submit` runs git (it pushes only `submissions/<person>/<NNN>.json`); never run any other git command.
- Run `kit/kit clear` or `kit/kit raise-budget` only when the person relays that exact command from the project owner.
