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
- `stopTests.command` replaces `commands.test` here: a quick part of the tests, for a project whose full run takes long.
  /sdlc:verify always runs `commands.test`.
- After LIMIT seconds the tests are stopped, before Claude Code would stop this hook without a word. Claude is told once
  and must run them itself; after that the user sees a warning, and the same code isn't tried again.
- Without git there is no stamp: the tests run after every turn that edited code.
- Loop guard (deliberate): keep blocking even when stop_hook_active is true. Claude Code's own cap ends it after
  8 blocks in a row (CLAUDE_CODE_STOP_HOOK_BLOCK_CAP). A profile it can't read blocks once, to say so.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import code_changes  # noqa: E402
import sdlc_config as cfg  # noqa: E402
from code_changes import watched, watched_files  # noqa: E402
from worktree import work_root  # noqa: E402

STAMP = "sdlc-last-green"
TOO_SLOW = "sdlc-tests-too-slow"  # the code whose tests ran out of time
MAX_REASON = 4000
LIMIT = float(os.environ.get("SDLC_STOP_LIMIT") or 280)  # below the 300 s in hooks.json; the variable is for the tests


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


def run_tests(command: str, root: str) -> tuple[int | None, str]:
    """(exit code, output); the exit code is None when the time was up. Output that isn't UTF-8 is read as far as it goes."""
    process = None

    def kill() -> None:
        try:
            if process and hasattr(os, "killpg"):
                os.killpg(process.pid, signal.SIGKILL)
            elif process:
                process.kill()
        except OSError:
            pass

    def stopped(*_) -> None:  # this hook is stopped (the user interrupts, the session ends): the tests go too
        kill()
        sys.exit(1)

    # Before the tests start: run.sh's shell starts this hook with SIGINT and SIGQUIT ignored, and a command would inherit
    # that. A signal with a handler is back at its default in the command.
    for name in ("SIGTERM", "SIGINT", "SIGHUP", "SIGQUIT"):
        if hasattr(signal, name):  # Windows doesn't have them all
            signal.signal(getattr(signal, name), stopped)
    # A session of its own, so that a time-out also stops what the command started.
    process = subprocess.Popen(command, shell=True, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, start_new_session=True)
    try:
        output, _ = process.communicate(timeout=LIMIT)
        code = process.returncode
    except subprocess.TimeoutExpired:
        kill()
        output, code = b"", None
        process.wait()
    return code, output.decode("utf-8", "replace")


def too_slow(event: dict, command: str, late: str | None, current: str) -> None:
    """The time was up: block once, so that Claude runs the tests itself, then only warn."""
    if late:
        with open(late, "w", encoding="utf-8") as f:
            f.write(current)
    text = (f"stop_tests: `{command}` took longer than {LIMIT:.0f} s and was stopped, so this turn's code is NOT checked by "
            "the hook.")
    if event.get("stop_hook_active"):
        warn(text)
    else:
        block(f"{text} Run the tests yourself, in the background, and don't finish on red. Tell the user, and suggest a "
              f"quicker command for this hook: `stopTests.command` in {cfg.PROFILE}.")


def warn(text: str) -> None:
    print(json.dumps({"systemMessage": text}))


def main() -> int:
    event = json.load(sys.stdin)
    root = work_root(event)
    try:
        profile = cfg.load(root)
        command = cfg.text(profile, "stopTests", "command") or cfg.text(profile, "commands", "test")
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
    late = os.path.join(git_dir, TOO_SLOW) if git_dir else None
    current = code_hash(root, patterns, include) if git_dir else ""
    session = event.get("session_id") or ""
    if stamp and os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as f:
            if f.read().strip() == current:
                code_changes.passed(session, root)
                return 0  # nothing changed since the last green run
    if not code_changes.changed(session, root):
        return 0

    if late and os.path.exists(late):
        with open(late, encoding="utf-8") as f:
            if f.read().strip() == current:
                warn(f"stop_tests: `{command}` ran out of time on this code before, so the hook didn't run it again.")
                return 0
    code, output = run_tests(command, root)
    if code is None:
        too_slow(event, command, late, current)
        return 0
    if code == 0:
        if stamp:
            with open(stamp, "w", encoding="utf-8") as f:
                f.write(current)
        code_changes.passed(session, root)
        return 0

    again = " (still failing after a previous block)" if event.get("stop_hook_active") else ""
    block(f"stop_tests: `{command}` is red{again}. Fix it before finishing, or tell the user why it can't be fixed "
          f"now.\n\n{summary(output, failure_lines)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
