#!/usr/bin/env python3
"""Start the project's app in the background, for the smoke test of an @claude run on GitHub: start_app.py 1, or 2 for a second instance.

Claude Code asks about every command that ends in `&`, and in that run nobody can answer. So the workflow allows this script instead
(templates/github/claude.yml). What keeps that narrow:
  - The command comes from profile.json next to this file: the project profile of the default branch, which the workflow puts there
    before Claude starts. The checkout's own profile, which a PR can change, isn't read. (The app itself is the checkout's code.)
  - The only argument is which instance, 1 or 2.
  - The workflow allows it as `python3 <path> 1`. On a PR by someone without write access the action (restrict_untrusted_prs) denies
    whatever starts with python3, as it does the build and the tests: "Bash(python3:*)" in UNTRUSTED_PR_DISALLOWED_TOOLS,
    https://github.com/anthropics/claude-code-action/blob/v1/src/github/validation/untrusted-pr.ts. Under a name of its own it would stay allowed there: so don't
    move it to bin/, and keep the rule's `python3`.

It uses `app` of the profile: start, env and ports, with {port} (the first of the range, for instance 2 the next) and {dataDir} (a new
empty folder) filled in. It waits until the app listens on the port, and says so. Standard library only, and nothing from the plugin's
other files, because it runs as a copy.
"""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time

WAIT = float(os.environ.get("SDLC_START_WAIT") or 90)


def fail(text: str, code: int = 1) -> int:
    print(f"start_app: {text}", file=sys.stderr)
    return code


def listens(port: int) -> bool:
    try:
        with socket.create_connection(("localhost", port), timeout=1):  # a connection to a closed port can hang
            return True
    except OSError:
        return False


def in_use(port: int) -> bool:
    """By claiming it, which also sees what doesn't answer yet, and by a connection, for an app that listens on ::1 only."""
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return True
    return listens(port)


def main(args: list[str]) -> int:
    if args not in (["1"], ["2"]):
        return fail("the only argument is which instance to start: 1 or 2", 2)
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "profile.json"), encoding="utf-8") as f:
            app = json.load(f).get("app") or {}
        command, env = app.get("start"), {k: str(v) for k, v in (app.get("env") or {}).items()}
    except (OSError, ValueError, AttributeError) as exc:
        return fail(f"the default branch's profile can't be read: {exc}")
    if not isinstance(command, str) or not command.strip():
        return fail("the profile on the default branch has no app.start")
    first = re.match(r"\s*(\d+)", str(app.get("ports") or ""))
    if not first:
        return fail("the profile on the default branch has no app.ports")
    port = int(first.group(1)) + int(args[0]) - 1
    if in_use(port):
        return fail(f"port {port} is in use: is instance {args[0]} running already?")

    folder = tempfile.mkdtemp(prefix=f"sdlc-app-{args[0]}-")
    data = os.path.join(folder, "data")
    os.mkdir(data)

    def filled(text: str) -> str:
        return text.replace("{port}", str(port)).replace("{dataDir}", data)

    log = os.path.join(folder, "app.log")
    with open(log, "wb") as out:
        process = subprocess.Popen(filled(command), shell=True, env={**os.environ, **{k: filled(v) for k, v in env.items()}},
                                   stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    end = time.monotonic() + WAIT
    while time.monotonic() < end:
        up, code = listens(port), process.poll()
        if up:
            break
        if code is not None:
            with open(log, encoding="utf-8", errors="replace") as f:
                return fail(f"the app ended with exit code {code} before it listened on port {port}. Its output:\n{f.read()[-4000:]}")
        time.sleep(0.3)
    else:
        print(f"start_app: nothing listens on port {port} after {WAIT:.0f} seconds; the app is still running (process {process.pid}). Its log: {log}")
        return 1
    print(f"Instance {args[0]} runs at http://localhost:{port} (process {process.pid}). Data folder: {data}. Log: {log}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
