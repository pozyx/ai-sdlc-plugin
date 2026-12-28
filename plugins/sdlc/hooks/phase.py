#!/usr/bin/env python3
"""Where a work item stands, worked out from its files: the phase indicator's single source of truth.

The work item is the folder docs/work/<issue#>-<slug>/ named by the issue number that the branch's last part starts with
(4-tags, feat/4-tags, claude/issue-4-20261224). A number further on is not one: step-3-done isn't item 3.
Its phase is the first stage not done yet, or the last one done while the next stage's file doesn't exist yet:

  dropped              intent.md says "Status: dropped ...", whatever the other files say
  intent               intent.md missing or not approved
  intent ✓             intent approved, no spec.md yet (the spec hasn't started)
  spec, plan           the file's Status line doesn't say approved
  spec ✓               spec approved, no plan.md yet
  build                plan approved, no verify.md yet (build has no file of its own, so no "plan ✓")
  verify               verify.md not approved yet
  verify ✓             verify approved, no review.md yet
  review               review.md has no merge-approval line yet
  approval             team mode: review.md says the merge approval is on GitHub, and the branch isn't merged yet
  done                 solo: an "Approved for merge" line; team: the GitHub line, and the branch's last commit is in
                       origin/<default> as the last fetch saw it (review-work merges with --merge and then pulls)

"Approved" is a Status line starting with "approved" or "re-approved" (the rule writes "approved" for both; the
second is the likely slip), or with "unattended": a CI run did that stage, and the PR is its gate.

A stage that has started but has no file yet: phase_title.py notes when a stage's skill starts (mark_started()), and
label() then shows that stage instead of "intent ✓", "spec ✓", "build" or "verify ✓". Only the stage due next counts;
once its file exists, or the files say anything else, the files win. A started verify also ends with the branch's next
commit: it may have stopped early ("not built yet", red tests), and the build has no file to say it goes on.
A started review outlives a fix that reopens verify.md: once that is approved again, the label is "review" again. The
notes are in sdlc-started.json in the repo's git folder, shared by its worktrees and sessions, so the status line sees
them too.

A squash merge done by hand leaves a team item at "approval": its commits aren't in origin/<default>.

Not every session in a folder works on the branch's item (it may be a release or the setup): phase_title.py notes in the session's
state which one it works on, and asks for a title only for that one. The status line belongs to the folder and always shows it.

What a session shows is decided here once, in advance(), for the session title (phase_title.py) and the status line
(bin/sdlc-statusline) alike: the branch's item, an intent that has no folder yet ("[intent] #37", "[intent] new idea"), a retro
or the setup, or the session's last item after its branch was left. phase_title.py runs it on every event, in the app and in a terminal, and saves the
result per session (title-<session>.json in the plugin's data folder); the status line runs it on that saved state.

No gh call and no network, so the status line can run it after every message.
"""
from __future__ import annotations

import glob
import json
import os
import re
import subprocess

import sdlc_config
from plugin_rules import state_dir

STAGES = ("intent", "spec", "plan")
DUE_NEXT = {"intent ✓": "spec", "spec ✓": "plan", "build": "verify", "verify ✓": "review"}
NEW_IDEA = "[intent] new idea"
# What a session does without an item: only its title says so. The status line goes on with the folder's item (line_label()).
NO_ITEM = (NEW_IDEA, "[retro]", "[setup]")
STARTED_FILE = "sdlc-started.json"
APPROVED = re.compile(r"^Status:[ \t]*(?:(?:re-)?approved|unattended)\b", re.IGNORECASE | re.MULTILINE)
DROPPED = re.compile(r"^Status:[ \t]*dropped\b", re.IGNORECASE | re.MULTILINE)
MERGE_OK = re.compile(r"^Approved for merge\b", re.IGNORECASE | re.MULTILINE)
ON_GITHUB = re.compile(r"^Merge approval:[ \t]*on GitHub\b", re.IGNORECASE | re.MULTILINE)


def branch(root: str) -> str:
    try:
        r = subprocess.run(["git", "branch", "--show-current"], cwd=root, capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def issue_of(branch_name: str) -> str:
    """The issue number the branch's last segment starts with, "" without one."""
    num = re.match(r"(?:issue-)?(\d+)-", branch_name.split("/")[-1])
    return num.group(1) if num else ""


def work_items(root: str, branch_name: str) -> list[str]:
    """The work-item folders named by the branch's issue number (4-tags -> docs/work/4-*)."""
    num = issue_of(branch_name)
    found = sorted(glob.glob(os.path.join(root, "docs", "work", f"{num}-*"))) if num else []
    return [f for f in found if os.path.isdir(f)]


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _in_default(root: str, branch_name: str) -> bool | None:
    """Whether the branch's last commit is in origin/<default>; None when git can't tell, e.g. without an origin."""
    ref = f"refs/heads/{branch_name}" if branch_name else "HEAD"
    upstream = f"refs/remotes/origin/{sdlc_config.default_branch(root)}"
    try:
        r = subprocess.run(["git", "merge-base", "--is-ancestor", ref, upstream], cwd=root, capture_output=True,
                           timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {0: True, 1: False}.get(r.returncode)


def merged(root: str, branch_name: str = "") -> bool:
    """Whether the branch's last commit is in origin/<default> (local refs only, as the last fetch left them)."""
    return bool(_in_default(root, branch_name))


def small_change(root: str, branch_name: str, state: dict) -> str:
    """'[small] #37 slug' for a small change: the intent this session showed turned into one, or the user continues one; else ''.

    The sign: the issue's branch has a commit of its own, made since the intent started ("tips"), and still no folder (an intent is
    committed with its folder). A small change that grew gets an intent on a branch with commits: that one stays an intent.
    Only after "[intent] #37", after an idea (its issue got its number later), or when the user said to continue it ("continued"),
    so a branch that merely starts with a number isn't taken for one."""
    num = re.fullmatch(r"\[intent\] #(\d+)", state.get("label", ""))
    own = re.match(r"(?:issue-)?(\d+)-(.+)", branch_name.split("/")[-1])
    if not own or _in_default(root, branch_name) is not False:
        return ""
    if num or state.get("label") == NEW_IDEA:
        if num and own.group(1) != num.group(1) or _tip(root, branch_name) in state.get("tips", []):
            return ""
    elif state.get("continued") != own.group(1):
        return ""
    return f"[small] #{own.group(1)} {own.group(2)}"


def phase_of(folder: str, root: str | None = None, branch_name: str = "") -> str:
    """The phase of the work item in folder; root (the checkout) is needed only to see a team item merged."""
    for i, stage in enumerate(STAGES):
        text = _read(os.path.join(folder, f"{stage}.md"))
        if text is None:
            return f"{STAGES[i - 1]} ✓" if i else stage
        if stage == "intent" and DROPPED.search(text):
            return "dropped"
        if not APPROVED.search(text):
            return stage
    verify = _read(os.path.join(folder, "verify.md"))
    if verify is None:
        return "build"
    if not APPROVED.search(verify):
        return "verify"
    review = _read(os.path.join(folder, "review.md"))
    if review is None:
        return "verify ✓"
    if MERGE_OK.search(review):
        return "done"
    if not ON_GITHUB.search(review):
        return "review"
    return "done" if root and merged(root, branch_name) else "approval"


def _started_path(root: str) -> str | None:
    try:
        r = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=root,
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return os.path.join(r.stdout.strip(), STARTED_FILE) if r.returncode == 0 else None


def _tip(root: str, branch_name: str) -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"refs/heads/{branch_name}"], cwd=root,
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _tips(root: str) -> list[str]:
    """The last commit of every branch here: a new branch may start from any of them, and none of these is its own."""
    try:
        r = subprocess.run(["git", "for-each-ref", "--format=%(objectname)", "refs/heads"], cwd=root,
                           capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    return sorted(set(r.stdout.split()))


def started(root: str) -> dict:
    """{issue number: {"stage": the stage whose skill started, "tip": the branch's commit then (verify only),
    "begun": True once the stage was due, so it really started (review only)}}."""
    path = _started_path(root)
    try:
        data = json.loads(_read(path) or "{}") if path else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _save_started(root: str, notes: dict) -> None:
    path = _started_path(root)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(notes, f)


def mark_started(root: str, num: str, stage: str) -> None:
    notes = started(root)
    if stage in ("verify", "review") and isinstance(notes.get(num), dict) and notes[num].get("begun"):
        return  # verify redoes rows for a fix during the review, which goes on afterwards (or was started again)
    _save_started(root, {**notes, num: {"stage": stage}})


def _is_due(root: str, note: object, now: str, branch_name: str) -> bool:
    """Whether the noted stage is the one due next after phase `now` (and, for verify, no commit came since)."""
    if not isinstance(note, dict) or note.get("stage") != DUE_NEXT.get(now, ""):
        return False
    return not note.get("tip") or note["tip"] == _tip(root, branch_name)


def drop_stale(root: str) -> None:
    """Forget the note of the current branch's item when that stage isn't the one due next: its file exists by now,
    or its skill was started at the wrong time. Otherwise it would show up later, when the stage does come due.
    A review that has begun is kept while a fix has verify.md reopened.
    A verify that is due gets the branch's commit here, since the skill may have been typed on another branch."""
    name = branch(root)
    items = work_items(root, name)
    if not items:
        return
    num, notes = os.path.basename(items[0]).partition("-")[0], started(root)
    if num not in notes:
        return
    note, now = notes[num], phase_of(items[0], root, name)
    if not _is_due(root, note, now, name):
        if now == "verify" and isinstance(note, dict) and note.get("begun"):
            return
        _save_started(root, {k: v for k, v in notes.items() if k != num})
    elif note["stage"] == "review" and not note.get("begun"):
        _save_started(root, {**notes, num: {"stage": "review", "begun": True}})
    elif note["stage"] == "verify" and not note.get("tip"):
        _save_started(root, {**notes, num: {"stage": "verify", "tip": _tip(root, name)}})


def label(root: str, branch_name: str | None = None) -> str:
    """'[build] #37 due-date-filter' for the branch's work item, or '' when the branch has none."""
    name = branch(root) if branch_name is None else branch_name
    items = work_items(root, name)
    if not items:
        return ""
    folder = items[0]
    num, _, slug = os.path.basename(folder).partition("-")
    now = phase_of(folder, root, name)
    if now in DUE_NEXT and _is_due(root, started(root).get(num), now, name):
        now = DUE_NEXT[now]
    return f"[{now}] #{num} {slug}"


def _session_file(session_id: str) -> str:
    return os.path.join(state_dir(), "title-" + re.sub(r"[^\w.-]", "_", session_id) + ".json")


def load_session(session_id: str) -> dict:
    """What the session showed last: "label", the "branch" of its item, "over" and "before" (see advance()), "told" (the title),
    and phase_title.py's "works", "continued" and "at"."""
    try:
        data = json.loads(_read(_session_file(session_id)) or "{}") if session_id else {}
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def save_session(session_id: str, state: dict) -> None:
    path = _session_file(session_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f)


def advance(root: str, state: dict, intent: str = "", start: str = "") -> dict:
    """The session's state now, given its last one; intent = the issue number when the intent skill starts just now, start = the
    label of something that starts without a number: an idea, a retro, the setup.

    - An intent for an issue without a folder shows as "[intent] #<n>". On another item's branch, whose label it
      replaces ("over"), it stays until that label changes or the branch does.
    - What starts without an item stays the same way; "before" keeps the label it replaced, for the status line.
    - Nothing to show here, e.g. back on the default branch: the last label stays; the last item is looked at once
      more, so a team item gets its "[done]" when the merge is pulled.
      One dropped just before the branch was left shows that too.
    - A small change has no folder: "[small]" from its first commit on (small_change()), "[done]" once its merge is pulled.
    """
    name = branch(root)
    own = label(root, name)
    if intent and not work_items(root, f"{intent}-"):
        start = f"[intent] #{intent}"
    if start:
        before = state.get("before", "") if state.get("label") in NO_ITEM else state.get("label", "")
        return {**state, "label": start, "branch": "", "over": own, "tips": _tips(root), "before": before}
    if state.get("over") and state["over"] == own:
        return state
    if own:
        return {**state, "label": own, "branch": name, "over": ""}
    small = small_change(root, name, state)
    if small:
        return {**state, "label": small, "branch": name, "over": ""}
    last = state.get("branch")
    if last and state.get("label", "").startswith("[small]") and merged(root, last):
        return {**state, "label": "[done]" + state["label"][len("[small]"):]}
    after = label(root, last) if last else ""
    return {**state, "label": after} if after.startswith(("[done]", "[dropped]")) else state


def line_label(root: str, state: dict) -> str:
    """What the status line shows for this session."""
    now = advance(root, state)
    if now.get("label") in NO_ITEM:
        now = advance(root, {**now, "label": now.get("before", ""), "over": ""})
    return now.get("label", "")
