"""Shared by the hook scripts: the project profile (.claude/sdlc.json) and facts about the plugin and the repo.

The profile is the project's half of the process: its commands, folders, sealed and protected paths, how to start the
app for a smoke test, and its GitHub names. Every key is optional. /sdlc:setup writes it, `/sdlc:setup check` reviews
it, and the plugin's README lists the keys. It is read from the checkout Claude works in: a worktree has its own
committed copy. A checkout without one (an older branch, say) uses the default branch's.

The profile is also what says that a project uses the process at all: without one, there or on the default branch, the
hooks do nothing but point to /sdlc:setup (find(), set_up()).

A profile that exists but can't be used raises ProfileError. Guards fail closed on it (ask or deny, never allow
silently), so a typo can't quietly unseal a path.
"""
from __future__ import annotations

import fnmatch
import json
import os
import posixpath
import re
import subprocess
import sys

PROFILE = ".claude/sdlc.json"
PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GLOB_CHARS = "*?"
OLDEST_PYTHON = (3, 9)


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
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, encoding="utf-8",
                           errors="surrogateescape", timeout=timeout)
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


def _on_default_branch(root: str) -> str | None:
    """The profile's text on the default branch (as last fetched, else the local one), None if it has none."""
    default = default_branch(root)
    for ref in (f"refs/remotes/origin/{default}", f"refs/heads/{default}"):
        try:
            r = subprocess.run(["git", "show", f"{ref}:{PROFILE}"], cwd=root, capture_output=True, timeout=5)
        except subprocess.TimeoutExpired as exc:
            raise ProfileError(f"git didn't say in time whether the default branch has a {PROFILE}") from exc
        except OSError:
            return None
        if r.returncode == 0:
            return r.stdout.decode("utf-8")
    return None


def find(root: str) -> dict | None:
    """The profile for the checkout at root: its own, else the default branch's. None: the project isn't set up."""
    where = PROFILE
    try:
        try:
            with open(os.path.join(root, PROFILE), encoding="utf-8") as f:
                content = f.read()
        except (FileNotFoundError, NotADirectoryError):
            where = f"{PROFILE} on the default branch"
            content = _on_default_branch(root)
            if content is None:
                return None
        if sys.version_info < OLDEST_PYTHON:
            raise ProfileError("the sdlc hooks need Python 3.9 or newer, and python3 here is "
                               f"{sys.version_info[0]}.{sys.version_info[1]}")
        data = json.loads(content)
    except (OSError, ValueError) as exc:
        raise ProfileError(f"{where} can't be read: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileError(f"{where} is not a JSON object")
    return data


def load(root: str) -> dict:
    """find(), with {} for a project that isn't set up."""
    return find(root) or {}


def set_up(root: str) -> bool:
    """Does this project use the process? A profile that can't be read says yes: the guards must not go quiet over it."""
    try:
        return find(root) is not None
    except ProfileError:
        return True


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


def _parts(path: str) -> list[str]:
    return [p for p in path.replace(os.sep, "/").split("/") if p]


def sealed_below(folder: str, root: str, sealed: list[str], depth: int | None = None) -> str | None:
    """The sealed path that a search of the folder, `depth` levels deep, would run into. One that isn't there can't be."""
    folder = os.path.realpath(folder).rstrip(os.sep)
    for path in sealed:
        full = os.path.join(root, path)
        if os.path.lexists(full) and (full == folder or full.startswith(folder + os.sep)):
            if depth is None or len(_parts(full[len(folder):])) <= depth:
                return path
    return None


def sealed_by_glob(pattern: str, root: str, sealed: list[str], hidden: bool = False) -> str | None:
    """The sealed path that an absolute path glob names, itself or something in it. hidden: `*` matches .names too."""
    given = _parts(pattern)
    for path in sealed:
        full = _parts(os.path.join(root, path))
        if len(given) >= len(full) and os.path.lexists(os.path.join(root, path)) and all(
                fnmatch.fnmatchcase(name, glob_) and (hidden or not name.startswith(".") or glob_.startswith("."))
                for name, glob_ in zip(full, given)):
            return path
    return None


def braces(text: str) -> list[str]:
    """`{a,b}/c` as the shell reads it: a/c and b/c. At most some 200 of them: JSON in a word looks the same."""
    done, todo = [], [text]
    while todo and len(done) + len(todo) < 200:
        text = todo.pop()
        match = re.search(r"(?<!\$)\{([^{}]*,[^{}]*)\}", text)
        if match:
            todo += [text[:match.start()] + part + text[match.end():] for part in match.group(1).split(",")]
        else:
            done.append(text)
    return done + todo


def segment_named(text_: str, path: str) -> bool:
    """Does the text name the path, or its last part as a path segment? Catches `cd docs && cat .sealed/x`."""
    if path in text_:
        return True
    last = path.rsplit("/", 1)[-1]
    if last in re.split(r"[/=:\s'\"]+", text_):
        return True
    return "{" in text_ and any(path in t or last in t.split("/") for word in text_.split() if "{" in word for t in braces(word))


def config_dir() -> str:
    return os.path.realpath(os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude"))


def installed_copy(path: str) -> bool:
    """A file in an installed copy of a plugin or a cloned marketplace: replaced on the next update, so never edited."""
    base = os.path.join(config_dir(), "plugins")
    return any(path.startswith(os.path.join(base, sub) + os.sep) for sub in ("cache", "marketplaces"))


INSTALLED_COPY_TEXT = (".claude/plugins/cache", ".claude/plugins/marketplaces")


def plugin_script(path: str) -> bool:
    """A file in a plugin's bin/ folder: its commands run without a permission prompt, so a change needs the user's OK."""
    folder = os.path.dirname(path)
    return (os.path.basename(folder) == "bin"
            and os.path.isfile(os.path.join(os.path.dirname(folder), ".claude-plugin", "plugin.json")))
