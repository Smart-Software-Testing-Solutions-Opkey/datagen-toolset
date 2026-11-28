# Proposed kit `.claude/settings.json` (NOT active; awaiting the user's confirmation)

**Status 28 Nov: DECIDED NARROW (user).** The kit ships `.claude/settings.json` (locked) with the narrow allow list below. `PROPOSED_settings.json`
in this folder is the earlier BROAD proposal; it is superseded, kept for reference only, and never to be activated.

Narrow allow list as shipped:
- `Read(...)` / `Edit(~/.cache/prefill-datagen-kit/sandboxes/**)`, plus `additionalDirectories` for that folder.
- `Bash(kit/kit doctor)`, `Bash(kit/kit verify)` and `Bash(kit/kit status|next|run|done|submit *)`. The same 7 again as `Bash(.venv/bin/python kit/kitcli.py ...)`.
  Hub-sent commands (`clear`, `raise-budget`, `warmup-pass`) are deliberately NOT allowed: they still prompt, so the teammate sees each one.
- Helper scripts the step tasks print: `Bash(.venv/bin/python run_pass2.py *)` and `Bash(.venv/bin/python intent_check.py *)`.
- The exact `-c` one-liners from `generator/batch_tasks.py` / `batch_prep.py`: two `writers_v2` extract forms, the writer's render self-test
  and the planner's `planner.validate` loop, with `*` only where the task text has a file number, doc name, format or seed.
- `sandbox.enabled = true`, `autoAllowBashIfSandboxed = false`, so that the sandbox does not auto-approve every command and the allow list
  decides. Sandbox writes are allowed only in the sandbox folder.

Caveats, to check with the first real run (no network was used to re-check the docs):
- A `*` inside a quoted `-c` pattern matches any text, so those four lines are only as narrow as the command the agent writes. They are still
  limited to the kit's own one-liners, and the sandbox still applies.
- The `autoAllowBashIfSandboxed` key name is not re-confirmed against the docs. If Claude Code ignores it, sandboxed commands may run without a prompt.
- Writes inside `work/` (plans, written) are project files, so Claude Code asks for them as usual. The writer's render self-test writes to `/tmp`.

Syntax checked against the current Claude Code docs (permissions, settings, sandboxing, sub-agents pages), 27 Nov:
- `permissions.additionalDirectories` grants file access outside the project and sandboxed write access; `~` expansion there is NOT confirmed by the docs (fallback: the absolute path in `.claude/settings.local.json`).
- `Read(~/...)` / `Edit(~/...)` are the home-relative rule forms; Edit covers Write.
- `Bash(kit/kit *)` matches `kit/kit` and its arguments; compound `cd <sandbox> && .venv/bin/python ...` needs every sub-command allowed (`cd` into an allowed directory is free).
- Committed allow rules apply only after each teammate accepts the workspace trust dialog.
- Sub-agent inheritance of allow rules: confirmed for built-in sub-agents, to be tested with one run.

Why it is not active yet: `Bash(.venv/bin/python *)` lets any agent in the kit folder run ANY Python without a prompt on a teammate's machine,
and the sandbox paths become writable without prompts. That is a security choice for the user, not for the kit owner or reviewer.
To activate: copy this file to `.claude/settings.json`, add `.claude/settings.json` to the lock (it is already in LOCKED_FILES) and re-lock.
A narrower alternative: allow only `Bash(.venv/bin/python run_pass2.py *)` and the specific `-c "import writers_v2 ..."` extract command.
