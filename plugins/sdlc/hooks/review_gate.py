#!/usr/bin/env python3
"""PreToolUse hook on Bash: no `gh pr create` without a review by the plugin's code-reviewer of what the PR contains.

review_record.py (SubagentStop on <plugin>:code-reviewer) stores the commit each review saw, per branch. This hook
denies `gh pr create` when the PR's branch has no recorded review, when the reviewed commit is no longer in the branch's
history (rebase, amend), or when the branch's own commits since then change anything outside the review-free paths
(profile `paths.reviewFree`, default docs/). Changes there (verify.md, review.md, notes) don't need a new review: a
change only reopens the later gates that made claims about what changed. A branch whose whole difference from the default
branch is in those paths needs no review at all (docs_only()). Commits that came in by merging the default
branch aren't the branch's own work and don't count either.

Finding it: guard_bash.py's splitter sees `gh pr create` anywhere in the line (`a && gh pr create`, `then gh pr create`,
`bash -c '...'`, `$(...)`), but not text that only mentions it (a commit message, a quoted heredoc). A matcher `if`
field could narrow the hook to `Bash(gh pr create*)`, but that wouldn't see a call later in a chain.

Then it must stand in the simple form: `[cd <folder in this repo> &&] [VAR=x ...] gh pr create <args>`, one line, no
other operators. Anything fancier (subshells, `||`, `;`, pipes, `pushd`, `cd -`, `$(...)` in the arguments) is denied
with "run it on its own": following where such a line really runs is a guessing game. The
PR's branch is the one checked out in that folder, or `--head`/`-H`; `--repo`/`-R` and `GH_REPO` are denied.

A guardrail against forgetting the review, not a sandbox. Known holes: `gh api` POST to /pulls, `eval` and scripts, a
GitHub MCP tool, editing the record by hand; merges that resolve conflicts by hand or bring in a branch other than the
default one aren't counted as the branch's own changes, while a fast-forward of the default branch into the branch is
(a safe false alarm). It reads the local branch, so commits that are only on GitHub (a stale local branch named with
`--head`) aren't seen. In a project that isn't set up (no profile) it does nothing. Fails closed: if git can't answer within the time limit, or the profile can't be read, it denies.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard_bash  # noqa: E402
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402

PR_CREATE = re.compile(r"(?:^|[\s;&|(`$])gh\s+pr\s+create\b")  # fallback when the line can't be parsed
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")
STATE_FILE = "sdlc-reviewed.json"
DEADLINE = time.monotonic() + 20  # the hook's own timeout is 30 s; a timeout would let the PR through
OTHER_REPO = ("which the gate can't check from here. Open the PR in a session started in that repository's folder")
ON_ITS_OWN = ("run `gh pr create` on its own (optionally after a plain `cd <folder> &&`), with the body in "
              "--body-file, so the gate can tell which branch it is for")


def git(root: str, *args: str) -> str | None:
    left = DEADLINE - time.monotonic()
    if left <= 0:
        return None
    try:
        # quotePath off: otherwise git quotes a name like docs/poznámky.md, and it matches no path.
        r = subprocess.run(["git", "-c", "core.quotePath=false", *args], cwd=root, capture_output=True,
                           encoding="utf-8", errors="surrogateescape", timeout=min(4, left))
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def state_path(root: str) -> str | None:
    """Shared by all worktrees of the repo, so a review recorded in one counts in another."""
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return os.path.join(common, STATE_FILE) if common else None


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def mentions_pr_create(command: str) -> bool:
    text = guard_bash.strip_quoted_heredocs(command)
    try:
        commands = guard_bash.expand(text)
        commands += [t for sub in guard_bash.substitutions(text) for t in guard_bash.expand(sub)]
    except ValueError:
        return bool(PR_CREATE.search(text))
    for tokens in commands:
        if guard_bash.program(tokens) == "gh" and tokens[1:3] == ["pr", "create"]:
            return True
    return False


def simple_form(command: str, cwd: str, project: str) -> tuple[str, list[str]] | str:
    """(checkout root, gh's arguments) for the one allowed form, or the reason it isn't that form."""
    text = command.strip()
    if "\n" in text:
        return ON_ITS_OWN
    # Single-quoted text is literal; anywhere else bash expands $ and backticks, so the real arguments are unknown.
    if re.search(r"[$`]", re.sub(r"'[^']*'", "''", text)):
        return ("the line has $ or a backtick outside single quotes, so bash would change it before gh sees it. "
                "Put such text in single quotes or in --body-file")
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""  # shlex would cut the line at any #, bash only at one that starts a word
        tokens = list(lexer)
    except ValueError:
        return ON_ITS_OWN
    folder = cwd
    if tokens[:1] == ["cd"]:
        if len(tokens) < 3 or tokens[2] != "&&" or tokens[1].startswith(("-", "~")):
            return ON_ITS_OWN
        folder = os.path.realpath(os.path.join(cwd, tokens[1]))
        if not os.path.isdir(folder):
            return f"the folder in `cd {tokens[1]}` doesn't exist"
        tokens = tokens[3:]
    if any(t in guard_bash.SEPARATORS or (t and set(t) <= set("<>&|;()")) for t in tokens):
        return ON_ITS_OWN
    while tokens and ASSIGNMENT.match(tokens[0]):
        if tokens[0].startswith("GH_REPO="):
            return f"GH_REPO points at another repository, {OTHER_REPO}"
        tokens = tokens[1:]
    if tokens[:3] != ["gh", "pr", "create"]:
        return ON_ITS_OWN
    root = worktree._checkout(folder, project)
    if root is None:
        return f"the command runs outside this repository, {OTHER_REPO}"
    return root, tokens[3:]


def option(args: list[str], long: str, short: str) -> str | None:
    """Value of `--long x`, `--long=x`, `-s x`, `-sx` or `-s=x`."""
    for i, a in enumerate(args):
        if a in (long, short):
            return args[i + 1] if i + 1 < len(args) else ""
        if a.startswith(long + "="):
            return a[len(long) + 1:]
        if a.startswith(short) and not a.startswith("--"):
            return a[len(short):].removeprefix("=")
    return None


def docs_only(root: str, args: list[str], head: str, free: list[str]) -> bool:
    """Whether everything the PR would contain is in the review-free paths, so no review is needed.

    Compares files from the merge base, not the branch's own commits as check() does: a merged-in feature branch must
    show its code too. Only for a PR against the default branch. Any doubt (git fails, no difference) is a no.
    """
    default = cfg.default_branch(root)
    if (option(args, "--base", "-B") or default) != default:
        return False
    for ref in (f"refs/remotes/origin/{default}", f"refs/heads/{default}"):
        if git(root, "rev-parse", "--verify", "--quiet", ref):
            # No rename detection: a file moved from src/ into docs/ must show its src/ side too.
            changed = git(root, "diff", "--no-renames", "--name-only", f"{ref}...{head}")
            return bool(changed) and all(cfg.matches(p, free) for p in changed.splitlines())
    return False


def check(root: str, args: list[str] | None = None) -> str | None:
    """Return a reason to deny, or None to allow."""
    args = args or []
    if option(args, "--repo", "-R") is not None:
        return f"--repo points at another repository, {OTHER_REPO}"
    current = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    named = option(args, "--head", "-H")
    branch = (named or current or "").split(":", 1)[-1]  # owner:branch
    if not branch or branch == "HEAD":
        return "HEAD is detached, so there's no branch to check. Switch to the work item's branch first"
    head = git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
    path = state_path(root)
    if not head or not path:
        return f"the review gate couldn't read branch {branch} with git in time, so the PR is held"
    try:
        free = cfg.review_free(cfg.load(root))
    except cfg.ProfileError as exc:
        return f"{exc}, so the review gate can't tell which changes need a review"
    if docs_only(root, args, head, free):
        return None
    reviewer = cfg.agent("code-reviewer")
    reviewed = load(path).get(branch)
    if not reviewed:
        return (f"no {reviewer} review is recorded for branch {branch}. Run a fresh {reviewer} on it "
                f"(/{cfg.plugin_name()}:review-work does), then open the PR")
    if git(root, "merge-base", "--is-ancestor", reviewed, head) is None:
        return (f"the reviewed commit {reviewed[:7]} is no longer in {branch}'s history (rebase or amend?), or git "
                f"didn't answer in time. Run a fresh {reviewer}")
    # The branch's own commits since the review: first parent only, so a merge of main brings nothing in.
    # No rename detection: a file moved from src/ into docs/ must show its src/ side too.
    changed = git(root, "log", "--first-parent", "--no-merges", "--no-renames", "--format=", "--name-only",
                  f"{reviewed}..{head}")
    if changed is None:
        return "the review gate couldn't compare the reviewed commit with the branch in time, so the PR is held"
    outside = sorted({p for p in changed.splitlines() if p and not cfg.matches(p, free)})
    if outside:
        shown = ", ".join(outside[:5]) + (f" and {len(outside) - 5} more" if len(outside) > 5 else "")
        return (f"changed since the review of {reviewed[:7]} (outside {', '.join(free) or 'the review-free paths'}): "
                f"{shown}. Run a fresh {reviewer} on the new changes, then open the PR")
    return None


def main() -> None:
    try:
        event = json.load(sys.stdin)
        command = event["tool_input"]["command"]
        if not isinstance(command, str):
            raise TypeError
    except (ValueError, KeyError, TypeError):
        return  # not a Bash call this hook can read; guard_bash.py handles malformed input
    if not mentions_pr_create(command):
        return
    try:
        if not cfg.set_up(worktree.work_root(event)):
            return
        form = simple_form(command, event.get("cwd") or worktree.project_dir(event), worktree.project_dir(event))
        reason = form if isinstance(form, str) else check(*form)
    except Exception as exc:  # fail closed: the PR is held when the gate can't check it
        reason = f"the gate could not check this PR ({type(exc).__name__}), so it is held"
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"Review gate: {reason}."}}))


if __name__ == "__main__":
    main()
