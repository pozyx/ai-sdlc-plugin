#!/usr/bin/env python3
"""PreToolUse hook on AskUserQuestion: one question per box.

"Questions" in instructions.md says one question per message, because each is closed before the next one appears: an answer
often settles a later question, and a remark keeps the question open until it's discussed. A box with several questions
takes that away, and the rule alone was forgotten, so this denies such a box and Claude asks again, one at a time.

Several answers to one question (multiSelect) are fine. In a project that isn't set up (no profile) it does nothing. No
guard: when it can't run, the box goes through.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
import worktree  # noqa: E402


def main() -> int:
    try:
        event = json.load(sys.stdin)
        questions = event["tool_input"]["questions"]
        if not isinstance(questions, list) or len(questions) < 2 or not cfg.set_up(worktree.work_root(event)):
            return 0
    except Exception:  # best effort: a needless denial would be worse than two questions
        return 0
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": f"One question per message: this box has {len(questions)}. Ask the most important one alone, say how "
                                    "many come (\"1 of 3\"), and ask the next one only when this one is settled."}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
