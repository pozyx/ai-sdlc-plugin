# Take the process out of a project

Read by `/sdlc:setup remove` only. It takes out what setup put in; the project's own work stays. Uninstalling the plugin alone leaves all
of this behind: rules that ask or deny, workflows that use the subscription, a required check that nothing reports any more.

## 1. Look and show

Read only. One table: what is there, what would happen to it, one row each.

| What | Proposal |
|---|---|
| Live ruleset (`github.rulesetId`) and `.github/rulesets/<default>.json` | Loosen first: take `claude-review` out of the required checks, or no PR can merge any more once the workflow is gone. Then ask: keep the rest (PRs only, CI required), or delete the ruleset. Without a ruleset: nothing |
| `.github/workflows/claude-code-review.yml`, `claude.yml`, `claude-maintenance.yml` | Delete. Only files that came from the plugin's templates (compare); one of the project's own stays |
| The CI workflow | Keep: it's useful without the plugin |
| `.claude/sdlc.json` | Delete, last. The guards and the review gate stay on until the removal is merged and pulled: a branch without a profile uses the default branch's |
| `.claude/settings.json` | Take out `enabledPlugins` and `extraKnownMarketplaces` for this plugin, the `sdlc-*` allow rules and `plansDirectory`. The other allow, ask and deny rules work without the plugin: list them and ask |
| Status line in `.claude/settings.local.json` | Delete the setting; with `--then '<their command>'`, put their command back |
| The approver's name (`git config --local sdlc.approver`) | Take out, after the merge. It is set per clone (its worktrees share it), so each teammate does it in their own |
| Browser tool (`claude mcp list`: `chrome-devtools`) | Ask: useful without the plugin too. To take it out: `claude mcp remove chrome-devtools --scope local` |
| `.gitignore` | Keep `.claude/worktrees/` and `.claude/settings.local.json`; take out `docs/work/.plans/` once that folder is gone |
| `docs/work/`, `docs/retros/`, `docs/process-log.md`, `docs/features.md`, `docs/user-guide.md`, `CLAUDE.md` | Keep: the project's history and docs. Name any line in `CLAUDE.md` that points to the process |
| Secret `CLAUDE_CODE_OAUTH_TOKEN`, label `maintenance`, the Claude GitHub app | The user decides; other workflows may use them. Give the command (`gh secret delete CLAUDE_CODE_OAUTH_TOKEN`) or the page, and never run it unasked |

Say what is still open: work items without a merged PR, an open maintenance report. Then ask once: **all as proposed**, or what to change.

## 2. Do it

1. The live ruleset first (loosening before the PR, as in [ruleset.md](ruleset.md)): ask before the write and show the difference.
2. On a new branch `remove-sdlc`: the files, the profile last. The guard asks before the workflow files and the profile. Commit, push and open
   a PR (ask first). It needs a review by `sdlc:code-reviewer` only if it changes something outside the review-free paths; the gate says so.
3. After the merge: `git fetch origin <default>:<default>`, then `git switch <default>`. Take out the approver's name, if this clone has one:
   `git config --local --unset sdlc.approver`. It is set per clone: give the user the command for their other clones and for teammates.
   Only then the user uninstalls the plugin, on each clone:
   `claude plugin uninstall sdlc@<marketplace> --scope <scope>`, and `claude plugin marketplace remove <marketplace>` only if no project of theirs uses
   anything from it any more: it uninstalls all that came from it.
   Its data folder goes with it.

End with what is gone, what stays and why, and what the user still has to do.
