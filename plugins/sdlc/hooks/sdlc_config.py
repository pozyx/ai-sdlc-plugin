"""Shared by the hook scripts: the project profile (.claude/sdlc.json) and facts about the plugin and the repo.

The profile is the project's half of the process: its commands, folders, sealed and protected paths, how to start the
app for a smoke test, and its GitHub names. Every key is optional. /sdlc:setup writes it, `/sdlc:setup check` reviews
it, and the plugin's README lists the keys. It is read from the checkout Claude works in: a worktree has its own
committed copy.

A profile that exists but can't be used raises ProfileError. Guards fail closed on it (ask or deny, never allow
silently), so a typo can't quietly unseal a path.
"""
from __future__ import annotations

import json
import os
import posixpath
import re
import subprocess

PROFILE = ".claude/sdlc.json"
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLOB_CHARS = "*?"


class ProfileError(Exception):
    """The profile exists but can't be used."""


def plugin_name() -> str:
    try:
        with open(os.path.join(PLUGIN_ROOT, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            name = json.load(f).get("name")
    except (OSError, ValueError, AttributeError):
        return "sdlc"
    return name if isinstance(name, str) and name else "sdlc"


def agent(name: str) -> str:
    """The name hooks see for one of this plugin's agents: `<plugin>:<agent>`."""
    return f"{plugin_name()}:{name}"


def git(root: str, *args: str, timeout: float = 5) -> str | None:
    try:
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def default_branch(root: str) -> str:
    """The repo's default branch: origin's HEAD, else a local main or master, else "main"."""
    remote = git(root, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD")  # origin/main
    if remote and "/" in remote:
        return remote.split("/", 1)[1]
    for name in ("main", "master"):
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
            return name
    return "main"


def load(root: str) -> dict:
    """The profile of the checkout at root, {} if there is none."""
    try:
        with open(os.path.join(root, PROFILE), encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ProfileError(f"{PROFILE} can't be read: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileError(f"{PROFILE} is not a JSON object")
    return data


def value(profile: dict, *keys: str):
    for key in keys:
        if not isinstance(profile, dict):
            return None
        profile = profile.get(key)
    return profile


def text(profile: dict, *keys: str) -> str | None:
    found = value(profile, *keys)
    if found is None:
        return None
    if not isinstance(found, str):
        raise ProfileError(f"{'.'.join(keys)} in {PROFILE} must be a string")
    return found or None


def strings(profile: dict, *keys: str) -> list[str]:
    found = value(profile, *keys)
    if found is None:
        return []
    if not isinstance(found, list) or not all(isinstance(v, str) and v.strip() for v in found):
        raise ProfileError(f"{'.'.join(keys)} in {PROFILE} must be a list of non-empty strings")
    return found


def repo_paths(profile: dict, *keys: str) -> list[str]:
    """A list of paths inside the repo, normalised (no ./, no trailing /). Outside the repo is an error."""
    result = []
    for raw in strings(profile, *keys):
        path = posixpath.normpath(raw.strip().replace("\\", "/"))
        if path in (".", "") or path.startswith(("/", "../")) or path == "..":
            raise ProfileError(f"{'.'.join(keys)} in {PROFILE}: {raw!r} is not a path inside the repo")
        result.append(path + ("/" if raw.rstrip().endswith("/") else ""))
    return result


def sealed_paths(profile: dict) -> list[str]:
    return [p.rstrip("/") for p in repo_paths(profile, "sealedPaths")]


def protected_paths(profile: dict) -> list[str]:
    return [p.rstrip("/") for p in repo_paths(profile, "protectedPaths")]


def review_free(profile: dict) -> list[str]:
    """Paths whose changes need no new review (default: docs/)."""
    return repo_paths(profile, "paths", "reviewFree") if value(profile, "paths", "reviewFree") is not None else ["docs/"]


def glob_regex(pattern: str) -> re.Pattern:
    """A path glob as in rules' `paths:`: `*` and `?` stay inside one folder, `**` crosses folders."""
    out, i = [], 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def matches(rel: str, patterns: list[str]) -> bool:
    """Does a repo-relative path fall under one of the patterns: a glob, or a file or folder path (and what's in it)?"""
    rel = rel.replace(os.sep, "/")
    for pattern in patterns:
        if any(c in pattern for c in GLOB_CHARS):
            if glob_regex(pattern).match(rel):
                return True
        else:
            folder = pattern.rstrip("/")
            if rel == folder or rel.startswith(folder + "/"):
                return True
    return False


def segment_named(text_: str, path: str) -> bool:
    """Does the text name the path, or its last part as a path segment? Catches `cd docs && cat .sealed/x`."""
    if path in text_:
        return True
    last = path.rsplit("/", 1)[-1]
    return last in re.split(r"[/=:\s'\"]+", text_)


def config_dir() -> str:
    return os.path.realpath(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"))


def installed_copy(path: str) -> bool:
    """A file in an installed copy of a plugin or a cloned marketplace: replaced on the next update, so never edited."""
    base = os.path.join(config_dir(), "plugins")
    return any(path.startswith(os.path.join(base, sub) + os.sep) for sub in ("cache", "marketplaces"))


INSTALLED_COPY_TEXT = (".claude/plugins/cache/", ".claude/plugins/marketplaces/")


def plugin_script(path: str) -> bool:
    """A file in a plugin's bin/ folder: its commands run without a permission prompt, so a change needs the user's OK."""
    folder = os.path.dirname(path)
    return (os.path.basename(folder) == "bin"
            and os.path.isfile(os.path.join(os.path.dirname(folder), ".claude-plugin", "plugin.json")))
