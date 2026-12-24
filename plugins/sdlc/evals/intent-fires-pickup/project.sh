#!/usr/bin/env bash
# The workspace of every case: a project that is set up for the process. Without a profile the plugin keeps out of the way.
set -euo pipefail
git init -q -b main . # the profile is looked for at the root of the repo
mkdir -p .claude docs/work src
echo '{"commands": {"test": "true"}, "paths": {"code": ["src/"]}}' > .claude/sdlc.json
echo '# Tasks: a small to-do app' > README.md
