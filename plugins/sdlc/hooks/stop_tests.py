#!/usr/bin/env python3
"""Stop hook: Claude may not finish a turn while the project's tests are red.

When Claude tries to stop, run the profile's `commands.test`. If it fails, answer {"decision": "block", "reason": ...}:
Claude can't stop and gets the failures as its next instruction. No test command in the profile: the hook does nothing
(`/sdlc:setup check` says so).

- Skip when the code is unchanged since the last green run: a hash of the files under the profile's `paths.code` and
  `paths.tests` (tracked, or new and not ignored; without those keys, every file outside the review-free paths), so
  chat-only turns cost nothing. Committed changes still count: it's a content hash. The stamp lives in the checkout's
  own git folder (one per worktree, never committed).
- Skip when this session changed no code itself since then (code_changes.py keeps track): another session in the same
  folder may be in the middle of its build, and its red tests are not this one's to fix.
- `stopTests.failureLines` (a regex) picks the lines that say what broke; without it, the end of the output.
- Loop guard (deliberate): keep blocking even when stop_hook_active is true. Claude Code's own cap ends it after
  8 blocks in a row (CLAUDE_CODE_STOP_HOOK_BLOCK_CAP). A profile it can't read blocks once, to say so.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import code_changes  # noqa: E402
import sdlc_config as cfg  # noqa: E402
from code_changes import watched, watched_files  # noqa: E402
from worktree import work_root  # noqa: E402

STAMP = "sdlc-last-green"
MAX_REASON = 4000


def code_hash(root: str, patterns: list[str], include: bool) -> str:
    h = hashlib.sha256()
    for rel in watched_files(root, patterns, include):
        path = os.path.join(root, rel)
        if os.path.isfile(path):  # deleted but still in the index
            h.update(rel.encode("utf-8", "surrogateescape") + b"\0")
            with open(path, "rb") as f:
                h.update(f.read())
    return h.hexdigest()


def summary(output: str, pattern: str | None) -> str:
    """Keep the lines that say what broke (failureLines), or the last 40 lines."""
    lines = output.splitlines()
    try:
        regex = re.compile(pattern) if pattern else None
    except re.error:
        regex = None
    keep = [line.rstrip() for line in lines if regex and regex.search(line)]
    text = "\n".join(dict.fromkeys(keep)) or "\n".join(lines[-40:])
    return text[:MAX_REASON]


def block(reason: str) -> None:
    print(json.dumps({"decision": "block", "reason": reason}))


def main() -> int:
    event = json.load(sys.stdin)
    root = work_root(event)
    try:
        profile = cfg.load(root)
        command = cfg.text(profile, "commands", "test")
        patterns, include = watched(profile)
        failure_lines = cfg.text(profile, "stopTests", "failureLines")
    except cfg.ProfileError as exc:
        if not event.get("stop_hook_active"):
            block(f"stop_tests: {exc}, so the tests weren't run. Fix the profile, or tell the user why it can't be "
                  "fixed now.")
        return 0
    if not command:
        return 0

    git_dir = cfg.git(root, "rev-parse", "--absolute-git-dir")
    stamp = os.path.join(git_dir, STAMP) if git_dir else None
    current = code_hash(root, patterns, include)
    session = event.get("session_id") or ""
    if stamp and os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as f:
            if f.read().strip() == current:
                code_changes.passed(session, root)
                return 0  # nothing changed since the last green run
    if not code_changes.changed(session, root):
        return 0

    result = subprocess.run(command, shell=True, cwd=root, capture_output=True, text=True)
    if result.returncode == 0:
        if stamp:
            with open(stamp, "w", encoding="utf-8") as f:
                f.write(current)
        code_changes.passed(session, root)
        return 0

    again = " (still failing after a previous block)" if event.get("stop_hook_active") else ""
    block(f"stop_tests: `{command}` is red{again}. Fix it before finishing, or tell the user why it can't be fixed "
          f"now.\n\n{summary(result.stdout + result.stderr, failure_lines)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
