#!/usr/bin/env python3
"""SessionStart hook: in an unattended run (SDLC_UNATTENDED=1, set by a CI workflow), what replaces the chat gates.

Prints unattended.md, and nothing in a session with a user. A hook of its own, not a part of session_context.py, because
each hook's output has its own limit of 10,000 characters: past it Claude gets only a preview and a file path. SessionStart
hooks run in parallel, so the text can't count on coming after instructions.md: it names what it replaces.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402

UNATTENDED = os.path.join(cfg.PLUGIN_ROOT, "unattended.md")


def unattended() -> bool:
    return os.environ.get("SDLC_UNATTENDED", "").strip().lower() in ("1", "true")


def main() -> int:
    if unattended():
        with open(UNATTENDED, encoding="utf-8") as f:
            text = f.read().replace("${CLAUDE_PLUGIN_ROOT}", cfg.PLUGIN_ROOT)
        # Filled in, because the workflow's allow rule has the full path. Outside GitHub it stays, and the script isn't there.
        print(text.replace("${RUNNER_TEMP}", os.environ.get("RUNNER_TEMP") or "${RUNNER_TEMP}").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
