#!/usr/bin/env python3
"""The phase indicator: keep what each session shows up to date, and in the desktop app ask Claude to set the title.

What to show ('[build] #37 due-date-filter') is decided in phase.py (advance()), for the title and the status line
alike. This hook runs it on every event below, in the app and in a terminal, and saves the result for the session; the
status line reads it. The desktop app gives its sessions a title tool, so there the hook also tells Claude the new
label and Claude sets it. Once the title is Claude's, the app renames it without asking; taking over a title the user set asks once. (The hooks docs list a `sessionTitle` output
for UserPromptSubmit and SessionStart, not for the tool events, where most changes happen; not tried in the app yet.)

- **Only for the item the session works on** (works_on()): a session about something else, in a folder that happens to be on an
  item's branch, isn't named after it. It works on it once a stage starts, the user says "continue" or names the number, or the
  session edits the item's files, commits on its branch or switches to it. The status line belongs to the folder and shows its
  branch's item either way.
- UserPromptSubmit: at the start of every turn, so the first message of a session gets it too (a note in the
  SessionStart context was passed over in the live check: there's no turn to act in yet).
- PostToolUse on Edit, Write and MultiEdit of a file under docs/work/, and on every Bash command (a shell edit or a
  git command can change the phase; the live check approved an intent with sed). Cheap, and silent unless the label
  changed.
- PreToolUse on Skill, and a typed `/sdlc:<stage>` in UserPromptSubmit (typing a skill skips PreToolUse): a stage's
  skill has started, which phase.py shows before the stage's file exists. The intent skill has no work item to show yet, so it shows just
  the issue number it was given ("[intent] #37"), or "[intent] new idea". A retro and the setup show their name; the setup also in
  a project that isn't set up yet, where this hook does nothing else.
- The title only in the desktop app: a terminal session has no title tool. The test is CLAUDE_CODE_ENTRYPOINT=claude-desktop,
  which the app sets for its sessions but the docs don't list; if it changes, the title just stops following the
  phase (the status line still shows it).
- Not inside a subagent: a subagent can't rename the session it runs in, so the change waits for the main session.
- State: phase.py's load_session(), plus the last label told to Claude. Best effort: a problem means no note, never a
  block.
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import phase  # noqa: E402
import sdlc_config as cfg  # noqa: E402
from worktree import locate, work_root  # noqa: E402


SKILL_STAGES = {"intent": "intent", "spec": "spec", "plan-work": "plan", "verify": "verify", "review-work": "review"}


NAMED = {"retro": "[retro]", "setup": "[setup]"}
# "continue" as the message's own word at its start, not "discontinue" or "we'll continue tomorrow".
GO_ON = re.compile(r"\s*(?:(?:ok(?:ay)?|yes|please)[,.!]?\s+)*(?:continue|resume|go on|carry on)\b", re.I)

COMMIT = re.compile(r"\bgit(?:\s+-[cC]\s+\S+)*\s+commit\b")


def desktop() -> bool:
    return os.environ.get("CLAUDE_CODE_ENTRYPOINT", "") == "claude-desktop"


def started_skill(event: dict) -> tuple[str, str] | None:
    """(stage, the skill's arguments) when this event starts a stage's skill, typed by the user or called by Claude. The retro and
    the setup are no stages: ("retro", ...), ("setup", ...)."""
    prefix = cfg.plugin_name() + ":"
    if event.get("hook_event_name") == "UserPromptSubmit":
        typed = re.match(r"\s*/(\S+)(.*)", str(event.get("prompt") or ""), re.S)
        name, args = typed.groups() if typed else ("", "")
    elif event.get("hook_event_name") == "PreToolUse" and event.get("tool_name") == "Skill":
        given = event.get("tool_input") or {}
        name, args = str(given.get("skill") or ""), str(given.get("args") or "")
    else:
        return None
    stage = {**SKILL_STAGES, **{k: k for k in NAMED}}.get(name.removeprefix(prefix)) if name.startswith(prefix) else None
    return (stage, args) if stage else None


def issue_number(args: str) -> str:
    number = re.match(r"\s*#?(\d+)\b", args)
    return number.group(1) if number else ""


def intent_issue(args: str) -> str:
    """The issue the intent skill was given; an idea can start with a number too ("3 columns in the export")."""
    number = re.match(r"\s*(?:#(\d+)\b|(\d+)\s*(?:$|[:,;]))", args)
    return (number.group(1) or number.group(2)) if number else ""


def note_start(event: dict, root: str) -> None:
    """Record a started stage for the item its argument names, else the branch's item; drop a note that isn't due."""
    if event.get("agent_id"):
        return
    begun = started_skill(event)
    if begun and begun[0] != "intent" and begun[0] not in NAMED:
        stage, args = begun
        items = phase.work_items(root, phase.branch(root))
        num = issue_number(args) or (os.path.basename(items[0]).partition("-")[0] if items else "")
        if num:
            phase.mark_started(root, num, stage)
    phase.drop_stale(root)


def works_on(event: dict, root: str, name: str, last: dict) -> dict:
    """What this event says about the item the session works on: {"works": its number}, with "continued" when the user said so.
    name is the branch now; last is the session's state, with the branch ("at") and the label at its last event."""
    here, begun = phase.issue_of(name), started_skill(event)
    if begun:
        stage, args = begun
        number = intent_issue(args) if stage == "intent" and args.strip() else "" if stage in NAMED else issue_number(args) or here
        return {"works": number}
    args = event.get("tool_input") or {}
    if event.get("hook_event_name") == "UserPromptSubmit":
        text = str(event.get("prompt") or "")
        numbers, go_on = re.findall(r"#(\d+)\b", text), GO_ON.match(text)
        number = here if here and (here in numbers or go_on and not numbers) else numbers[0] if go_on and numbers else ""
        return {"works": number, "continued": number} if number else {}
    if event.get("tool_name") == "Bash":
        command = str(args.get("command") or "")
        moved = last.get("at") not in (None, name) and re.search(r"\bgit\b.*\s(?:switch|checkout|worktree)\b", command)
        changed = f"docs/work/{here}-" in command and phase.label(root, name) != last.get("label")  # reading them changes nothing
        return {"works": here} if here and (moved or changed or COMMIT.search(command)) else {}
    edited = re.search(r"docs/work/(\d+)-", str(args.get("file_path") or "").replace(os.sep, "/"))
    return {"works": edited.group(1)} if edited else {}


def note(event: dict, root: str) -> str:
    """Move the session's state on; in the desktop app, the instruction to set the title when its label is new."""
    if event.get("agent_id"):
        return ""
    session = event.get("session_id") or "none"
    stage, args = started_skill(event) or ("", "")
    last, name = phase.load_session(session), phase.branch(root)
    number = intent_issue(args) if stage == "intent" else ""
    start = NAMED.get(stage, "")
    if stage == "intent" and not number and (args.strip() or not phase.work_items(root, name)):
        start = phase.NEW_IDEA
    works = works_on(event, root, name, last)
    if works.get("works") and works["works"] == phase.issue_of(name):
        works["over"] = ""  # back to the branch's item, whatever else the session started meanwhile
    now = phase.advance(root, {**last, **works, "at": name}, number, start)
    label = now.get("label", "")
    issue = re.search(r"^\[[^\]]*\] #(\d+)", label)
    tell = desktop() and bool(label) and label != now.get("told") and (not issue or issue.group(1) == now.get("works"))
    if tell:
        now = {**now, "told": label}
    if now != last:
        phase.save_session(session, now)
    if not tell:
        return ""
    return (f"Phase indicator: this session's work item is now at {label}. First, before anything else, set the "
            f"session title to \"{label}\" with the app's session-title tool (session \"self\"). Don't mention it "
            "unless it fails.")


def relevant(event: dict) -> bool:
    if event.get("hook_event_name") == "UserPromptSubmit":
        return True
    tool, args = event.get("tool_name", ""), event.get("tool_input") or {}
    if tool in ("Bash", "Skill"):
        return True
    path = args.get("file_path") or ""
    if not path:
        return False
    _, full = locate(event, path)
    return "/docs/work/" in full.replace(os.sep, "/")


def main() -> int:
    try:
        event = json.load(sys.stdin)
        text = ""
        if relevant(event):
            root = work_root(event)
            begun = started_skill(event)
            if cfg.set_up(root) or begun and begun[0] == "setup":
                note_start(event, root)
                text = note(event, root)
    except Exception:  # best effort: never block a tool call
        return 0
    if text:
        name = event.get("hook_event_name") or "PostToolUse"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
