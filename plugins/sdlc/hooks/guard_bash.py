#!/usr/bin/env python3
"""PreToolUse hook: guard Bash commands.

Covers what prefix-based permission rules (`Bash(rm -rf *)`) miss: other spellings (`rm -fr`, `/bin/rm -r -f`,
`git -C dir push --force`), dangerous commands inside a chain, a loop or an `if` (`cd x && git reset --hard`), and shell
access to paths that the file-tool guard (protect_paths.py) can't see:
  - sealed paths (profile `sealedPaths`): a command that names one is denied, reading or leaving it out included, and so
    is a search from above that would run into one (`grep -r x .`, `find docs`, `cat docs/*`);
  - an installed copy of a plugin or a cloned marketplace: writes are denied (the next update replaces them);
  - workflow files, the project profile, the plugin's bin/ scripts and the profile's `protectedPaths`: writes ask.

In a project that isn't set up (no profile) it does nothing.

This is a guardrail against accidents, not a sandbox: string checks can be bypassed on purpose (eval, base64, a script).
Known holes for sealed paths:
  - a program that reads a whole folder by itself (`tar`, `cp -r`, a test run);
  - git commands that print old content (`git log -p`, `git show`, `git diff`);
  - an absolute wildcard as the search folder (`grep -r x /*`, `/ho*`): it is judged from the session's folder;
  - a search folder with `[[:lower:]]*`, or a quoted one with real brackets (`'app/[id]'`): not seen as reaching what is in it;
  - a depth limit together with a wildcard folder (`find d* -maxdepth 1`): the depth counts from the folder before it.
Known holes for protected paths: what the `w` in a script file (`sed -f`) writes; a `cd` to a variable that is set twice.
Known hole for lost work: `git checkout <file>` without `--` looks like a branch name.
Needless question: `find` with an -exec that only tests, before a -prune (`-path x -exec test -d {} \\; -prune`).
It answers with JSON on stdout, like protect_paths. A profile it can't read makes every command ask.
"""
from __future__ import annotations

import fnmatch
import itertools
import json
import os
import posixpath
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402

DENY, ASK = "deny", "ask"


# Segments that parse() adds where parentheses open and close: a `cd` in between ends with them.
OPEN, CLOSE = ["cd", "\0("], ["cd", "\0)"]
SEPARATORS = {";", ";;", "&", "&&", "|", "||", "|&", "(", ")"}
QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"])(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.S | re.M)
# Stand for the command in a segment that only holds a redirection's file, written or read.
REDIRECTED, READ_FROM = "<redirect>", "<input>"
# An unquoted * ? [ is marked while parsing: only those expand to file names.
MARKS = {"*": "\ue000", "?": "\ue001", "[": "\ue002"}
UNMARK = str.maketrans({mark: char for char, mark in MARKS.items()})


def strip_quoted_heredocs(command: str) -> str:
    """Drop the bodies of <<'EOF' / <<"EOF" heredocs: bash passes them on as plain text."""
    return QUOTED_HEREDOC.sub(lambda m: m.group(0).split("\n", 1)[0], command)


def substitutions(text: str) -> list[str]:
    """Commands inside $(...) and `...` that bash would run. Single-quoted text is skipped."""
    unquoted = re.sub(r"'[^']*'", "''", text)
    return re.findall(r"\$\(([^()]*)\)", unquoted) + re.findall(r"`([^`]*)`", unquoted)


def parse(text: str) -> list[list[str]]:
    """Split a script into simple commands, each a list of words, as bash does: quotes, escapes, comments, line
    continuations. A redirection's file becomes a segment of its own. ValueError on an unclosed quote."""
    result, current, word, redirect, i = [], [], None, "", 0
    pattern = False  # where a pattern of a `case` stands: its `)` closes no parentheses
    opened = False  # `case $(...)`: its `in` comes after the parentheses

    def end_word() -> None:
        nonlocal word, redirect
        if word is not None:
            if redirect:
                result.append([redirect, word])
            else:
                current.append(word)
            word, redirect = None, ""

    def end_command() -> None:
        nonlocal current, redirect, pattern, opened
        end_word()
        redirect = ""
        if "case" in current and "in" in current[current.index("case"):]:
            pattern, opened = True, False
        elif "case" in current:
            opened = True
        elif opened and current[:1] == ["in"]:
            pattern, opened = True, False
        elif current[:1] == ["esac"]:
            pattern = False
        if current:
            result.append(current)
        current = []

    while i < len(text):
        c = text[i]
        if c == "\\":
            if text[i + 1:i + 2] != "\n":  # backslash-newline continues the line
                word = (word or "") + text[i + 1:i + 2]
            i += 2
        elif c == "'":
            end = text.index("'", i + 1)
            word = (word or "") + text[i + 1:end]
            i = end + 1
        elif c == '"':
            word, i = word or "", i + 1
            while text[i:i + 1] != '"':
                if i >= len(text):
                    raise ValueError("unclosed quote")
                if text[i] == "\\" and text[i + 1:i + 2] in ('"', "\\", "$", "`", "\n"):
                    i += 1
                    word += "" if text[i] == "\n" else text[i]
                else:
                    word += text[i]
                i += 1
            i += 1
        elif c == "#" and word is None:
            while i < len(text) and text[i] != "\n":
                i += 1
        elif c in "<>" or (c == "&" and text[i + 1:i + 2] == ">"):
            if word is not None and word.isdigit():  # 2> file
                word = None
            end_word()
            start = i
            while text[i:i + 1] and text[i] in "<>&|":
                i += 1
            redirect = REDIRECTED if ">" in text[start:i] else READ_FROM
        elif c in ";&|()\n":
            end_command()
            if c in "()" and not pattern:
                result.append(list(OPEN if c == "(" else CLOSE))
            elif c == ")":
                pattern = False
            if c == ";" and text[i + 1:i + 2] in (";", "&"):  # the next pattern of a `case`
                pattern, i = True, i + 1
            i += 1
        elif c.isspace():
            end_word()
            i += 1
        else:
            word = (word or "") + MARKS.get(c, c)
            i += 1
    end_command()
    return result


def segments(command: str, marked: bool = False) -> list[list[str]]:
    """The simple commands in a script, those in $(...) and `...` included. marked: keep the marks of unquoted globs."""
    try:
        result = parse(command)
    except ValueError:  # an unclosed quote: line by line, and by whitespace where that fails too
        result = []
        for line in command.split("\n"):
            try:
                result.extend(parse(line))
            except ValueError:
                result.extend(filter(None, (part.split() for part in re.split(r"[;&|()]+", line))))
    if not marked:
        result = [[t.translate(UNMARK) for t in tokens] for tokens in result]
    for inner in substitutions(command):
        result += [list(OPEN), *segments(inner, marked), list(CLOSE)]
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


def program(tokens: list[str]) -> str:
    """The command's name without its folder: /bin/rm is rm."""
    return tokens[0].rsplit("/", 1)[-1]


def check_segment(tokens: list[str]):
    cmd, args = program(tokens), tokens[1:]
    if cmd == "git":
        args = git_args(args)
    short, long_ = flags(args)
    sub = args[0] if args else ""

    if cmd == "rm":
        recursive = bool({"r", "R"} & short) or "recursive" in long_
        force = "f" in short or "force" in long_
        if recursive and force:
            return DENY, "Recursive force delete. If it's really needed, the user runs it themselves."
    if cmd == "git" and sub == "push":
        if {"force", "mirror"} & long_ or "f" in short or any(a.startswith("+") for a in args[1:]):
            return DENY, "Force push (or --mirror) rewrites shared history. Push a new commit instead."
    if cmd == "git" and sub == "reset" and "hard" in long_:
        return DENY, "git reset --hard throws away uncommitted work."
    if cmd == "git" and sub == "clean" and ("f" in short or "force" in long_):
        return ASK, "git clean -f deletes untracked files (uncommitted notes, new files)."
    if cmd == "git" and sub in ("checkout", "restore") and "." in args[1:]:
        return ASK, "This discards all unstaged changes in the working tree."
    if cmd == "git" and sub == "checkout" and "--" in args and args[args.index("--") + 1:]:
        return ASK, "git checkout -- <file> throws away the uncommitted changes in it."
    if cmd == "git" and (sub in ("checkout", "switch") and ("f" in short or "force" in long_) or "discard-changes" in long_):
        return ASK, f"git {sub} with force throws away all uncommitted changes."
    if cmd == "git" and sub == "restore" and ({"W", "worktree"} & (short | long_) or not {"S", "staged"} & (short | long_)):
        return ASK, "git restore throws away the uncommitted changes in the files it names."  # --staged alone only unstages
    if cmd == "git" and sub == "stash" and args[1:2] in (["clear"], ["drop"]):
        return ASK, f"git stash {args[1]} deletes stashed work."
    if cmd == "git" and sub == "branch" and ("D" in short or (
            ("d" in short or "delete" in long_) and ("f" in short or "force" in long_))):
        return ASK, "git branch -D deletes a branch also when its commits are nowhere else."
    if cmd == "git" and sub == "push" and ("d" in short or "delete" in long_ or any(re.match(r":.", a) for a in args[1:])):
        return ASK, "This deletes a branch or tag on the remote."
    return None


# Always asked about: workflow files (run with repo secrets), the profile (it sets these guards), the plugin's scripts
# (they run without a permission prompt).
ALWAYS_PROTECTED = [".github/workflows", cfg.PROFILE, "bin/sdlc-"]
# `>`, `>>`, `2>`, `&>`, `>|` and the word after it; `>&2` (to another stream) isn't a file.
REDIRECT = re.compile(r"(?:\d|&)?>>?\|?\s*(?!&)(['\"]?)([^\s;&|<>()'\"]+)\1")
HARMLESS_TARGETS = {"/dev/null", "/dev/stdout", "/dev/stderr"}
# Commands that change the files they name (cp and install only change the last one, unless -t says otherwise).
WRITERS = {"tee", "mv", "rm", "truncate", "chmod", "ln", "touch", "mkdir", "rmdir"}
# Commands that only read what they copy: of their arguments the target is all that counts.
COPIERS = {"cp", "install", "rsync"}
# Commands that run the command after them: `sudo rm x` is `rm x`. Value = options that take an argument.
WRAPPERS = {"sudo": {"u", "g"}, "doas": {"u"}, "env": {"u"}, "nohup": set(), "time": set(), "command": set(),
            "builtin": set(), "nice": {"n"}, "stdbuf": {"i", "o", "e"}, "setsid": set(),
            "xargs": {"I", "n", "d", "L", "P", "s", "a", "E"}, "timeout": {"s", "k"}, "exec": set()}
# Words of the shell itself that a command can follow: `then rm x` is `rm x`.
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}"}
SHELLS = {"bash", "sh", "zsh", "dash"}
ASSIGNMENT = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.S)
FIND_RUNS = {"-exec", "-execdir", "-ok", "-okdir"}


def unwrap(tokens: list[str]) -> list[str]:
    """Drop shell keywords, `VAR=x` prefixes and wrappers (sudo, env, xargs, ...), so the real command comes first.

    After xargs, the real command also gets the files it reads from its input: they are unknown here,
    so they are added as `$XARGS`, which the checks treat like any variable."""
    i, extra = 0, []
    while i < len(tokens):
        t = tokens[i].rsplit("/", 1)[-1]
        if tokens[i] in KEYWORDS or ASSIGNMENT.match(tokens[i]):
            i += 1
        elif t in WRAPPERS:
            takes = WRAPPERS[t]
            i += 1
            while i < len(tokens) and (tokens[i].startswith("-") or ASSIGNMENT.match(tokens[i])):
                i += 2 if tokens[i].lstrip("-")[:1] in takes and len(tokens[i]) == 2 else 1
            if t == "timeout" and i < len(tokens):
                i += 1  # the duration
            if t == "xargs":
                extra = ["$XARGS"]
        else:
            break
    return tokens[i:] + extra if i < len(tokens) else []


def find_starts(args: list[str]) -> list[str]:
    """The folders a find command starts from."""
    while args and args[0] in ("-H", "-L", "-P"):
        args = args[1:]
    starts = []
    for a in args:
        if a.startswith(("-", "(", "!")):
            break
        starts.append(a)
    return starts or ["."]


def left_out(args: list[str], at: int) -> bool:
    """Does find skip what the filter at this place picks? `! -path x`, `-path x -type d -prune`, also for a group in \\( \\)."""
    negated, level = args[:at][-1:] in (["-not"], ["!"]), 0
    for i in range(at - 1, -1, -1):  # the groups it is in
        level += {")": 1, "(": -1}.get(args[i], 0)
        if level < 0:
            negated, level = negated != (args[:i][-1:] in (["-not"], ["!"])), 0
    level, skipping = 0, False
    for a in args[at + 2:]:  # -prune in the same chain; after an -o, only what follows the group still belongs to it
        level += {"(": 1, ")": -1}.get(a, 0)
        if level < 0:
            level, skipping = 0, False
        elif level == 0 and a in ("-o", "-or", ","):
            skipping = True
        elif not skipping and a in FIND_RUNS | {"-delete"}:  # acted on first; a -prune after it only stops the descent
            break
        elif level == 0 and a == "-prune" and not skipping:
            return True
    return negated


def find_places(args: list[str]) -> list[str]:
    """What a find command acts on: the folders it starts from, and the paths its filters pick (`-path '*/x/*'` is x), but not
    those they leave out (left_out)."""
    places = find_starts(args)
    for i, a in enumerate(args[:-1]):
        if a in ("-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex") and not left_out(args, i):
            value = args[i + 1].replace("\\", "").translate(UNMARK)
            places.append(re.sub(r"^(\.?\*)+/?|/?(\.?\*)+$", "", value) or ".")
    return places


def expand(command: str, marked: bool = False) -> list[list[str]]:
    """segments(), with wrappers dropped, and what `bash -c '...'` and `find -exec ...` run checked as commands too."""
    result = []
    for tokens in segments(command, marked):
        result.extend(_inner(unwrap(tokens), marked))
    return result


def _inner(tokens: list[str], marked: bool) -> list[list[str]]:
    if not tokens:
        return []
    result = [tokens]
    if program(tokens) in SHELLS:
        for i, t in enumerate(tokens[1:-1], 1):
            if re.match(r"^-[a-z]*c$", t):  # -c, -lc
                result.extend(expand(tokens[i + 1].translate(UNMARK), marked))
                break
    elif program(tokens) == "find":
        for i, t in enumerate(tokens):
            if t in FIND_RUNS:
                run = []
                for a in tokens[i + 1:]:
                    if a in (";", "+"):
                        break
                    places = find_places(tokens[1:]) if "{}" in a else []
                    if " " in a:  # a script for `sh -c`
                        run.append(a.replace("{}", " ".join(places)))
                    else:
                        run += [a.replace("{}", p) for p in places] or [a]
                result.extend(_inner(unwrap(run), marked))
    return result


def git_args(args: list[str]) -> list[str]:
    """git's arguments without its global options (`git -C dir checkout ...` is a checkout)."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
    return args[i:]


def variables(command: str, every: dict[str, list[str]] | None = None) -> dict[str, str]:
    """The shell variables whose value the command itself makes plain (`S=/tmp/x; ...`), and $HOME and $TMPDIR. every gets
    all values that the command gives each one, for those set twice."""
    found: dict[str, str | None] = {k: os.environ[k] for k in ("HOME", "TMPDIR") if os.environ.get(k)}
    own = set()
    for tokens in segments(command):
        for t in tokens[1:] if tokens[0] in ("export", "local", "readonly", "declare") else tokens:
            match = ASSIGNMENT.match(t)
            if not match:
                if tokens[0] not in ("export", "local", "readonly", "declare"):
                    break
                continue
            name, text = match.group(1), resolve(match.group(2), {k: v for k, v in found.items() if v is not None})
            # Set twice, or from something unknown: no telling which value counts where.
            found[name] = None if name in own or "$" in text or "`" in text else text
            own.add(name)
            if every is not None:
                every.setdefault(name, []).append(text)
    return {k: v for k, v in found.items() if v is not None}


def resolve(text: str, known: dict[str, str]) -> str:
    return re.sub(r"\$(?:\{(\w+)\}|(\w+))", lambda m: known.get(m.group(1) or m.group(2), m.group(0)), text)


def readings(text: str, every: dict[str, list[str]]) -> list[str]:
    """The text with each value of its variables, where that makes the whole of it plain. At most 50."""
    used = [name for name in dict.fromkeys(a or b for a, b in re.findall(r"\$(?:\{(\w+)\}|(\w+))", text)) if name in every]
    options = itertools.islice(itertools.product(*(dict.fromkeys(every[name]) for name in used)), 50)
    return [t for t in (resolve(text, dict(zip(used, values))) for values in options) if "$" not in t and "`" not in t]


def names(text: str, name: str) -> bool:
    """Does the text hold this path, as whole path segments? A name ending in - or / may go on."""
    after = "" if name.endswith(("-", "/")) else r"(?![\w-]|\.\w)"
    return re.search(r"(?<![\w.-])" + re.escape(name) + after, text) is not None


def folders(parsed: list[list[str]], cwd: str | None, known: dict[str, str], every: bool = False) -> list[str]:
    """Where a relative path in the command may count from: the session's folder and each folder it cd's into; those in
    parentheses that are closed again only with every."""
    here = (cwd or "").rstrip("/")
    found, outside = [here] if here else [], []
    for tokens in parsed:
        if tokens == OPEN:
            outside.append((here, list(found)))
        elif tokens == CLOSE:
            if outside:  # `a)` of a case has no opening one
                here, before = outside.pop()
                found = found if every else before
        elif tokens[0] == "cd" and len(tokens) > 1:
            to = resolve(tokens[1], known)
            here = to if to.startswith(("/", "~")) or not here else f"{here}/{to}"
            found.append(here)
    return found


HERE = re.compile(r"\$PWD\b|\$\{PWD\}|\$\(\s*pwd\s*\)|`\s*pwd\s*`")
TOP = re.compile(r"\$CLAUDE_PROJECT_DIR\b|\$\{CLAUDE_PROJECT_DIR\}|\$\(\s*git rev-parse --show-toplevel\s*\)")
SUBSTITUTION = re.compile(r"\$\([^()]*\)|`[^`]*`")


def places_in(text: str) -> list[str]:
    """The paths in a word: its {a,b} written out. A word with many of them (JSON) stays as it is, with a $ in front: a place
    that can't be told."""
    return cfg.braces(text) if text.count("{") <= 3 else ["$" + text]


def here_filled(command: str, cwd: str | None) -> str:
    """The command with $PWD and $(pwd) filled in: the session's folder up to the first `cd`; after it "." (the folder it is in
    then), but kept in an assignment, since it may be used after another `cd`."""
    moves = re.search(r"(?:^|[\s;&|(])(?:cd|pushd)\s", command)
    first = moves.start() if moves else len(command)

    def fill(match: re.Match) -> str:
        if match.start() <= first:
            return cwd.replace(os.sep, "/") if cwd and not re.search(r"\s", cwd) else "."
        return match.group(0) if re.search(r"\w=[\"']?$", command[:match.start()]) else "."

    return HERE.sub(fill, command)


# $(mktemp ...) with flags only, with a name after -t, or with a full path: something new in the temp folder, or at that path.
MKTEMP = re.compile(r"(?:\$\(|`)\s*mktemp(?:\s+(?:-[dqu]+|--directory|--quiet|--tmpdir|-[dqu]*t\s+[\w.-]+))*(?:\s+(/[\w./-]+))?\s*[)`]")


def temp_filled(command: str) -> str:
    """The command with a path in the temp folder in the place of each $(mktemp ...). Not when the command sets that folder itself."""
    folder = tempfile.gettempdir().replace(os.sep, "/")
    return command if re.search(r"\s", folder) or re.search(r"\bTMPDIR\+?=", command) else MKTEMP.sub(lambda m: m.group(1) or f"{folder}/mktemp", command)


def copy_targets(cmd: str, args: list[str]) -> list[str]:
    return (target_folders(args) if cmd != "rsync" else []) or args[-1:]  # rsync's -t is something else


def without_sources(tokens: list[str]) -> list[str]:
    """The words of a copy without what it copies; those of any other command as they are."""
    rest = [t for t in unwrap(tokens) if t != "$XARGS"]
    if not rest or program(rest) not in COPIERS:
        return tokens
    return tokens[:len(tokens) - len(rest)] + copy_targets(program(rest), rest[1:])


def sed_w_files(script: str) -> list[str]:
    """The files that `w` names in a sed script: `/a/w file` and `s/a/b/w file`. Reads it once, from left to right."""
    found, i = [], 0

    def after(delimiter: str, i: int) -> int:
        """The place behind the next delimiter that no backslash stands before."""
        while i < len(script) and script[i] != delimiter:
            i += 2 if script[i] == "\\" else 1
        return i + 1

    def line_end(i: int) -> int:
        end = script.find("\n", i)
        return len(script) if end < 0 else end

    while i < len(script):
        c = script[i]
        i += 1
        if c == "/":  # an address, also `\\,a,`
            i = after("/", i)
        elif c == "\\":
            i = after(script[i:i + 1], i + 1)
        elif c in "sy":
            delimiter = script[i:i + 1]
            i = after(delimiter, after(delimiter, i + 1))
            while script[i:i + 1] and script[i] in "0123456789gpiIeMm":
                i += 1
            if script[i:i + 1] == "w":
                found.append(script[i + 1:line_end(i)].strip())
                i = line_end(i)
        elif c in "wW":
            found.append(script[i:line_end(i)].strip())
            i = line_end(i)
        elif c in "aicrR#":  # text or a file it reads, to the end of the line
            i = line_end(i)
        elif c in "btT:":  # a label
            while script[i:i + 1] not in ("", "\n", ";", "}"):
                i += 1
    return found


def sed_writes(args: list[str]) -> list[str]:
    """The files a sed command writes: those it edits with -i, and those the `w` in its script names. Everything else in the
    script is text, not a path."""
    scripts, files, suffix, in_place, script_given, i = [], [], [], False, False, 0
    while i < len(args):
        a, following = args[i], "".join(args[i + 1:i + 2])
        i += 1
        short = re.match(r"-([nrsuzE]*)([efli])(.*)", a, re.S)
        if a == "--":
            files += args[i:]
            break
        if a.startswith("--"):
            name, given, text = a[2:].partition("=")
            if name in ("expression", "file", "line-length") and not given:
                text, i = following, i + 1
            in_place |= name == "in-place"
            script_given |= name in ("expression", "file")
            scripts += [text] if name == "expression" else []
        elif short and short.group(2) == "i":
            in_place = True
            if not short.group(3) and i < len(args) and re.fullmatch(r"(\.\w+)?", following):
                i += 1  # on a Mac the suffix is a word of its own: -i ''. On Linux it is the file: sed 's/a/b/' -i .env
                suffix += [following] if following else []
        elif short:
            letter, text = short.group(2), short.group(3)
            if not text:
                text, i = following, i + 1
            script_given |= letter in "ef"
            scripts += [text] if letter == "e" else []
        elif not a.startswith("-") or a == "-":
            files.append(a)
    if not script_given:
        scripts, files = files[:1], files[1:]
    return (files + suffix if in_place else []) + [file for text in scripts for file in sed_w_files(text) if file]


def writes_to(command: str, targets: list[str], cwd: str | None = None, root: str = "") -> tuple[str, str] | None:
    """("yes", the path) when the command writes to a path containing one of the names, ("maybe", "<what it names>, and writes
    to <where>") when it names one and writes to a place that can't be told (an unknown variable), else None: reading is fine.
    With root, the names are paths in the project's checkouts (that one, the main one or a worktree): only the same path
    there counts, not the name anywhere."""
    def named(text: str) -> bool:
        return any(names(text, n) for n in targets)

    command = temp_filled(here_filled(command, cwd))
    if root and not re.search(r"\s", root):
        command = TOP.sub(lambda _: root, command)
    # A second reading with each $(...) as an unknown variable: the first one takes what is in it as a command of its own,
    # which breaks up a path such as $(x)/src/a.
    texts = list(dict.fromkeys([command, SUBSTITUTION.sub("$_unknown", command)]))
    every: dict[str, list[str]] = {}
    passes, known = [expand(text) for text in texts], variables(command, every)
    dirs = list(dict.fromkeys(d for parsed in passes for d in folders(parsed, cwd, known, True)))

    def protects(path: str) -> bool:
        """Is this one of the names in the checkout that holds it, as written or with symlinks followed?"""
        if "$" in path:  # below a folder that can't be told
            return named(path.replace(root, ""))
        path = os.path.join(root, os.path.expanduser(path))
        real = os.path.realpath(path)
        folder = os.path.dirname(real)
        while not os.path.isdir(folder):
            folder = os.path.dirname(folder)
        places = [(path, root), (real, worktree.checkout_of(folder, root))]
        return any(cfg.matches(os.path.relpath(p, top).replace(os.sep, "/"), targets) for p, top in places)

    def named_somewhere(copy: bool) -> str | None:
        """What the command names of these paths. For the target of a copy, what the command copies is left out."""
        if not root and not copy and named(command):
            return next((w for w in re.split(r"[\s'\";|&()<>=]+", command) if named(w)), targets[0])
        # segments() too: it still has the assignments. A value can be a list of paths.
        words = list(dict.fromkeys(
            part for text in texts for tokens in expand(text) + segments(text) if tokens not in (OPEN, CLOSE)
            for w in (without_sources(tokens) if copy else tokens)
            for part in resolve(re.sub(r"^[\w-]+\+?=", "", w), known).split() for part in places_in(part)))
        if not root:
            return next((w for w in [f"{d}/" for d in dirs] + words if named(w)), None)
        return next((d for d in dirs if protects(d)), None) or next(
            (w for w in words if (named(w.replace(root, "")) if "$" in w or "`" in w else
                                  any(protects(os.path.join(d, os.path.expanduser(w))) for d in dirs or [root]))), None)

    found: dict[str, str] = {}

    def shown(target: str, dirs: list[str]) -> str:
        """The path for the message: from the session's folder when it is in there."""
        full = posixpath.normpath(target if target.startswith(("/", "~")) or not dirs else f"{dirs[-1]}/{target}")
        return full[len(cwd) + 1:] if cwd and full.startswith(cwd + "/") else full

    def look(target: str, dirs: list[str], copy: bool = False) -> None:
        written = re.sub(r"^(-t(?=.)|--target-directory=)", "", target)
        target = resolve(written, known)
        # A variable with a list of paths, or {a,b}.
        for part in [p for t in (target.split() if target != written else [target]) for p in places_in(t)] if root else [target]:
            for t in [part, *(readings(part, every) if "$" in part else [])]:
                judge(t, dirs, copy, t == part)

    def judge(target: str, dirs: list[str], copy: bool, sure: bool = True) -> None:
        if "$" in target or "`" in target:
            if named(target):
                found.setdefault("yes", target)
            elif "maybe" not in found:
                name = named_somewhere(copy)
                if name:
                    found["maybe"] = f"{name}, and writes to {target}"
        elif (any(protects(os.path.join(d, os.path.expanduser(target))) for d in dirs or [root]) if root else
              named(target) or (not target.startswith(("/", "~")) and any(named(posixpath.normpath(f"{d}/{target}")) for d in dirs))):
            if sure or root:
                found.setdefault("yes", shown(target, dirs))
            else:  # an installed copy, where "yes" refuses: with a variable set twice it may be the other value
                found.setdefault("maybe", f"{shown(target, dirs)}, and writes to a path with a variable that is set twice")

    seen = {tokens[1] for parsed in passes for tokens in parsed if tokens[0] == REDIRECTED} | HARMLESS_TARGETS
    for _, target in [found for text in texts for found in REDIRECT.findall(text)]:
        if target not in seen:  # in quotes, e.g. for a program that runs it
            look(target, [cwd] if cwd else [])
    for parsed, i, tokens in [(parsed, i, tokens) for parsed in passes for i, tokens in enumerate(parsed)]:
        cmd, args = program(tokens), tokens[1:]
        if cmd == "git":
            args = git_args(args)
            cmd, args = (f"git {args[0]}", args[1:]) if args else ("git", [])
        if cmd in WRITERS:
            named_args = args
        elif cmd == "sed":
            named_args = sed_writes(args)
        elif cmd in COPIERS and args:
            named_args = copy_targets(cmd, args)
        elif cmd == REDIRECTED and args[0] not in HARMLESS_TARGETS and not args[0].isdigit():  # 2>&1 is no file
            named_args = args
        elif cmd == "find" and "-delete" in args:
            named_args = find_places(args)
        elif cmd in ("git checkout", "git restore", "git rm", "git mv"):
            named_args = args
        else:
            continue
        so_far = folders(parsed[:i], cwd, known)  # a later cd doesn't count, nor one in parentheses that are closed
        for a in named_args:
            look(a, so_far, cmd in COPIERS)
    return next(((sure, found[sure]) for sure in ("yes", "maybe") if sure in found), None)


def target_folders(args: list[str]) -> list[str]:
    """The folder that `cp` or `install` gets with -t or --target-directory, also as `-rt x` or `-tx`."""
    found = []
    for a, after in zip(args, args[1:] + [""]):
        match = re.match(r"(?:--target-directory(?:=|$)|-[abdfilnprsuvxzHLPRTZDcC]*t)(.*)", a, re.S)
        if match:
            found.append(match.group(1) or after)
    return found


GREPS = {"grep", "egrep", "fgrep", "zgrep"}
# Commands that search a folder on their own, or with -r; the first argument is the pattern. Value = options that take one.
SEARCHERS = {"rg": "ABCEMdefgjmrtT", "ag": "ABCGmpW", "ack": "ABCm", "fd": "cdEejoStxX", "fdfind": "cdEejoStxX",
             "git grep": "ABCefmO", **{name: "ABCDdefm" for name in GREPS}}
LONG_VALUE = {"--type", "--glob", "--regexp", "--file", "--max-count", "--context", "--extension", "--exclude"}


def searched(tokens: list[str]) -> tuple[list[str], int | None] | None:
    """(folders, depth) that a command searches or lists with everything below them, None when it isn't such a command."""
    cmd, args = program(tokens), tokens[1:]
    if cmd == "git":
        args = git_args(args)
        cmd, args = (f"git {args[0]}", args[1:]) if args else ("git", [])
    short, long_ = flags(args)
    if cmd == "find":
        depth = args[args.index("-maxdepth") + 1:][:1] if "-maxdepth" in args else []
        return find_starts(args), int(depth[0]) if depth and depth[0].isdigit() else None
    if cmd == "tree":
        depth = args[args.index("-L") + 1:][:1] if "-L" in args else []
        rest = [a for i, a in enumerate(args) if not a.startswith("-") and args[i - 1:i] not in (["-L"], ["-I"], ["-P"])]
        return rest or ["."], int(depth[0]) if depth and depth[0].isdigit() else None
    if cmd == "ls":
        return ([a for a in args if not a.startswith("-")] or ["."], None) if "R" in short or "recursive" in long_ else None
    if cmd not in SEARCHERS or (
            cmd in GREPS and not ({"r", "R"} & short or {"recursive", "dereference-recursive"} & long_)):
        return None
    rest, skip, pattern_given = [], False, False
    for a in args:
        if skip:
            skip = False
        elif a.startswith("--"):
            pattern_given |= a.split("=")[0] in ("--regexp", "--file", "--files")
            skip = a in LONG_VALUE
        elif a.startswith("-") and len(a) > 1:
            for at, letter in enumerate(a[1:], 2):  # -rne x: r and n are switches, e takes the rest or the next word
                if letter in SEARCHERS[cmd]:
                    pattern_given |= letter in "ef" and cmd not in ("fd", "fdfind", "ag", "ack")
                    skip = at == len(a)
                    break
        else:
            rest.append(a)
    return (rest if pattern_given else rest[1:]) or ["."], None


def glob_reaches(folder: str, pattern: str, path: str) -> bool:
    """Can a search of what the glob matches in the folder run into the path? `docs/*.md` can't reach docs/private.
    Yes when it can't be told (`**`, `..`)."""
    given = [part for part in pattern.replace("[^", "[!").split("/") if part not in ("", ".")]
    if ".." in given or any("**" in part for part in given):
        return True
    below = os.path.relpath(path, os.path.realpath(folder)).split(os.sep)
    return all(fnmatch.fnmatchcase(name, part) for name, part in zip(below, given))


def runs_into_sealed(command: str, sealed: list[str], cwd: str, root: str) -> str | None:
    """The sealed path that a search from above, or an unquoted glob, would reach without naming it."""
    known, here, outside = variables(command), cwd, []

    def full(path: str) -> str:
        return os.path.normpath(os.path.join(here, os.path.expanduser(resolve(path, known))))

    for tokens in expand(command, marked=True):
        if tokens == OPEN:
            outside.append(here)
            continue
        if tokens == CLOSE:
            here = outside.pop() if outside else here
            continue
        if tokens[0] == "cd" and len(tokens) > 1:
            here = full(tokens[1].translate(UNMARK))
            continue
        for t in tokens[1:]:
            if any(mark in t for mark in MARKS.values()):
                for path in cfg.braces(full(t).translate(UNMARK)):
                    hit = cfg.sealed_by_glob(path, root, sealed)
                    if hit:
                        return hit
        search = searched([t.translate(UNMARK) for t in tokens])
        for folder in [f for word in (search[0] if search else []) for f in cfg.braces(word)]:
            # A glob in the folder's own path (`grep -r x d*`): from the part before it.
            fixed = re.split(r"[*?\[]", folder, maxsplit=1)
            before = fixed[0].rpartition("/")[0]
            start = full(folder) if len(fixed) == 1 else full(before or ".")
            for path in sealed:
                if cfg.sealed_below(start, root, [path], search[1]) and (
                        len(fixed) == 1 or glob_reaches(start, folder[len(before):], os.path.join(root, path))):
                    return path
    return None


def installed_copy_names() -> list[str]:
    names = list(cfg.INSTALLED_COPY_TEXT)
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        names += [os.path.join(cfg.config_dir(), "plugins", sub) for sub in ("cache", "marketplaces")]
    return names


def own_bin_names() -> list[str]:
    """The plugin's bin/ folder by its path in the repo, when the plugin runs from a checkout of its source
    (`plugins/sdlc/bin`, the same in every worktree): catches writes aimed at the folder (`cp -t`, `find -exec`).
    With the plugin at the repo's root that would be just `bin`, any project's folder name, so then the full path."""
    root = cfg.git(cfg.PLUGIN_ROOT, "rev-parse", "--show-toplevel")
    if not root:
        return []
    rel = os.path.relpath(os.path.join(cfg.PLUGIN_ROOT, "bin"), root).replace(os.sep, "/")
    if rel.startswith(".."):
        return []
    return [rel] if "/" in rel else [os.path.join(root, rel)]


def check(command: str, sealed: list[str] | None = None, protected: list[str] | None = None, cwd: str = "",
          root: str = ""):
    command = strip_quoted_heredocs(command)
    # Sealed paths come first: a command that also writes elsewhere must still be denied, not just asked about.
    # Checked on the whole string (redirections) and on the parsed words: bash joins quoted pieces ('.sea''led').
    words = [t for tokens in expand(command) if tokens not in (OPEN, CLOSE) for t in tokens]
    for path in sealed or []:
        if cfg.segment_named(command, path) or any(cfg.segment_named(t, path) for t in words):
            return DENY, (f"{path} is sealed (sealedPaths in {cfg.PROFILE}): no shell access to it, not even to leave "
                          "it out. To search around it, name the folders to search instead.")
    if sealed and root:
        path = runs_into_sealed(command, sealed, cwd or root, root)
        if path:
            return DENY, (f"this would run into {path}, which is sealed (sealedPaths in {cfg.PROFILE}). Name the folders "
                          "or files to look at instead, without that one and without a wildcard that takes it in.")
    into_copy = writes_to(command, installed_copy_names(), cwd)
    if into_copy and into_copy[0] == "yes":
        return DENY, (f"This writes to {into_copy[1]}, in an installed copy of a plugin, which its next update replaces. Change "
                      "the plugin's source instead.")
    hits = [hit for hit in map(check_segment, expand(command)) if hit]
    denied = [hit for hit in hits if hit[0] == DENY]
    if denied:  # before anything that only asks: a yes to the question would let the rest run too
        return denied[0]
    if into_copy:
        return ASK, (f"This names an installed copy of a plugin, {into_copy[1]}: a place the guard can't tell. Reading the copy "
                     "is fine; a write into it is lost at the next update.")
    always = writes_to(command, ALWAYS_PROTECTED + own_bin_names(), cwd)
    own = writes_to(command, protected, cwd or root, root) if protected else None
    if always or own:
        hit = always if always and (always[0] == "yes" or not own or own[0] != "yes") else own
        why = ("Workflow files run with repo secrets on GitHub, the project profile sets these guards, and the plugin's bin/ "
               "scripts run without a permission prompt." if hit is always else f"It is in the protectedPaths of {cfg.PROFILE}.")
        what = (f"Shell write to a protected path: {hit[1]}." if hit[0] == "yes" else
                f"This names a protected path, {hit[1]}: a place the guard can't tell.")
        return ASK, f"{what} {why}"
    return hits[0] if hits else None


def main() -> int:
    try:
        event = json.load(sys.stdin)
        command = event.get("tool_input", {}).get("command", "")
        root = worktree.work_root(event)
        profile = cfg.find(root)
        hit = None if profile is None else check(command, cfg.sealed_paths(profile), cfg.protected_paths(profile),
                                                 os.path.realpath(event.get("cwd") or root), root)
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
