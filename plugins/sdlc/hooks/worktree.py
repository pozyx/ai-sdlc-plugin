"""Shared by the hook scripts: which checkout is this about?

CLAUDE_PROJECT_DIR is where the session started, which can be the main checkout while Claude works in a git
worktree. It's right for finding the hook scripts, but not for looking at the work: for that, use the checkout
that holds the event's cwd, or the file being edited. A checkout only counts if it belongs to the project's repo.
"""
from __future__ import annotations

import functools
import os
import subprocess


def _git(cwd: str, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", *args], cwd=cwd, capture_output=True, encoding="utf-8",
                           errors="surrogateescape", timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _checkout(path: str, project: str) -> str | None:
    """Root of the checkout holding path (which may not exist yet), if it's the project's repo or a worktree of it."""
    folder = os.path.realpath(path)
    while not os.path.isdir(folder):
        folder = os.path.dirname(folder)
    root = _git(folder, "--show-toplevel")
    common = ("--path-format=absolute", "--git-common-dir")
    if root and _git(folder, *common) == _git(project, *common):
        return os.path.realpath(root)
    return None


@functools.lru_cache(maxsize=None)
def checkout_of(folder: str, project: str) -> str:
    """As _checkout, remembered for one hook run; the project itself for a folder outside its checkouts."""
    return _checkout(folder, project) or project


def project_dir(event: dict) -> str:
    """Where the session started."""
    return os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")


def work_root(event: dict) -> str:
    """The checkout Claude is working in; the project dir if cwd is outside the repo."""
    project = project_dir(event)
    return _checkout(event.get("cwd") or project, project) or project


def locate(event: dict, path: str) -> tuple[str, str]:
    """(checkout root, absolute path) of a file named in a tool call; a relative path counts from the event's cwd,
    as for the tool itself. The root is the work root when the file is outside the project's checkouts."""
    base = os.path.realpath(event.get("cwd") or project_dir(event))
    # realpath resolves "..", "." and symlinks.
    target = os.path.realpath(os.path.join(base, path))
    return _checkout(target, project_dir(event)) or work_root(event), target
