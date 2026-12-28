# Review: <title> (#<issue>)

PR: <not opened yet, then [#<n>](<PR URL>)>
Reviewed: `<sha>` <the last commit `sdlc:code-reviewer` covered; updated after every review, also one without findings>
<Solo, on "approve for merge": Approved for merge by <approver> on <date> (in chat)>
<Team, written before the review request: Merge approval: on GitHub, <n> required, requested from <reviewers> on <date>>

Build and tests: <where they ran and on which commit: verify (`<sha>`), and the PR's CI once it has run. The reviewer itself only reads.>

## Findings
<Every review before and after the PR, one table: sdlc:code-reviewer, the PR's automated review, human reviewers, CI, and
problems found by verify that were fixed. Team mode: nothing is added after the approval (a push would need a new one);
the approval itself is on GitHub. Label the source exactly as below (the check names are the profile's
github.ciCheck and github.reviewCheck). Say once above the table when the user agreed to the decisions.>

| # | Source | Finding | Decision | Why / commit |
|---|---|---|---|---|
| 1 | `sdlc:code-reviewer` agent / `<review check>` / <reviewer> / CI / Verify | | Fixed / Waived / Rejected / New issue #<n> | <reason, commit> |
| — | CI `<CI check>` | Pass / Fail on `<sha>` (<time>) | — | |
| — | `<review check>` | Pass on `<sha>` (<time>), PR comment: "<first line>" | — | <whether it really ran> |

## Notes
<Lessons from this item. A process idea (something that should change CLAUDE.md, a rule, a template, a skill or the
plugin) also gets a dated line in `docs/process-log.md`, where `/sdlc:retro` picks it up.>
-
