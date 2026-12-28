# Changelog

What changes for people who use the plugin. The version is the one in `plugins/sdlc/.claude-plugin/plugin.json`; from 0.10.0 on, each has a
[release](https://github.com/pozyx/ai-sdlc-plugin/releases). How to update: [README](README.md#update).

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
