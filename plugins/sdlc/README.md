# sdlc: an AI-assisted SDLC for Claude Code

A Claude Code plugin that runs software work as a chain of small, approved stages. Each work item goes from a GitHub
issue through **intent → spec → plan → tests first → build → verify → review and merge**, with the user approving
every stage in chat, guard hooks that keep Claude from doing damage by accident, a review gate that holds
`gh pr create` until a code review covers the branch, and a **retro** that improves the process from the evidence the
work leaves behind.

It is used and tried out in [ai-sdlc-playground](https://github.com/pozyx/ai-sdlc-playground), a small web app.

## What's in it

| Part | What it does |
|---|---|
| `/sdlc:intent <n>` or `<idea>` | Writes `docs/work/<n>-<slug>/intent.md` from issue #n (from an idea it drafts the issue first, and creates it after your yes): problem, who it's for, success criteria, out of scope |
| `/sdlc:spec <n>` | Writes `spec.md`: behaviour, edge cases, numbered testable acceptance criteria (ACs) |
| `/sdlc:plan-work <n>` | Writes `plan.md` in plan mode: design choices, steps, files touched, a test for each AC, risks |
| build | No skill: the always-on instructions say how (tests first by `sdlc:test-writer`, red tests committed alone, then the code) |
| `/sdlc:verify <n>` | Runs the build and tests, maps every AC to its tests, smoke-tests the running app on throwaway data, writes `verify.md` |
| `/sdlc:review-work <n>` | Runs `sdlc:code-reviewer`, triages its findings with you, opens the PR, waits for the checks, writes `review.md`, merges on your approval (team mode: after a teammate's approval on GitHub and your go-ahead) |
| `/sdlc:retro` | Reads the process log, reviews, recent work and auto memory; suggests what to change, add or remove; applies what you accept |
| `/sdlc:maintenance` | Looks for outdated packages, leftover TODOs and missing tests, and keeps the findings in one issue; changes no code. Usually [on a schedule](#maintenance-check) |
| `/sdlc:setup` | Sets a project up for the process; `/sdlc:setup check` reports what is missing or has drifted, `/sdlc:setup <what to change>` changes a setting (e.g. `back to solo`), `/sdlc:setup remove` takes the process out again |
| agents | `sdlc:code-reviewer` (read-only, git only), `sdlc:test-writer` (tests from ACs, red first), `sdlc:codebase-explorer` (cheap "where is" lookups) |
| hooks | See [Hooks](#hooks) |
| `bin/` | `sdlc-pr-status <pr>` (waits for a PR's checks, then shows results, failed logs and comments), `sdlc-retro-gather [date]` (the facts a retro starts from), `sdlc-statusline [--then '<cmd>']` (the work item's phase for the status line, on a line above the user's own; settings point at the stub `${CLAUDE_PLUGIN_DATA}/sdlc-statusline` that the SessionStart hook keeps up to date, because a status line doesn't get `bin/` on its PATH) |
| `instructions.md` | Always on, through the SessionStart hook: the chain, what counts as approval, the build, subagent routing, one question per message, process ideas |
| `other-ways.md` | Read when needed: [small and urgent changes, undoing, pausing, dropping, splitting](#not-everything-takes-the-full-way) |
| `unattended.md` | Added to `instructions.md` in an [unattended run](#unattended-runs): what replaces the approvals in chat |
| `rules/` | Path-scoped rules, added the first time a conversation touches a matching file: `work-items.md` (branches, gates, what a late change reopens), `github.md` |
| `templates/` | For `/sdlc:setup`: the Claude review workflow, the `@claude` workflow, the maintenance workflow, a ruleset, a CI workflow, and skeletons of the process docs |

Gates are approved in chat: only a clear "approve" in your own message counts, and Claude writes
`Status: approved by <you> on <date> (in chat)` into the file. Each gate offers **Approve and start <next stage>** and
**Approve**; with plain "Approve", "continue" starts the next stage later. Questions come one per message.

## Not everything takes the full way

Say it in your own words ("this is urgent", "undo #12", "drop #12"); Claude suggests the short way by itself when a change is small.

| Case | What happens |
|---|---|
| **Small change** (one sentence says what is wrong and what will be right; no design choice, dependency, or change to stored data, security or permissions) | Issue, a failing test if behaviour changes, fix, code review, PR, **one approval** at the merge; no files in `docs/work/`. You can always choose the full way |
| **Urgent fix** (only you call it that) | Undoing the change that caused it, or the short way. PR, review, checks and your approval are never skipped; a hard-to-write test, the docs and the full issue text may follow in a second PR, and an issue keeps track of them |
| **Undo a merged change** | A PR that reverts it, and the product docs with it; stored data is put back by a new migration, as far as it can be. The issue is reopened: try again, or drop it |
| **Pause** | Everything committed and pushed, the issue says where it stands; "continue #12" checks first whether the approved files still fit |
| **Drop** | You give the reason; it goes into `intent.md` and the issue, which is closed. The branch stays, and you can take the item up again |
| **Too big for one PR** | At the intent or the plan, Claude suggests a split into issues, in order |

## Unattended runs

With `SDLC_UNATTENDED=1` in the environment, the same process runs without anyone in the chat, e.g. for `@claude` on an
issue. The stages run in one go, their files say `Status: unattended, to be approved with the PR`, and the pull request
is the only gate. Small doubts become assumptions listed in the PR; with a real one, Claude asks on the issue and stops.
The hooks (review gate, tests before a turn ends, guards) stay on. Use it for small, clear items: a wrong spec shows
only at the end. A small change takes the short way there only if the issue or the comment asks for it. With a browser tool in the workflow (an MCP server in `--mcp-config`, limited to `localhost`), the smoke
test runs too; without one, the PR lists its steps as not run.

`/sdlc:setup` offers the workflow for it (`templates/github/claude.yml`, for `claude-code-action`): it loads the plugin at a fixed release, sets
the variable, turns background tasks off, checks out the full history, installs the project's tools, and allows the
commands a run needs, because the allow rules in `.claude/settings.json` don't count in a folder nobody has marked as trusted.

**One security setting is loosened there, on purpose.** On a PR by someone without write access, the action blocks every command
that runs its code (`restrict_untrusted_prs`), and it counts Claude as such. The template turns that off for PRs that Claude
itself opened, and only those; otherwise it couldn't build or test when asked for a change there. Such a PR may carry code that
a stranger's issue asked for, so read it before starting another run on it. Setup asks about this setting on its own.

After Claude pushes to an open PR, GitHub may hold its checks until someone with write access starts them on the PR's page
("Approve workflows to run"). That runs the PR's code too, so read the change first. It isn't the review approval.

Claude's comment on the issue shows when a run has finished or failed, but one that hangs only looks busy: the repo's Actions tab
shows what it is doing. The template stops a run after 45 minutes.

It runs with a token that can write to the
repo, and issue text can carry instructions from strangers: only people with write access should be able to start it, on
issues they have read. That it doesn't merge is a rule for Claude, not a lock; for a lock, have the ruleset require an
approval. Never set the variable on a developer's machine: it switches off the approvals in chat.

## Maintenance check

`/sdlc:setup` offers a workflow that runs `/sdlc:maintenance` on a schedule and asks how often (default weekly) and what to look
for: `packages`, `todos`, `tests`, and checks of your own in words. To change it later:
`/sdlc:setup maintenance every night, only packages`. By hand: `/sdlc:maintenance` in a session, or the workflow from the Actions tab.

There is one report issue at a time, labelled `maintenance`. Tick a line when it's done or not worth doing, and it isn't reported
again. Closing the report settles everything in it. A run changes the issue only when a finding is new, gone or wrong, or a check
couldn't run, so silence is good news; that it ran shows in the Actions tab.
The workflow's token can write issues but no code. GitHub turns schedules off in a public repo after 60 days without activity.

## Phase in the title

In the desktop app the session title shows where the work item stands, e.g. `[build] #37 due-date-filter`; in a
terminal, the status line can show the same (`/sdlc:setup` offers it). Both come from the same logic (`advance()` in
`hooks/phase.py`), so everything below holds for both. The title changes when Claude sets it; the status line when the
terminal next refreshes it.

- **When it appears:** when `/sdlc:intent <n>` starts, as `[intent] #<n>`; the full title follows once the work item has
  its branch and folder, i.e. when `intent.md` is first written. Without an issue number it waits for the file. On a
  branch without a work item a session that hasn't worked on one shows nothing.
- **What it says:** worked out from the work-item files' `Status` lines. `[intent]`, `[spec]`, `[plan]`,
  `[verify]`, `[review]`: that stage is in progress. `[intent ✓]`, `[spec ✓]`, `[verify ✓]`: that stage is approved and
  the next one hasn't started. `[build]`: the plan is approved and there's no
  `verify.md` yet. `[dropped]`: the item was dropped. `[small]`: the intent became a small change, shown from its branch's first commit on, and `[done]` once its merge is
  pulled. `[approval]` (team mode): the PR waits for a teammate's approval on GitHub. `[done]`: approved for
  merge (solo), or merged into the default branch as the last fetch saw it (team; `/sdlc:review-work` merges with
  `--merge`, while a squash or rebase merge done by hand on GitHub leaves the item at `[approval]`).
- **A started stage shows at once:** when the skill of the stage due next starts, typed by you or by Claude, the title
  moves to it (e.g. `[plan]` during plan mode) before its file exists. A skill started out of turn changes nothing, and
  once the files say something else, the files win. A started `[verify]` also ends with the next commit, because the
  verify may have stopped early; so if verify first commits leftover changes, the title says `[build]` until
  `verify.md` is saved. A started `[review]` comes back after a fix: `[verify]` while `verify.md` is reopened, then
  `[review]` again once it's approved.
- **After the merge:** back on the default branch the session's last stage stays, and a team item gets its `[done]` once the merge has
  been pulled.
- **When it changes:** at your next message, when a stage's skill starts, or right after Claude edits a work-item file
  or runs a shell command (`phase_title.py`). So it can trail the work by a step. What was only started, or left, is
  kept per session: another session in the same folder shows what the files and the started stages say.

## Requirements

- Claude Code 2.1.295 or newer, `python3` 3.9 or newer (the hooks), `git`.
- A GitHub repository and the GitHub CLI (`gh`), signed in: a work item starts from an issue and ends in a PR. Without GitHub only the guards and
  the tests at the end of a turn are of use.
- A team (`github.requiredApprovals` 1 or more) needs someone other than the PR's author with write access to the
  repo: GitHub never counts the author's own approval.
- Optional: the [Claude GitHub app](https://github.com/apps/claude) with a review workflow (from `/sdlc:setup`), and
  for a web app a browser tool for the smoke test (setup offers Chrome's; needs Chrome and Node.js).

## Install

From GitHub, in Claude Code:

```
/plugin marketplace add pozyx/ai-sdlc-plugin
/plugin install sdlc@ai-sdlc
```

or in one step: `/plugin install sdlc --marketplace pozyx/ai-sdlc-plugin`. For a team, commit the marketplace and the plugin
in the project's `.claude/settings.json` (`/sdlc:setup` does it). That turns the plugin on for everyone who has it, but installs nothing: each person
runs the two commands above once per clone.

```json
{
  "extraKnownMarketplaces": {"ai-sdlc": {"source": {"source": "github", "repo": "pozyx/ai-sdlc-plugin"}}},
  "enabledPlugins": {"sdlc@ai-sdlc": true}
}
```

Then run `/sdlc:setup` once in the project.

## Update

`/plugin update sdlc@ai-sdlc`, then a new session. Afterwards `/sdlc:setup check` shows what a newer version expects in the project, and `/sdlc:setup`
proposes it. The [releases](https://github.com/pozyx/ai-sdlc-plugin/releases) say what changed.

The `@claude` and maintenance workflows don't follow by themselves: they run with tokens of your repo, so they stay at the release that setup wrote
into them (`git clone … --branch v…`) until `/sdlc:setup` raises it in a PR.

## Remove

`/sdlc:setup remove` first, while the plugin is still there: it lists what setup put into the project (ruleset, workflows, settings, status line,
profile), proposes what goes and what stays, and opens a PR. Your work items and docs stay. Then `/plugin uninstall sdlc@ai-sdlc`. Uninstalling alone leaves
all of it behind, including a required check that nothing reports any more.

## The project profile `.claude/sdlc.json`

The project's half of the process: the plugin reads it, `/sdlc:setup` writes it, and edits to it ask first (it controls
the guards). A checkout without the file, e.g. an older branch, uses the one on the default branch. Every key is optional. Example for a small Node.js web app:

```json
{
  "commands": {
    "build": "npm run build",
    "test": "npm test",
    "format": [{"match": "\\.(js|ts|css)$", "run": "npx prettier --write {file}"}]
  },
  "paths": {
    "code": ["src/", "package.json", "package-lock.json"],
    "tests": ["tests/"],
    "generated": ["src/generated/**"],
    "reviewFree": ["docs/"]
  },
  "sealedPaths": ["docs/private"],
  "protectedPaths": ["migrations"],
  "stopTests": {"failureLines": "^\\s*not ok|AssertionError|Expected|Received"},
  "app": {
    "start": "npm start -- --port {port}",
    "env": {"DATABASE_FILE": "{dataDir}/verify.db"},
    "ports": "5301-5399"
  },
  "github": {"rulesetId": 1234567, "ciCheck": "build-and-test", "reviewCheck": "claude-review"}
}
```

| Key | Meaning | Used by |
|---|---|---|
| `commands.build`, `commands.test` | The project's build and test commands | Stop hook (`test`, unless `stopTests.command` is set), `verify`, `test-writer`, setup (CI, allow rules) |
| `commands.format` | Formatters after an edit: `match` is a regex on the repo-relative path, `run` a command with `{file}`; keep it fast | `format_on_edit` |
| `paths.code`, `paths.tests` | Folders (ending in `/`), files or globs (`**` crosses folders) | Stop hook (what counts as a code change), `verify`, `review-work`, agents |
| `paths.generated` | Generated files reviewers and searches skip | `code-reviewer`, `codebase-explorer` |
| `paths.reviewFree` | Changes that need no new review before the PR (default `["docs/"]`) | review gate, Stop hook, subagent context, `review-work` |
| `sealedPaths` | Paths nobody opens, lists or names. Denied: every file tool and shell command that names one, and every search from above that would run into one ([what stays possible](#what-the-guards-dont-stop)) | guards, session and subagent context, setup (deny rules) |
| `protectedPaths` | Paths whose edits ask first | guards |
| `stopTests.command` | A quicker test command for the Stop hook, when `commands.test` takes long: the hook stops the tests after 280 seconds. `verify` always runs `commands.test` | Stop hook, setup |
| `stopTests.failureLines` | A regex for the lines that say what broke; otherwise the last 40 lines | Stop hook |
| `app.start`, `app.env`, `app.ports` | How `verify` starts a second instance: `{port}` from the range, `{dataDir}` a fresh scratch folder, so it runs on throwaway data | `verify` |
| `github.rulesetId`, `github.ciCheck`, `github.reviewCheck` | The live ruleset and the names of the required checks | `rules/github.md`, `review-work`, setup |
| `github.requiredApprovals` | How many people other than the author must approve a PR on GitHub (a number, 0 or more). 0 or missing: solo, the author approves the merge in chat. 1 or more: team, GitHub's Approve is the merge gate, and the ruleset requires the last push to be approved by someone else. Back to 0: setup removes this key and `github.reviewers` | setup (ruleset), `review-work` |
| `github.reviewers` | Who is requested to review every PR, minus its author: GitHub logins, or `org/team` slugs (GitHub's team auto-assignment can then pick members). Empty or missing: `review-work` asks each time | `review-work`, setup |

**Without a profile, here or on the default branch, the project isn't set up,** and the plugin stays out of the way: no guards, no
review gate, no process text. A new session only gets one line that points to `/sdlc:setup`. A profile that exists but can't be read
does the opposite: the guards ask or block until it is fixed.

## Hooks

| Hook | Event | What it does |
|---|---|---|
| `session_context.py` | SessionStart | Prints the instructions, the sealed paths and where the work stands (branch, PR, work item and its phase) |
| `unattended_context.py` | SessionStart | In an unattended run (`SDLC_UNATTENDED=1`) prints `unattended.md`; otherwise nothing |
| `subagent_context.py` | SubagentStart | Subagents don't get the SessionStart text: gives every subagent the sealed paths, and the plugin's agents the project facts |
| `protect_paths.py` | PreToolUse on the file tools | Denies sealed paths (reading too) and edits of installed plugin copies; asks before edits of workflows, the profile, `bin/` scripts, protected paths; denies a search from above a sealed path |
| `guard_bash.py` | PreToolUse on Bash | Denies `rm -rf`, `git push --force` and `--mirror` (not `--force-with-lease`), `git reset --hard`, and shell access to sealed paths; asks before commands that throw work away (`git clean -f`, `git checkout -- <file>` and `-f`, `git restore`, `git stash drop` and `clear`, `git branch -D`, `git push --delete`) and before shell writes to protected paths. It knows the ordinary spellings, also in chains, loops and `bash -c`, not every possible one |
| `reviewer_git_only.py` | PreToolUse on Bash | For `sdlc:code-reviewer` only: one read-only git command at a time |
| `review_gate.py` | PreToolUse on Bash | Denies `gh pr create` until a `sdlc:code-reviewer` review covers the branch's changes outside the review-free paths; a branch that only changes those needs none |
| `review_record.py` | SubagentStop on `sdlc:code-reviewer` | Records the commit the review saw (`Reviewed commit:` line) for the branches that contain it, also when the branch is checked out in another folder |
| `format_on_edit.py` | PostToolUse on edits | Runs the profile's formatter; tells Claude to re-read a file it changed |
| `plugin_rules.py` | PostToolUse on file tools | Adds a rule from `rules/` the first time a conversation touches a matching file |
| `phase_title.py` | UserPromptSubmit; PreToolUse on Skill; PostToolUse on work-item edits and every Bash command | Keeps the work item's phase for the session (`[build] #37 due-date-filter`), which the status line shows; in the desktop app, asks Claude to set the session title to it when it changes |
| `code_changes.py` | PreToolUse, PostToolUse and PostToolUseFailure on Bash; PostToolUse on edits | Notes which session changed code, for the Stop hook |
| `stop_tests.py` | Stop | Runs the tests when this session changed code since the last green run; a red run blocks the end of the turn. Tests that take over 280 seconds are stopped, and it says that nothing was checked. Another session in the same folder isn't held for it |

**When a guard can't run** (no `python3`, one older than 3.9, a crash, a time-out), the call is blocked or asked about, not let
through. That needs Claude Code 2.1.295 or newer; an older one lets the call through after a crash or a time-out.

### What the guards don't stop

They catch forgetting, not malice: `eval`, a script or `gh api` gets past them. For sealed paths, these stay possible: a program that
reads a whole folder by itself (`tar`, `cp -r`, a test run), and git commands that print old content (`git log -p`, `git show`,
`git diff`). Keep what must never leak out of the repo. Each hook's docstring lists its known holes.

## Make it your own

**Without changing the plugin:** the project's `CLAUDE.md` and `.claude/rules/` add to the plugin's instructions and win where they differ, for example "commit
messages are in German" or "no `docs/user-guide.md` here". Commands, folders, guarded paths and approvals are set in the
[profile](#the-project-profile-claudesdlcjson). Two things a project's text
can't change: every merge needs its approval, and the rule on sealed paths can't be loosened. Everything else can, the approvals of the other stages included. A rule can't change the hooks: what they
guard and run is set in the profile, and nothing else about them.

**Your own version:** for other stages, skills or hooks, fork the repository and install your fork instead:

1. Fork [pozyx/ai-sdlc-plugin](https://github.com/pozyx/ai-sdlc-plugin) on GitHub.
2. In a terminal, in your project: `claude plugin marketplace add <you>/ai-sdlc-plugin`, then `claude plugin update sdlc@ai-sdlc --scope <scope>` (`claude plugin list`
   shows the scope). It takes the place of the original, and the commands stay the same. Don't remove the old marketplace first: that also takes the plugin out of the
   project's settings.
3. Run `/sdlc:setup use my fork` in your projects, so that their settings and workflows point to it.
4. Raise `version` in `plugins/sdlc/.claude-plugin/plugin.json` with every change of yours, or it doesn't arrive. For the `@claude` and maintenance workflows it also
   needs a release tag: switch GitHub Actions on in your fork (it is off in a new one), then the merge creates the tag, and `/sdlc:setup` raises the workflows to it. Get later changes of the original with "Sync fork" on GitHub.

Never edit the installed copy: the next update replaces it.

**Improve it from use:** `/sdlc:retro` sorts what you accept into changes for this project only and changes that are useful everywhere. The second kind goes back
to where your plugin comes from: with write access (your own repository or fork) it prepares a PR there; otherwise it drafts an issue, which is sent only after you have
seen its text and said yes. Nothing about your project is to go into either; read the text with that in mind.

## Known limits

- One profile per repo, so one build and one test command, also when the repo holds several projects. What works: a command that runs all their
  tests, all their folders under `paths`, and a formatter per file type.
- Claude can't review PRs from forks or by Dependabot, since GitHub gives those no secrets. The check `claude-review` passes with a warning there; review
  them yourself.
- claude.ai's plugin directory refuses a plugin with files in `bin/` (Claude Code loads it). Publishing there would
  mean moving the three scripts into the skill folders and running them by path, which asks for permission outside the
  skills.
- Plugin agents ignore hooks in their own frontmatter, so the reviewer's limit is a plugin hook that checks
  `agent_type`.
- A plugin from a local marketplace loads in place from the checkout that registered it, also in that repo's worktree
  sessions; a change on a branch is tried with `claude --plugin-dir <its copy>`.

## Developing the plugin

How to propose a change: [CONTRIBUTING.md](https://github.com/pozyx/ai-sdlc-plugin/blob/main/CONTRIBUTING.md).

In a checkout of its repo (the plugin is in `plugins/sdlc/`, listed in `.claude-plugin/marketplace.json`):

```bash
claude --plugin-dir plugins/sdlc           # a session that runs this copy instead of the installed one
python3 plugins/sdlc/tests/test_hooks.py   # the hook tests (CI job hook-tests)
claude plugin validate plugins/sdlc        # the plugin
claude plugin validate .                   # the marketplace
```

The skill trigger tests (does each skill fire on the prompts it should, and only those) are in `evals/`, one folder per
case. `--scaffold` lets each case write its
small project first (`project.sh`): without a profile the plugin keeps its skills out of the way: the tests of what starts one would fail, and the others would prove nothing. They cost usage (about $8 for the suite, $2.50 with `--runs 1`), so they run by hand after a skill's `description` changes:

```bash
cd plugins/sdlc && claude plugin eval . --ablation none --no-publish --scaffold -j 5   # add --case <name> for one case
```

With `--plugin-dir` the plugin loads in place: an edit is live after `/reload-plugins` or in a new session. A session that was already open keeps the skills and hooks it loaded at its start, so test an edited skill in a new session, not the one that edited it. The `CLAUDE.md` files in
`hooks/` and `skills/` hold the notes for working on them. Bump `version` in `.claude-plugin/plugin.json` when a
change should reach projects that installed the plugin from git.
