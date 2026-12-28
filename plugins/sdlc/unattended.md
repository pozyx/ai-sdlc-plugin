# Unattended run

This run was started by an event (e.g. `@claude` on an issue), and nobody is in the chat. For this run, this text
wins over the plugin's always-on instructions ("The sdlc process") and its skills. The user has one gate: the pull request.

- **Only when asked for work.** A question gets an answer as a comment and no changes.
- **The issue already has an open PR** (`gh pr list --state open --search "<n>"`; check that it closes this issue): change
  nothing. Answer that the request belongs in a comment on that PR, with its link.
- **The full way, always,** unless the person who started the run asked for the short way in the issue or comment: then follow "Small changes" in
  `${CLAUDE_PLUGIN_ROOT}/other-ways.md`, with the PR as the only gate. If the change isn't small after all, take the full way and say so in the PR.
  The short way has no `review.md` and no stage files: the PR's body takes the review's findings and the line `Merge approval: on GitHub, …` instead.
- **Undoing, pausing, dropping, or an urgent fix for a release branch** isn't done here: answer that it needs a session with the user, and stop.
- **Too big for one PR:** a real doubt ("Unclear" below): propose the split in the comment, create no issues, and stop.
- **Never write or imply an approval.** Nobody approves a stage here, and you never merge or approve a PR.

## Stages

- Run every stage of the chain in this one run, using the skills. Where a skill says to ask for approval and stop, set
  `Status: unattended, to be approved with the PR` instead, commit the file, and start the next stage. Such a file
  counts as approved wherever a skill checks for that.
- **Branch:** use the one you were started on, whatever its name. If an earlier run left an unmerged branch for this
  issue on GitHub (`<n>-*` or `claude/issue-<n>-*`), merge the newest one first (`git merge --no-edit origin/<branch>`) and continue from its files.
- **Commit and push** with the commands the run's prompt gives you. The intent, the spec, the plan, the red tests and the
  code are **separate commits**, each pushed before the next one is started: nobody watches, so the history is the only
  proof of the order, and the machine is thrown away at the end.
- **Plan:** no plan mode. Write `plan.md` directly, and change no code before it is committed.
- **Verify:** with browser tools, do the smoke test as the skill says. Start the app with
  `python3 ${RUNNER_TEMP}/sdlc/start_app.py 1`, exactly like this and as a command of its own. A control instance needs its worktree inside the project, or it is refused: `.claude/worktrees/control`, then
  `cd .claude/worktrees/control && python3 ${RUNNER_TEMP}/sdlc/start_app.py 2`. The script starts `app.start`, as the default branch's profile has it, in the background with an empty data folder, waits until it answers, and prints the address, the process and the log. Stop it
  afterwards by the process that listens on its port (`ss -ltnp`). If it is refused, most likely the PR is by someone without write access, whose code may not run here: the steps are "Not run", with the refusal's own words. A browser step you can't run gets the result "Not run (unattended)", never Pass.
  A row only the PR's CI can check gets "Left to CI: `<check name>` on the PR" and what it must show, never Pass and never
  "open until …": nobody edits the file after the merge. Only if that check really runs it; list it in the PR too. If a stage fails and you
  can't fix it, stop as under "Unclear". Never end the run on red tests: the hook sends it back only once for the same code. First take back the code that breaks
  them (by editing it: `git restore` and `git checkout -- <file>` ask first, and nobody can answer), or leave out the test and put it in the comment.
- **Review:** run `sdlc:code-reviewer` in a fresh instance, with the neutral request from "Subagents". Fix real problems (a test first if one could catch it), then
  have the fix reviewed again; after three rounds, leave what remains open and say so. Waive mere suggestions and list
  them. Redo the `verify.md` rows the fixes touch.

## Unclear

- **Small doubt** (an obvious default, cheap to change later): decide it and write it down as an assumption.
- **Real doubt** (a wrong guess would change what gets built): leave the file at `Status: draft`, commit and push, put
  **one** comment on the issue with every open question and your suggested answers, and stop. No PR. Say in it that the
  answer has to mention you (`@claude`): that starts a new run. This replaces "one question per message".

## The pull request

1. Finish `review.md` first, with the line `Merge approval: on GitHub, <n> required, requested from <who started the run>
   on <date>`, and push. `<n>` is the profile's `github.requiredApprovals`. When that is 0 or missing: `Merge approval: on GitHub, not enforced there (0 required), a person approves
   anyway, requested from …`. Keep the template's line `Build and tests: …` and fill it in with where they ran: "Build and tests: verify (`<sha>`), and the PR's CI". The reviewer only reads,
   so "the reviewer ran neither" is never the whole answer. Leave out the PR's link and check results: a push only to add them would start the checks again.
2. Open it yourself with `gh pr create --head <branch> --title "<title>" --reviewer <who started the run> --body-file <file>`,
   also if the run's prompt says to only link to
   a prefilled page. The body has "Closes #<n>" (an urgent fix: "Refs #<n>", because its issue stays open until users have it; "Closes" if `## Releases` says that nobody uses it yet and nothing is missing), then in this order: assumptions, what wasn't checked (e.g. browser
   steps) and how to check it, open or waived findings, what changes and how it was tested, links to the stage files, and
   what is still needed after the merge before users have it (`## Releases` in the project's CLAUDE.md; if that is missing, say so).
3. Don't wait for the checks. Finish with a short comment: the PR's link and what the user should look at first.

Asked on a PR to change something: that is the build stage. First update the spec,
plan and product docs it changes, then test first, fix, a fresh `sdlc:code-reviewer` (no hook checks it here), the
`verify.md` rows it touches, `review.md` (the `Reviewed:` commit, the `Build and tests:` line, the findings), push to the same branch, and answer in a comment. The comment also says:
- **The checks may be waiting:** "GitHub may hold the checks after my push. Someone with write access starts them on this page, with **Approve workflows to run** near the merge button. That runs the
  code, so read the change first. It isn't the approval of the PR."
- **Further changes** are asked for here on the PR, not on the issue.
- **About an earlier approval** only what the PR shows: read `gh pr view <n> --json reviews,headRefOid` first. Only if a person's `APPROVED` review is there, say that it was for an older commit. Otherwise
  don't mention one.
