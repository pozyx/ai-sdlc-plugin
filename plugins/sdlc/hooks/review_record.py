#!/usr/bin/env python3
"""SubagentStop hook, matcher `^sdlc:code-reviewer$`: record which commit the review saw, for review_gate.py.

The reviewer ends a complete review with `Reviewed commit: <sha>`, the HEAD it read before looking at the diff
(agents/code-reviewer.md). Only that commit is recorded, so a commit made while the review ran isn't counted as
reviewed, and a reply without the line (a probe, a crash, an "Incomplete review") records nothing. A stop of any other
agent records nothing either, whatever the matcher says.

Where the report comes from: `last_assistant_message` in the event (usually there, but a
live stop without it has been seen), else `agent_transcript_path`, whose last assistant entry holds the report, as text or as
the input of the hand-back tool call. That transcript format isn't documented, so the field is tried first.

It is recorded for every local branch that contains the commit, except the default one: the reviewed branch may be
checked out in another folder than the session's (a worktree), and a branch that builds on a reviewed commit has it
reviewed too; the gate looks at what came after it.

Stores {branch: sha} in the repo's git folder (shared by worktrees, never committed). Never blocks the subagent.
In a project that isn't set up (no profile) it does nothing.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_gate  # noqa: E402
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402

REVIEWED = re.compile(r"^\s*`?Reviewed commit:\s*`?([0-9a-f]{7,40})`?\s*$", re.M)


def report_from_transcript(path: str) -> str:
    """The last assistant entry's text, or the message of its hand-back tool call."""
    last = ""
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or entry.get("type") != "assistant":
                    continue
                content = (entry.get("message") or {}).get("content")
                parts = content if isinstance(content, list) else [{"type": "text", "text": content}]
                for part in parts:
                    if not isinstance(part, dict):
                        continue
                    if part.get("type") == "text" and isinstance(part.get("text"), str) and part["text"].strip():
                        last = part["text"]
                    elif part.get("type") == "tool_use" and isinstance(part.get("input"), dict):
                        text = part["input"].get("message")
                        if isinstance(text, str) and text.strip():
                            last = text
    except OSError:
        return ""
    return last


def report(event: dict) -> str:
    text = event.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    path = event.get("agent_transcript_path")
    return report_from_transcript(path) if isinstance(path, str) else ""


def main() -> None:
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    if not isinstance(event, dict) or event.get("agent_type") != cfg.agent("code-reviewer"):
        return
    found = REVIEWED.findall(report(event))
    if not found:
        return
    root = worktree.work_root(event)
    if not cfg.set_up(root):
        return
    sha = review_gate.git(root, "rev-parse", "--verify", "--quiet", f"{found[-1]}^{{commit}}")
    path = review_gate.state_path(root)
    if not sha or not path:
        return
    holding = review_gate.git(root, "for-each-ref", "--contains", sha, "--format=%(refname:lstrip=2)", "refs/heads") or ""
    branches = set(holding.splitlines()) - {cfg.default_branch(root)}
    if not branches:
        return
    data = review_gate.load(path)
    for branch in branches:
        # An older commit than the one on record would undo a newer review of that branch.
        if not data.get(branch) or review_gate.git(root, "merge-base", "--is-ancestor", sha, data[branch]) is None \
                or data[branch] == sha or review_gate.git(root, "merge-base", "--is-ancestor", data[branch], branch) is None:
            data[branch] = sha
    fd, tmp = tempfile.mkstemp(prefix="sdlc-reviewed.", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, sort_keys=True)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


if __name__ == "__main__":
    main()
