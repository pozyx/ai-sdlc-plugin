#!/usr/bin/env python3
"""PostToolUse hook on Read, Edit, Write, MultiEdit and NotebookEdit: the plugin's path-scoped rules.

A plugin can't ship `.claude/rules/`, so this does what Claude Code does for them: the first time a conversation (the
main one or a subagent's) touches a file that matches a rule's `paths:`, the rule's text is added to its context, once.
session_context.py forgets what was added after /clear and compaction, when the text has left the context.

Rules live in the plugin's rules/ folder, with frontmatter `paths:` as in native rules (globs; `**` crosses folders).
State: one small file per session in the plugin's data folder (CLAUDE_PLUGIN_DATA), keyed by agent. Best effort: a
problem leaves the rule out, never blocks.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
from worktree import locate  # noqa: E402

RULES_DIR = os.path.join(cfg.PLUGIN_ROOT, "rules")
KEEP_DAYS = 14


def state_dir() -> str:
    return os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(tempfile.gettempdir(), "sdlc-plugin")


def state_file(session_id: str) -> str:
    return os.path.join(state_dir(), "rules-" + re.sub(r"[^\w.-]", "_", session_id or "none") + ".json")


def forget(session_id: str) -> None:
    """Called by session_context.py: after /clear or compaction the rules are no longer in the context."""
    try:
        os.remove(state_file(session_id))
    except OSError:
        pass


def prune() -> None:
    """Drop the state of sessions untouched for KEEP_DAYS: the rules seen, the last title
    (phase_title.py) and the code changes (code_changes.py)."""
    cutoff = time.time() - KEEP_DAYS * 86400
    for path in [p for kind in ("rules", "title", "code") for p in glob.glob(os.path.join(state_dir(), f"{kind}-*.json"))]:
        try:
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
        except OSError:
            pass


def parse(path: str) -> tuple[list[str], str]:
    """(paths globs, body) of a rule file with `---` frontmatter holding a `paths:` list."""
    with open(path, encoding="utf-8") as f:
        text = f.read()
    match = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
    if not match:
        return [], text
    globs, in_paths = [], False
    for line in match.group(1).splitlines():
        if re.match(r"^paths:\s*$", line):
            in_paths = True
        elif in_paths and re.match(r"^\s+-\s+", line):
            globs.append(re.sub(r"^\s+-\s+", "", line).strip().strip("'\""))
        elif line.strip():
            in_paths = False
    return globs, match.group(2).strip()


def rules() -> list[tuple[str, list[str], str]]:
    found = []
    for path in sorted(glob.glob(os.path.join(RULES_DIR, "*.md"))):
        globs, body = parse(path)
        if globs:
            found.append((os.path.basename(path), globs, body))
    return found


def main() -> int:
    try:
        return inject(json.load(sys.stdin))
    except Exception:  # best effort: no rule is better than a hook error on every file
        return 0


def inject(event: dict) -> int:
    tool_input = event.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not isinstance(path, str) or not path:
        return 0
    root, target = locate(event, path)
    rel = os.path.relpath(target, root).replace(os.sep, "/")
    if rel.startswith("..") or not cfg.set_up(root):
        return 0
    matching = [(name, body) for name, globs, body in rules() if cfg.matches(rel, globs)]
    if not matching:
        return 0

    file = state_file(event.get("session_id") or "")
    try:
        with open(file, encoding="utf-8") as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    agent = event.get("agent_id") or "main"
    done = set(seen.get(agent, []))
    new = [(name, body) for name, body in matching if name not in done]
    if not new:
        return 0
    seen[agent] = sorted(done | {name for name, _ in new})
    try:
        os.makedirs(state_dir(), exist_ok=True)
        with open(file, "w", encoding="utf-8") as f:
            json.dump(seen, f)
    except OSError:
        return 0  # without a record the rule would come again on every touch: leave it out instead
    text = "\n\n".join(f"Rule from the {cfg.plugin_name()} plugin (rules/{name}), because this conversation touched "
                       f"{rel}:\n\n{body.replace('${CLAUDE_PLUGIN_ROOT}', cfg.PLUGIN_ROOT)}" for name, body in new)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
