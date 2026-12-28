# The plugin's hooks

Notes for working on them; they load while the plugin's source is edited, never for its users.

## Guard hooks

- A guard hook catches **forgetting, not malice**: allow the simple form of a command, deny everything else, and list
  the known holes in the hook's docstring. A deny-list of bad spellings never ends.
- A reviewer finding another way to slip past is fixed only if it is a false denial (a good command blocked) or a real
  bug, not because it is one more spelling.

## Working on them

- Tests: `python3 plugins/sdlc/tests/test_hooks.py` (CI job `hook-tests`). A change to a hook or a `bin/` script gets a
  case there; the cases build their own throwaway repos and profiles, so they don't depend on this repo.
- A project without a profile, here or on the default branch, isn't set up: every hook stays silent there
  (`sdlc_config.set_up()`; `session_context.py` prints one line). Two exceptions: `reviewer_git_only.py`, whose limit
  belongs to that agent, wherever it runs, and the title `[setup]` in `phase_title.py`.
- `hooks.json` starts each script through `run.sh`, which handles a missing `python3`. A guard also gets
  `"onFailure": "block"`, so a crash or a time-out blocks the call.
- Project settings come only from the profile (`.claude/sdlc.json`), through `sdlc_config.py`. A profile that can't be
  read makes a guard ask or deny, never allow.
- A hook runs from wherever the plugin is installed: it finds the plugin's files from `__file__`
  (`sdlc_config.PLUGIN_ROOT`) and the work from the event's `cwd` (`worktree.py`), never from the current directory.
- Plugin agents reach hooks as `<plugin>:<agent>` (`sdlc_config.agent()`); their own frontmatter hooks are ignored, so
  an agent's hook goes in `hooks.json` and checks `agent_type`.
