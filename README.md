# ai-sdlc-plugin

`sdlc` is a [Claude Code](https://code.claude.com) plugin for developing software with Claude and GitHub. It takes each piece of work from a GitHub
issue through small, approved stages: **intent → spec → plan → tests first → build → verify → review and merge**. A **retro** then improves the
process itself.

> **Not 1.0 yet.** It works and is in use, but known problems are still being fixed and the documentation isn't finished. Commands and settings may
> change until then.

## Install

In Claude Code, in the project you want to use it in:

```
/plugin marketplace add pozyx/ai-sdlc-plugin
/plugin install sdlc@ai-sdlc
```

Then run `/sdlc:setup`. In a project that isn't set up, the plugin does nothing but say so once per session.

It needs Claude Code 2.1.295 or newer, `git`, `python3` 3.9 or newer and the [GitHub CLI](https://cli.github.com) (`gh`, logged in), on Linux, macOS or Windows with WSL. Windows without WSL
is untested. GitHub is the only issue tracker it works with.

What it does and how to set it up: [plugins/sdlc/README.md](plugins/sdlc/README.md).

## Licence

[MIT](LICENSE)
