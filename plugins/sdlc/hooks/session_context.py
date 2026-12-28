#!/usr/bin/env python3
"""SessionStart hook: the process instructions and where the work stands, at every start, resume, /clear and compaction.

For SessionStart, plain stdout on exit 0 is added to Claude's context (at most 10,000 characters). It prints:
  1. where the work stands: branch, uncommitted changes, the branch's PR and work item, and the name for the approval lines;
  2. the project profile's sealed paths, as an instruction (the guard hooks enforce them), or what is missing;
  3. the plugin's always-on instructions (instructions.md): a plugin can't ship CLAUDE.md, so they come this way.
In a project that isn't set up (no profile) all of that is one line, which points to /sdlc:setup.
What an unattended run needs on top comes from unattended_context.py.
It also keeps the status-line stub up to date (statusline_stub()).
After /clear and compaction it also forgets which plugin rules the session has seen (plugin_rules.py), because their
text has left the context. Best effort: a failing command just leaves its line out, never blocks.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase  # noqa: E402
import plugin_rules  # noqa: E402
import sdlc_config as cfg  # noqa: E402
from unattended_context import unattended  # noqa: E402
from worktree import work_root  # noqa: E402

INSTRUCTIONS = os.path.join(cfg.PLUGIN_ROOT, "instructions.md")


def run(*cmd: str, cwd: str, timeout: float = 5) -> str:
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def status(root: str) -> list[str]:
    lines = []
    branch = run("git", "branch", "--show-current", cwd=root)
    default = cfg.default_branch(root)
    changes = run("git", "status", "--porcelain", cwd=root).splitlines()
    lines.append(f"- Branch: {branch or '(detached)'}; {len(changes)} uncommitted change(s); default branch {default}")
    if branch and branch != default:
        prs = run("gh", "pr", "list", "--head", branch, "--state", "all",
                  "--json", "number,title,state,closingIssuesReferences", cwd=root)
        try:
            found = json.loads(prs or "[]")[:1]
        except ValueError:
            found = []
        for pr in found:
            issues = ", ".join(f"#{i['number']} {i.get('title', '')}".strip()
                               for i in pr.get("closingIssuesReferences", []))
            lines.append(f"- PR #{pr['number']} ({pr['state'].lower()}): {pr['title']}"
                         + (f"; closes {issues}" if issues else ""))
        # Work-item folder named after an issue number in the branch, e.g. 4-tags -> docs/work/4-*
        for folder in phase.work_items(root, branch):
            item_phase = phase.phase_of(folder, root, branch)
            lines.append(f"- Work item: {os.path.relpath(folder, root)}/ (phase: {item_phase})"
                         + (". Don't go on with it: say that it was dropped and why (the Status line in its intent.md)."
                            if item_phase == "dropped" else ""))
    return lines


def approver(root: str) -> list[str]:
    """The name that the approval lines use: `git config sdlc.approver` (/sdlc:setup asks for it), else the first name in
    git's user name, which is often only a handle. Nobody approves in an unattended run."""
    name = cfg.git(root, "config", "sdlc.approver") or (cfg.git(root, "config", "user.name") or "").partition(" ")[0]
    return [f"- Approver, for the approval lines: {name}"] if name and not unattended() else []


def profile_lines(root: str) -> list[str]:
    try:
        profile = cfg.load(root)
        sealed = cfg.sealed_paths(profile)
    except cfg.ProfileError as exc:
        return [f"- The project profile can't be used: {exc}. The guard hooks ask before every call until it is "
                "fixed."]
    lines = []
    if not cfg.set_up(root):  # an unattended run
        lines.append(f"- No project profile ({cfg.PROFILE}), here or on the default branch: no guards, and no tests at the end of "
                     f"a turn. `/{cfg.plugin_name()}:setup` writes one.")
    elif not os.path.isfile(os.path.join(root, cfg.PROFILE)):
        lines.append(f"- This checkout has no {cfg.PROFILE}; the hooks use the one on the default branch.")
    if not run("git", "rev-parse", "--git-dir", cwd=root):
        lines.append("- Not a git repository: the process needs one, on GitHub. The tests still run at the end of a turn that "
                     "edited code, but changes made by shell commands go unnoticed.")
    if not sealed:
        return lines
    return lines + [f"- Sealed paths ({cfg.PROFILE}): {', '.join(sealed)}. Never open, quote, link to or hint at them, and "
            "don't name them in a command, not even to leave them out: to search, name the folders to search "
            "instead. The hooks deny any access."]


def instructions() -> str:
    try:
        with open(INSTRUCTIONS, encoding="utf-8") as f:
            return f.read().replace("${CLAUDE_PLUGIN_ROOT}", cfg.PLUGIN_ROOT).strip()
    except OSError:
        return ""


NOT_SET_UP = (
    f"The {cfg.plugin_name()} plugin is installed, but this project isn't set up for it (no {cfg.PROFILE}, here or on the "
    f"default branch), so its hooks do nothing here. Don't start its skills or agents on your own. If the user starts one or "
    f"asks about the process, say that `/{cfg.plugin_name()}:setup` sets the project up; only they can start it.")

STUB = """#!/bin/sh
# Written by the sdlc plugin at every session start: runs the plugin's current status-line script, wherever the
# plugin is installed now. Without the plugin it still runs the user's own command (--then), or prints nothing.
# The plugin's data folder, where the session's phase is kept; a status-line command doesn't get this variable.
export CLAUDE_PLUGIN_DATA={data}
S={script}
[ -f "$S" ] && exec python3 "$S" "$@"
[ "$1" = --then ] && exec sh -c "$2"
exit 0
"""


def statusline_stub() -> None:
    """Write ${CLAUDE_PLUGIN_DATA}/sdlc-statusline, the fixed path settings point at (bin/ isn't on its PATH)."""
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if not data:
        return
    script = os.path.join(cfg.PLUGIN_ROOT, "bin", "sdlc-statusline")
    quoted = ["'" + value.replace("'", "'\\''") + "'" for value in (script, data)]
    text = STUB.format(script=quoted[0], data=quoted[1])
    path = os.path.join(data, "sdlc-statusline")
    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return
    except OSError:
        pass
    try:
        os.makedirs(data, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path, 0o755)
    except OSError:
        pass


def main() -> int:
    event = json.load(sys.stdin)
    source = event.get("source", "startup")
    if source in ("clear", "compact"):
        plugin_rules.forget(event.get("session_id") or "")
    elif source == "startup":
        plugin_rules.prune()
    statusline_stub()
    root = work_root(event)
    if not cfg.set_up(root) and not unattended():
        print(NOT_SET_UP)
        return 0
    lines = [f"Session context ({source}), from the {cfg.plugin_name()} plugin:"]
    lines += status(root) + approver(root) + profile_lines(root)
    print("\n\n".join(filter(None, ["\n".join(lines), instructions()])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
