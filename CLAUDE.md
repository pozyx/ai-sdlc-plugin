# CLAUDE.md

The source of the `sdlc` Claude Code plugin (`plugins/sdlc/`) and its marketplace, `ai-sdlc` (`.claude-plugin/marketplace.json`).

## Commands

```bash
python3 plugins/sdlc/tests/test_hooks.py   # tests of the hooks and scripts; after every change to one
claude plugin validate plugins/sdlc        # after a change to a skill, an agent or a manifest
claude plugin validate .                   # the marketplace; after a change in .claude-plugin/
claude --plugin-dir plugins/sdlc           # try an edit; the installed copy, from GitHub, doesn't have it
```

## Rules

- **For any project:** nothing personal, nothing about one project, nothing tied to one technology. What differs between projects comes from the
  project profile (`.claude/sdlc.json`, described in `plugins/sdlc/README.md`).
- **This repo is public:** nothing from a private project goes into a file, an issue, a PR or a commit message.
- **Version:** users only get a change when `version` in `plugins/sdlc/.claude-plugin/plugin.json` changes. Each version gets a section in
  `CHANGELOG.md`, in words a user understands.
- **Mac job:** on a PR with a new version the check `ci` also waits for it. GitHub cancels it when no machine came in time: `gh run rerun <run id> --failed`.
- **Product docs:** the READMEs do the job of `docs/features.md` and `docs/user-guide.md`, which this repo doesn't have.
- Notes on hooks and skills: `plugins/sdlc/hooks/CLAUDE.md`, `plugins/sdlc/skills/CLAUDE.md`.

## Releases

By itself: merging a new `version` to `main` releases it, and users get it with their next plugin update. The merge's CI run then tags it `v<version>`. A merge without a new
`version` reaches nobody until the next one.

## Architecture

Skills run the stages, agents do delegated work, and hooks guard and inform. All of it is in `plugins/sdlc/`:

- `instructions.md`, `unattended.md`: the process text a session gets at its start (`unattended.md` for runs with nobody in the chat).
- `skills/`: one folder per command; `rules/`: details, added when a session touches a matching file.
- `agents/`: test writer, code reviewer, codebase explorer.
- `hooks/`: Python, standard library only, wired in `hooks.json`; settings through `sdlc_config.py`.
- `bin/`: scripts on the PATH while the plugin is on; `templates/`: files that `/sdlc:setup` copies into a project.
- `tests/`: the hook tests; `evals/`: does each skill start on the right prompts (costs usage, run by hand).
