# Contributing

Ideas and bug reports are welcome as [issues](https://github.com/pozyx/ai-sdlc-plugin/issues/new/choose). `/sdlc:retro` can draft one from your own project. This repository
is public: leave out names, code, paths and links from your project.

## A change

1. For anything bigger than a small fix, open an issue first, so that nobody works for nothing.
2. Fork the repository and make a branch. You don't need the process or a `docs/work/` folder for a contribution.
3. Try your copy: `claude --plugin-dir <path to your clone>/plugins/sdlc` in a project of yours.
4. Run the checks:

   ```bash
   python3 plugins/sdlc/tests/test_hooks.py   # Python 3.9 or newer, nothing to install
   claude plugin validate plugins/sdlc
   claude plugin validate .
   ```

5. Open a PR. Say what changes, why, and how you checked it. Leave `version` and `CHANGELOG.md` alone: the maintainer raises the version and writes the entry at the release.

PRs from forks get no automatic review by Claude, because GitHub gives them no secrets. The maintainer reviews them.

## What fits

- **For any project:** nothing personal, nothing about one project, nothing tied to one technology. What differs between projects belongs in the project profile.
- **Hooks** use only Python's standard library, run on Python 3.9, and come with test cases for what they stop and what they let through.
- **Text for Claude** costs context in every session: the shortest wording that works. Details belong in a file that is read only when needed.
- **A change in behaviour** also changes [the front page](README.md) or [the reference](plugins/sdlc/README.md), wherever it is described.

Notes on how the parts work: [CLAUDE.md](CLAUDE.md), [hooks](plugins/sdlc/hooks/CLAUDE.md), [skills](plugins/sdlc/skills/CLAUDE.md).

By contributing you agree that your change is published under the [MIT licence](LICENSE).
