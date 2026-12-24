# CLAUDE.md

The source of the `sdlc` Claude Code plugin (`plugins/sdlc/`) and its marketplace, `ai-sdlc` (`.claude-plugin/marketplace.json`).

```bash
python3 plugins/sdlc/tests/test_hooks.py   # tests of the hooks and scripts; after every change to one
claude plugin validate plugins/sdlc        # after a change to a skill, an agent or a manifest
```

- **For any project:** nothing personal, nothing about one project, nothing tied to one technology. What differs between projects comes from the
  project profile (`.claude/sdlc.json`, described in `plugins/sdlc/README.md`).
- **This repo is public:** nothing from a private project goes into a file, an issue, a PR or a commit message.
- **Version:** users only get a change when `version` in `plugins/sdlc/.claude-plugin/plugin.json` changes.
- Notes on hooks and skills: `plugins/sdlc/hooks/CLAUDE.md`, `plugins/sdlc/skills/CLAUDE.md`.
