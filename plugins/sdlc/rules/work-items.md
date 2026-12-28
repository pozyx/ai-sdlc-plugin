---
paths:
  - "docs/work/**"
  - "docs/features.md"
  - "docs/user-guide.md"
  - "docs/process-log.md"
  - "docs/retros/**"
---

# Work items: branches and gates

The chain and what counts as approval are in the plugin's always-on instructions. This is the detail the skills share.
`<default>` below is the repo's default branch (the session context names it).

## Product docs

`docs/features.md` and `docs/user-guide.md` are scaled to the project: one page each for a small app, a hierarchy of
pages for a bigger one. The plan names the sections a work item changes, the build edits them, `sdlc:code-reviewer`
checks them. Their `Status` line records the first approval; later changes are reviewed with the PR that makes them,
not approved again on their own.

## Branch

One branch per work item, named `<issue#>-<slug>` like its folder. The work-item skills handle it themselves, in two
parts, and say in one line which branch they switched to or created. They don't push it.

**Find it**, before looking for the item's files, because those may exist only there. The search, for a branch here or
on GitHub: `git branch -a --no-merged origin/<default> --list '<issue#>-*' 'origin/<issue#>-*'` (the same name here and
on `origin/` is one branch).
Search the same way for an undo that isn't merged yet: `git branch -a --no-merged origin/<default> --list 'undo-<issue#>-*' 'origin/undo-<issue#>-*'`.
If there is one, go on with that ("Undoing a merged change" in `${CLAUDE_PLUGIN_ROOT}/other-ways.md`).
- Already on `<issue#>-*`: stay.
- On `<default>`: if there are uncommitted changes, ask what to do with them first. Then `git pull --ff-only` and
  search. One branch: `git switch <branch>`. None: stay on `<default>` for now; it has the item's current files, if any.
- On any other branch, or none (detached): `git fetch origin` and search. If the item has a branch, ask. If not, stay
  when the current branch has no commits of its own (`git log origin/<default>..HEAD`) or only this item's, like a new
  worktree session's branch; it's then the item's branch, whatever its name. Otherwise ask.
- A branch whose last commit was merged by its PR (`gh pr list --head <branch> --state merged --json headRefOid` names that commit) is finished, also when `<default>` doesn't have its commits: a fix or an undo for a release
  branch stays in this list for good. Leave it out, and go by what the issue says is still needed.
- Several branches, or a command fails (e.g. the branch is open in another worktree): say so and ask.

**A dropped item** (`intent.md` says `Status: dropped …`): every stage's skill, and "continue", stops here and says when and why it was dropped. How it's taken
up again: "Dropping an item" in `${CLAUDE_PLUGIN_ROOT}/other-ways.md`. That file also has pausing, undoing a merged change, small and urgent
changes, and items too big for one PR.

**Create it**, only if still on `<default>`, once the skill's checks have passed and before it writes anything:
`git switch -c <issue#>-<slug>`, with the slug of the item's folder, or the one chosen for it now. If the name is
taken, ask.

## Gates

- On approval Claude writes the line itself: `Status: approved by <approver> on <date> (in chat)`, commits it with the
  file, and goes on to the next stage only on "Approve and start …". `<approver>` is the name of the person who approved, never a bot's: in a local
  session the one the session context gives (`git config sdlc.approver`, which `/sdlc:setup` asks for once; else the first name in git's user name), the same in every record. The approver's responsibility for having read it is the same as with a
  file edit. A re-approval writes the same line with the new date, never "re-approved" (the phase indicator reads it);
  what was re-checked, and for which commit, goes in the file's body (in `verify.md`, a row in its "Re-verification" section).
- Where the gate is recorded: **where GitHub can record and enforce a gate, GitHub is the record; where it can't, an
  explicit line in the file.** Intent, spec, plan and verify come before any PR, so they are lines in the file. The
  merge gate depends on the profile's `github.requiredApprovals`:
  - **Solo** (0 or missing): a PR author can't approve their own PR, so it's a line in `review.md`: on "approve for
    merge" Claude writes `Approved for merge by <approver> on <date> (in chat)`, commits and pushes it to the PR branch
    **before** the merge (a merge only takes what is on the branch).
  - **Team** (1 or more): GitHub's Approve is the gate and the record. The ruleset requires the last push to be
    approved by someone other than its pusher, so nothing is pushed after the approval: `review.md` says beforehand
    `Merge approval: on GitHub, <n> required, requested from <reviewers> on <date>`, and the merge, on the author's
    go-ahead in chat, is pinned to the approved commit (`--match-head-commit`). A push after an approval (a fix, an
    update from the default branch) needs a new approval.

  Who clicks merge is separate.
- **Unattended runs** (`SDLC_UNATTENDED=1`, set by a CI workflow such as `@claude` on an issue): nobody is in the chat, so
  the stage files say `Status: unattended, to be approved with the PR`. That counts as approved for starting the next
  stage, also when a session takes the item over later. The gate is the PR: GitHub's Approve by the user, who isn't its
  author (Claude is), so the merge follows the **team** path: one person approves, also when the profile
  asks for none and GitHub therefore doesn't enforce it. The
  plugin's `unattended.md` has the details. Never use this status in a session with a user.
- Verify gate: an approved `verify.md` means "checked, the PR can be opened". If the code changes after it, e.g. after
  `sdlc:code-reviewer` findings, the rows the change touches are redone and approved again before the PR, once, when
  no review finding is left to fix.
- A late change reopens the **later** gates that made claims about what changed, never the earlier ones: intent →
  everything after it; spec → the plan, tests and code for the changed ACs, their verify rows, the product docs they
  touch, the review; plan → the tests and code of the changed steps, their verify rows, the review; code or tests → the
  verify rows they touch and a fresh `sdlc:code-reviewer`; only the review-free paths (default `docs/`) → nothing. A
  changed file goes back to `Status: draft` and is approved again, except the product docs, which are reviewed with
  the PR.
- **Comments only:** when a change outside the review-free paths touches nothing but comments, `verify.md` stays
  approved. Run the build and tests once and add a row to its "Re-verification" section, with the new commit and "only
  comments"; no AC rows are redone and no new approval is asked. A fresh `sdlc:code-reviewer` still runs and is
  asked to confirm that it's only comments. Anything a tool or a user reads is not a comment: `#pragma`, lint
  directives, doc comments that generate output, text shown in the app. In doubt, the full path applies.
- Review gate: `gh pr create` is denied by a hook (`review_gate.py`) until a `sdlc:code-reviewer` review, recorded when
  the agent finishes (`review_record.py`, from the `Reviewed commit:` line of its report), covers the branch's own
  changes outside the review-free paths (a branch that only changes those needs none). `/sdlc:review-work`
  runs the whole stage, PR and merge included. The gate is a
  guardrail, not a sandbox: `gh api`, `eval`, scripts and an MCP tool can get past it; never use them to.
- Plan gate: plan mode writes its draft wherever `plansDirectory` points (`/sdlc:setup` sets `docs/work/.plans/`,
  git-ignored). The plan-mode button only means "leave plan mode": Claude saves `docs/work/<issue#>-<slug>/plan.md` as
  `Status: draft` and asks for approval as above. The build starts only after it.
