# Changelog

What changes for people who use the plugin. The version is the one in `plugins/sdlc/.claude-plugin/plugin.json`; from 0.10.0 on, each has a
[release](https://github.com/pozyx/ai-sdlc-plugin/releases). How to update: [README](README.md#update).

## 1.0.2

Fixed:

- When you interrupt Claude while it checks the tests at the end of a turn, the tests always stop too. Before, if the interruption came in the very moment they were starting, they
  went on in the background until they were done.

## 1.0.1

**Run `/sdlc:setup` again in a project that is already set up** to get the new rule.

Fixed:

- `gh repo new` asks first, like `gh repo create`: it is another name for the same command. Before, the permission rules that `/sdlc:setup` writes missed it.

## 1.0.0

The first stable version. **In a project set up with 0.15 you don't have to change anything.**

Fixed:

- `/sdlc:setup remove` also takes out the name on your approvals, the git setting `sdlc.approver`. Before, it stayed behind. The setting is per clone, so each teammate removes it in their own:
  `git config --local --unset sdlc.approver`.

## 0.15.1

- `/sdlc:setup` asks once before it changes a workflow. Before, preparing the draft could ask too, although nothing in the project was touched.
- `review.md` from a run by `@claude` says where the build and the tests ran, not only that the reviewer didn't run them. For this, the `@claude` workflow has to run the new release: **run
  `/sdlc:setup` again** if you use it.

## 0.15.0

**Run `/sdlc:setup` again in a project that is already set up.** It asks for the name on your approvals, replaces a permission rule that asked too often, allows Claude to start a review check
again, and changes the `@claude` workflow so that it can start your app.

What works differently:

- **Tests that stay red:** the first time, a turn on red tests is sent back as before. If the same code is still red then, the turn ends with a warning instead of being held again and again, and the tests run again only
  when the code changes. Verify and the pull request still need green tests.
- **The session title** names the item that the session works on, not the branch that the folder happens to be on. It also shows `[intent] new idea`, `[retro]` and `[setup]` at once,
  and `[small]` for a small change that began as an idea or that a new session continues. The status line still shows the branch's item.
- **Question boxes** hold one question each; a hook refuses more.
- **Setup** opens with its six steps and says which one it is at. It always asks whether others approve, also when nobody else has access yet, and how a merge reaches your users. It no longer
  asks about the security setting of `@claude`, but says the risk in one line.
- **Looking at a repository** with `gh repo view` or `list` no longer asks. The `gh repo` commands that change something do.
- **Approvals** carry one name in every file: `git config sdlc.approver`, each person's own.
- **A review check that posted no review** is started again once, by itself.
- **After a merge or a pause** you are back on an up-to-date default branch, and an app that is running doesn't pick up old files in between.

Fixed:

- The guard no longer stops everyday commands: text inside a `sed` script that looks like a path, copying **from** a protected path, a temporary folder in a variable. Its message says which path it means.
  It now also notices a `sed` script that writes to a protected file, and a protected path put together from a variable that is set twice.
- The retro misses no commits of its first day, sees the whole history in every time zone, and reads process-log entries of several lines in full. It reads records of past sessions only
  after your yes, and shows you what it quotes.
- `@claude` can start your app for its smoke test. The start command comes from the project profile on the default branch, and on a pull request by someone without write access it is refused, like the build
  and the tests.
- `@claude` says only what is true about approvals, and where held checks are started.
- The review gate says what to do for a pull request in another repository.
- Smaller gaps with urgent fixes, undoing, pausing, splitting and release notes.

README: more figures on what it costs, the work in the chat included.

## 0.14.0

- Waiting for a pull request's checks no longer ends early when a call to GitHub fails, for example on a network timeout: it asks again. If GitHub can't be reached,
  Claude says so and doesn't report a failed check.
- Working alone, `/sdlc:review-work` pushes once less: the finished `review.md` goes to the pull request together with your merge approval. That saves an automated review and a wait.
- Claude asks about Auto-fix only when a pull request will stay open or others review it. Otherwise it stays off.
- Claude opens a pull request with a command of its own, so the review gate no longer refuses the first try.

## 0.13.0

- `/sdlc:setup` asks how a merge reaches your users and writes the answer into the project's `CLAUDE.md`. **Run it again in a project that is already set up.**
- After every merge, Claude says in one line what is still needed before users have the change. It releases and deploys nothing unasked.
- An urgent fix is finished when users have it, not at the merge. With release branches it starts from the branch users run, and a second PR brings it to the default branch.

## 0.12.1

- A new front page for the README: quick start, one piece of work from start to finish, settings for several stacks, costs, what the guards don't notice, troubleshooting.
  The plugin's own README is now the reference.
- The review check's warning on a PR from a fork says to read the PR before checking it out, since its tests can run on your computer.

## 0.12.0

- `/sdlc:retro` knows where the plugin came from: with write access it prepares a PR there, otherwise it drafts an issue and sends it only after your yes.
- A project's own `CLAUDE.md` and rules win over the plugin's text where they differ, except on the merge approval and sealed paths.
- The session title and the status line show "[small]" when an intent turned into a small change.
- README: how to adapt the plugin or keep your own version. Notes for contributors, issue templates, this changelog, an icon.

## 0.11.0

- New ways besides the full chain: small changes with one approval, urgent fixes, undoing a merged change, pausing, dropping, splitting an item that is too big.
- `/sdlc:intent` also starts from an idea and drafts the issue.
- The session title and the status line show "dropped".

## 0.10.0

- `/sdlc:setup` shows all proposals at once, checks the tools first, goes on after its PR is merged, and offers a browser tool for web apps.
- `/sdlc:setup remove` takes the process out of a project.
- The `@claude` and maintenance workflows run a fixed release of the plugin. **Run `/sdlc:setup` to change existing ones.**
- PRs from forks and by Dependabot pass the review check with a warning, since Claude can't review them.
- The guard asks before `git stash drop` and `clear`, `git branch -D`, `git checkout -- <file>`, `git restore` and deleting a remote branch.

## 0.9.0

- In a project that isn't set up, the plugin stays silent except for one line per session.
- The guards for sealed and protected paths see the ordinary spellings of a command. When a guard can't run, the call is stopped or asked about.
- Needs Claude Code 2.1.295 or newer for that.

## 0.8.0

- First version in this repository.
