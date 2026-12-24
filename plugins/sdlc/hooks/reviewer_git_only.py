#!/usr/bin/env python3
"""PreToolUse hook on Bash: while the plugin's code-reviewer agent runs, allow a single read-only git command and deny
everything else.

Plugin agents ignore hooks in their own frontmatter, so this is registered in the plugin's hooks.json for every Bash
call, and acts only when the hook input's `agent_type` is `<plugin>:code-reviewer` (the name Claude Code gives a plugin
agent). Every other caller passes through untouched.

Allowed: `git <sub> ...` with <sub> in READ_ONLY, no global git options before <sub>, no shell operators,
no --output / --ext-diff (they write files or run programs), no --no-index / --contents / -O<file> (they read files
outside git's view), no blame (it accepts abbreviated options, so a denylist can't hold it), no glob characters (git
and the shell expand them, which would dodge the sealed-path text check), nothing that names a sealed path (profile
`sealedPaths`). Fails closed: input it can't read is denied, and so is a reviewer's call when the profile can't be read.

Limit: a sealed file that is tracked in git can be printed by history commands (`git log -p`, `git show <commit>`)
without naming it. No text filter can stop that; the sealing instruction is the real seal.
"""
from __future__ import annotations

import json
import os
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402

REVIEWER = cfg.agent("code-reviewer")
# No blame: it accepts abbreviated options (--cont=<file> prints any file), so a denylist can't hold it.
READ_ONLY = {"diff", "log", "show", "status", "merge-base", "rev-parse", "ls-files"}
SHELL_OPERATORS = set(";&|<>`$()\n")
GLOB_CHARS = set("*?[")
BANNED_FLAGS = ("--output", "--ext-diff", "--no-index", "--contents")


def check(command: str, sealed: list[str]) -> str | None:
    """Return a reason to deny, or None to allow."""
    for path in sealed:
        if cfg.segment_named(command, path):
            return f"{path} is sealed"
    if any(ch in SHELL_OPERATORS for ch in command):
        return "one plain git command only: no pipes, redirects, chaining or substitution"
    if any(ch in GLOB_CHARS for ch in command):
        return "no glob characters (* ? [): name paths literally"
    try:
        tokens = shlex.split(command)
    except ValueError:
        return "could not parse the command"
    for path in sealed:  # bash joins quoted pieces ('.sea''led') before git runs
        if any(cfg.segment_named(t, path) for t in tokens):
            return f"{path} is sealed"
    if len(tokens) < 2 or tokens[0] != "git":
        return "only git commands are allowed"
    if tokens[1] not in READ_ONLY:
        return f"only read-only git subcommands are allowed: {', '.join(sorted(READ_ONLY))}"
    if any(t.startswith(BANNED_FLAGS) or t.startswith("-O") for t in tokens[2:]):  # -O<file>: order file
        return f"not allowed: {', '.join(BANNED_FLAGS)}, -O"
    return None


def main() -> int:
    try:
        data = json.load(sys.stdin)
        if not isinstance(data, dict):
            raise TypeError("event")
        if data.get("agent_type") != REVIEWER or data.get("tool_name") != "Bash":
            return 0
        command = data.get("tool_input", {}).get("command", "")
        if isinstance(command, str):
            reason = check(command, cfg.sealed_paths(cfg.load(worktree.work_root(data))))
        else:
            reason = "command is not a string"
    except cfg.ProfileError as exc:
        reason = f"{exc}, so sealed paths can't be checked"
    except Exception as exc:  # fail closed: a hook that crashes would let the command run
        reason = f"hook could not read its input ({type(exc).__name__})"
    if reason:
        json.dump({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": f"reviewer_git_only: {reason}",
            }
        }, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
