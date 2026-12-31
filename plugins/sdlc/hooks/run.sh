#!/bin/sh
# Starts one of the hook scripts: run.sh <script.py>. In a project that isn't set up for the process, whatever goes wrong
# stays silent. In one that is, a guard that can't run must not wave the call through: exit 2 blocks it, and so does any
# other failure or a timeout, through `onFailure` in hooks.json (Claude Code 2.1.295 or newer).
script=$1
here=$(dirname "$0")

# The reviewer agent's limit holds in every project. The hook runs on every shell call, so look whose this one is; in the
# input a quote inside a text is escaped, so this can only be the key itself.
reviewer=
if [ "$script" = reviewer_git_only.py ]; then
  input=$(cat)
  case $input in *'"agent_type"'*\"sdlc:code-reviewer\"*) reviewer=yes ;; esac
  exec <<EOF
$input
EOF
fi

root=${CLAUDE_PROJECT_DIR:-.}
set_up() {
  [ -n "$reviewer" ] && return 0
  top=$(git -C "$root" rev-parse --show-toplevel 2>/dev/null) && root=$top
  [ -e "$root/.claude/sdlc.json" ] && return 0
  for ref in refs/remotes/origin/HEAD refs/remotes/origin/main refs/heads/main refs/remotes/origin/master refs/heads/master; do
    git -C "$root" cat-file -e "$ref:.claude/sdlc.json" 2>/dev/null && return 0
  done
  return 1
}

if command -v python3 >/dev/null 2>&1; then
  # In the background, so that this shell can pass on a signal; a foreground one would leave the hook running.
  # Through descriptor 3: a shell may give a background command an empty input.
  exec 3<&0
  # The trap comes first, or a signal right after the start would end this shell only.
  trap 'kill "$!" 2>/dev/null; exit 1' TERM INT HUP
  python3 "$here/$script" <&3 3<&- &
  wait "$!"
  code=$?
  [ "$code" -eq 0 ] && exit 0
  set_up || exit 0
  exit "$code"
fi

set_up || exit 0
missing="python3 isn't installed or not on the PATH, and the sdlc plugin's hooks need it (3.9 or newer)"
case $script in
  protect_paths.py | guard_bash.py | reviewer_git_only.py | review_gate.py)
    echo "$missing. Until it is there, this project's guards can't check anything, so the call is blocked. Tell the user." >&2
    exit 2 ;;
  session_context.py)
    echo "$missing. Tell the user first: until it is installed, the guards block file and shell calls in this project." ;;
esac
exit 0
