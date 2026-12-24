#!/usr/bin/env python3
"""SubagentStart hook: what subagents need from the process. They don't get the SessionStart context, but
they do get what this hook returns as additionalContext.

Every subagent: the project profile's sealed paths, as an instruction (the guard hooks enforce them anyway).
The plugin's own agents (<plugin>:code-reviewer, :test-writer, :codebase-explorer): also the project facts they work
from: the default branch, the build and test commands, and the code, test, generated and review-free paths.
In a project that isn't set up (no profile): nothing. Best effort: a problem leaves the context out, never blocks.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdlc_config as cfg  # noqa: E402
from worktree import work_root  # noqa: E402

OWN_AGENTS = {"code-reviewer", "test-writer", "codebase-explorer"}


def listed(paths: list[str]) -> str:
    return ", ".join(paths) if paths else "(not set)"


def facts(profile: dict, root: str) -> list[str]:
    build, test = cfg.text(profile, "commands", "build"), cfg.text(profile, "commands", "test")
    return [
        f"- Default branch: {cfg.default_branch(root)} (compare with it: `git diff {cfg.default_branch(root)}...HEAD`)",
        f"- Build: `{build}`" if build else "- Build: not set; look in the project's CLAUDE.md",
        f"- Test: `{test}`" if test else "- Test: not set; look in the project's CLAUDE.md",
        f"- Code: {listed(cfg.repo_paths(profile, 'paths', 'code'))}; tests: {listed(cfg.repo_paths(profile, 'paths', 'tests'))}",
        f"- Generated (skip them): {listed(cfg.repo_paths(profile, 'paths', 'generated'))}",
        f"- Changes that need no new review: {listed(cfg.review_free(profile))}",
    ]


def context(event: dict) -> str:
    root = work_root(event)
    agent = event.get("agent_type") or ""
    own = any(agent == cfg.agent(name) for name in OWN_AGENTS)
    try:
        profile = cfg.find(root)
        if profile is None:  # not set up
            return ""
        sealed = cfg.sealed_paths(profile)
        lines = facts(profile, root) if own else []
    except cfg.ProfileError as exc:
        return f"The project profile ({cfg.PROFILE}) can't be used: {exc}. Say so in your report."
    if sealed:
        lines.append(f"- Sealed paths: {', '.join(sealed)}. Never open, list, search or quote them, and don't name them "
                     "in a command, not even to leave them out: name the folders to search instead.")
    if not lines:
        return ""
    head = f"Project facts from the {cfg.plugin_name()} plugin ({cfg.PROFILE}):" if own else \
        f"From the {cfg.plugin_name()} plugin ({cfg.PROFILE}):"
    return "\n".join([head, *lines])


def main() -> int:
    try:
        text = context(json.load(sys.stdin))
    except Exception:
        return 0
    if text:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
