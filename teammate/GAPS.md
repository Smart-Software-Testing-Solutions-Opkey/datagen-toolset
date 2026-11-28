# Gaps on a teammate's path (27 Nov 2026, read-only review of the kit as it stood)

The gaps are ranked by how badly each would block a teammate. Each entry gives the evidence (file:line) and the smallest fix I can see. Nothing here has been implemented. Line numbers can drift, because the kit is being edited in parallel.

## Blocking

**G1. The dev kit fails `kit verify`, and every kit command refuses.** `kit/kit verify` on the dev tree (27 Nov) reports 34 `changed:` and 17 `not in KIT.lock:` entries, including `.env.example` and `.gitignore`. Every `next/run/done` calls verify first and refuses on any mismatch (`kit/steps.py:115-120`). *Fix:* publish only a locked, tested snapshot (the kit_stage* practice), tag it, and register it with `hub/kit_version.py` (HUB_ONBOARDING §0).

**G2. Hand-ins sit in a git-ignored folder.** `kit submit` writes `WORK/datagen/NNN` (`kit/submit.py:219`), WORK defaults to `https://github.com/ayush0x01/datagen-toolset.git/work` (`generator/kitpaths.py:39`), and `.gitignore` line 1 is `work/`. The README uses `git add -f work/datagen`. *Fix (optional):* replace `work/` with `work/*` + `!work/datagen/` + `!work/warmup/`. Because `.gitignore` is a locked file (`kit/kitcli.py:22`), this needs a re-lock.

**G3. The hand-in size is likely too big for one git repo.** Every sandbox except the intent planner's gets a copy of the 2.2 MB `catalogs/Core_HR.json` (`generator/sandbox.py:110`). `kit submit` copies each finished blind stage's whole sandbox into `blind/<stage>/` (`kit/submit.py:196-198, 241-242`). With 5-9 blind stages per file, that is roughly 11-20 MB per hand-in. I estimated this and did not measure a real one. At 100-150 files a week per person, it comes to 1-3 GB a week per person, against GitHub's push and repo size limits. *Fix:* add `"Core_HR.json"` to `_copy_tree`'s `ignore_patterns`. `hub/accept.py` reads the catalog only from the kit (`KP.CATALOGS`, `hub/accept.py:354`), never from `blind/`. Alternatives are Git LFS, or handing in through a shared drive.

**G4. Every file needs the 27B endpoint.** The judge is a SCRIPT step on every file (`kit/steps.py:561-570, 624`), and argus-base writers call it too. An unreachable endpoint gives `WAIT` forever (`generator/endpoint.py:61-82`). Perf has so far been reached through the owner's access. *Fix:* the owner confirms that teammates can reach the URL (VPN or allow-list), or the files stall at `judge`.

**G5. There is no `.claude/settings.json`, so sub-agents prompt on every sandbox access.** Sandboxes are at `~/.cache/prefill-datagen-kit/sandboxes` (`generator/kitpaths.py:41`), outside the project folder. Claude Code asks permission for file tools there. With Claude Code's Bash sandbox on, writes there are blocked. *Fix:* the proposed settings file (see the report). It is a locked file (`kit/kitcli.py:22`), so it needs a re-lock.

## Serious (wasted spend or confusing stops)

**G6. `teammate/CLAUDE.md` is not loaded automatically.** Claude Code reads `CLAUDE.md` from the start folder (the kit root) and its parents. *Fix:* the owner adds a root `CLAUDE.md` containing `@teammate/CLAUDE.md`. Root `CLAUDE.md` is not locked (`kit/kitcli.py:21-22`). Make sure it does not affect the owner's own sessions started in the dev tree.

**G7. The warm-up is scored only at the first `hub accept`.** `kit submit` needs W00 finished (`kit/submit.py:217-218`). Hub step 4 re-scores it from `datagen/warmup/` (`hub/accept.py:214-228`). A failing teammate learns this after a whole assignment has been spent. *Fix (no code):* push `work/warmup/pass2_values.csv` after W00, and the owner runs `hub/warmup_score.py` (HUB_ONBOARDING §3).

**G8. "Hub only" commands act on state that lives on the teammate's machine.** State is `WORK/state/NNN.json` (`kit/steps.py:74-75`). `clear` and `raise-budget` are local CLI commands (`kit/kitcli.py:188-189`). *Fix (no code):* the owner sends the exact command, and the teammate runs it (README and CLAUDE.md say so).

**G9. A kit update part-way through a file HOLDs at hub step 2.** Per-stage version stamps are written (`kit/steps.py:204`), but the hub reads them only for persons listed in `[hub] person_snapshot` (`hub/accept.py:154-155`). Everyone else is checked against the datacard's version, which is the KIT.lock at submit time (`hub/accept.py:469`, `kit/submit.py:49-50`). *Fix:* use the stamps whenever they are present (drop the `if snap` guard for stamps), or add each teammate to `person_snapshot`. Meanwhile the rule is: update only between files.

**G10. The content-overlap check is empty on a teammate's machine.** `EVAL_TEXTS` and `prior_texts` are hub-only (`generator/pipeline.py:31, 166-176`). With `EVAL_TEXTS = ""` the glob is the relative `*.txt` in the current folder. The kit's `check` step therefore passes, and the 8-gram REJECT comes only at hub step 11 (`hub/accept.py:407-422`), after the full spend. *Fix:* ship a salted-hash 8-gram set of the protected texts in `config/`, the same idea as `banned_hashed.json`.

**G11. Names diverge between teammates and the owner.** Client-stem and banned-name screens use the locked `config/banned_hashed.json`, which changes only when a new kit is released. Hub step 12 HOLDs an industry reused by another contributor, while `hub assign` allows 8 uses per industry across persons (`hub/assign.py:45`). *Fix:* expect these HOLDs, or refresh the hashed list with each release.

## Friction (each documented in the README)

**G12. The printed command does not exist on PATH.** `next` prints `kit run NNN <step>` (`kit/steps.py:160`) and `kit done ...` (`kit/kitcli.py:141`), but the launcher is `kit/kit` (`kit/kit:4`). `SKILL.md` does not mention the `DONE` line (`kit/steps.py:245`). `FAILED` and `HALT` exit with code 3 (`kit/kitcli.py:172`), which a Claude session may read as a crash. *Fix:* print `kit/kit`, and add `DONE` to `SKILL.md`. That is a locked change.

**G13. A sub-agent must be fresh and get the exact text.** `kit done` compares the transcript's first user message with the task file (`kit/steps.py:285-286`). A fork, a summary or a truncated Read gives `REFUSED ... re-launch it`. *Fix:* say "fresh general-purpose sub-agent" in `SKILL.md`.

**G14. Python dependencies are only partly pinned.** `requirements.txt` pins 7 top-level packages, and `kit doctor` checks only those (`kit/kitcli.py:75-83`). Transitive packages are unpinned (pdfminer.six 20260107, lxml 6.1.3, pillow 13.0.0, cryptography 50.0.2 in the owner's venv), and so is pytest. Text extraction drift would trip hub step 5's 0.98 similarity (`hub/accept.py:231-240`). Python must be exactly 3.12 (`kit/kitcli.py:74`), and the launcher needs `https://github.com/ayush0x01/datagen-toolset.git/.venv` (`kit/kit:4`). *Fix:* commit a full `pip freeze` as `requirements.lock` and check it in `kit doctor`.

**G15. Numbers and assignments are tightly coupled.** File numbers are 3 digits, with 001-099 and 900-999 reserved (`hub/assign.py:41`), which leaves 752 numbers (148-899) after the stages used so far. `--start` has no upper bound (`hub/assign.py:135, 184`). One assignment file per person id, never rewritten (`hub/assign.py:101-103`). `prep` reads earlier files from the same assignment only (`kit/steps.py:497-499`). Replacing `work/assignment.json` breaks unfinished files (`generator/kitpaths.py:124-130`). *Fix:* decide on 4-digit numbers (`:03d` formatting allows them, but nothing has tested them) and add `--end` to `hub assign`. Until then, switch a teammate's assignment only when every file is submitted or HALTed.

**G16. Pool capacity may run out.** Each pool cell is used once, and each industry at most 8 times (`hub/assign.py:45, 121, 150`). Hundreds of files a week need a much larger `pool.json`.

**G17. Windows is not supported.** `os.getuid()` runs when `kitpaths` is imported (`generator/kitpaths.py:47`), and `fcntl` is imported in `generator/argus_client.py:12`. *Fix:* require WSL (the README does), or guard both.

**G18. Tests assume the owner's machine.** With an empty `HOME` (simulating a teammate) the result was `1 failed, 181 passed, 19 skipped, 7 errors`. `tests/test_writers_v2.py:12,86` opens a `~/benchmark_data` file with no skip. `tests/test_hub_audit.py:7` imports the skill fixture from `test_hub_accept`, but not its `skipif` (`tests/test_hub_accept.py:11`). With the owner's real HOME, both files pass (17 tests). *Fix:* add `skipif` to both. Teammates do not need the tests: `kit doctor` is their check.

**G19. KIT.lock on another machine.** It hashes bytes of relative paths only, so nothing machine-specific is in it. However, Windows `core.autocrlf` would change those bytes, and `README.md`, `.gitignore`, `.env.example` and `.claude/settings.json` at the root are all locked when they exist (`kit/kitcli.py:22`). Any owner edit to them needs a re-lock. Teammates' personal settings belong in `.claude/settings.local.json`, which is not locked.

**G20. The hub `--apply-audit` CLI.** `hub/accept.py:498-503` parses `sys.argv[1:]` with a positional `flag`. In my reproduction of that parser under the kit's Python 3.12, the documented form `--apply-audit <folder> --person P` (`docs/M3_hub_review.md:9`) fails with "required: folder". *Fix:* `ap.parse_args(sys.argv[2:])` without the `flag` positional.

**G21. Smaller points.**
- Transcript roots default to `/private/tmp/claude-<uid>` and `~/.claude/projects` (`generator/kitpaths.py:45-47`). On Linux only the second exists, which is enough. `find_transcript` walks all of `~/.claude/projects` on every `kit done` (`generator/kitpaths.py:92-102`), which is slow on long histories.
- The leak scan forbids blind agents from reading `/tmp`, `/private/tmp` and `/.claude/` (`generator/provenance.py:36`). A kit cloned under `/tmp` would trip every blind stage, which is why the README says to clone under home.
- The per-person cap is per WORK folder (`generator/endpoint.py:70-74`). Two clones on one machine get 2 x 2.
- Hand-ins carry no sub-agent transcripts. `stage_log` checks are written by the teammate's own kit (`kit/submit.py:317-320`), so the hub trusts that kit.
- `blind/*/task.txt` holds the teammate's absolute sandbox paths, including their username.
