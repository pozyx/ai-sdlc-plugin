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

Choose the **project** or **local** scope: for now the plugin also acts in projects that aren't set up for it. Then run `/sdlc:setup`.

It needs `git`, `python3` and the [GitHub CLI](https://cli.github.com) (`gh`, logged in), on Linux, macOS or Windows with WSL. Windows without WSL
is untested. GitHub is the only issue tracker it works with.

What it does and how to set it up: [plugins/sdlc/README.md](plugins/sdlc/README.md).

## Licence

[MIT](LICENSE)
