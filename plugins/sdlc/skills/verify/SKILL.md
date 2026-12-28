---
name: verify
description: Verifies a built work item and writes its verify.md - runs the build and all tests, maps every acceptance criterion to the tests or browser steps that cover it, smoke-tests the app in a real browser on throwaway data - then asks the user to approve it. Use when the user wants to verify, smoke-test or check a work item against its spec after it's built, write or redo its verify.md, or continue a work item whose code is done but has no approved verify.md yet. Not for questions about a verify.md, for just running the tests, for items that aren't built yet, for reviewing code or a PR, for smoke tests outside a work item, or for opening the PR.
argument-hint: <issue number>
---

# Verify a work item

Issue: $ARGUMENTS

Verify shows that what was built does what the spec says: every acceptance criterion (AC) is covered by a passing test,
a browser step, or both, and the app works when a person uses it. Its approval means "checked, the PR can be opened".
Verify checks and reports; it doesn't change production code or tests.

The project's commands, folders and how to start the app come from its profile `.claude/sdlc.json` (`commands`, `paths`,
`app`). Without one, take them from the project's CLAUDE.md, and ask if they aren't there.

1. **Find the work item.** If no issue number is given above or in the conversation, ask for it. Find the
   item's branch ("Branch" in `${CLAUDE_PLUGIN_ROOT}/rules/work-items.md`), then look for `docs/work/<n>-*/`. Verify
   never creates a branch: if there's none, nothing has been built.
   - `intent.md` says `Status: dropped`: say when and why, and stop.
   - No `plan.md`, or one that isn't approved: say so and stop.
   - Not built yet: no commit under the code or test paths (`paths.code`, `paths.tests`; a fix can be in the tests alone)
     since the plan's approval (`git log --oneline <sha>..HEAD -- <code and test paths>`, where `<sha>` is the last commit of `plan.md`:
     `git log -1 --format=%h -- <folder>/plan.md`). Say so and stop.
   - Uncommitted changes in the item's files or code: ask whether to commit them first. Verify checks a commit, not a working tree.
   - `verify.md` already approved: compare with the last commit verified, `<sha>`: the last row of its "Re-verification"
     section, or without one the commit in its header (`git diff --stat <sha> HEAD -- <code and test paths>`). No
     change: say so and stop, unless the user asked to redo it. Changed: say which rows the change touches; redo those,
     add a row to "Re-verification", set `Status: draft`, and ask for a new approval. Only comments changed: the short path ("Comments
     only" in `${CLAUDE_PLUGIN_ROOT}/rules/work-items.md`).
   - `verify.md` is still a draft: continue from it, keep the rows that still hold for the current commit.
   - If the item's PR is already open, the new `verify.md` is committed and pushed to its branch, like any other change.
2. **Build and test** with the profile's `commands.build` and `commands.test`. If anything fails, report it and stop
   (see step 5).
3. **Map the ACs.** Read the spec, the plan's test plan and the tests. For every AC, and every edge case no AC covers, find the
   tests that check it, by name, in the test code, not just in the plan. Mark what only the running app can show. An AC
   with no test and no browser step is a finding; don't fill the gap with a weaker check and call it covered.
   If an AC rests on a single test that has never been seen failing, you may break the behaviour once in a scratch copy and
   check that the test fails. Never undo the change there (`git checkout -- .` asks first, as it should in the user's project): throw the whole copy away, a worktree with
   `git worktree remove --force <its path in the scratchpad>`. Say so in the notes.
4. **Smoke-test the running app** the way a user would use it: in a real browser for a web UI.
   - **A second instance on throwaway data**, never the user's own instance or data: start it with the profile's
     `app.start`, `{port}` set to a free port in `app.ports` (parallel sessions each take their own), and `app.env` with
     `{dataDir}` set to a new scratch folder. No `app` in the profile: ask how to start the app on throwaway data, and
     suggest adding it to the profile.
   - Steps: what a user would do, one for every AC the user can see, those that only the app can check first, plus the
     obvious edge cases and one look at a narrow window (390px). Read the result from the page, not from what you expected.
   - Driving the browser: take a fresh snapshot after every re-render before clicking (a stale element id hits the wrong
     row). A box that acts on Enter or on each keystroke is verified by **typing** into it, not by filling the value:
     filling skips the key events, so bugs in what happens per key only show up when typing. The browser is shared, so
     verify one item at a time.
   - Two tabs (e.g. a change in one, a reaction in the other): open a second page on the same instance, so both use the same
     data. Take a fresh snapshot of a page before every action on it; the other page may have changed it.
   - **Control:** a Pass only counts if the step could have failed. For a **bug**, always run the steps that show the bug on the
     code before the fix as well, where they must fail: `git worktree add <scratchpad>/control $(git merge-base origin/<default> HEAD)`,
     started on the next port with its own throwaway data. For a fix inside a feature that no test shows (e.g. a rendering
     fix), the control is the same commit with only that fix left out. Throw the control worktree away
     when done, changes in it included: `git worktree remove --force <scratchpad>/control`. If a control step passes too, the step proves nothing: it's a finding.
   - Browser tools not available: say so and ask what to do. Never write Pass for a step that didn't run.
   - Save a screenshot of the main result as `smoke-test.png` next to `verify.md`. Stop all app instances you started when done.
5. **Handle what failed.** Don't fix it yourself. List it, say what you suggest (fix, or waive with a reason),
   and ask. When the user has to check something themselves (a file in a program you can't run, a
   device), the message gives all they need: the file's full path (under WSL also its Windows path,
   `\\wsl.localhost\<distro>\…`), what to open it with and what to look for. An attachment is extra, never the only
   pointer. A fix is the build stage's work: a test first if one could catch it, then the code, committed. After that,
   `/sdlc:verify <n>` runs again on the new commit and redoes the rows the fix touches; the row then reads "Failed, fixed in `<sha>`, pass".
6. **Write `verify.md`** next to the plan, from [template.md](template.md). Keep `Status: draft`, fill in every section and
   remove the template's `<...>` hints. Every row says what was actually seen.
7. **Ask for approval**, with a link to the file: "verify.md is ready, please review it. Approve?" Say plainly if anything
   is waived or not covered. Offer the two gate replies, then stop. The replies and what counts as approval are in the
   sdlc instructions ("Gates"), how to record it in `${CLAUDE_PLUGIN_ROOT}/rules/work-items.md`.

After approval: on "Approve and start the review", start it (`/sdlc:review-work <n>`) in the same turn; on
"Approve", say that the review before the PR is next: "continue" or `/sdlc:review-work <n>`.
