#!/usr/bin/env python3
"""Which session changed code? stop_tests.py holds only a session that did, not one beside it in the same folder.

- PostToolUse on the edit tools: an edited file that counts as code (the profile's `paths.code` and `paths.tests`)
  marks the session. A subagent's edits carry its session's id, so they count for the session.
- PreToolUse on Bash, and PostToolUse or, when the command fails, PostToolUseFailure: the size and time of those files,
  before and after the command. A difference marks the session. What is left at the end of the turn (a command that was
  denied, or still runs in the background) is compared then and dropped, so that it can't pick up someone else's later
  changes.
- The mark goes when the tests have passed. Without a session id, or when the state can't be read, the session counts
  as the one that changed code: a needless test run is better than a red turn that ends.

Known holes: not noticed are code changed through an MCP tool, and code a background command writes after the turn that
started it has ended. /clear starts a new session without the mark.
State: small files in the plugin's data folder, one per mark or command, so that parallel hooks don't overwrite each
other. Best effort: never blocks a tool call.
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
from plugin_rules import state_dir  # noqa: E402
from worktree import locate, work_root  # noqa: E402


def watched(profile: dict) -> tuple[list[str], bool]:
    """(patterns, True if they are the files to watch / False if they are the ones to leave out)."""
    paths = cfg.repo_paths(profile, "paths", "code") + cfg.repo_paths(profile, "paths", "tests")
    return (paths, True) if paths else (cfg.review_free(profile), False)


def watched_files(root: str, patterns: list[str], include: bool) -> list[str]:
    """The files that count as code: tracked, or new and not ignored."""
    files = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],  # -z: names with accents unquoted
        cwd=root, capture_output=True, encoding="utf-8", errors="surrogateescape", check=True,
    ).stdout.split("\0")
    return sorted(f for f in files if f and cfg.matches(f, patterns) == include)


def _file(session: str, kind: str, key: str) -> str:
    session, key = (re.sub(r"[^\w-]", "_", part) for part in (session, key))
    return os.path.join(state_dir(), f"code-{session}.{kind}-{key}.json")


def _mark(session: str, root: str) -> str:
    return _file(session, "changed", hashlib.sha256(root.encode()).hexdigest()[:16])


def _write(path: str, data: dict) -> None:
    os.makedirs(state_dir(), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def _remove(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _before(session: str, root: str) -> list[tuple[str, str]]:
    """(state file, fingerprint before it) of the session's commands whose changes haven't been looked at."""
    found = []
    for path in glob.glob(glob.escape(_file(session, "before", "")[:-len(".json")]) + "*.json"):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:  # its own PostToolUse was faster
            continue
        if data["root"] == root:
            found.append((path, data["files"]))
    return found


def has_tests(root: str) -> bool:
    profile = cfg.load(root)
    return bool(cfg.text(profile, "stopTests", "command") or cfg.text(profile, "commands", "test"))


def fingerprint(root: str) -> str:
    """Size and time of every file that counts as code: cheap enough to take around each command."""
    h = hashlib.sha256()
    for rel in watched_files(root, *watched(cfg.load(root))):
        try:
            stat = os.stat(os.path.join(root, rel))
        except OSError:  # deleted but still in the index
            continue
        h.update(f"{rel}\0{stat.st_size}\0{stat.st_mtime_ns}\0".encode("utf-8", "surrogateescape"))
    return h.hexdigest()


def changed(session: str, root: str) -> bool:
    """At the end of a turn: did this session change code here that hasn't passed the tests yet?"""
    if not session:
        return True
    try:
        before = _before(session, root)
        if before:
            now = fingerprint(root)
            if any(files != now for _, files in before):
                _write(_mark(session, root), {"root": root})
            for path, _ in before:
                _remove(path)
        return os.path.exists(_mark(session, root))
    except Exception:
        return True


def passed(session: str, root: str) -> None:
    """The tests are green with the code as it is: nothing left to hold the session for."""
    if session:
        _remove(_mark(session, root))
        try:
            for path, _ in _before(session, root):
                _remove(path)
        except (OSError, ValueError, KeyError):
            pass


def notice(event: dict) -> None:
    session = event.get("session_id") or ""
    tool, args = event.get("tool_name", ""), event.get("tool_input") or {}
    if not session:
        return
    if tool != "Bash":
        path = args.get("file_path") or args.get("notebook_path")
        root, target = locate(event, path)
        patterns, include = watched(cfg.load(root))
        rel = os.path.relpath(target, root).replace(os.sep, "/")
        if not rel.startswith("../") and cfg.matches(rel, patterns) == include:
            _write(_mark(session, root), {"root": root})
        return
    root = work_root(event)
    if os.path.exists(_mark(session, root)) or not has_tests(root):
        return  # already marked, or no tests to hold it for
    before = _file(session, "before", event.get("tool_use_id") or "none")
    if event.get("hook_event_name") == "PreToolUse":
        _write(before, {"root": root, "files": fingerprint(root)})
        return
    try:
        with open(before, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):  # no "before", e.g. a turn ended while a subagent's command ran: can't tell
        _write(_mark(session, root), {"root": root})
        return
    if data["files"] != fingerprint(data["root"]):
        _write(_mark(session, data["root"]), {"root": data["root"]})
    elif args.get("run_in_background"):
        return
    _remove(before)


def main() -> int:
    try:
        notice(json.load(sys.stdin))
    except Exception:  # best effort: never block a tool call
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
