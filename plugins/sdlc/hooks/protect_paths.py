#!/usr/bin/env python3
"""PreToolUse hook: guard paths against the file tools (Read, Grep, Glob, Edit, Write, MultiEdit, NotebookEdit).

Claude Code pipes the tool call as JSON on stdin. We answer with JSON on stdout:
  - deny: the call is cancelled and Claude is told why
  - ask:  the call goes to the human as a permission prompt
  - (no output, exit 0): normal permission flow continues

Rules (a deny wins over an ask):
  - sealed paths (profile `sealedPaths`): deny any of these tools, reading included. Grep and Glob are denied when
    their path or pattern names a sealed path; a search of a folder above one can't be told apart here, which the
    `Read(...)` deny rules that /sdlc:setup writes cover (best effort);
  - an installed copy of a plugin or a cloned marketplace (~/.claude/plugins/cache, .../marketplaces): deny edits, the
    next update replaces them; change the plugin's source instead;
  - ask before an edit of the project profile, a workflow file, a plugin's bin/ script (they run without a permission
    prompt) or a path in the profile's `protectedPaths`.

Limit: this only sees these tools. A Bash command such as `echo > file` bypasses it; that is what guard_bash.py and the
deny rules are for.

Paths are resolved against the checkout they're in (the main checkout or a worktree), so the rules hold in every
worktree. Fails closed: input it can't read is denied, and a profile it can't read makes every call ask.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
PATH_KEYS = {"Read": ("file_path",), "Grep": ("path",), "Glob": ("path",), "NotebookEdit": ("notebook_path",)}
PATTERN_KEYS = {"Grep": ("glob",), "Glob": ("pattern",)}
WORKFLOWS = ".github/workflows"


def inputs(event: dict) -> tuple[str, list[str], list[str]]:
    """(tool, file paths, glob patterns) named by the call. Raises on input that isn't what the tools send."""
    tool = event.get("tool_name") or ""
    tool_input = event["tool_input"]
    if not isinstance(tool_input, dict) or not isinstance(tool, str):
        raise TypeError("tool_input")
    paths = [tool_input.get(k) for k in PATH_KEYS.get(tool, ("file_path", "notebook_path"))]
    patterns = [tool_input.get(k) for k in PATTERN_KEYS.get(tool, ())]
    paths, patterns = [p for p in paths if p is not None], [p for p in patterns if p is not None]
    for p in paths + patterns:
        if not isinstance(p, str) or "\0" in p:
            raise ValueError("path")
    return tool, [p for p in paths if p], [p for p in patterns if p]


def check(event: dict):
    """Return (decision, reason), or None for the normal permission flow."""
    tool, paths, patterns = inputs(event)
    if not paths and not patterns:
        return None
    work = worktree.work_root(event)
    located = []
    for path in paths:
        root, target = worktree.locate(event, path)
        rel = os.path.relpath(target, root).replace(os.sep, "/")
        located.append((root, target, None if rel == ".." or rel.startswith("../") else rel))
    try:
        profiles = {root: cfg.load(root) for root in {work} | {r for r, _, _ in located}}
        sealed = {root: cfg.sealed_paths(p) for root, p in profiles.items()}
        protected = {root: cfg.protected_paths(p) for root, p in profiles.items()}
    except cfg.ProfileError as exc:
        return "ask", f"{exc}. Sealed and protected paths can't be checked until it is fixed"

    for root, target, rel in located:
        if rel is not None and cfg.matches(rel, sealed[root]):
            return "deny", f"{rel} is sealed (sealedPaths in {cfg.PROFILE}): it must not be read or changed"
    for pattern in patterns:
        for path in sealed[work]:
            if cfg.segment_named(pattern, path):
                return "deny", f"the pattern {pattern!r} names {path}, which is sealed (sealedPaths in {cfg.PROFILE})"
    if tool not in EDIT_TOOLS and tool:
        return None

    asks = []
    for root, target, rel in located:
        if cfg.installed_copy(target):
            return "deny", (f"{target} is in an installed copy of a plugin, which its next update replaces. "
                            "Change the plugin's source instead")
        if rel == cfg.PROFILE:
            asks.append(f"{cfg.PROFILE} is the project profile: it sets the sealed and protected paths and the "
                        "commands the hooks run")
        elif rel is not None and cfg.matches(rel, [WORKFLOWS]):
            asks.append(f"Workflow files run with repo secrets on GitHub. Edit only when the user asked for it ({rel})")
        elif cfg.plugin_script(target):
            asks.append("Scripts in a plugin's bin/ folder run without a permission prompt, so a change to one needs "
                        f"the user's OK ({target})")
        elif rel is not None and cfg.matches(rel, protected[root]):
            asks.append(f"{rel} is protected (protectedPaths in {cfg.PROFILE})")
    return ("ask", asks[0]) if asks else None


def main() -> int:
    try:
        hit = check(json.load(sys.stdin))
    except Exception as exc:
        hit = "deny", f"hook could not read its input ({type(exc).__name__})"
    if hit:
        decision, reason = hit
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": f"protect_paths: {reason}",
            }
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
