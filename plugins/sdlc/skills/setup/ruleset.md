# The ruleset for the default branch

Read by `/sdlc:setup` only when a ruleset is created, changed or compared. The file is
`.github/rulesets/<default>.json`, the committed copy; `<id>` is the profile's `github.rulesetId`. GitHub doesn't sync the two.

It protects `<default>`: no deletion or force push, changes only through PRs with review threads resolved, the CI and
review checks required, and in team mode the profile's number of approvals, the last push approved by someone else. It
needs admin rights (`viewerPermission`). GitHub's free plan has no rulesets for private repos: then say so and skip.

## Fill the file

From the plugin's `templates/github/ruleset.json` (full path in step 9.4): `{{ciCheck}}` and `{{reviewCheck}}` (leave out a check that
doesn't run), `{{requiredApprovals}}` (the profile's, 0 when missing), `{{lastPushApproval}}` (`true` with 1 or more
approvals, else `false`).

Find a ruleset that already covers `<default>`: by `<id>`, else list `gh api repos/<owner>/<repo>/rulesets` (several:
show them and ask) and record its id in the profile. Update that one, never add a second.

## Before every write

- Ask first, and show what it changes against the live ruleset (`gh api repos/<owner>/<repo>/rulesets/<id>`).
- A `PUT` replaces the whole ruleset, so carry over any setting only the live one has. Send back only `name`, `target`,
  `enforcement`, `bypass_actors`, `conditions` and `rules`.
- Write a body that isn't the committed file to the scratchpad with the Write tool, for `--input`.

## The order

The PR that records a change must not wait for an approval or a check that the change itself adds or removes:

| Change | Live (`gh api -X PUT repos/<owner>/<repo>/rulesets/<id> --input <body>`) | File and profile |
|---|---|---|
| **New** | `POST` to `…/rulesets` at once, with 0 approvals and last-push approval off; `PUT` the file after the merge if it asks for more | The real numbers and the new id, in a PR of their own |
| **Looser** (fewer approvals, a check removed) | Before the PR is opened: the live ruleset with only the loosened fields changed | In the setup PR |
| **Stricter** (more approvals, a check added) | After the PR is merged, and once a new check has run on `<default>` | In the setup PR |
| **Both** | The looser part before the PR is opened, the file after the merge | In the setup PR |

- PR not merged yet when a step waits for it: say so and stop. Merged later in the same session: go on by yourself; otherwise running
  `/sdlc:setup` again picks it up.
- PR abandoned after a live loosening: `PUT` `<default>`'s own file back, read from GitHub (below), not the working copy.
- Between the live change and the merge the two differ: say so, and name the step still to do.

## Compare (check mode)

- Read `<default>`'s file and profile from GitHub, so a stale checkout can't mislead:
  `gh api -H "Accept: application/vnd.github.raw" "repos/<owner>/<repo>/contents/<path>?ref=<default>"`.
- Compare what is enforced: the rule types, and in each rule only the fields the file sets (GitHub adds defaults of its
  own). A different `name` is cosmetic. The approvals and last-push approval match the profile. Both checks are
  required, and each ran recently: the CI check on `<default>`'s latest commit, the review check on the latest PR.
- Compare the file with the plugin's template, filled in, too: a setting only the template has came with a plugin
  update. Offer to add it.
- Live stricter than the file: drift, to fix with `/sdlc:setup`.
- Live looser on any field: drift too, but maybe a step in between: a loosening whose PR is still open (look for one
  that changes `.github/rulesets/`) or was abandoned, or a tightening whose `PUT` is still to do. Name the
  possibilities and what each needs; don't call it a mistake.
