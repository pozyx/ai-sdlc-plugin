# Process log

Open process ideas: something in the process that got in the way, or an idea to improve it, noticed during any work.
One dated line each, with where it was seen. Don't stop the work to fix it; `/sdlc:retro` handles the lines later and
moves each one to its record in `docs/retros/`. Fix it at once only if it blocks the work or is unsafe. A line a retro
finds too big for itself stays here, marked "needs its own design", until it gets one.

Format: `- <date>: <what happened or the idea> (<where: issue, PR, file>)`

## Open
- 2026-12-24: `hooks/phase.py` takes any branch with a number in it for a work item: `step-3-done` was shown as item #3 (seen in a project that uses the plugin)
- 2026-12-24: the first run of `/sdlc:setup` in a new GitHub project (this repo, 0.8.0):
  - it planned about 13 questions, one by one, though most have an obvious answer; "accept the rest" comes too late. Show all proposals first, and ask only the real choices
  - step 2 expects a clean tree, but installing the plugin at project scope always leaves `.claude/settings.json` uncommitted
  - the profile holds one CI check name; nothing says what to do when the CI has several jobs (here: a last job that waits for the others)
  - nothing on slow jobs, such as Mac machines, that shouldn't hold a PR
  - step 7 assumes an app: a library, a command-line tool or a plugin may have a README instead of `docs/features.md` and `docs/user-guide.md`
  - nothing says that `commands.build` can be a validation or lint command when there is nothing to build
  - public repo: PRs from forks get no secrets, so the review check probably fails on every outside contribution (to check in GitHub's docs)
  - for the review workflow, step 9.2 doesn't say whether the template's first comment is copied; for the other two it says to leave it out
