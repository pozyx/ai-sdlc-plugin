---
paths:
  - ".github/**"
---

# GitHub workflows and rulesets

- The Claude review workflow (`templates/github/claude-code-review.yml` in the sdlc plugin; its check is the profile's
  `github.reviewCheck`, default `claude-review`) **skips itself and reports success** when a PR changes that file
  itself: the action only runs when its own workflow is identical to the default branch's. Changes to other workflows don't matter. When a PR changes the review workflow, a green
  check is not a review: say so in `review.md`.
- So **run a changed review prompt locally before merging it**: `claude -p "<the prompt>"` with the workflow's
  `--allowedTools`, `--plugin-dir <the code-review plugin>` and `--output-format stream-json --verbose`, on a PR that
  exists, with posting blocked (`--disallowedTools "Bash(gh pr comment *)" "Bash(gh pr review *)" "Bash(gh api *)"`).
  Check in the output that the plugin's agents start and that nothing the review needs was denied. The next PR is the
  first real run: check its log too (`modelUsage` lists every model that ran; only one means no agents).
- In a workflow, an `ask` or `deny` rule in the project's `.claude/settings.json` wins over `--allowedTools`, and an
  `ask` nobody can answer is a denial. If Claude needs such a command's output, have an earlier step write it to a
  file, and tell Claude to read that file.
- `.github/rulesets/*.json` is a copy of the live ruleset (its id is the profile's `github.rulesetId`). GitHub doesn't
  sync it: change the live ruleset with `gh api -X PUT repos/<owner>/<repo>/rulesets/<id> --input <file>` (owner and
  repo from `gh repo view --json nameWithOwner`), and commit the copy in the same PR; the order is in `/sdlc:setup`,
  step 9. A required check is added to the ruleset only once the job that reports it runs on the default branch, or
  every PR waits for it.
- The ruleset's required approvals come from the profile's `github.requiredApprovals` (`/sdlc:setup`); change both
  together, in one PR. For an existing ruleset, more approvals go live after that PR is merged, fewer before it (a new
  one starts at 0), so the PR never waits for an approval it is removing or adding (setup, step 9). With 1 or more, the
  last push needs an approval from someone else, so a push to an approved PR (a fix, an update from the default branch)
  means asking for a new one.
- Check the latest major version of an action before adding or bumping it (`gh api repos/<owner>/<action>/releases/latest`).
- Pushing workflow files needs the `workflow` scope on the `gh` token.
