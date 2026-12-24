# Retro checklist

Where to look for evidence, and what usually follows from it. Not every item finds something; skip the empty ones
silently.

## What got in the way

- **Process-log lines.** Each one is a finding already. Check whether it is still true before suggesting a fix.
- **Repeated review findings.** The same kind of finding in two or more `review.md` files (or rounds of one) means the
  step before review misses it: a rule, a template line, a test, or a `code-reviewer` instruction.
- **Reopened gates.** A spec, plan or verify that went back to draft: why? A missing question in an earlier skill, or
  a late change that was unavoidable?
- **Corrections.** The user correcting Claude on the same thing twice (in memory `feedback` entries, review comments,
  notes): it belongs in a tracked instruction.
- **Hooks and prompts.** Hook denials that were false alarms, permission prompts on read-only commands, gates that
  had to be worked around.
- **Waits and rework.** CI or tool steps that failed for process reasons (not product bugs), work redone because a
  step ran in the wrong order.

## What costs more than it gives (removal candidates)

- A rule, skill step or hook that never fired, or was always waived or skipped in the period.
- Two places that say the same thing (CLAUDE.md and a rule, a skill and a template): keep one, link from the other.
- Always-on context: CLAUDE.md over ~200 lines, the plugin's `instructions.md` (its SessionStart output is capped at
  10,000 characters), rules without `paths:` that are only needed for some files, skill
  descriptions that grew long. A path-scoped rule is right only if its instruction is needed when those files are touched.
- Instructions about a past situation that can't recur.

## Docs drift

- `docs/features.md` and `docs/user-guide.md` against what the merged PRs changed; the commands in the README,
  CLAUDE.md and the profile (`.claude/sdlc.json`) against what actually runs. Suggest a fix; don't rewrite whole docs in the retro.

## Memory

- Each memory file: is it a team rule (promote), a personal preference that's fine where it is (keep), or stale or
  already in a tracked file (delete)? Promoted memories are deleted, so no instruction lives in two places.

## Each suggestion

- Evidence, the change, where it goes, its cost, and what it lets you remove. Smallest change that would have
  prevented the problem; a new hook or skill only if a line in an existing file wouldn't do.
