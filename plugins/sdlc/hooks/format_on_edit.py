#!/usr/bin/env python3
"""PostToolUse hook: run the project's formatter on a file Claude just edited (profile `commands.format`).

`commands.format` is a list of {"match": <regex searched in the repo-relative path>, "run": <shell command; {file} is
that path, quoted>}. The first matching entry runs, in the file's checkout. Keep the command fast, because it runs
after every edit: whitespace only, not a full style and analyzer pass (for .NET, ~3 s against ~12 s).

PostToolUse can't undo or block the edit (it has already happened); it can only act afterwards and give Claude
feedback. If the formatter changed the file, Claude is told to re-read it: its copy is now stale, and an exact-match
Edit on the old text would fail. A file with merge conflict markers isn't formatted: it isn't valid code yet, and a
formatter can mangle a marker. Never blocks: a failing formatter shows as a hook error, and the edit stands.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
from worktree import locate  # noqa: E402


def digest(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def formatter(profile: dict, rel: str) -> str | None:
    entries = cfg.value(profile, "commands", "format") or []
    if not isinstance(entries, list):
        raise cfg.ProfileError(f"commands.format in {cfg.PROFILE} must be a list")
    for entry in entries:
        if not (isinstance(entry, dict) and isinstance(entry.get("match"), str) and isinstance(entry.get("run"), str)):
            raise cfg.ProfileError(f'each entry of commands.format in {cfg.PROFILE} needs "match" and "run"')
        try:
            if re.search(entry["match"], rel):
                return entry["run"]
        except re.error as exc:
            raise cfg.ProfileError(f"commands.format in {cfg.PROFILE}: bad regex {entry['match']!r} ({exc})") from exc
    return None


def main() -> int:
    event = json.load(sys.stdin)
    path = event.get("tool_input", {}).get("file_path") or ""
    if not path:
        return 0
    root, target = locate(event, path)
    rel = os.path.relpath(target, root).replace(os.sep, "/")
    if rel.startswith("..") or not os.path.isfile(target):
        return 0  # outside the repo, or deleted
    try:
        command = formatter(cfg.load(root), rel)
    except cfg.ProfileError as exc:
        print(f"format_on_edit: {exc}", file=sys.stderr)
        return 1
    if not command:
        return 0

    # Mid-merge: a file with conflict markers isn't valid code yet, and formatting can mangle a marker.
    with open(target, encoding="utf-8", errors="replace") as f:
        if any(line.startswith(("<<<<<<< ", ">>>>>>> ")) or line.rstrip("\r\n") == "=======" for line in f):
            return 0

    before = digest(target)
    run = command.replace("{file}", shlex.quote(rel))
    result = subprocess.run(run, shell=True, cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        # Non-blocking: exit 1 shows a hook error, the edit stands.
        print(f"format_on_edit: `{run}` failed:\n{result.stderr or result.stdout}", file=sys.stderr)
        return 1

    if digest(target) != before:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": f"format_on_edit: the formatter changed {rel} (`{run}`). "
                                     "Re-read it before editing it again.",
            }
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
