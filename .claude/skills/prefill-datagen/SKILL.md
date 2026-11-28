---
name: prefill-datagen
description: Generate the assigned Core HR training files with the prefill data-generation kit. Use when the person asks to generate, continue or check their assigned prefill training files.
---

# Prefill training files: drive the kit, one step at a time

The kit holds the method. Your job is to run its loop exactly. You never decide what comes next and never edit the kit.

## Setup (once)

1. `kit/kit doctor`: every line must be ok. If a line fails, stop and report the failing line.
2. `WORK/assignment.json` comes from the hub. Never write or change it.
3. **Warm-up first:** run the loop below for the file `W00`. It is the same labelling the pass-2 reader does, on a fixed warm-up document, and the hub scores it. Run `kit/kit submit W00` when it is done; `kit next` opens file 1 once W00 is submitted. Your files are accepted only if the warm-up passes at the hub; if the owner says the warm-up failed, stop.

## The loop (per file NNN, in the assignment's order)

Repeat:

```
kit/kit next NNN
```

It prints exactly one of these.

**`SCRIPT  kit run NNN <step>`:** run that command. Then run `kit next` again.

**`AGENT`:** one or more task files.
1. For each one, launch ONE sub-agent. Its prompt is the **entire text of the task file, verbatim**: read the file and pass it unchanged. Add nothing, summarise nothing, and do not split or reorder it. Agents listed together may run in parallel.
2. When an agent finishes, run `kit/kit done NNN <step> --agent-id <its agent id> --tokens <total_tokens from its result>`.
3. If the agent **stopped**: refused, was blocked by a safety classifier, or stopped partway. Run `kit/kit done NNN <step> --agent-id <id> --tokens <n> --stopped "<what happened>"`. Do not relaunch it; the file halts for the hub.

**`WAIT <reason>`:** (an endpoint wait after `kit run` means the 27B endpoint did not answer; run the same command again later)
- If the reason is "all steps done": run `kit/kit submit NNN` (also for `W00`), then move on to the next file. It writes the zip `WORK/handin/<person>_<NNN>.zip` and pushes only a metadata file of hashes. If it prints `NOT PUSHED`, give the person the retry lines it printed, word for word; the zip is still valid. After `W00`, go on to the first file; if the owner says the warm-up failed, stop.
- Otherwise, report the reason (endpoint released, spend stop) and go to the next file, or stop if none is left. Never work around a WAIT.

**`HALT <reason>`:** stop work on this file and report the reason word for word. Only the hub clears a HALT.

**`REFUSED <reason>`:** do what it says. For example, re-launch an agent with the task text unchanged, or run `kit next`. Never retry a refused command unchanged.

**`FAILED`:** a validator failed and the kit re-opened an earlier step. Run `kit next` again.

## Never

- Edit, move or delete anything in the kit repo, `WORK/plans`, `docs`, `written`, `checks`, `pass2`, `reconcile` or `ground_truth`. The kit snapshots them and halts on any change it did not make.
- Write a key value, verdict or plan fact yourself, or "fix" an agent's output. A wrong output is fixed by the kit's own steps.
- Open a sandbox's files or the hub's material, or pass any agent extra context.
- Run git commands yourself. Only `kit/kit submit` runs git, and it commits and pushes only `submissions/<person>/<NNN>.json`.

## Report (when every file has stopped)

One line per file: NNN, its last `kit next` line, and the tokens spent (`kit status NNN`). Name the hand-in zips (`WORK/handin/<person>_<NNN>.zip`): the person sends them to the owner. You never commit or push anything yourself.
