---
name: setup
description: Sets a project up for the sdlc process - the project profile (.claude/sdlc.json), the process permissions and plan folder in .claude/settings.json, .gitignore lines, a CLAUDE.md skeleton, the process docs, the phase in the user's status line, and on GitHub a CI workflow, the Claude review workflow and a ruleset for the default branch. With "check" it only reports what is missing or has drifted; with "remove" it takes the process out of the project again. Started by the user, once per project and again after a plugin update.
argument-hint: "[check | remove | what to change]"
disable-model-invocation: true
allowed-tools: Bash(gh auth status), Bash(gh repo view *), Bash(gh secret list), Bash(gh secret list *), Bash(claude plugin list *), Bash(claude plugin marketplace list)
---

# Set a project up for the sdlc process

Arguments: $ARGUMENTS

The plugin brings the process: skills, agents, hooks and the always-on instructions. Each project brings its half: the
**project profile** `.claude/sdlc.json` (commands, folders, sealed paths, how to start the app, GitHub check names;
every key is explained in `${CLAUDE_PLUGIN_ROOT}/README.md`), permissions, a few files, and the GitHub side. This skill
sets that half up. It only adds what is missing, so running it again is safe; that is also how a project picks up what
a newer plugin version needs.

- `check` in the arguments: **check mode**, step 10 only. Read, report, change nothing.
- `remove` in the arguments: **take the process out** of the project. Follow [remove.md](remove.md) and nothing below.
- Any other text is **a requested change**, e.g. `back to solo` or `2 required approvals`. It wins over the profile's
  current value. Setup mode, but ask only what that change needs and leave the other settings alone.
- Otherwise **setup mode**. First show every proposal at once (step 1), and ask on its own only what is a real choice; the rest is
  accepted in one go. One question per message ("Questions" in the sdlc instructions). Before a write,
  show what will be written: the whole file, or the diff for a file that exists. Merge into existing files; never
  overwrite, reorder or drop what is there (three exceptions: the old ask rule `Bash(gh repo *)` is replaced (step 4), going back to solo removes the profile's two team keys, and a change to a fork replaces the plugin's address).
- **Explain before asking.** The user may not know the process's terms. Each question first says in plain words what
  the setting is and what it does in this project ("What the settings mean", below), then the proposal and why, then
  the question. A file shown for approval gets a line per key or rule group under it, not just the JSON.
- **First read `${CLAUDE_PLUGIN_ROOT}/instructions.md`** if its text isn't in this conversation: in a project without a profile
  the hooks don't add it. Where it says CLAUDE_PLUGIN_ROOT, that is the folder it is in. From the profile's first write on, the guards are active too.
- **Drafts** go in the scratchpad under a plain file name: `claude.yml`, not `…/.github/workflows/claude.yml`; `sdlc.json`, not `…/.claude/sdlc.json`. The guard goes by the path and would
  ask for the draft too, although nothing in the project changes. With a plain name only the real write asks.
- Never open, list or name what is inside a sealed path. Never handle a secret: a token goes from the user to GitHub.
- `<default>` is the repo's default branch (the session context names it).

## The six steps

Open a first setup with this overview, in the user's words, before you look at anything: setup brings the process into this project; it takes a while, because the build and the
tests run once; **nothing is written before their yes**; and these steps come:

1. **Look at the project** and show all proposals in one table. The user accepts or changes them (step 1 below).
2. **Write the files** on a branch: profile, permissions, `CLAUDE.md`, process docs (steps 2 to 7).
3. **Personal extras:** the name on approvals, the status line, a browser tool (steps 5a, 8 and 8a).
4. **Workflows on GitHub:** the tests, the review by Claude, and if wanted `@claude` and the maintenance check (step 9, 1 and 2). The user allows the Claude app and stores a token.
5. **The pull request** with all of it, reviewed and checked (step 9, 3). The user merges it, or says so.
6. **The rule for the default branch,** so that only checked pull requests get in (step 9, 4).

Without GitHub, 4 to 6 fall away: say so. When one of the six begins, say it in the heading of the message: "**Step 4 of 6: workflows on GitHub**", with a sentence on what it is for. A
run that only changes something names the steps it needs and skips the overview. In check mode there are none.

## What the settings mean

Say it this way, in the user's terms, before asking about one:
- **Project profile** (`.claude/sdlc.json`): the facts the plugin needs about this project; the hooks, skills and
  agents read it. Committed, so the team shares it.
- **Build and test commands:** the checks Claude runs. Without anything to build, the build command can be another check, such as a linter or a
  validation. After every turn that changed code, the Stop hook runs the
  tests and sends a red turn back to be fixed, so they should be quick. It stops them after 280 seconds; a project whose tests
  take over a minute or two gets a quicker command for that hook (`stopTests.command`), and verify still runs them all.
- **Formatter:** runs on each file right after Claude edits it, so the code keeps the project's style.
- **Code and test folders** (`paths.code`, `paths.tests`): which changes count as code, so the tests run and a review
  is needed for them. **Generated** files: reviews and searches skip them. **Review-free** paths (default `docs/`):
  changes there need no new code review before a PR.
- **Failure lines:** a pattern that picks out the lines saying what broke, so a red run shows those instead of the
  last 40 lines of output.
- **Sealed paths:** files or folders Claude must never see. The guards block every call that names one or
  searches from above it, and Claude is told never to name them. It is a guardrail, not a lock: a program that reads a whole
  folder by itself (a copy, an archive, a test run) and git commands that print old content can still show them. For real customer data, secrets kept in files, an answer key.
- **Protected paths:** files Claude may change, but only after asking you each time. For generated or vendored code,
  infrastructure.
- **The app** (`app`): how `/sdlc:verify` starts a second copy of the app on its own port, with its data in a scratch
  folder, to try a change in a real browser without touching your own copy or data.
- **Plan folder** (`plansDirectory`): where plan mode keeps its drafts, so they stay in the repo.
- **Permissions:** *allow* runs without asking (read-only git and gh, the project's own commands), *ask* always
  asks (push, merge, GitHub API), *deny* is never allowed (force push, `rm -rf`, reading secrets).
- **The plugin for the team** (`enabledPlugins`): turns the plugin on for everyone who opens the project.
- **Status line:** the line under the prompt in a terminal; the plugin can add the work item's phase to it.
- **CI, review workflow, ruleset:** GitHub builds and tests every PR, Claude reviews it, and the default branch only
  takes PRs that passed both. PRs from forks and by Dependabot get no secrets from GitHub, so Claude can't review them there: the check passes with
  a warning, and a person reviews them.
- **Browser tool** (web apps, optional): lets Claude click through the app in Chrome for `/sdlc:verify`. Without it everything else works;
  `verify.md` then says which steps nobody ran.
- **`@claude` on issues** (optional): someone with write access mentions `@claude` on an issue, and Claude does the whole
  work item on GitHub's servers with nobody in the chat, then opens a PR that a person approves. For small, clear items.
  It uses the subscription, and it runs with a token that can write to the repo: start it only on issues you have read.
- **Maintenance check** (optional): on a schedule, Claude looks through the project on GitHub's servers and keeps what it
  finds in one issue, the maintenance report. It changes no code, and its token couldn't. **How often** (default weekly)
  and **what to look for** are yours: outdated or vulnerable packages, leftover TODOs, code no test covers, and any check of your
  own in words. Each run uses the subscription.
- **Required approvals** (`github.requiredApprovals`): how many people other than a PR's author must approve it on
  GitHub before it can merge. **0** (solo): you approve each merge in chat, and Claude records it in the work item's
  `review.md`. **1 or more** (team): a teammate's Approve on GitHub is the merge gate, and the ruleset also requires
  the last push to be approved by someone other than its pusher, so nothing slips in after a review. GitHub never
  counts the author's own approval and only counts people with write access, so with 1 or more, a repo where you're
  alone can't merge anything.
- **Reviewers** (`github.reviewers`, team only): who `/sdlc:review-work` asks to review every PR, leaving out its
  author. A small team lists everyone's GitHub login (the first approvals settle it); a few default reviewers work too,
  since anyone with write access may still approve; in an organization, a team slug (`org/team`) lets GitHub's team
  auto-assignment pick members (round robin or load balance, set on the team's page on GitHub). Empty: review-work asks
  each time. Any PR can still get other reviewers on request.

## 1. Look (read only)

- **Tools first,** because a missing one stops everything later:
  - `python3 --version`: 3.9 or newer. Missing or older: say so and **stop here**. The hooks need it, and once the profile exists the guards block
    every shell and file call without it.
  - `claude --version`: 2.1.295 or newer. Older: go on, but say that a guard that crashes lets the call through.
  - Windows without WSL (`uname -s` says `MINGW`, `MSYS` or `CYGWIN`): warn that nobody has tested the plugin there, that WSL is the supported way, and go on.
- **Repo:** its root, uncommitted changes, `<default>`. **GitHub:** `gh auth status`, then
  `gh repo view --json nameWithOwner,defaultBranchRef,viewerPermission,visibility`. **The work-item stages need GitHub:** the intent starts from an
  issue, and the review ends in a PR. Without a GitHub remote or `gh`, say so at once, and ask: set GitHub up first (proposed), or only the guards and
  the tests at the end of a turn. Then step 9 is skipped.
- **What exists:** `.claude/sdlc.json`, `.claude/settings.json`, `.gitignore`, `CLAUDE.md` and its sections, the three
  process docs (step 7), the status line (step 8), `.github/workflows/`, `.github/rulesets/`; on GitHub the rulesets
  (`gh api repos/<owner>/<repo>/rulesets`) and the secret names (`gh secret list`).
- **Commands:** what the project already uses wins: its CI workflows, README, CLAUDE.md, `package.json` scripts,
  Makefile targets. Fallbacks by stack:
  - .NET (`*.slnx`, `*.sln`, `*.csproj`): `dotnet build`, `dotnet test`; format `\.cs$` →
    `dotnet format whitespace --folder --include {file}`.
  - Node (`package.json`): its `build` and `test` scripts, with the package manager its lockfile names; format, if
    Prettier is set up, `\.(jsx?|tsx?|css|json|md)$` → `npx prettier --write {file}`.
  - Python (`pyproject.toml`, `requirements*.txt`): `pytest`, through `uv run` or `poetry run` if the project uses
    them; format, if Ruff or Black is set up, `\.py$` → `ruff format {file}` or `black -q {file}`.
  - Go (`go.mod`): `go build ./...`, `go test ./...`; format `\.go$` → `gofmt -w {file}`.
  - Rust (`Cargo.toml`): `cargo build`, `cargo test`. JVM (`pom.xml`, `build.gradle*`): `mvn -q compile` and
    `mvn -q test`, or `./gradlew assemble` and `./gradlew test`. Anything else: ask.

  Check each command exists (`command -v`), and run the build and the tests once: they must pass, and their time
  matters, because the Stop hook runs the tests at the end of every turn that changed code. Over two minutes: propose a
  `stopTests.command` that runs a quick part of them (the unit tests, or only what changed). A formatter must be fast
  and take one file.
- **Several projects in one repo:** there is one profile, so one build and one test command for all of them. Propose a command that runs every
  project's tests (`make test`, a workspace command, `npm test && (cd api && pytest)`), a quicker `stopTests.command` if that is slow, and all their
  folders under `paths`. Formatters can differ, by file name. Say that it's a limit: `verify` and the CI always run everything.
- **Folders:** code (`src/`, `lib/`, `app/`, …) and tests (`tests/`, `test/`, `__tests__/`, or `**/*_test.go` next to
  the code). Add to the code paths the build files that change what the tests run against: solution or project files,
  the toolchain pin, the lockfile. Generated files that reviews and searches skip: migration snapshots, generated
  clients.
- **Failure lines** (optional; without them the Stop hook shows the last 40 lines of a red run): a regex for the lines
  that say what broke. Starting points: .NET `error [A-Z]+\d+|^\s*Failed |Assert\.|Expected|Actual`; pytest
  `^(FAILED|ERROR) |^E `; Go `^--- FAIL|^FAIL|panic:`; Jest or Vitest `✕|×|FAIL |Expected|Received`.
- **The app:** does it have a UI or an API for `/sdlc:verify` to smoke-test? Then find how to start a second instance
  on a port of its own (`{port}`) with its data in a scratch folder (`{dataDir}`), through a flag or an environment
  variable, so a check never touches the user's own instance or data.

If the profile names a ruleset, or one covers `<default>`, compare it here ("Compare" in [ruleset.md](ruleset.md)): a
live update still to do from an earlier run is something to change, even when all the files are complete.

Then show one message:
- **Something to add or change:** a table with a row per item: what exists, what this run proposes (the value itself, not "to be asked"), and why in a
  few words. Optional parts (`@claude`, maintenance check, status line, browser tool) are proposed as "no, unless you want it". Mark the rows that are
  **a real choice**: those the code can't answer (sealed and protected paths, the optional parts). Two are never part of "accept all", because the answer is easily missed there: mark them **asked on
  its own**, and ask each as one question with the proposal: whether others approve (step 3) and how a merge reaches the users (step 6). Then ask
  once: **Accept all**, **Ask me the real choices**, or name what to change. Everything not named counts as accepted; writes on GitHub and the ruleset are
  still asked for one by one, at their step.
- **Nothing to add or change:** no table and no list of what was checked, because the settings get overlooked below it.
  Only these three parts, then stop:
  1. One line: "Everything is set up, nothing to change." If something was skipped (e.g. step 9, without GitHub or
     `gh`), a second line says what and why.
  2. The settings people change later, each with its current value and what to type, e.g. "Required approvals: 0
     (solo). To change: `/sdlc:setup 1 required approval`": the required approvals and reviewers, sealed and protected
     paths, the build, test and format commands, and how the app starts.
  3. A last line: "For the full status: `/sdlc:setup check`."

## 2. Branch

The setup's files are a change like any other. On `<default>` with a clean tree: `git switch -c sdlc-setup`.
Installing the plugin at project scope leaves `.claude/settings.json` uncommitted: that change belongs to the setup, so take it along, and the tree
counts as clean.
Otherwise say which branch you're on and ask whether the changes go there.

## 3. The profile `.claude/sdlc.json`

Write the file as accepted in step 1. Leave out a key you couldn't settle rather than guess. Ask only what is still open, one question per message:
- `sealedPaths`: is there anything Claude must never open, list or name (an answer key, a folder of customer data)?
  Default: none. The hooks then deny every tool on it, every session is told, and step 4 adds deny rules.
- `protectedPaths`: anything whose edits should ask first (generated or vendored code, infrastructure)? Default: none.
- `app`, if step 1 didn't settle it.
- `github.requiredApprovals` (with GitHub only): in a first setup **always ask, also when nobody else has access yet**: "Will someone else approve your pull requests, or do you
  work on this alone?" Never conclude it from the list of collaborators. If the repo has other people with write access (`gh api repos/<owner>/<repo>/collaborators --jq '.[].login'`,
  an ask-listed read), say who. Alone: 0. Others: how many approvals (proposed: 1). **Others, but nobody has access yet:** say how to add them (on GitHub: **Settings**, **Collaborators**,
  **Add people**; in an organization, a team with the role Write), and that with 1 or more nobody can merge until someone has accepted. Offer to start with 0 until then, and
  `/sdlc:setup 1 required approval` later. In a later run the profile's current value stays; going back to solo is the user's answer 0. Team mode wants the ruleset (step 9): without one GitHub
  enforces no approvals, and only review-work's own count holds the merge. Write the key only when it's 1 or more.
- `github.reviewers`, only when it's 1 or more: who is requested on every PR (the options in "What the settings
  mean"). Default: the profile's current list; without one, the other collaborators, if there are at most four;
  otherwise ask.
- Back to solo (0): remove both keys, the one removal setup makes in an existing profile; show it in the diff. The
  live ruleset still requires approvals until 9.4 loosens it, before the PR is opened.

Write pretty-printed JSON, two-space indent, backslashes in regexes doubled. The guard asks again before this write,
because the profile controls the guards. From the next prompt on, the session context says if the hooks can't read it.

## 4. `.claude/settings.json` (committed, shared with the team)

Merge into it:
- `"plansDirectory": "docs/work/.plans"`: plan mode's drafts stay inside the repo, and `/sdlc:plan-work` copies the
  approved plan into the work item.
- `permissions.allow`: read-only git and gh: `Bash(git status *)`, `Bash(git diff *)`, `Bash(git log *)`,
  `Bash(git branch --show-current)`, `Bash(git branch --list *)`, `Bash(git branch -a)`,
  `Bash(git branch -a --no-merged *)` (the branch search in `work-items.md`; not `Bash(git branch *)` or
  `Bash(git branch -a *)`, which would also allow `-D`; git refuses `-D` together with `--no-merged`, exit 129, so
  this one only lists), `Bash(gh issue view *)`, `Bash(gh issue list *)`,
  `Bash(gh pr view *)`, `Bash(gh pr list *)`, `Bash(gh pr checks *)`, `Bash(gh repo view *)`, `Bash(gh repo list *)`; and `Bash(gh run rerun --job *)`, which starts a check again
  whose review wasn't posted. The rule covers every job: if a workflow deploys or publishes, say so and leave it out, then starting a check again asks. The plugin's scripts: `Bash(sdlc-pr-status *)`,
  `Bash(sdlc-retro-gather)`, `Bash(sdlc-retro-gather *)`. Each profile command as `Bash(<command>)` and
  `Bash(<command> *)`; a format command up to its first `{`, e.g. `Bash(dotnet format *)`.
- `permissions.ask`: `Bash(git push *)`, `Bash(gh pr merge *)`, `Bash(gh api *)`, and the `gh repo` commands that change something:
  `Bash(gh repo create *)`, `Bash(gh repo new *)`, `Bash(gh repo delete *)`, `Bash(gh repo edit *)`, `Bash(gh repo rename *)`, `Bash(gh repo archive *)`, `Bash(gh repo unarchive *)`,
  `Bash(gh repo fork *)`, `Bash(gh repo sync *)`, `Bash(gh repo deploy-key *)`, `Bash(gh repo autolink *)`. An older setup wrote `Bash(gh repo *)`, which also stops the plugin's own `gh repo view` (an ask rule
  wins over an allow rule): replace it with these.
- `permissions.deny`: `Bash(git push --force *)`, `Bash(git push -f *)`, `Bash(git reset --hard *)`, `Bash(rm -rf *)`,
  `Read(./**/.env)`, `Read(./<path>/**)` for each sealed path, and files with real data the user names (e.g.
  `Read(./**/*.db)`). The hooks enforce more than these; the rules make the intent visible in `/permissions`.
- The plugin for the team: `"enabledPlugins": {"sdlc@<marketplace>": true}`, the marketplace from
  `claude plugin list --json`. If `claude plugin marketplace list` shows that marketplace's source on GitHub or another
  git host, add it under `extraKnownMarketplaces` too.
  An entry there that names another git host address than the one the plugin was installed from (the user has changed to a fork; never for a plugin from a local
  folder): propose to replace it, and the address and
  release in the `@claude` and maintenance workflows with it.
  Say what each teammate does, once per clone, since the committed settings alone install nothing:
  `claude plugin marketplace add <owner>/<repo>`, then `claude plugin install sdlc@<marketplace> --scope project`. A
  marketplace in a local folder is never committed, since its path is the user's own: each person adds it once with
  `claude plugin marketplace add <path> --scope local`.

## 5. `.gitignore`

Add what is missing, under a `# sdlc plugin` comment: `docs/work/.plans/` (plan drafts), `.claude/worktrees/` (Claude
Code's worktrees, not ignored on their own), `.claude/settings.local.json` (personal settings).

## 5a. The approver's name

Personal, not in a file: every approval is recorded with a name. If `git config sdlc.approver` is empty, ask once: "Which name should your
approvals carry?" Propose the first name from `git config user.name`, and say when that looks like a handle, and that the records are committed, so in a public repo everyone
can read the name. Then `git config sdlc.approver "<name>"`: it holds for this clone and its worktrees, and each teammate sets their own.

## 6. `CLAUDE.md`

The plugin's instructions bring the process. CLAUDE.md holds the project's own facts. If it's missing, offer a draft
from the code with three sections:
- `## Commands`: build, test, one test, run the app.
- `## Architecture`: the layers, where the business rules live, then a repo map with one line per main folder.
  `sdlc:codebase-explorer` reads this map instead of the whole tree.
- `## Releases`: how a merge reaches the users, in a line or two. Always ask it as a question of its own, never as a row that is accepted with others, also in a project that is set up but has no such section: **"How does a merge
  reach your users?"** By itself after every merge; with a version that someone releases; through release branches; on fixed dates; or nobody uses it yet. Suggest the answer that the
  repo shows, and say from what: `git tag`, `gh release list`, workflows that deploy or publish and what starts them, branches like `release/*`.
  Write what happens and who or what starts it, e.g. "Users get a merge with the next version: a maintainer publishes a release on GitHub, and `release.yml` does the
  rest." With release branches, also which ones users run. If CLAUDE.md already says it elsewhere, propose to put it under this heading. The plugin only reads it and starts no release by itself.

If it exists, offer only a missing section. Lines that repeat the plugin's instructions (one question per message,
which subagent to use) cost always-on context twice: point them out, and remove them only if the user agrees.

## 7. Process docs

Copy the missing ones from `${CLAUDE_PLUGIN_ROOT}/templates/docs/`: `docs/process-log.md`, `docs/features.md`,
`docs/user-guide.md`. The last two fit an app. A library, a command-line tool or a plugin often has a README that does their job: propose to skip them then,
and write in CLAUDE.md that the README is the product doc. For an app that already does things, offer to draft `docs/features.md` from the code instead of
the bare template (one section per area: the rules, limits and messages a user meets; `Status: draft`), and the user
guide from the UI. The user reviews the drafts like any other. `docs/work/` and `docs/retros/` appear with the first
work item and the first retro.

## 8. Status line (personal, optional)

The plugin can show the work item's phase, e.g. `[build] #37 due-date-filter`, in the status line under the prompt
(a terminal shows it; the desktop app shows the phase in the session title instead, with no setup). A plugin can't set
a status line, and a status line doesn't get the plugin's `bin/` on its PATH, so the setting points at a stub the
plugin keeps up to date at a fixed path: `${CLAUDE_PLUGIN_DATA}/sdlc-statusline`. If that file doesn't exist yet, the
session started before the plugin was installed or updated: say so, and offer this step again in a new session.
If the path's folder ends in `-inline`, the plugin was loaded with `--plugin-dir` for this session only: a normal
session keeps a stub in a different folder, so this one would go stale. Say so, and offer this step in a session that
loads the installed plugin instead.

This is the user's own setting, never the team's: it goes to `.claude/settings.local.json` (this project only, not
committed). Look for an existing `statusLine` in `~/.claude/settings.json`, `.claude/settings.json` and
`.claude/settings.local.json` (the last one set wins), then:
- **None:** ask whether to add the phase. If yes, offer to write
  `"statusLine": {"type": "command", "command": "'${CLAUDE_PLUGIN_DATA}/sdlc-statusline'"}`, or show it for the user to
  add.
- **One exists:** show it, and ask first whether to touch it at all. A setting in `.claude/settings.local.json` would
  *replace* it in this project, not add to it, so the only way that keeps it is a merge:
  - **Chain** (works with any command): the stub prints the phase on a line of its own, then runs their command with
    the same input below it:
    `"command": "'${CLAUDE_PLUGIN_DATA}/sdlc-statusline' --then '<their command>'"`, single quotes inside their
    command written as `'\''`, and their other keys (`padding`, `refreshInterval`) kept. Show the result and offer to
    write it, or show it for the user to add.
  - **A tool with segments of its own**, where you recognise it (e.g. ccstatusline: a `custom-command` widget, in
    `~/.config/ccstatusline/settings.json`, with `commandPath` set to the stub): offer it as the alternative, as steps
    for the user in that tool's own editor, since its config isn't this project's. Say what isn't certain (whether
    the tool passes Claude's status-line input on to the widget's command; without it the phase is empty).
- After a write, the status line picks it up at its next refresh. If the phase doesn't appear on a work-item branch,
  run the stub by hand with `echo '{"cwd": "'$PWD'"}' | '<stub>'` to see what it prints.

## 8a. Browser tool (web apps only, optional)

If step 1 found a web UI: is a browser tool there already (Claude in Chrome, or an MCP server such as `chrome-devtools`)? Then only say so. If not, and
the user wants one, offer Chrome's own tool, for this user in this project. It needs Chrome and Node.js; under WSL, a Chrome inside WSL:
`claude mcp add --scope local chrome-devtools -- npx -y chrome-devtools-mcp@1.17.0 --isolated --usageStatistics=false`
(`--isolated`: a fresh browser profile, never the user's own). It is there from the next session on. An API or anything else without a UI doesn't need it.

## 9. GitHub (skipped without GitHub or `gh`)

1. **CI.** If no workflow runs the build and tests on pull requests, offer
   `${CLAUDE_PLUGIN_ROOT}/templates/github/ci.yml` filled in: the job name `github.ciCheck` (default `build-and-test`,
   also written to the profile), `<default>`, the build and test commands, and the stack's toolchain setup steps, each
   action at its latest major version (`gh api repos/<owner>/<action>/releases/latest`). If a CI exists, put its test
   job's check name in the profile instead.
   - **Several jobs** (a matrix, a separate lint job): the profile and the ruleset name one check. Propose a last job that waits for the others:
     `needs: [<jobs>]`, `if: always()`, and a step that fails unless every `needs.<job>.result` is `success`. Without `if: always()` it would be
     skipped after a failure, and GitHub counts a skipped check as passed.
   - **Slow jobs** (Mac or Windows machines, long end-to-end tests): propose to run them on `<default>` after a merge, not on every PR, and to
     leave them out of that last job.
2. **Claude review.** `${CLAUDE_PLUGIN_ROOT}/templates/github/claude-code-review.yml` →
   `.github/workflows/claude-code-review.yml`; leave out the template's first comment; if a different one exists, show the diff and ask. It reviews every
   push to a PR with the `code-review` plugin and fails when that push got no review. Its check is `claude-review`
   (`github.reviewCheck`, also written to the profile). It needs the Claude GitHub app and the secret
   `CLAUDE_CODE_OAUTH_TOKEN`. If `gh secret list` doesn't show the secret, the user runs `/install-github-app` in the
   `claude` CLI (it also offers the `@claude` workflow), or `claude setup-token` and then
   `gh secret set CLAUDE_CODE_OAUTH_TOKEN` in their own terminal.
   **Before the PR, have the user confirm that the app covers this repo**: on https://github.com/apps/claude, "Configure", the account, "Repository access".
   You can't read it with `gh`, and without it the PR's review check is red ("Claude Code is not installed on this repository").

   **`@claude` on issues** (optional, same app and secret): ask whether they want it. If yes, fill in
   `${CLAUDE_PLUGIN_ROOT}/templates/github/claude.yml` → `.github/workflows/claude.yml` as its first comment says, and leave that
   comment out; the file from `/install-github-app` has the same name, so show the diff. The plugin's address comes
   from `claude plugin marketplace list`, and `{{pluginTag}}` is the release to run: `v<version>` of the installed plugin, if
   `git ls-remote --tags <address>` has it, else the newest one there (none: say so and skip this). It stays at that release until setup changes it; a marketplace in a local folder can't work on GitHub: say so and skip this.
   **Say in one line of that question, without asking about it:** "It may build and test on pull requests it opened itself; such a PR can carry code that a stranger's issue asked for, so read it before
   you start another run on it." (`restrict_untrusted_prs`: on a PR by someone without write access the action blocks every command that runs its code, and it counts Claude as
   such. The template turns that off for Claude's own PRs only; without it Claude couldn't test a change asked for there. Only if the user objects, remove the line and its comment.)
   **An app that Claude starts there** (`app` in the profile) needs no rule of its own: the workflow's script starts it, with `app.start` from the profile on the default branch. So a change to
   `app` counts there once it is merged. `{{pluginFolder}}` is the plugin's folder in its marketplace (`source` in the marketplace's `marketplace.json`, without the `./`). Take rules for
   `app.start` that an older setup wrote out of the workflow.
   After a push by Claude to an
   open PR, GitHub may hold the checks until someone with write access starts them on the PR's page ("Approve workflows to run").
   That runs the PR's code too, so they read the change first. It works once the file is on `<default>`.

   **Maintenance check** (optional, same secret): ask whether they want it. If yes, two questions: **how often** (weekly,
   proposed; every night, for a large or busy project; monthly) and **what to look for** (all three checks, proposed; some of
   them; plus any of their own). Fill in `${CLAUDE_PLUGIN_ROOT}/templates/github/claude-maintenance.yml` →
   `.github/workflows/claude-maintenance.yml` as its first comment says, and leave that comment out. Create the label:
   `gh label create maintenance --description "Findings of the maintenance check"`. Once the file is on `<default>`, offer a first
   run by hand (`gh workflow run claude-maintenance.yml`). In a public repo GitHub turns schedules off after 60 days without
   activity; say so. Both answers live in that file only (`cron` and `prompt`), so a later change, e.g.
   `/sdlc:setup maintenance every night, only packages`, edits those two lines (a check
   that needs another tool also needs its setup step and allow rule), and `/sdlc:setup no maintenance` removes the file. In the
   `prompt` line, double an apostrophe (`''`): it stands in single quotes.
3. **Commit and PR.** Commit the setup's files on the branch (ask first). Offer the PR: `sdlc:code-reviewer` reviews the
   branch first (the review gate holds `gh pr create` until a review covers it), then push, write the PR's text to a file, and run
   `gh pr create … --body-file <file>` as a command of its own (the gate refuses it combined with others). Pushing
   workflow files needs the `workflow` scope on the `gh` token. Wait for the checks with `sdlc-pr-status <n>`. The merge
   is the user's call. **Once it is merged in this session** (by you on their word, or they say so), go on by yourself: `git fetch origin <default>:<default>`, `git switch <default>`,
   wait for the CI run on `<default>`, then 9.4. A second `/sdlc:setup` is only for a merge that comes later. When a ruleset already covers `<default>` and this run changes it, do 9.4 before this commit: the
   changed file goes in this PR, and a loosening goes live before the PR is opened.
4. **Ruleset**, once the CI check has run on `<default>` and the review check on a PR (it runs only there; the setup PR's own counts, also with its
   warning that a PR which adds the workflow isn't reviewed): in a new project after the setup PR is merged, on
   a re-run at once. If they haven't run yet, say so and stop: running `/sdlc:setup` again picks it up. Follow
   [ruleset.md](ruleset.md): how to fill the file from `${CLAUDE_PLUGIN_ROOT}/templates/github/ruleset.json`, what to show before each write, and the order of the live change and
   the PR. Read it only when there is a ruleset to create, change or compare.

Finish with a short list: what was written, what was skipped and why, and what the user still has to do (the secret,
`/install-github-app`, adding a local marketplace on each machine, the status line in a new session, the merge).

## 10. Check mode

Read only: no writes, and no questions until the report is done (the `gh api` reads may still ask for permission:
`gh api` is on the ask list). Report a table with one row per item: **ok**, **missing**, **drift** (differs from what
setup would write) or **off** (a guard that doesn't run, and why), and what to do about it.
- **Approver's name:** `git config sdlc.approver`; without it the first name in git's user name is used (say which).
- **Tools:** `python3` (3.9 or newer), `claude` (2.1.295 or newer), `git`, `gh` and `gh auth status`; each profile command on the PATH; a browser tool
  when `app` is a web UI (**off** without one, it's optional).
- **Profile:** valid JSON, only known keys (a misspelt key is ignored without a word), a test command (without one the
  Stop hook is off), the `paths` exist (sealed paths: not checked, since naming one is denied; say so), `app` set
  when the app has a UI or API (without it `/sdlc:verify` can't smoke-test), the GitHub names and id set (a new
  ruleset's id is missing on `<default>` until its PR is merged: say so, not missing).
- **Status line:** whether the setting in force runs the stub (directly or with `--then`), and whether the stub exists.
  Not set up is **off**, not missing: it's optional.
- **Settings:** `plansDirectory`; the allow, ask and deny rules from step 4, including one per sealed path and per
  profile command; `enabledPlugins`.
- **Files:** the `.gitignore` lines; CLAUDE.md's three sections (no `## Releases`: **missing**), and lines in it that repeat the plugin's instructions;
  the process docs.
- **GitHub:** the CI runs the profile's commands under the profile's check name; the review workflow against the
  template (diff, leaving out the template's leading `#` comment block, which only describes the template); the `@claude`
  workflow against its template filled in from the profile (the browser parts or the `restrict_untrusted_prs` line left out
  is a choice, not drift, and a re-run doesn't propose them again; not there, or without the plugin: **off**, it's optional; say whether
  `restrict_untrusted_prs` is off for Claude's own PRs); the
  maintenance workflow the same way (not there: **off**; its schedule and checks are the project's choice: report them, they
  aren't drift), and whether its label exists; the secret
  by name; the live ruleset against `<default>`'s file and profile ("Compare" in [ruleset.md](ruleset.md)).
- **Release in the workflows:** the tag that `claude.yml` and `claude-maintenance.yml` clone, against the installed plugin's version. Older:
  **drift**; a re-run offers the newer one, with a link to what changed (`https://github.com/<owner>/<repo>/releases`). Without a tag (a file from
  before 0.10): it runs whatever is newest, so propose the pinned form.
- **The plugin:** its version (`${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`) and where it loads from.

End with the number of items to fix, and that `/sdlc:setup` proposes exactly those.
