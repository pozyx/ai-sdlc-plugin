---
name: retro
description: Retrospective on the process - reads the process log, review findings, recent work and auto memory, suggests what to change, add or remove in the sdlc plugin (instructions, rules, skills, hooks, agents) and in the project's CLAUDE.md, rules and profile, triages each memory, applies what the user accepts, and writes a record to docs/retros/. Started by the user after one or more finished work items.
argument-hint: "[optional: since YYYY-MM-DD] [optional: extra notes files]"
disable-model-invocation: true
allowed-tools: Bash(sdlc-retro-gather), Bash(sdlc-retro-gather *), Bash(sdlc-pr-status *)
---

# Retro

Arguments: $ARGUMENTS

A retro improves the **process**, not the product: the instructions, rules, skills, hooks, agents, CLAUDE.md, profile
and memory that shape how work gets done. Its input is evidence from recent work; its output is changes the user
accepted, made on a branch, and a short record of what was decided and why. Removing something that costs more than it
gives is as good an outcome as adding.

`<default>` is the repo's default branch (the session context names it).

1. **Branch.** On `<default>` with no uncommitted changes: `git pull --ff-only`, then `git switch -c retro-<today>`. If that
   branch or `docs/retros/<today>.md` already exists (a second retro the same day), add `-2`, `-3`, … and use the same name
   for the record. Uncommitted changes: ask first. On any other branch: say which and ask whether the retro's changes go there.
2. **Period.** The arguments are optional; the end is always today. The start is, in this order: a date in the arguments;
   else the newest record in `docs/retros/`. State the period and where its start came from in one line (e.g. "since
   the last retro, `docs/retros/<date>.md`"), and go on; the user corrects it if it's wrong. No record yet (first retro):
   ask once, offering **the last two weeks** and **the whole history**. The start day is included, so the previous
   retro's own day shows up again: skip what its record already covers.
3. **Gather.** Run `sdlc-retro-gather [since]`, with the date only (`YYYY-MM-DD`) (read-only; without a date it starts at
   the newest record, or at the beginning if there is none, which is the "whole history" choice). It also says where the
   plugin's source is. Then read: every open line of `docs/process-log.md`, each listed `review.md`, every memory file,
   the project's CLAUDE.md files, `.claude/rules/` and `.claude/sdlc.json`, the plugin's own instructions
   (`${CLAUDE_PLUGIN_ROOT}/instructions.md`) and rules (`${CLAUDE_PLUGIN_ROOT}/rules/`), and any extra notes files named
   in the arguments, only the part in the period. Merged PRs: with a `review.md`, read the PR's comments only where that file points
   to something worth following up. Marked "(no review.md)" (small and urgent changes, undos): read its text and comments, `gh pr view <n> --json title,body` and
   `sdlc-pr-status <n> --now`, because what its reviews found is nowhere else.
   **Records of past sessions** (transcripts that Claude Code keeps on this computer) are not part of the input. They can hold anything that was ever said or
   shown. If one would really help, say which and what for, and read it only after a yes. The same for a tool that searches them.
4. **Diagnose**, following [checklist.md](checklist.md). Every finding needs evidence (a file and line, a PR, a log line);
   a hunch without evidence goes in "Left open", not in the suggestions.
5. **Suggest.** Rank by how much it would have saved or prevented, most important first. Each suggestion in a few lines:
   - what happened (evidence), what to change, add or **remove**, where, and what it costs (always-on context,
     prompts, extra steps).
   - its **layer**: **process** (true for any project using this process: the work-item skills, the agents, the hooks
     and the review gate, the gate rules, this skill: the plugin) or **project** (only this codebase: its stack,
     commands, data rules, test conventions: its CLAUDE.md, `.claude/rules/` and profile). A project-specific need is
     often a general rule with a project setting: look for that version first.
   - No fixed number. Say how many there are, then present them one at a time ("Questions" in the sdlc instructions).
     Every open process-log line gets an answer, even if it is "drop it".
   The user decides on each: **accept**, **change** or **reject**. Don't argue a rejected one twice.
6. **Memory triage.** Decide, with the user, for every memory: **promote** (its rule goes into the tracked file where it
   belongs), **keep** (still useful, not shared with the team; say why), or **delete**. Nothing changes yet; step 8 does it.
7. **Ask the user**, with one open question. First list in a few lines what they already said along the way (process-log
   lines marked as theirs, notes, review comments) and what came of it; then ask whether anything is missing: something that got
   in the way, could be better or could go. "Nothing" is a full answer; don't ask again in other words. In a team, ask each
   person who took part. Record the answers as theirs. Anything they raise that needs a change becomes a suggestion,
   decided like the others. This step concludes the discussion; then apply.
8. **Apply** the accepted changes on the retro's branch, one commit per topic.
   - Before a change relies on a Claude Code or GitHub feature, check it against the current docs.
   - Process changes go to the plugin's source. If it is in this repo (step 3 says where), edit it there, bump the
     version in its `.claude-plugin/plugin.json` once per retro (projects that install it from git get it by that), and
     run its hook tests (`python3 <plugin source>/tests/test_hooks.py`) after a change to a hook or a script. If the source is elsewhere:
     "Process changes when the plugin's source is elsewhere", below. In this
     session the change is live after `/reload-plugins` only if the session loads the plugin from this checkout; to try
     a branch's copy, start a session with `claude --plugin-dir <plugin source>`.
   - **Evals:** if an accepted change touches something that has an eval (look for `evals/` in the repo and in the plugin's source;
     its README or the plugin's says what it covers), or the model it runs on, say which eval, how long it takes and what it costs, and ask
     whether to run it. Compare with the results recorded there, and record the new ones.
   - Project changes go to the project's CLAUDE.md files, `.claude/rules/` and `.claude/sdlc.json`.
   - Memory: commit each promoted rule as its own topic, then delete the memory file; delete those marked delete.
     Memory lives outside the repo, so only the ones the user said yes to, and update `MEMORY.md` with them.
   - Remove the handled lines from `docs/process-log.md`. A change too big for the retro (it needs its own design) stays
     there, marked "needs its own design", or goes to the plugin's repository as an issue (with the rules on what may leave the project, and only after a yes: "Process
     changes when the plugin's source is elsewhere", below).
     GitHub issues in the project are its product backlog, not process.
9. **Write the record** `docs/retros/<today>.md` (with the branch's suffix, if any) from [template.md](template.md):
   period, inputs, every suggestion with the decision and the commit or issue, the memory triage, the user's view, and
   what is left open. **Quotes** from a session, a chat or a person are shown to the user word for word before the record is committed, and only what they agree
   to stays; everyone who can read the repo can read the record. Prefer your own words. Commit it.
10. **Review and PR.** If anything outside the review-free paths changed, run a fresh `sdlc:code-reviewer` before the PR
   (the review gate requires it). Then open the PR as usual. A retro needs no approval gate of its own: the user decided
   each suggestion, and the merge approval covers the whole.

Don't fix product bugs in a retro: a bug found on the way gets an issue.

## Process changes when the plugin's source is elsewhere

Never edit the installed copy: the next update replaces it, and a hook denies it. Step 3 says which repository the plugin came from and whether the user can push there.

**In every case:**
- **The project gets the change now,** where its own files can hold it: a line in its CLAUDE.md or `.claude/rules/` (they add to the plugin's text and win where they
  differ, except on the merge approval and sealed paths), a setting in its profile. Hooks can't be changed that way. Note next to such a line that it can go once the plugin has the change.
- **Nothing about the project leaves it.** Most plugin repositories are public. Describe what happened in general words, with an invented example: no names of people,
  companies or the project, no code, paths, issue texts or links from it. Show the user the exact text before it is sent.

**The user can push there** (the plugin is theirs, or it is their fork): a PR in that repository, made in a local copy and in a **session of its own**, because the review
gate only covers the repository a session was started in.
1. The folder of their local copy: step 3 shows it when the plugin is loaded from one; otherwise ask. Without one, offer `gh repo clone <repo> <folder next to this project>`.
2. Write what is to change to the record's section "For the plugin" (step 9): one item per change, with the reason in general words. Commit it.
3. Give the user the command that starts it, with full paths: `cd <copy> && claude "Make the changes in the section 'For the plugin' of <the record>. Take over nothing about the project it
   comes from: general words and invented examples only. Before you push, show me the commit messages and the PR's text in full, and wait for my yes."` That session follows the CLAUDE.md there: a branch, the change, tests, a new version, a review, the PR. The user merges it.
4. It is a fork, and a change would help everyone: offer the issue below too, in the repository it was forked from.

**The user can't push there:** offer an issue, one per change. Draft it: what got in the way, what would help, the plugin's version. Show title and text in full, and only
after a clear yes: `gh issue create --repo <repo> --title "…" --body-file <file>`. A no is fine: the change stays in the project only. To change the plugin itself for
their own needs, they can fork it ("Make it your own": https://github.com/pozyx/ai-sdlc-plugin#make-it-your-own).

**Not on GitHub, or not known:** keep the text in the record's section "For the plugin", and tell the user.
