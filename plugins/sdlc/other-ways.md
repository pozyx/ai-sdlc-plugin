# Other ways than the full chain

Read the section you need when one of these comes up. The full way is the chain in `instructions.md`; the user can always choose it. `<default>` is the
repo's default branch, and "solo" and "team" are explained in `rules/work-items.md` ("Gates").

## Small changes: the short way

**Small** means: one sentence says what is wrong and what will be right, and it needs no design choice, no new dependency, and no change to stored data,
security or permissions. A bug with a clear cause fits. Claude suggests the short way and says why; the user says yes first.

1. **Issue.** Use the one there is, else draft a short one, show it, and create it after a yes. Branch: `<issue#>-<slug>` from an up-to-date `<default>`.
2. **Test first** if behaviour changes: a test that fails without the change, committed on its own as in the build. Then the change, build and tests green.
3. **Product docs:** if it changes what users see or can do, the same PR updates `docs/features.md` and `docs/user-guide.md` (or what the project uses for them).
4. **Code review** by a fresh `sdlc:code-reviewer`; its findings are triaged with the user as always.
   The PR's text lists them with what was decided on each (or "no findings"): there is no `review.md`, and a retro reads them there.
5. **PR** with "Closes #<n>", what changed, and how it was checked. For a web app it also says what was tried in the browser, or that nobody tried it.
   Wait for the checks and read their comments ("PRs" in the sdlc instructions). If the PR changes the review workflow itself, its green check is no review: say so in the PR's text.
6. **One approval, for the merge.** Solo: "PR #<n> is ready. Approve for merge?", and after "approve for merge" in the user's own message put it on
   record as a comment on the PR: `Approved for merge by <approver> on <date> (in chat)`. Team: a teammate's Approve on GitHub, then the user's go-ahead. Merge the
   commit that was approved: `gh pr merge <n> --merge --match-head-commit <sha>`. A new commit after the approval needs a new one.

There is no folder in `docs/work/`: the issue says why, the PR says what and how it was checked. "Continue" reads both, and the branch's commits.

**It grows:** as soon as the change stops being small, stop, say why, and move to the full way with `/sdlc:intent <n>`, on the same branch. What is built already
stays until the plan decides about it.

## Urgent fixes

Something is broken for users now. Only the user calls a change urgent, never Claude.

- **Where users are:** read `## Releases` in the project's CLAUDE.md. If it is missing, ask the user how a merge reaches users ("Releases" in `/sdlc:setup`, step 6),
  and don't guess. The answer goes into CLAUDE.md with a later PR, not with the fix.
- **Undo first:** if a recent change caused it, suggest undoing that one (below). It's usually faster and safer than a new fix.
- Otherwise the short way. **Never skipped:** the PR, the code review, the checks, the approval for the merge.
- **May follow after the merge:** a full issue text, a failing test that is hard to write, the product docs. Then:
  - The issue lists what is still missing.
  - Without a failing test, the PR says how the fix was checked: what was broken before, and what works now.
  - The second PR comes right after the first, by the short way.
- **Finished when users have it, not at the merge.** The issue stays open until then; if there is none, create a short one before the branch, one line is enough. Every PR of
  the fix says "Refs #<n>", not "Closes #<n>". After the merge a comment on the issue says what is still needed, e.g. "Merged, not released yet".
  - **A merge goes out by itself:** if that has a condition (e.g. only with a new version), check that this merge met it. Look at its deployment
    (`gh run list --commit <sha>`), and say so if it fails.
  - **Nobody uses it yet:** the merge finishes it, so its PR says "Closes #<n>" unless something is still missing.
  - **Otherwise** say what still has to be started, and by whom: a release, or an extra one before the next fixed date.
  - **Close the issue** when users have it and nothing is missing any more. Users have it when the user says so, or when GitHub shows it: a published release whose tag contains
    the merge (`git fetch --tags`, `git tag --contains <sha>`), or its deployment that succeeded. Look right after the merge and on "continue #<n>"; don't wait for it.
  - **"Continue" while users don't have it yet:** the release comes first, before anything else that is open, also when the fix was an undo: "Merged, but your users don't have it yet.
    <What still has to happen, and who starts it>. Shall we?" Only then "try again or drop it".
- **Release branches:** the fix starts from the branch users run, not from `<default>`.
  1. Which one? If more than one is in use, ask; each gets a PR of its own. Branch: `git fetch origin`, then
     `git switch --no-track -c <n>-<slug> origin/<release branch>` (without `--no-track` a push could go straight to the release branch); with several, the version goes at the end
     of the name. Push it with `git push -u origin <n>-<slug>`.
  2. Tell the reviewer the base: "compare with `origin/<release branch>`". The PR: `gh pr create --base <release branch>`. The ruleset protects only `<default>`, and the checks there can be
     older or missing: run the build and the tests yourself, and say in the PR which checks ran.
  3. Right after its merge, a second PR carries the fix over to `<default>`, or the next release brings the bug back: branch `<n>-<slug>-carry` from an up-to-date `<default>`,
     `git cherry-pick -x <the fix's commits>`, with review, checks and approval like any other. If `<default>` doesn't have the bug, say how you know in the issue instead.
  4. The issue closes only when this is merged too.
  - Undoing works the same: revert on the release branch, where the change can be another commit than on `<default>`, then on `<default>`.
- **Too big for the short way:** the urgent PR only stops the damage. The proper fix goes the full way, with an issue of its own.

## Undoing a merged change

By a new PR, never by rewriting `<default>`. It gets a code review, the checks and the merge approval, like the short way, but its PR says
"Refs #<n>", not "Closes #<n>": the merge must not close the issue that step 6 reopens. "Continue #<n>" looks for an unmerged branch `undo-<n>-*` too.

1. **Look first, and say what you find:** does later work build on the change? Do open issues (`gh issue list --state open --search "<words>"`)? They wait for something that goes: say which, and
   note it in them after a yes. Did it alter how data is stored?
2. **Revert** on a branch `undo-<issue#>-<slug>` from an up-to-date `<default>`: `git revert -m 1 --no-commit <merge commit>` (without `-m 1` for a squashed or
   single commit). That also takes the item's own files out: bring them back with `git restore --source=HEAD --staged --worktree docs/work/<n>-<slug>`
   (the guard asks; say why), since they stay as history. The same for lines the item
   added to `docs/process-log.md`, and for its migration (3). Commit right away, before anything is discussed: without a commit of its own, the branch isn't found by "continue".
3. **Stored data:** a plain revert would only remove the migration from the code, while a database that already ran it stays changed. So keep that migration, and
   propose a **new one** that undoes it. Say which data can't be brought back, before anything is built.
4. **Product docs** go back with the code: they say what the app does now.
5. `review.md` gets a line under its PR line: `Undone on <date>: <reason>`. An item that went the short way has no such file; its issue is enough.
6. **Reopen the issue** with the reason, and ask: try again, or drop it?
   - **Again:** on a new branch `<issue#>-<slug>-2`, once the undo is merged. The old `review.md` becomes `review-1.md`, and `intent.md` and the files after it go back
     to `Status: draft`. Each is checked against what went wrong and approved again.
     **The code doesn't come back by merging the old branch:** its commits are in the history of `<default>` already, so git says "Already up to date". The plan says which
     way, and it's the first step of the build: revert the undo (`git revert -m 1 --no-commit <the undo's merge commit>`, then bring the item's files and the undo's
     migration back with `git restore`, as in 2) and fix what went wrong, or build the change anew.
     With stored data it needs **another new migration**, either way: databases have run both the first one and the one that undid it, so both stay.
   - **Drop:** as below, but the item's files are on `<default>`, so the status line goes into the undo's PR, or into one of its own if that is merged.

## Pausing an item

The user stops for now and wants to come back.

1. Commit what is there, as it is ("paused" in the message; red tests are fine to commit). The Stop hook sends a turn on red tests back: so leave the
   failing tests out of the run in the way the test tool offers (skip, with "paused #<n>"), commit that too ("paused #<n>" in the message), and list them in the comment below.
2. Ask, then push the branch, so that nothing exists on one computer only.
3. A comment on the issue: where the work stands, what comes next, why it stopped. The issue stays open.
4. An open PR becomes a draft: `gh pr ready <n> --undo`. Where GitHub's plan has no drafts (private repos on the free plan), say "paused, don't merge" in a comment on it.
5. Back to the default branch, as after a merge, so that the next work doesn't start on the paused one: `git fetch origin <default>:<default>`, then `git switch <default>`. With uncommitted
   changes left, or in a worktree of its own, stay and say so.

**Coming back** ("continue #<n>"): find the branch and read that comment. If `<default>` moved on, merge it into the branch and check whether the approved files still
fit; a file that doesn't goes back to `Status: draft` ("A late change reopens" in `rules/work-items.md`). Only when the build goes on, after any new approval, take out every
skip marked "paused #<n>": they mustn't hide a failing test, but a turn that waits for an approval shouldn't end on red ones. A draft PR is marked ready when the work is.

## Dropping an item

It won't be done. Only on the user's word, never by Claude itself. Ask for the reason, one sentence.

1. `intent.md`: the status line becomes `Status: dropped on <date>: <reason>`. Commit and push the branch (ask first). Without an `intent.md` (the short way),
   the issue is enough.
2. The issue: a comment with the reason, then `gh issue close <n> --reason "not planned"`. An open PR: `gh pr close <n>`, without a merge.
3. The branch stays on GitHub with all its files, and nothing goes to `<default>`. Delete it only if the user asks.
4. Something in it worth keeping becomes an issue of its own, after a yes.

**"Continue" on a dropped item:** don't go on. Say that it was dropped, when and why.

**Taking it up again**, on the user's word: `gh issue reopen <n>`, and `intent.md` goes back to `Status: draft`, so that it's approved again; the reason it was dropped stays
in the issue. Then as in "Coming back": the later files are checked too.

## An item too big for one PR

Look for it when writing the intent, and again at the plan. Signs: several results that would each be useful on its own, or a PR too big to review in one go.

- Suggest a split into issues, in order. Each can be merged by itself and is of use by itself. Show title, one sentence and what it waits for, for each.
- Create the new issues only after a yes. Push the branch first (ask) if they link to a file or a commit on it: a link to something that isn't on GitHub opens nothing. The item keeps the first part, its number and its files. The new issues link to it and say what they wait for.
- **At the plan:** the smaller scope changes `intent.md` and `spec.md` too. Both go back to `Status: draft`, the intent first, and are approved again before the plan goes on.
- The user can keep it as one item. Say it once, not at every stage.
