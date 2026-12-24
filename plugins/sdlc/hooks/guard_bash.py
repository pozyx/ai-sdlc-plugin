#!/usr/bin/env python3
"""PreToolUse hook: guard Bash commands.

Covers what prefix-based permission rules (`Bash(rm -rf *)`) miss: other spellings (`rm -fr`, `rm -r -f`), dangerous
commands inside a chain (`cd x && git reset --hard`), and shell access to paths that the file-tool guard
(protect_paths.py) can't see:
  - sealed paths (profile `sealedPaths`): a command that names one is denied, reading or leaving it out included;
  - an installed copy of a plugin or a cloned marketplace: writes are denied (the next update replaces them);
  - workflow files, the project profile, the plugin's bin/ scripts and the profile's `protectedPaths`: writes ask.

This is a guardrail against accidents, not a sandbox: string checks can be bypassed on purpose (variables, eval,
base64). It answers with JSON on stdout, like protect_paths. A profile it can't read makes every command ask.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402

DENY, ASK = "deny", "ask"


SEPARATORS = {";", ";;", "&", "&&", "|", "||", "|&", "(", ")"}
QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"])(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.S | re.M)


def strip_quoted_heredocs(command: str) -> str:
    """Drop the bodies of <<'EOF' / <<"EOF" heredocs: bash passes them on as plain text."""
    return QUOTED_HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0], command)


def substitutions(text: str) -> list[str]:
    """Commands inside $(...) and `...` that bash would run. Single-quoted text is skipped."""
    unquoted = re.sub(r"'[^']*'", "''", text)
    return re.findall(r"\$\(([^()]*)\)", unquoted) + re.findall(r"`([^`]*)`", unquoted)


def segments(command: str) -> list[list[str]]:
    """Split a command line into simple commands, respecting quotes, each as a token list."""
    result = []
    for line in command.split("\n"):
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        try:
            tokens = list(lexer)
        except ValueError:  # unbalanced quotes: fall back to a whitespace split
            tokens = line.split()
        current = []
        for t in tokens:
            if t in SEPARATORS:
                if current:
                    result.append(current)
                current = []
            else:
                current.append(t)
        if current:
            result.append(current)
    for inner in substitutions(command):
        result.extend(segments(inner))
    return result


def flags(tokens: list[str]) -> tuple[set[str], set[str]]:
    """Return (short flag letters, long flag names) from a token list."""
    short, long_ = set(), set()
    for t in tokens:
        if t.startswith("--"):
            long_.add(t[2:].split("=")[0])
        elif t.startswith("-") and len(t) > 1:
            short.update(t[1:])
    return short, long_


def check_segment(tokens: list[str]):
    cmd, args = tokens[0], tokens[1:]
    short, long_ = flags(args)
    sub = args[0] if args else ""

    if cmd == "rm":
        recursive = bool({"r", "R"} & short) or "recursive" in long_
        force = "f" in short or "force" in long_
        if recursive and force:
            return DENY, "Recursive force delete. If it's really needed, the user runs it themselves."
    if cmd == "git" and sub == "push":
        if "force" in long_ or "f" in short or any(a.startswith("+") for a in args[1:]):
            return DENY, "Force push rewrites shared history. Push a new commit instead."
    if cmd == "git" and sub == "reset" and "hard" in long_:
        return DENY, "git reset --hard throws away uncommitted work."
    if cmd == "git" and sub == "clean" and "f" in short:
        return ASK, "git clean -f deletes untracked files (uncommitted notes, new files)."
    if cmd == "git" and sub in ("checkout", "restore") and "." in args[1:]:
        return ASK, "This discards all unstaged changes in the working tree."
    return None


# Always asked about: workflow files (run with repo secrets), the profile (it sets these guards), the plugin's scripts
# (they run without a permission prompt).
ALWAYS_PROTECTED = [".github/workflows", cfg.PROFILE, "bin/sdlc-"]
# `>`, `>>`, `2>`, `&>`, `>|` and the word after it; `>&2` (to another stream) isn't a file.
REDIRECT = re.compile(r"(?:\d|&)?>>?\|?\s*(?!&)(['\"]?)([^\s;&|<>()'\"]+)\1")
HARMLESS_TARGETS = {"/dev/null", "/dev/stdout", "/dev/stderr"}
# Commands that change the files they name (cp and install only change the last one, unless -t says otherwise).
WRITERS = {"tee", "mv", "rm", "truncate", "chmod", "ln", "touch", "mkdir", "rmdir"}
# Commands that run the command after them: `sudo rm x` is `rm x`. Value = options that take an argument.
WRAPPERS = {"sudo": {"u", "g"}, "env": {"u"}, "nohup": set(), "time": set(), "command": set(), "nice": {"n"},
            "xargs": {"I", "n", "d", "L", "P", "s", "a", "E"}, "timeout": {"s", "k"}, "exec": set()}
SHELLS = {"bash", "sh", "zsh", "dash"}


def unwrap(tokens: list[str]) -> list[str]:
    """Drop `VAR=x` prefixes and wrappers (sudo, env, xargs, ...), so the real command comes first.

    After xargs, the real command also gets the files it reads from its input: they are unknown here,
    so they are added as `$XARGS`, which the checks treat like any variable."""
    i, extra = 0, []
    while i < len(tokens):
        t = tokens[i]
        if re.match(r"^[A-Za-z_]\w*=", t):
            i += 1
        elif t in WRAPPERS:
            takes = WRAPPERS[t]
            i += 1
            while i < len(tokens) and (tokens[i].startswith("-") or re.match(r"^[A-Za-z_]\w*=", tokens[i])):
                i += 2 if tokens[i].lstrip("-")[:1] in takes and len(tokens[i]) == 2 else 1
            if t == "timeout" and i < len(tokens):
                i += 1  # the duration
            if t == "xargs":
                extra = ["$XARGS"]
        else:
            break
    return tokens[i:] + extra if i < len(tokens) else []


def expand(command: str) -> list[list[str]]:
    """segments(), with wrappers dropped and the script of `bash -c '...'` checked as commands too."""
    result = []
    for tokens in segments(command):
        tokens = unwrap(tokens)
        if not tokens:
            continue
        result.append(tokens)
        if tokens[0] in SHELLS and "-c" in tokens[1:-1]:
            result.extend(expand(tokens[tokens.index("-c") + 1]))
    return result


def git_args(args: list[str]) -> list[str]:
    """git's arguments without its global options (`git -C dir checkout ...` is a checkout)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c", "--git-dir", "--work-tree") else 1
    return args[i:]


def writes_to(command: str, names: list[str]) -> bool:
    """True when the command may write to a path containing one of the names; reading them is fine."""
    def named(text: str) -> bool:
        return any(n in text for n in names)

    parsed = expand(command)
    # Folders the command cd's into: a relative target is checked as if joined to each of them.
    dirs = [t[1].rstrip("/") + "/" for t in parsed if t[0] == "cd" and len(t) > 1]
    inside = any(named(d) for d in dirs)
    named_somewhere = named(command) or inside

    def hits(target: str) -> bool:
        if "$" in target or "`" in target:  # a variable: can't tell where it points, so ask if a name is in the line
            return named_somewhere
        return inside or named(target) or (not target.startswith("/") and any(named(d + target) for d in dirs))

    for _, target in REDIRECT.findall(command):
        if target not in HARMLESS_TARGETS and hits(target):
            return True
    for tokens in parsed:
        cmd, args = tokens[0], tokens[1:]
        if cmd == "git":
            args = git_args(args)
            cmd, args = (f"git {args[0]}", args[1:]) if args else ("git", [])
        if cmd in WRITERS or (cmd == "sed" and any(a.startswith("-i") or a.startswith("--in-place") for a in args)):
            named_args = args
        elif cmd in ("cp", "install", "rsync") and args:
            target_dir = any(a.startswith("-t") or a.startswith("--target-directory") for a in args)
            named_args = args if target_dir else args[-1:]
        elif cmd == "find" and set(args) & {"-delete", "-exec", "-execdir", "-ok", "-okdir"}:
            named_args = args
        elif cmd in ("git checkout", "git restore", "git rm", "git mv"):
            named_args = args
        else:
            continue
        if any(hits(a) for a in named_args):
            return True
    return False


def installed_copy_names() -> list[str]:
    names = list(cfg.INSTALLED_COPY_TEXT)
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        names += [os.path.join(cfg.config_dir(), "plugins", sub) + "/" for sub in ("cache", "marketplaces")]
    return names


def own_bin_names() -> list[str]:
    """The plugin's bin/ folder by its path in the repo, when the plugin runs from a checkout of its source
    (`plugins/sdlc/bin`, the same in every worktree): catches writes aimed at the folder (`cp -t`, `find -exec`)."""
    root = cfg.git(cfg.PLUGIN_ROOT, "rev-parse", "--show-toplevel")
    if not root:
        return []
    rel = os.path.relpath(os.path.join(cfg.PLUGIN_ROOT, "bin"), root).replace(os.sep, "/")
    return [] if rel.startswith("..") else [rel]


def check(command: str, sealed: list[str] | None = None, protected: list[str] | None = None):
    command = strip_quoted_heredocs(command)
    # Sealed paths come first: a command that also writes elsewhere must still be denied, not just asked about.
    # Checked on the whole string (redirections) and on the parsed words: bash joins quoted pieces ('.sea''led').
    words = [t for tokens in expand(command) for t in tokens]
    for path in sealed or []:
        if cfg.segment_named(command, path) or any(cfg.segment_named(t, path) for t in words):
            return DENY, (f"{path} is sealed (sealedPaths in {cfg.PROFILE}): no shell access to it, not even to leave "
                          "it out. To search around it, name the folders to search instead.")
    if writes_to(command, installed_copy_names()):
        return DENY, ("This writes into an installed copy of a plugin, which its next update replaces. Change the "
                      "plugin's source instead.")
    if writes_to(command, ALWAYS_PROTECTED + own_bin_names() + (protected or [])):
        return ASK, ("Shell write to a protected path: workflow files run with repo secrets on GitHub, the project "
                     f"profile ({cfg.PROFILE}) sets these guards, the plugin's bin/ scripts run without a permission "
                     "prompt, and the profile's protectedPaths are the project's own.")
    for tokens in expand(command):
        hit = check_segment(tokens)
        if hit:
            return hit
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        profile = cfg.load(worktree.work_root(event))
        hit = check(event.get("tool_input", {}).get("command", ""), cfg.sealed_paths(profile),
                    cfg.protected_paths(profile))
    except cfg.ProfileError as exc:
        hit = ASK, f"{exc}. Sealed and protected paths can't be checked until it is fixed."
    except Exception as exc:  # fail closed: a guard that can't check denies
        hit = DENY, f"the hook could not check this command ({type(exc).__name__})"
    if hit:
        decision, reason = hit
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": f"guard_bash: {reason}",
            }
        }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
