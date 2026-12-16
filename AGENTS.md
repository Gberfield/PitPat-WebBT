
## Project status

- PitPat is open source only and non-commercial, and will never be a sellable project (owner decision, November 30, 2026). Do not propose selling it, pricing it or turning it into a paid product, and leave it out of revenue plans. This records the owner's intent; the LICENSE is unchanged.

## Local project LLM wiki

Exception (October 30, 2026): on macOS this project has no wiki. The repository is the complete record; start from `docs/README.md`. The rules below apply only where the Linux wiki exists.

- Read `wiki/index.md` and the relevant linked pages before material work in this project. The wiki is a derived synthesis; current governing instructions, specifications, source code and evidence retain authority.
- During authorized project work, maintain `wiki/architecture.md`, `wiki/decisions.md`, `wiki/open-questions.md`, `wiki/sources.md` and `wiki/log.md` when material findings change. Record reasons, source links, dated verification, contradictions and explicit unknowns; preserve historical decisions with supersession rather than silently replacing them. Do not produce a session transcript or copy raw/private payloads.
- Update `wiki/sources-json.md` hashes only for sources actually reviewed and incorporated. A changed hash is not proof of understanding or acceptance. Keep notes specific and useful; do not change knowledge merely to clear a health warning.
- QMD indexes the maintained wiki by default and source documentation separately. Use the matching `*-wiki` collection first, then the source collection and actual files. The hourly job refreshes registry coverage, search and source/link health; it does not synthesize or authorize actions.
- Preserve existing holds, user notes, source custody, tests and deployment/desktop/authentication gates. Coordinate with an existing source writer before cross-task edits. If writing is outside this task's permission or sole-writer scope, report the pending wiki delta instead of claiming it was maintained.

- `wiki/` is a local shortcut to this project's canonical Obsidian vault wiki. Human and Codex edits share the same files. Use the guarded wiki_storage.py writer with the reviewed page SHA256 before replacing shared content; preserve and reconcile concurrent edits. See /home/gabe/.local/share/qmd-codex/WIKI-STORAGE.md.

## macOS checkout

- Do not enroll this project in a wiki on macOS. Keep documentation in the repository and update `docs/STATUS.md` with current state and optional work.
- macOS support is merged into `main` (via `mac-compat` → `codex/dedicated-safety`
  → `main`, October 2026). Branch new work from `main`. Plans are in `docs/mac/`;
  results are in `docs/macos-acceptance.md`; upkeep is in `docs/macos-operations.md`.
- Safety boundary: never arm, run or simulate physical treadmill tests without
  the user's explicit go-ahead in chat. Use `--simulate` for all automated work.
- Checks:
  - `node --test --test-isolation=none`
  - `uv sync --locked && uv run --frozen python -m unittest discover -s tests -p 'test_*.py'`
- No automatic commits or pushes; authentication stays with the user.

## Task approvals and review

- Gabriel provides the plan. New tasks start as proposed and require his approval in chat before delegation. Work through approved tasks in table order.
- Codex handles one brief at a time and never edits `PLAN.md` or `docs/handoffs/`. Each delegated task needs a self-contained brief in `docs/handoffs/` before it is sent.
- For delegated Codex tasks, use `gpt-6.1-sol` unless Gabriel specifies another model in the Model column. Record the Effort in the task row and pass it explicitly. Gabriel can override it at approval.
- Use low effort for docs, renames, configuration tweaks and trivial scripts, medium for ordinary features and fixes, high for tricky logic, multi-file changes or hard bugs, and xhigh for high-stakes work. Resume the same task for fixes and start fresh for a new task.
- Leave the stop-time review gate off unless Gabriel enables it.
- Delegate one task at a time. Archive a task's Codex threads only once the task is done, merged or dropped by Gabriel, before removing its worktree and never between fix rounds.
- Parallel tasks each run in their own git worktree under .worktrees and never share files
- After each task, independently read the full diff and rerun the acceptance checks. A task report alone is insufficient.
- Allow at most two rounds of fixes per task for failed checks. Preserve earlier failures. If checks still fail, mark the task blocked and ask Gabriel.
- Before merge, require independent, read-only review of the task branch against its base. Also require independent adversarial review for authentication, data, payments, migrations or deletes.
- Show Gabriel the review output verbatim, check each finding against the code and report which findings hold up.
- Codex never commits. Before any commit, show Gabriel the staged diff and proposed commit message and wait for his approval in chat. Pushes, force-pushes, merges to `main` and branch deletion require his approval.
