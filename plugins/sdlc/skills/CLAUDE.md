# Writing the plugin's skills

Notes for working on the sdlc plugin's skills. They load while its source is edited, never for the plugin's users.

- **The frontmatter must parse as YAML.** Malformed frontmatter loads with empty metadata, so `allowed-tools` and
  `disable-model-invocation` are silently lost (seen: `argument-hint: [since ...] [...]` is a YAML flow sequence
  followed by junk). Quote any value that starts with `[` or `{` or contains `: `.
- **`allowed-tools` grants, it doesn't restrict**: listed tools run without a prompt while the skill is active.
  Restricting is `disallowed-tools`. (For an agent, `tools` does restrict.)
- **Name agents and skills with the plugin's prefix** in text Claude acts on: `sdlc:code-reviewer`, `/sdlc:verify`.
  The hooks see plugin agents by that name too (`agent_type`).
- **Plugin paths:** `${CLAUDE_PLUGIN_ROOT}` (and `${CLAUDE_SKILL_DIR}`) expand in a skill's body and `allowed-tools`, but
  aren't set in the Bash tool's environment. Commands meant to run without a prompt go in the plugin's `bin/` and are
  called by name (`sdlc-pr-status`).
- **Nothing project-specific:** commands, folders, ports and check names come from the project profile
  (`.claude/sdlc.json`, keys in the plugin's README); "the default branch", not `main`. A project's own lesson goes to
  its CLAUDE.md or rules; the plugin keeps the general version (a general rule with a project setting).
- **One question per message** in every skill that asks ("Questions" in `instructions.md`), and the gate replies from
  "Gates" in `instructions.md` (**Approve and start <next stage>** and **Approve**).
- After a change, `claude plugin validate plugins/sdlc`; after a changed description, the trigger tests
  (`claude plugin eval`).
