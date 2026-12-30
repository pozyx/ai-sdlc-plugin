# AI SDLC: a development process for Claude Code

AI SDLC is a plugin for [Claude Code](https://code.claude.com). SDLC stands for software development life cycle. The plugin takes each piece of work from a GitHub issue to a merged pull request in small stages, and you approve every stage
before the next one starts. Inside Claude Code the plugin is called `sdlc`, so its commands start with `/sdlc:`. `ai-sdlc` is the marketplace it is installed from.

- **You decide, Claude writes.** What to build, how it should behave and how it gets built are short files in your repository. You read them before there is any code.
- **Tests come first,** are seen failing, and only then comes the code.
- **Someone else looks at it:** a separate reviewer agent before the pull request, and a second review by Claude on GitHub.
- **Guards** stop the accidents: a force push, `rm -rf`, a pull request without a review. A turn that ends with failing tests is sent back.
- **It improves itself:** a retro looks at how the work went and suggests what to change in the process.

It suits one person or a small team who want Claude to do most of the work and still want to know what gets merged. For throwaway code it is too much.

**New to this way of working?** The article [From Idea to Merge: A Practical SDLC with Claude Code and GitHub](https://martinpozor.substack.com/p/from-idea-to-merge) explains why the process looks like this and
follows one real feature through every stage.

**Contents:** [What you need](#what-you-need) · [Install](#install) · [Quick start](#quick-start) · [One piece of work, start to finish](#one-piece-of-work-start-to-finish) ·
[Not everything takes the full way](#not-everything-takes-the-full-way) · [Commands](#commands) · [Settings](#settings) · [Alone or in a team](#alone-or-in-a-team) ·
[From the merge to your users](#from-the-merge-to-your-users) ·
[Claude on GitHub](#claude-on-github) · [Several things at once](#several-things-at-once) · [What it costs](#what-it-costs) ·
[What it runs, and what it can't stop](#what-it-runs-and-what-it-cant-stop) · [Update](#update) · [Remove](#remove) · [Make it your own](#make-it-your-own) ·
[Troubleshooting](#troubleshooting)

## What you need

| | |
|---|---|
| System | Linux, macOS, or Windows with [WSL](https://learn.microsoft.com/windows/wsl/install) |
| [Claude Code](https://code.claude.com/docs/en/setup) | 2.1.295 or newer (`claude --version`) |
| Python | `python3` 3.9 or newer. The guards are written in it; there is nothing else to install |
| `git` and the [GitHub CLI](https://cli.github.com) | `gh`, signed in (`gh auth login`) |
| A repository on GitHub | Work starts from an issue and ends in a pull request |
| Optional: a Claude subscription (Pro, Max, Team or Enterprise) | For the parts that run [on GitHub](#claude-on-github), which sign in with a token of it |
| Optional: Chrome and Node.js | For web apps, so that Claude can try a change in a real browser |

**Windows without WSL is untested.** You may try it, and setup only warns. But the guards watch the Bash tool, not PowerShell. WSL is
supported, in a terminal and in the desktop app, although [the documentation](https://code.claude.com/docs/en/desktop-wsl) says that the app's WSL sessions don't load plugins.

**GitHub only, on purpose.** Other issue trackers, such as Jira or Linear, and other git hosts aren't supported, and there are no plans for them.

## Install

In a terminal, in the project you want to use it in:

```bash
claude plugin marketplace add pozyx/ai-sdlc-plugin
```

```bash
claude plugin install sdlc@ai-sdlc
```

Then start a new Claude Code session. In a session, `/plugin marketplace add …` and `/plugin install …` do the same.

This installs it for you, in all your projects. In a project that isn't set up it does nothing, except for one line at the start of a session that points to `/sdlc:setup`.

**In a team,** setup writes the plugin into the project's committed settings. That turns it on for everyone but installs nothing, so each person runs this once per clone:

```bash
claude plugin marketplace add pozyx/ai-sdlc-plugin && claude plugin install sdlc@ai-sdlc --scope project
```

## Quick start

**1. Set the project up,** once. In a Claude Code session in the project, type:

```
/sdlc:setup
```

It takes six steps, says which one it is at, and writes nothing before your yes:

1. **Look at the project** and show one table with everything it proposes. Accept it, or say what to change. It asks on its own whether others approve, and how a merge reaches your users.
2. **Write the files** on a branch: the project profile, the permissions, `CLAUDE.md`, the process docs.
3. **Personal extras:** the name on your approvals, the status line, a browser tool for web apps.
4. **Workflows on GitHub:** your tests, the review by Claude, and if you want them `@claude` and the maintenance check.
5. **The pull request** with all of it. You merge it like any other.
6. **The rule for the default branch,** so that only checked pull requests get in.

For the review by Claude on GitHub it asks you to do two things yourself: allow the [Claude GitHub app](https://github.com/apps/claude) on the repository, and store a token as a
secret. Claude never sees the token.

**2. Start with something small.** Take an issue you already have, or just describe an idea:

```
/sdlc:intent 37
```

```
/sdlc:intent the list should show only the tasks that are due this week
```

**3. Read, then answer.** Claude writes a short file, links it and asks for your approval. Type "approve", or say what to change. From here on Claude tells you what comes next.
"Continue" picks the work up again at any time, also in a new session.

## One piece of work, start to finish

```mermaid
flowchart TB
    subgraph one [Decide]
        direction LR
        I([Issue]) --> A[Intent] -- ✓ --> B[Spec] -- ✓ --> C[Plan]
    end
    subgraph two [Deliver]
        direction LR
        D[Build] --> E[Verify] -- ✓ --> F[Review] -- ✓ --> G([Merged])
    end
    one -- ✓ --> two
```

✓ is your approval. Nothing goes past it without you.

Say issue 37 asks for a filter for tasks that are due soon. The work gets a branch and a folder of its own, `docs/work/37-due-date-filter/`, and every stage but the build leaves one file there.

| Stage | What happens | What you do |
|---|---|---|
| **Intent**<br/>`/sdlc:intent 37` | Claude reads the issue, asks what is unclear, one question at a time, and writes `intent.md`: the problem, who has it, how you'll know it's solved, what is left out | Check that it's the right problem. Approve |
| **Spec**<br/>`/sdlc:spec 37` | `spec.md`: how the filter behaves, the edge cases (due today? no date at all?), and numbered criteria that a test can check: "AC3: Given a task without a date, when the filter is on, then the task isn't shown" | Read the criteria: they are what you get. Approve |
| **Plan**<br/>`/sdlc:plan-work 37` | `plan.md`: the design choices and what was turned down, the steps, the files, a test for every criterion, the risks | Look at the design choices. Approve |
| **Build**<br/>no command | A separate agent writes the tests from the criteria. They fail and are committed. Then Claude writes the code until they pass | Nothing, unless Claude asks |
| **Verify**<br/>`/sdlc:verify 37` | Claude runs everything, matches each criterion with the test that proves it, and tries the running app with throwaway data, for a web app in a browser. `verify.md` holds the result, also what couldn't be checked | Read what wasn't checked. Try it yourself if you like. Approve |
| **Review**<br/>`/sdlc:review-work 37` | An agent that didn't write the code reviews it. You go through its findings: fix, or leave with a reason. Then come the pull request, the checks and the review on GitHub, and `review.md` | Decide on the findings. Then "approve for merge" |

- **What counts as approval:** only a clear "approve" in your own message. "Looks good" doesn't, and neither does anything Claude reads in an issue or a comment.
- **Approve and start the next stage, or only approve:** Claude offers both. The stages needn't happen in one sitting.
- **You don't have to type the commands.** "Write the spec" or "continue" works too.
- **You can clear the conversation between stages** (`/clear`). The files hold the work.
- **Changed your mind?** Say so. The file goes back to a draft, and so do the later ones that depend on it.
- **Where am I?** The session title in the desktop app shows it, for example `[build] #37 due-date-filter`. In a terminal, the status line can.

You can look at real items in [ai-sdlc-playground](https://github.com/pozyx/ai-sdlc-playground), the small web app where the plugin is tried out.

**The retro.** Every few items, type `/sdlc:retro`. It reads the notes, the reviews and the recent work, and suggests what to add, change or remove in the process. Nothing changes
without your yes.

## Not everything takes the full way

Say it in your own words. For a small change, Claude suggests the short way by itself.

| | What happens |
|---|---|
| **A small change,** such as a typo or a bug with a clear cause | Issue, test, fix, review, pull request, and **one approval** at the end. No files. You can always choose the full way |
| **"This is urgent"** | Undo the change that broke it, or take the short way. The review, the checks and your approval stay; a test that is hard to write and the docs may follow, and an issue keeps track of them. It is finished [when your users have it](#from-the-merge-to-your-users) |
| **"Undo #12"** | A new pull request takes the change out again, and the issue is reopened. Data that was already changed gets a migration of its own; Claude says first what can't be brought back |
| **"Pause this"** | Everything is committed and pushed, and the issue says where it stands. "Continue #12" picks it up |
| **"Drop #12"** | You say why, the issue is closed, and the branch stays in case you change your mind |
| **Too big for one pull request** | Claude suggests how to split it into issues that are each useful on their own |

## Commands

| Command | What it does |
|---|---|
| `/sdlc:setup` | Sets the project up. Run it again at any time: it proposes only what is missing or new |
| `/sdlc:setup check` | Reports what is missing or has changed, and changes nothing |
| `/sdlc:setup <what to change>` | Changes a setting, in your words: `/sdlc:setup 1 required approval`, `/sdlc:setup back to solo` |
| `/sdlc:setup remove` | Takes the process out of the project again |
| `/sdlc:intent <issue or idea>` | Starts a piece of work. From an idea it drafts the issue first and creates it after your yes |
| `/sdlc:spec <issue>` | Writes the spec |
| `/sdlc:plan-work <issue>` | Writes the plan |
| `/sdlc:verify <issue>` | Checks what was built against the spec |
| `/sdlc:review-work <issue>` | Review, pull request and merge |
| `/sdlc:retro` | Improves the process |
| `/sdlc:maintenance` | Looks for outdated packages, leftover TODOs and missing tests, and keeps them in one issue |

Claude never starts `/sdlc:setup`, `/sdlc:retro` or `/sdlc:maintenance` by itself: you type them. The stage commands also start when you ask for them in words.

## Settings

Setup writes what the plugin needs to know about your project into one file, `.claude/sdlc.json`, the project profile. It is committed, so a team shares it. Change it through
`/sdlc:setup`, or by hand. For a small Python project it can be as short as this:

```json
{
  "commands": {
    "build": "ruff check .",
    "test": "pytest -q",
    "format": [{"match": "\\.py$", "run": "ruff format {file}"}]
  },
  "paths": {
    "code": ["src/", "pyproject.toml"],
    "tests": ["tests/"]
  }
}
```

The same parts for other stacks. Setup proposes what your project already uses:

| Stack | `build` | `test` | `format` |
|---|---|---|---|
| Node.js | `npm run build` | `npm test` | `npx prettier --write {file}` |
| Go | `go build ./...` | `go test ./...` | `gofmt -w {file}` |
| Rust | `cargo build` | `cargo test` | `rustfmt {file}` |
| Java, Kotlin (Gradle) | `./gradlew assemble` | `./gradlew test` | |
| .NET | `dotnet build` | `dotnet test` | `dotnet format whitespace --folder --include {file}` |

What people change most:

| You want | Setting |
|---|---|
| Claude must never open some files | `"sealedPaths": ["customer-data"]`. Read [what that can't stop](#sealed-files) first |
| Claude asks before it changes some files | `"protectedPaths": ["infrastructure"]` |
| The tests take minutes, and run after every turn that changed code | `"stopTests": {"command": "pytest -q tests/unit"}`: a quicker command for that moment. Verify still runs them all |
| Claude should try the app | `"app"`: how to start a second copy on a port of its own, with throwaway data |
| A colleague must approve every merge | `/sdlc:setup 1 required approval` |

Every key, with an example that uses nearly all of them: [the reference](plugins/sdlc/README.md#the-project-profile-claudesdlcjson).

## Alone or in a team

**Alone,** which is the default, you approve the merge in the chat.

**In a team,** set how many colleagues must approve a pull request, with `/sdlc:setup 1 required approval`. The approval is then the normal **Approve** button on GitHub. Claude asks
the reviewers you named and stops. When they have approved, say "continue". Claude checks once more and asks you before it merges. A new push after the approval needs a new one. The other stages are still approved in the
chat, by whoever does the work.

GitHub never counts the author's own approval. So with 1 or more, someone else needs write access to the repository, or nothing can be merged.

## From the merge to your users

The plugin's work ends with the merge. **Releasing and deploying stay with your project's own tools.** The plugin has no command for it, on purpose,
and Claude starts neither unless you ask.

It does keep in mind that merged isn't the same as delivered. Setup asks how a merge reaches your users: by itself, with a version that someone releases, through release branches, on
fixed dates, or not at all yet. The answer goes into your `CLAUDE.md`, under `## Releases`. Then:

- **After every merge,** Claude says in one line what is still needed before users have the change.
- **An urgent fix** isn't finished until they have it. Its issue stays open until you say so, or until Claude sees the release or the deployment on GitHub. Say "continue #12" to have it look.
- **With release branches,** an urgent fix starts from the branch your users run, and a second pull request brings it to the default branch. Setup's rule on GitHub protects only
  the default branch. On a release branch Claude still asks for the review and your approval, but GitHub doesn't enforce them.

## Claude on GitHub

These parts run on GitHub's machines. Setup proposes the review, and offers the other two. Each is a workflow file in your repository, and uses your Claude subscription.

- **Review of every pull request.** Claude reviews each push and writes its findings as comments. Drafts are skipped. Pull requests from forks and by Dependabot can't be reviewed,
  because GitHub gives them no secrets: the check passes there with a warning, and you review them yourself. [Read them before you check them out](#what-it-runs-and-what-it-cant-stop).
- **`@claude` on an issue** (optional). Mention `@claude` on an issue, and Claude does the whole piece of work with nobody in the chat, then opens a pull request. That is the only
  approval, so use it for small, clear items. If something important is unclear, it asks on the issue and stops.
  Only people with write access can start it. The issue's text can come from strangers, though, and the run can write to your repository: **read the issue before you mention `@claude`.**
- **Maintenance check** (optional). Every week, or as often as you say, Claude looks for outdated packages, leftover TODOs and missing tests, and keeps what it finds in one issue. It
  can't change code. Silence means that there is nothing new.

More on their security settings and limits: [unattended runs](plugins/sdlc/README.md#unattended-runs), [maintenance check](plugins/sdlc/README.md#maintenance-check).

## Several things at once

Your approvals are the limit, not the building, so there is no command that builds many items together. Two ways work well:

- **One session per item, each in a folder of its own.** `claude --worktree due-date-filter` starts a session in a separate copy of the repository (a git worktree), so two items don't
  get in each other's way.
- **`@claude` on several small issues.** Each run opens its own pull request, and you review them when you have time.

## What it costs

The plugin is free. What it uses is your Claude usage: it counts towards your subscription's limits, or is billed if you work with an API key. A few figures, measured in small
projects in 2026, as what the usage would cost at API prices. Expect more in a bigger project.

| | Measured |
|---|---|
| Review by Claude on GitHub | $0.43 to $0.83 for each push to a pull request |
| `@claude`, the full way from the issue to the pull request | about $1.60 to $3.35, up to 8 minutes |
| `@claude`, the short way for a small change | $0.54 to $0.62, 1.5 minutes |
| `@claude`, a change asked for on its pull request | about $1.00, 3 minutes |
| Maintenance check | about $0.20 to $0.80 a run, 1 to 2 minutes |
| A retro | about $2.50 |

**In the chat** one regular feature took 27 minutes from the idea to the merge, the reading included. It used 45,500 output tokens, wrote 158,000 tokens to the cache and read 12.2 million from
it; the helper agents, such as the reviewer, come on top. Most of it is reading the conversation again at every step, which is what `/clear` saves. The full way uses more than just asking Claude for a change: it writes and reads the files, and each review is done by a
fresh agent. GitHub also counts the minutes its machines run; for public repositories they are free.

**To use less:**

- Let small changes go the short way.
- Keep a pull request a draft while you still push to it.
- Leave out the review on GitHub, or run the maintenance check once a month. Say so in `/sdlc:setup`. The review before the pull request stays.
- Type `/clear` between stages, so that Claude doesn't carry the whole conversation along.

## What it runs, and what it can't stop

**On your computer:**

- **Hooks:** small Python scripts that Claude Code starts at certain moments: at the start of a session, before and after Claude runs a command or touches a file, and at the end of a
  turn. They guard, run your formatter and tests, and tell Claude where the work stands. [The full list](plugins/sdlc/README.md#hooks).
- **Your project's own commands.** The formatter runs after every edit and the tests at the end of every turn that changed code, **without asking**. They come from
  `.claude/sdlc.json` in the repository. So open a stranger's repository with the same care as any project that brings its own scripts: read that file before you trust the folder.
  The same goes for **a stranger's pull request:** read it on GitHub before you check it out. On its branch, its code, its tests and its profile are the ones that run.
- **What it keeps:** a few small files per session in Claude Code's folder for plugin data, and in the repository's `.git` folder notes on what was reviewed and tested. None of it is committed.

**What it contacts:** GitHub, through `gh` and `git`, with your sign-in. The plugin has no server and collects nothing. Claude Code itself talks to Anthropic, as always. If you add the
browser tool, `npx` downloads it from npm.

**What asks first:** pushing, merging, changing workflows or the profile, and commands that throw work away. Force pushes, `git reset --hard` and `rm -rf` are refused.

**The guards catch accidents, not bad intent.** They know the usual ways to write a command, not every possible one. A script can get past them.

### Sealed files

Claude can't open, list or search the paths in `sealedPaths` in the usual ways, and it is told never to name them. The guard **doesn't notice** when a program reads a whole folder by
itself, or when git prints old content. Above all:

- `tar` and `cp -r` on a folder above the sealed one,
- `git log -p`, and also `git show` and `git diff` without a path,
- a test or a script that reads the files itself.

So it is a reminder that Claude can't overlook, not a safe. Keep what must never leak out of the repository.

## Update

```bash
claude plugin update sdlc@ai-sdlc
```

Then start a new session. In a project, `/sdlc:setup check` shows whether the new version expects something there, and `/sdlc:setup` proposes it. Until then, the `@claude` and maintenance
workflows stay at the release they were set up with. What changed: [CHANGELOG.md](CHANGELOG.md).

New versions don't arrive by themselves. If you want that, type `/plugin`, open **Marketplaces**, choose `ai-sdlc` and switch auto-update on.

## Remove

**From a project:** type `/sdlc:setup remove` while the plugin is still installed. It lists what setup added, says what goes and what stays, and opens a pull request. Your documents
and work items stay. The name on your approvals is a git setting in each clone, so after the merge each teammate takes it out in their own:

```bash
git config --local --unset sdlc.approver
```

**From your computer,** after that pull request is merged and pulled:

```bash
claude plugin uninstall sdlc@ai-sdlc
```

If you installed it for one project only, or with the team command, add `--scope project`. Uninstalling alone isn't enough for a project that was set up: its workflows would go on running, and your default
branch would still require their checks.

## Make it your own

**Without changing the plugin.** Your project's `CLAUDE.md` and `.claude/rules/` add to the plugin's instructions, and win where they differ. For example: "commit messages are in
German", "we have no user guide", or "the intent needs no approval". Two things they can't change: every merge needs its approval, and the rule on sealed files can't be loosened. What
the guards watch and which commands they run is set in the [profile](#settings), not in rules.

**Your own version.** For other stages, commands or guards, install a fork:

1. Fork this repository on GitHub, and switch GitHub Actions on in the fork. It is off in a new one, and it creates the release tags that the workflows need.
2. In a terminal, in your project, run `claude plugin marketplace add <you>/ai-sdlc-plugin`, then `claude plugin update sdlc@ai-sdlc --scope <scope>` (`claude plugin list` shows the
   scope). Your fork takes the original's place, and the commands keep their names. Don't remove the old marketplace first: that also takes the plugin out of the project's settings.
3. Type `/sdlc:setup use my fork` in each project, so that its settings and workflows point to the fork.
4. Raise `version` in `plugins/sdlc/.claude-plugin/plugin.json` with every change of yours, or it doesn't arrive. Then update, and run `/sdlc:setup` to raise the release in the
   workflows.
5. "Sync fork" on GitHub brings later changes of the original.

Don't edit the installed copy: the next update replaces it.

**Give something back.** When a retro finds something that would help everyone, it drafts an issue for the repository your plugin comes from, or prepares a pull request if you can push
to it. You see the text first, and nothing is sent without your yes. Read it with one question in mind: does it say anything about your project that shouldn't be public? How to
contribute: [CONTRIBUTING.md](CONTRIBUTING.md).

## Troubleshooting

Start with `/sdlc:setup check`. It finds many of these by itself.

| What you see | Why, and what to do |
|---|---|
| The `/sdlc:` commands aren't there | The session is older than the installation: start a new one. Still missing: `claude plugin list` shows whether it is installed and on |
| The plugin is enabled in the project but not installed | The settings came with the clone, the plugin didn't. Run the command under [Install](#install), "In a team" |
| "This project isn't set up for it" at the start of a session | The project has no `.claude/sdlc.json`, here or on the default branch. Type `/sdlc:setup`, or ignore the line |
| Every command is blocked or asked about | A guard can't run, so it lets nothing through. Check `python3 --version` (3.9 or newer), and that `.claude/sdlc.json` is valid JSON |
| A turn goes on because of failing tests | That is on purpose: Claude should fix them. If a test has to stay red for now, tell Claude: the turn ends after a second red run of the same code, with a warning. If it's the wrong command, change `commands.test` |
| The tests "took longer than 280 s", or every turn takes long | They run at the end of each turn that changed code. Set a quicker `stopTests.command` |
| `gh pr create` is refused | No review covers the newest changes. Ask Claude to review the branch, then to open the pull request again |
| `claude-review` fails with "Claude Code is not installed on this repository" | Allow the repository in the [Claude GitHub app](https://github.com/apps/claude): **Configure**, then **Repository access** |
| `claude-review` fails at signing in | The secret `CLAUDE_CODE_OAUTH_TOKEN` is missing or has run out (it lasts a year). Create a token with `claude setup-token`, then run `gh secret set CLAUDE_CODE_OAUTH_TOKEN` |
| `claude-review` passes, but there is no review | The pull request comes from a fork or Dependabot, or it changes the review workflow itself. Review it yourself |
| A pull request by `@claude` waits for its checks | After a push by Claude, GitHub may want a person to press **Approve workflows to run**. That runs the code, so read the change first |
| Nobody can merge | In a team setting GitHub needs an approval by someone other than the author. Alone in the repository: `/sdlc:setup back to solo` |
| Setup skips the rule for the default branch | Private repositories on GitHub's free plan don't have such rules. Everything else works; only the lock on GitHub is missing |

Something else? [Open an issue](https://github.com/pozyx/ai-sdlc-plugin/issues/new/choose), and leave out anything private.

## More

- [Reference](plugins/sdlc/README.md): every setting, every hook, the title's phases, unattended runs, known limits.
- [CONTRIBUTING.md](CONTRIBUTING.md): how to change the plugin.
- [CHANGELOG.md](CHANGELOG.md): what each version brought.

## Licence

[MIT](LICENSE)
