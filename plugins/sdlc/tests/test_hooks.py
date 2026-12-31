#!/usr/bin/env python3
"""Regression cases for the sdlc plugin's hooks and scripts: python3 plugins/sdlc/tests/test_hooks.py

Self-contained: the cases build throwaway git repos with their own project profile (.claude/sdlc.json), so they don't
depend on the repo the plugin is developed in. Claude Code's config folder (CLAUDE_CONFIG_DIR) and the plugin's data
folder (CLAUDE_PLUGIN_DATA) point at throwaway folders too.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.dirname(HERE)
HOOKS = os.path.join(PLUGIN, "hooks")
BIN = os.path.join(PLUGIN, "bin")
WORKERS = min(8, (os.cpu_count() or 2) * 2)  # the cases mostly wait for the hooks they start
REVIEWER = "sdlc:code-reviewer"
SEALED = "docs/.sealed"

TMP = tempfile.TemporaryDirectory()
BASE = os.path.realpath(TMP.name)
CONFIG = os.path.join(BASE, "claude-config")
os.makedirs(CONFIG)
ENV = {**{k: v for k, v in os.environ.items() if k != "SDLC_UNATTENDED"}, "CLAUDE_CONFIG_DIR": CONFIG,
       "CLAUDE_PLUGIN_DATA": os.path.join(BASE, "plugin-data")}
sys.path.insert(0, HOOKS)


def git(cwd, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr}{r.stdout}")
    return r.stdout.strip()


def write(root, rel, content):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(content)
    return path


def make_repo(name, profile=None, branch="main"):
    root = os.path.join(BASE, name)
    os.makedirs(root)
    git(root, "init", "-q", "-b", branch)
    git(root, "commit", "-q", "--allow-empty", "-m", "x")
    if profile is not None:
        write(root, ".claude/sdlc.json", profile if isinstance(profile, str) else json.dumps(profile))
    return root


def run(script, event, project, env=None):
    return subprocess.run([sys.executable, os.path.join(HOOKS, script)], capture_output=True, text=True,
                          input=event if isinstance(event, str) else json.dumps(event),
                          env={**ENV, "CLAUDE_PROJECT_DIR": project, **(env or {})})


def decision(out):
    return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else None


def context(out):
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""


REPO = make_repo("repo", {"sealedPaths": [SEALED], "protectedPaths": ["src/Generated"]})
BARE = make_repo("bare")  # no profile
BROKEN = make_repo("broken", "not json")
WRONG = make_repo("wrong", {"sealedPaths": SEALED})  # a string, not a list
SEARCH_REPO = make_repo("search", {"sealedPaths": ["data/private"]})
write(SEARCH_REPO, "data/private/a.md", "x")
write(SEARCH_REPO, "data/open/b.md", "x")
write(SEARCH_REPO, "src/a.cs", "x")
PLUG = os.path.join(BASE, "plug")  # an installed-looking plugin outside any repo
write(PLUG, ".claude-plugin/plugin.json", '{"name": "sdlc"}')
write(PLUG, "bin/sdlc-x", "#!/bin/sh\n")
write(PLUG, "hooks/x.py", "")

BASH = [
    ("rm -rf bin", "deny"), ("rm -fr bin", "deny"), ("rm -r -f bin", "deny"), ("rm --recursive --force x", "deny"),
    ("cd src && rm -Rf obj", "deny"), ("rm -r obj", None), ("rm file.txt", None),
    ("git push origin main --force", "deny"), ("git push -f", "deny"), ("git push origin +main", "deny"),
    ("git push --force-with-lease", None), ("git push -u origin feat/hooks", None),
    ("git status && git reset --hard HEAD~1", "deny"), ("git reset --soft HEAD~1", None),
    ("git clean -fd", "ask"), ("git checkout -- .", "ask"), ("git restore .", "ask"), ("git checkout main", None),
    ("cat docs/.sealed/notes.md", "deny"), ("echo x > docs/.sealed/a.md", "deny"),
    ("ls -R docs | grep -v '^docs/.sealed'", "deny"),
    ("echo '# x' >> .github/workflows/ci.yml", "ask"), ("sed -i 's/a/b/' .github/workflows/ci.yml", "ask"),
    ("cat .github/workflows/ci.yml", None), ("ls .github/workflows", None),
    # Only a write to the folder asks; reading it with a redirect elsewhere doesn't.
    ("grep -n claude .github/workflows/review.yml 2>/dev/null", None),
    ("cat .github/workflows/ci.yml > /tmp/ci.txt", None), ("cat .github/workflows/ci.yml >&2", None),
    ("cp .github/workflows/ci.yml /tmp/x", None), ("cp /tmp/x .github/workflows/ci.yml", "ask"),
    ("echo x > \".github/workflows/ci.yml\"", "ask"), ("echo x &>.github/workflows/ci.yml", "ask"),
    ("echo x | tee -a .github/workflows/ci.yml", "ask"), ("rm .github/workflows/ci.yml", "ask"),
    ("cd .github/workflows && echo x > ci.yml", "ask"), ("cd .github/workflows && ls 2>/dev/null", None),
    ("git checkout main -- .github/workflows/ci.yml", "ask"),
    # The plugin's bin/ scripts run without a prompt, so changing them asks; running them doesn't.
    ("echo x >> plugins/sdlc/bin/sdlc-pr-status", "ask"), ("chmod +x plugins/sdlc/bin/sdlc-pr-status", "ask"),
    ("sed -i 's/a/b/' plugins/sdlc/bin/sdlc-pr-status", "ask"), ("plugins/sdlc/bin/sdlc-pr-status 34 2>&1", None),
    ("sdlc-pr-status 34 2>&1", None), ("sdlc-retro-gather 2026-12-01", None),
    # Review of that change: writes behind a wrapper, a variable target, cp -t, a partial cd.
    ("ls .github/workflows | xargs rm", "ask"), ("ls .github/workflows | xargs -I {} rm {}", "ask"),
    ("find .github/workflows -name '*.yml' -delete", "ask"), ("find plugins/sdlc/bin -exec chmod -x {} +", "ask"),
    ("find .github/workflows -name '*.yml'", None),
    ("bash -c \"rm .github/workflows/ci.yml\"", "ask"), ("sh -c 'echo x > plugins/sdlc/bin/sdlc-a'", "ask"),
    ("FOO=1 rm .github/workflows/ci.yml", "ask"), ("sudo rm .github/workflows/ci.yml", "ask"),
    ("env -u X rm plugins/sdlc/bin/sdlc-a", "ask"), ("nohup tee plugins/sdlc/bin/sdlc-a", "ask"),
    ("time cp x .github/workflows/ci.yml", "ask"), ("timeout 5 cp x .github/workflows/ci.yml", "ask"),
    ("git -C . checkout -- .github/workflows/ci.yml", "ask"), ("git -C . log -- .github/workflows", None),
    ("f=.github/workflows/ci.yml; echo x > $f", "ask"), ("f=plugins/sdlc/bin/sdlc-a; rm \"$f\"", "ask"),
    ("echo x > $HOME/notes.txt", None),
    ("cp -t .github/workflows ci.yml", "ask"), ("cp --target-directory=plugins/sdlc/bin a.sh", "ask"),
    ("cd plugins/sdlc && echo x > bin/sdlc-a", "ask"), ("cd .github && rm workflows/ci.yml", "ask"),
    ("cd plugins/sdlc && cat bin/sdlc-pr-status > /tmp/x", None),
    # The profile sets these guards, so changing it asks; reading it doesn't.
    ("echo '{}' > .claude/sdlc.json", "ask"), ("cd .claude && sed -i s/a/b/ sdlc.json", "ask"),
    ("cat .claude/sdlc.json", None),
    # protectedPaths from the profile.
    ("echo x > src/Generated/a.cs", "ask"), ("cat src/Generated/a.cs", None),
    # An installed copy of a plugin is replaced on update: writing into it is denied, reading it is fine.
    ("echo x > ~/.claude/plugins/cache/ai-sdlc/sdlc/0.1.0/hooks/x.py", "deny"),
    (f"cp a {CONFIG}/plugins/cache/m/p/1/x", "deny"), ("sed -i s/a/b/ ~/.claude/plugins/marketplaces/m/x.json", "deny"),
    ("cat ~/.claude/plugins/cache/m/p/1/hooks/x.py", None),
    # Wrappers don't hide the deny rules either, and a sealed path wins over an ask.
    ("sudo rm -rf bin", "deny"), ("bash -c 'git reset --hard'", "deny"),
    ("echo x > .github/workflows/ci.yml; cat docs/'.sea''led'/x.md", "deny"),
    ("dotnet build && dotnet test", None), ("echo \"rm -rf is dangerous\"", None),
    # Text is not a command: quoted heredoc bodies and single quotes are never executed.
    ("cat >> notes.md <<'EOF'\n- caught `rm -fr` and `git reset --hard`\nEOF", None),
    ("cat >> notes.md <<\"EOF\"\n- caught `rm -fr`\nEOF\ndotnet test", None),
    ("echo 'use `rm -rf` with care'", None),
    ("git commit -m 'Guard: deny git push --force'", None),
    # ...but substitutions that do run are still checked.
    ("echo \"$(rm -rf bin)\"", "deny"), ("echo `git reset --hard`", "deny"),
    ("cat <<EOF\n$(rm -rf bin)\nEOF", "deny"),
    ("cat > x <<'EOF'\nharmless\nEOF\nrm -rf bin", "deny"),
    ("git status\ngit reset --hard", "deny"),
    # Quote splitting: bash joins the pieces before the command runs.
    ("cat docs/'.sea''led'/x.md", "deny"), ("cat docs/.sea\\led/x.md", "deny"), ("cat docs/\".sea\"led/x.md", "deny"),
    ("cd docs && cat .sealed/x.md", "deny"),
    # Ordinary spellings: git's global options, a full path, shell keywords, long options, lines that go on.
    ("git -C sub push --force", "deny"), ("git -c user.name=x push -f", "deny"), ("git -C sub reset --hard", "deny"),
    ("git --git-dir=x/.git push origin +main", "deny"), ("git push --mirror", "deny"), ("git clean --force -d", "ask"),
    ("git -C sub checkout .", "ask"), ("git -C sub push -u origin x", None), ("/bin/rm -rf x", "deny"),
    ("/usr/bin/git push -f", "deny"), ("/usr/bin/sudo /bin/rm -rf x", "deny"), ("if true; then rm -rf x; fi", "deny"),
    ("for d in a b; do rm -rf $d; done", "deny"), ("while true; do git push -f; done", "deny"), ("! rm -rf x", "deny"),
    ("clean() { rm -rf x; }", "deny"), ("(cd x); rm -rf y", "deny"), ("bash -lc 'rm -rf x'", "deny"),
    ("find . -name obj -exec rm -rf {} +", "deny"), ("find . -name obj | xargs rm -rf", "deny"),
    ("git push \\\n  --force", "deny"), ("rm \\\n  -rf x", "deny"), ("echo a#b; rm -rf x", "deny"),
    ("ls # then rm -rf x", None), ("ls # don't; rm -rf x", None), ("git commit -m 'one\nrm -rf two\nthree'", None),
    ("git commit -m \"one\nrm -rf two\"", None), ("echo don't\nrm -rf x", "deny"),
    # Uncommitted or unmerged work that would be gone: asks, doesn't deny.
    ("git stash clear", "ask"), ("git stash drop", "ask"), ("git stash drop stash@{1}", "ask"), ("git -C sub stash clear", "ask"),
    ("git stash", None), ("git stash pop", None), ("git stash list", None), ("git stash push -m clear", None),
    ("git branch -D x", "ask"), ("git branch -d --force x", "ask"), ("git branch --delete --force x", "ask"), ("git branch -df x", "ask"),
    ("cd sub && git branch -D x y", "ask"), ("git branch -d x", None), ("git branch --list 'D*'", None), ("git branch -a", None),
    ("git checkout -- src/a.cs", "ask"), ("git checkout HEAD -- src/a.cs", "ask"), ("git checkout -b x", None), ("git checkout x --", None),
    ("git restore src/a.cs", "ask"), ("git restore --source=HEAD~1 src/a.cs", "ask"), ("git restore --staged --worktree src/a.cs", "ask"),
    ("git restore -SW src/a.cs", "ask"), ("git restore --staged src/a.cs", None), ("git restore -S src/a.cs", None),
    ("git push origin --delete x", "ask"), ("git push -d origin x", "ask"), ("git push origin :x", "ask"),
    ("git checkout -f main", "ask"), ("git switch --discard-changes main", "ask"), ("git switch -f main", "ask"), ("git switch main", None),
    # A question never hides a denial further on.
    ("git stash drop && git reset --hard", "deny"), ("git restore x; rm -rf y", "deny"), ("git clean -fd && git push --force", "deny"),
    ("echo x > .github/workflows/ci.yml; rm -rf y", "deny"), ("git push origin HEAD:x", None), ("git push --dry-run origin x", None), ("git push --force origin :x", "deny"),
    # A redirection after the target doesn't hide it.
    ("cp /tmp/x .github/workflows/ci.yml 2>/dev/null", "ask"), ("cp .github/workflows/ci.yml /tmp/x 2>/dev/null", None),
    # Reading an installed copy, or a plugin's data folder, isn't a write into it.
    ("cp ~/.claude/plugins/data/m/x.json /tmp/x", None),
    ("S=/tmp/s; cp ~/.claude/plugins/data/m/x $S/x; cat ~/.claude/plugins/cache/m/p/1/y > $S/y", None),
    ("T=~/.claude/plugins/cache/m/p/1; cp $T/a.md docs/", None), ("sed 's/a/b/' ~/.claude/plugins/cache/m/p/1/a > \"$HOME/a\"", None),
    ("cd ~/.claude/plugins/cache/m && cp a /tmp/a", None), ("find ~/.claude/plugins/cache -name x -exec grep y {} +", None),
    ("(cd ~/.claude/plugins/cache/m && ls); touch lib/x", None), ("(cd ~/.claude/plugins/cache/m && rm x); ls", "deny"),
    ("(cd ~/.claude/plugins/cache/m; (cd /tmp && ls); rm x)", "deny"), ("N=$(cd ~/.claude/plugins/cache/m && ls | wc -l); touch x", None),
    ("case $x in a) cd ~/.claude/plugins/cache/m; rm y ;; esac", "deny"),
    ("S=$PWD; cd ~/.claude/plugins/cache/m && cp a.md $S/", None), ("out=$(pwd); cd ~/.claude/plugins/cache/m && cp f \"$out/\"", None),
    ("cd ~/.claude/plugins/cache/m && cp /tmp/a $PWD/a", "deny"), ("cd ~/.claude/plugins/cache/m && S=$PWD; cp /tmp/a $S/a", "ask"),
    ("T=~/.claude/plugins/cache/m/p/1; cp a $T/x", "deny"), ("cd ~/.claude/plugins/cache/m && cp /tmp/a a", "deny"),
    ("find ~/.claude/plugins/cache -name x -delete", "deny"), ("find ~ -path '*/.claude/plugins/cache/*' -delete", "deny"),
    ("find . -path './.github/workflows/*' -delete", "ask"), ("find . -path '*/.github/workflows/*' -exec rm {} +", "ask"),
    ("find . -path '*/.github/workflows/*' -exec grep x {} +", None), ("find ~/.claude/plugins/cache -name x -exec rm {} +", "deny"),
    # Can't tell where it goes: of a copy only the target counts, of anything else every name in the command.
    ("cp ~/.claude/plugins/cache/m/a $UNKNOWN_PLACE/a", None), ("mv ~/.claude/plugins/cache/m/a $UNKNOWN_PLACE/a", "deny"),
    ("ls ~/.claude/plugins/cache/m; cp a $UNKNOWN_PLACE/a", "ask"),
    # The everyday commands at a gate: the approval is recorded with sed, and the next template is read. `$` in what sed replaces is no path.
    ("sed -i 's/^Status: draft$/Status: approved by A on 2026-12-28 (in chat)/' docs/work/4-tags/spec.md && cat ~/.claude/plugins/cache/m/sdlc/1/skills/plan-work/template.md", None),
    ("sed -i '' 's/^Status: draft$/Status: approved/' docs/work/4-tags/spec.md && cat ~/.claude/plugins/cache/m/sdlc/1/x.md", None),
    ("sed -i.bak -e 's/draft$/approved/' -e '$d' docs/work/4-tags/spec.md; cat ~/.claude/plugins/cache/m/sdlc/1/x.md", None),
    ("sed -i 's/draft$/approved/' docs/work/4-tags/plan.md && git add docs/work/4-tags && git commit -m 'Plan approved' && cat ~/.claude/plugins/cache/m/sdlc/1/x.md", None),
    ("sed -i \"s/^Status: draft/Status: approved on $(date +%F)/\" docs/work/4-tags/spec.md && cat ~/.claude/plugins/cache/m/sdlc/1/x.md", None),
    ("sed -i 's/on: push$/on: x/' .github/workflows/ci.yml", "ask"), ("sed -i -e 's/a$/b/' -- .github/workflows/ci.yml", "ask"),
    ("sed -i '' 's/a$/b/' .github/workflows/ci.yml", "ask"), ("sed -i 's/a$/b/' ~/.claude/plugins/cache/m/x", "deny"), ("sed -Ei 's/a$/b/' src/Generated/a.cs", "ask"),
    ("sed -i 's/a/b/' $F; cat .github/workflows/ci.yml", "ask"),
    ("sed -i .bak 's/a$/b/' src/Generated/a.cs", "ask"),
    # The command says itself where its temp folder is.
    ("export TMPDIR=.github/workflows; f=$(mktemp); cat x > \"$f\"", "ask"), ("TMPDIR=src/Generated; S=$(mktemp -d); cp a $S/", "ask"),
    # sed's own `w` writes a file, with or without -i.
    ("sed -i 's/a/b/w src/Generated/a.cs' notes.md", "ask"), ("sed -n 's/a/b/gw src/Generated/a.cs' notes.md", "ask"), ("sed -n '/a/w .github/workflows/ci.yml' notes.md", "ask"),
    ("sed -n -e '/^x$/,$ w src/Generated/a.cs' notes.md", "ask"), ("sed -n 'w src/Generated/a.cs' notes.md", "ask"), ("sed -n '/a/w /tmp/x' src/Generated/a.cs", None),
    ("sed -n 's/a/b/w ~/.claude/plugins/cache/m/x' notes.md", "deny"),
    # A copy into a scratch folder, protected files among what is copied.
    ("S=$(mktemp -d) && cp -r src/Generated \"$S/\"", None), ("S=`mktemp -d`; cp -r src/Generated .github/workflows $S", None),
    ("S=$(mktemp -d /tmp/try.XXXXXX); cp -r src/Generated $S; rm $S/src/Generated/a.cs", None), ("cp -r src/Generated $SCRATCH/", None),
    ("S=$(mktemp -d); cd $S && cp -r src/Generated . && touch a", None), ("S=\"$(mktemp -d -t try)\"; rsync -a --exclude node_modules ./ $S/ && cat src/Generated/a.cs", None),
    ("S=$(mktemp -d); cp -r src/Generated $S/ && echo x > $S/notes", None), ("install -m 644 src/Generated/a.cs $D/a.cs", None),
    ("S=$(mktemp -d); cp $S/a.cs src/Generated/a.cs", "ask"), ("cp -t src/Generated a.cs", "ask"), ("cp -t src/Generated $S/a.cs", "ask"),
    ("S=$(mktemp -d); S=src/Generated; cp a.cs $S/", "ask"), ("S=/tmp/x; S=.github/workflows; cp ci.yml $S", "ask"),
    ("S=/tmp/x; S=.claude; cp x $S/sdlc.json", "ask"), ("S=.claude; cp x $S/sdlc.json; S=/tmp/x", "ask"), ("S=src; S=/tmp/x; echo a > ${S}/Generated/a.cs", "ask"),
    ("A=/tmp; A=src; B=x; B=Generated; touch $A/$B/a.cs", "ask"), ("S=/tmp/x; S=/tmp/y; cp x $S/sdlc.json", None),
    ("P=~/.claude/plugins/cache/m/p; ls $P; P=/tmp/x; mkdir -p $P", "ask"),  # may be the installed copy: no reason to refuse
    ("S=$(mktemp -d src/Generated/XXXX); cp a $S/", "ask"), ("S=src/Generated; cp a.cs $S/", "ask"), ("cp a.cs $S/src/Generated/", "ask"),
    ("cp src/Generated/a.cs /tmp/x; echo x > $OUT", "ask"),
    # Verify throws its scratch checkout away, it doesn't undo the change in it.
    ("git worktree remove --force /tmp/x/control", None),
    ("rm -r tmp && cd .github/workflows && ls", None), ("cd .github/workflows && rm ci.yml", "ask"),  # only an earlier cd counts
    # Names count as whole path segments.
    ("echo x > src/GeneratedNot/a.cs", None), ("echo x > docs/.github/workflows-notes.md", None),
]
# A search from above, or a wildcard, that would run into a sealed path which is there (SEARCH_REPO).
BASH_SEARCH = [
    ("grep -r x data", "deny"), ("grep -rn x .", "deny"), ("grep -r x", "deny"), ("grep --recursive x data", "deny"),
    ("grep -r -A 3 x", "deny"), ("rg x", "deny"), ("rg -n x data", "deny"), ("rg -e x data", "deny"), ("git grep x", "deny"),
    ("find .", "deny"), ("find data -name '*.md'", "deny"), ("find", "deny"), ("ls -R", "deny"), ("tree", "deny"),
    ("cd data && grep -r x .", "deny"), ("cd data && ls -R", "deny"), ("cat data/*", "deny"), ("cat data/*/a.md", "deny"),
    ("head data/[p]rivate/a.md", "deny"), ("D=data; grep -r x $D", "deny"), ("grep -r x d*", "deny"), ("fd x", "deny"),
    ("grep -rE 'pat' src", None), ("grep -r -E x src", None), ("grep -rne pat src", None), ("fd -e md . src", None), ("rg -tpy x src", None),
    ("grep -rne pat", "deny"), ("grep -rE pat data", "deny"), ("rg --files-with-matches x", "deny"), ("rg --files src", None),
    ("fd -e md", "deny"), ("grep -r x src", None), ("grep -rn data src", None), ("rg data src", None), ("rg -A 3 x src", None), ("grep x src/a.cs", None),
    ("find src -name '*.cs'", None), ("find . -maxdepth 1", None), ("find . -maxdepth 2", "deny"), ("ls", None), ("ls data", None),
    ("grep -r x {src,data}", "deny"), ("rg x {src,data}", "deny"), ("cat {src,data}/*/*", "deny"), ("cat {src,data}/private/a.md", "deny"),
    ("cat data/{open,private}/a.md", "deny"), ("ls -R {src,data}", "deny"), ("find {src,data} -name x", "deny"), ("cat d{ata,oc}/*/*", "deny"),
    ("grep -r x {src,lib}", None), ("cat {src,data/open}/*", None), ("cat data/{open,other}/b.md", None), ("grep -rE 'a{1,2}' src", None),
    # A wildcard folder counts only when it can match the way to the sealed path.
    ("grep -rn x data/*.md", None), ("rg x data/*.md", None), ("grep -rn x ./data/*.md", None), ("rg x data/[a-o]*", None),
    ("grep -rn x data/*.{md,txt}", None), ("cd data && grep -rn x *.md", None), ("grep -rn x *.md", None),
    ("grep -rn x data/*", "deny"), ("rg x data/*", "deny"), ("grep -rn x data/pri*", "deny"), ("rg x data/[^x]*", "deny"),
    ("grep -rn x data/**/*.md", "deny"), ("grep -rn x *", "deny"), ("cd data && rg x *", "deny"), ("grep -rn x */../data", "deny"),
    ("grep -rn x data/*.md data", "deny"), ("cd src && grep -r x .", None), ("(cd src && ls); grep -r x .", "deny"), ("(cd data && ls); grep -r x src", None), ("tree -L 1", None), ("cat src/*", None), ("echo '*' \"data/*\"", None),
    ("grep -r 'x.*' src", None), ("echo x | grep x", None), ("find data/open", None), ("cat data/*.md", None),
]
SEARCH = [
    ("Grep", {"pattern": "x"}, "deny"), ("Grep", {"pattern": "x", "path": "data"}, "deny"),
    ("Grep", {"pattern": "x", "path": "src"}, None), ("Grep", {"pattern": "x", "path": "src/a.cs"}, None),
    ("Glob", {"pattern": "**/*.md"}, "deny"), ("Glob", {"pattern": "**/*", "path": "data"}, "deny"),
    ("Glob", {"pattern": "data/*"}, "deny"), ("Glob", {"pattern": "src/**/*.cs"}, None), ("Glob", {"pattern": "*.md"}, None),
    ("Glob", {"pattern": "**/*.cs", "path": "src"}, None), ("Glob", {"pattern": "{src,data}/**"}, "deny"),
    ("Glob", {"pattern": "{src,data}/*/*"}, "deny"), ("Glob", {"pattern": "data/{open,private}/*"}, "deny"),
    ("Glob", {"pattern": "{src,lib}/**/*.{cs,md}"}, None), ("Glob", {"pattern": "data/open/*.{md,txt}"}, None),
]
# Without a profile the project isn't set up: nothing is guarded. A profile that can't be used makes every command ask (fail closed).
BASH_PROFILES = [
    (BARE, "cat docs/.sealed/x.md", None), (BARE, "echo x > .github/workflows/ci.yml", None),
    (BARE, "rm -rf bin", None), (BROKEN, "git status", "ask"), (WRONG, "git status", "ask"),
]
REVIEWER_CASES = [
    ("git diff main...HEAD", None), ("git diff --stat origin/main", None), ("git log --oneline -10", None),
    ("git show HEAD:src/App/Program.cs", None), ("git status --short", None), ("git merge-base main HEAD", None),
    ("git diff main -- src/App/Services/OrderService.cs", None),
    # Globs dodge the sealed-path text check; some options read any file.
    ("git diff main -- 'src/App/Services/*.cs'", "deny"), ("git ls-files 'docs/.sea*'", "deny"),
    ("git ls-files docs/.seal?d", "deny"), ("git diff main -- 'docs/.seal[e]d/'", "deny"),
    ("git diff --no-index /dev/null /etc/hostname", "deny"), ("git blame --contents /etc/hostname x", "deny"),
    ("git blame --contents=/etc/hostname x", "deny"),
    ("git show main:docs/'.sea''led'/x.md", "deny"), ("git show main:docs/.sea\\led/x.md", "deny"),
    ("git show main:docs/\".sea\"led/x.md", "deny"),
    # blame accepts abbreviated options (--cont= reads any file); diff -O reads an order file.
    ("git blame --cont=/etc/hostname README.md", "deny"), ("git blame README.md", "deny"),
    ("git diff -O/etc/hostname main", "deny"), ("git diff -O /etc/hostname main", "deny"),
    ("git commit -m x", "deny"), ("git checkout main", "deny"), ("git push", "deny"), ("git branch -D x", "deny"),
    ("git -c core.pager=sh diff", "deny"), ("git diff --output=x.patch", "deny"), ("git diff --ext-diff", "deny"),
    ("git diff | head", "deny"), ("git log > log.txt", "deny"), ("git status && rm x", "deny"),
    ("git show $(echo HEAD)", "deny"), ("cat src/App/Program.cs", "deny"), ("dotnet test", "deny"),
    ("git show main:docs/.sealed/notes.md", "deny"), ("git", "deny"),
]
# The hook acts only for the plugin's reviewer (plugin agents are `<plugin>:<agent>`).
REVIEWER_SCOPE = [
    (None, REPO, "cat src/a.cs", None), ("code-reviewer", REPO, "cat src/a.cs", None),
    ("sdlc:test-writer", REPO, "dotnet test", None), ("Explore", REPO, "rm x", None),
    (REVIEWER, BARE, "git show main:docs/.sealed/x.md", None), (REVIEWER, BROKEN, "git status", "deny"),
]
EDIT = [
    ("Edit", {"file_path": "docs/.sealed/notes.md"}, "deny"),
    ("Write", {"file_path": f"{REPO}/.github/workflows/ci.yml"}, "ask"),
    ("Edit", {"file_path": "src/../docs/.sealed/new.md"}, "deny"), ("Edit", {"file_path": "src/Program.cs"}, None),
    ("Write", {"file_path": "/tmp/x.txt"}, None), ("Edit", {"file_path": ".claude/sdlc.json"}, "ask"),
    ("Edit", {"file_path": "src/Generated/a.cs"}, "ask"),
    ("Edit", {"file_path": f"{CONFIG}/plugins/cache/m/sdlc/0.1.0/hooks/x.py"}, "deny"),
    ("Write", {"file_path": f"{CONFIG}/plugins/marketplaces/m/.claude-plugin/marketplace.json"}, "deny"),
    ("Write", {"file_path": f"{PLUG}/bin/sdlc-x"}, "ask"), ("Edit", {"file_path": f"{PLUG}/hooks/x.py"}, None),
    ("NotebookEdit", {"notebook_path": "docs/.sealed/n.ipynb"}, "deny"),
    # Sealed paths are closed for reading too; the rest reads as usual.
    ("Read", {"file_path": "docs/.sealed/x.md"}, "deny"), ("Read", {"file_path": "src/a.cs"}, None),
    ("Read", {"file_path": ".claude/sdlc.json"}, None), ("Read", {"file_path": f"{CONFIG}/plugins/cache/m/p/1/x"}, None),
    ("Grep", {"pattern": "x", "path": "docs/.sealed"}, "deny"), ("Grep", {"pattern": "x", "path": "docs", "glob": ".sealed/**"}, "deny"),
    ("Grep", {"pattern": "TODO", "path": "src"}, None), ("Grep", {"pattern": "TODO"}, None),
    ("Glob", {"pattern": "**/.sealed/*"}, "deny"), ("Glob", {"pattern": "*", "path": "docs/.sealed"}, "deny"),
    ("Glob", {"pattern": "docs/*.md"}, None),
    # MultiEdit is an edit tool like the others.
    ("MultiEdit", {"file_path": "docs/.sealed/x.md", "edits": [{"old_string": "a", "new_string": "b"}]}, "deny"),
    ("MultiEdit", {"file_path": ".claude/sdlc.json", "edits": [{"old_string": "a", "new_string": "b"}]}, "ask"),
    ("MultiEdit", {"file_path": "src/a.cs", "edits": [{"old_string": "a", "new_string": "b"}]}, None),
]
EDIT_PROFILES = [
    (BARE, "Edit", {"file_path": "docs/.sealed/x.md"}, None), (BARE, "Edit", {"file_path": ".github/workflows/ci.yml"}, None),
    (BROKEN, "Read", {"file_path": "src/a.cs"}, "ask"), (WRONG, "Edit", {"file_path": "src/a.cs"}, "ask"),
]


def guard_cases():
    def bash(root, cmd):
        return decision(run("guard_bash.py", {"cwd": root, "tool_name": "Bash", "tool_input": {"command": cmd}}, root).stdout)

    with ThreadPoolExecutor(WORKERS) as pool:
        for (cmd, want), got in zip(BASH, pool.map(lambda c: bash(REPO, c[0]), BASH)):
            yield got == want, f"{str(got):5} Bash  {cmd}"
        for (cmd, want), got in zip(BASH_SEARCH, pool.map(lambda c: bash(SEARCH_REPO, c[0]), BASH_SEARCH)):
            yield got == want, f"{str(got):5} Bash  (sealed data/private) {cmd}"
    for root, cmd, want in BASH_PROFILES:
        got = decision(run("guard_bash.py", {"cwd": root, "tool_name": "Bash", "tool_input": {"command": cmd}}, root).stdout)
        yield got == want, f"{str(got):5} Bash  ({os.path.basename(root)} profile) {cmd}"
    # The question says which path it is about, and in what place the guard can't tell where the command writes.
    for cmd, wanted in [("cd .github/workflows && echo x > ci.yml", [".github/workflows/ci.yml", "secrets"]), ("rm src/Generated/a.cs", ["src/Generated/a.cs", "protectedPaths"]),
                        ("F=src/Generated/a.cs; rm $F", ["src/Generated/a.cs"]), ("ls src/Generated; echo x > $OUT", ["src/Generated", "$OUT"]),
                        ("echo x > ~/.claude/plugins/cache/m/x", [".claude/plugins/cache/m/x"]), ("ls ~/.claude/plugins/cache/m; rm $F", [".claude/plugins/cache/m", "$F"])]:
        out = run("guard_bash.py", {"cwd": REPO, "tool_name": "Bash", "tool_input": {"command": cmd}}, REPO).stdout
        reason = json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"] if out.strip() else ""
        yield all(w in reason for w in wanted), f"      Bash  the reason names {' and '.join(wanted)}: {cmd}"
    for tool, tool_input, want in SEARCH:
        got = decision(run("protect_paths.py", {"cwd": SEARCH_REPO, "tool_name": tool, "tool_input": tool_input}, SEARCH_REPO).stdout)
        yield got == want, f"{str(got):5} {tool:5} (sealed data/private) {json.dumps(tool_input)}"
    got = decision(run("guard_bash.py", {"cwd": f"{SEARCH_REPO}/data", "tool_name": "Bash", "tool_input": {"command": "cat */a.md"}}, SEARCH_REPO).stdout)
    yield got == "deny", f"{str(got):5} Bash  (session in data/) cat */a.md"
    for cmd, want in REVIEWER_CASES:
        event = {"cwd": REPO, "tool_name": "Bash", "agent_type": REVIEWER, "tool_input": {"command": cmd}}
        got = decision(run("reviewer_git_only.py", event, REPO).stdout)
        yield got == want, f"{str(got):5} Rev   {cmd}"
    for agent, root, cmd, want in REVIEWER_SCOPE:
        event = {"cwd": root, "tool_name": "Bash", "tool_input": {"command": cmd}, **({"agent_type": agent} if agent else {})}
        got = decision(run("reviewer_git_only.py", event, root).stdout)
        yield got == want, f"{str(got):5} Rev   (agent {agent}, {os.path.basename(root)}) {cmd}"
    # Fail closed: input the hooks can't read is denied, not waved through.
    for raw in ["not json", "{}", '{"tool_input": {"file_path": 42}}', '{"tool_input": {"file_path": "a\\u0000b"}}',
                '{"tool_name": "Read", "tool_input": []}']:
        got = decision(run("protect_paths.py", raw, REPO).stdout)
        yield got == "deny", f"{str(got):5} Edit  (bad input) {raw}"
    for raw in ["not json", "[]", f'{{"tool_name": "Bash", "agent_type": "{REVIEWER}"}}',
                f'{{"tool_name": "Bash", "agent_type": "{REVIEWER}", "tool_input": {{"command": 42}}}}']:
        got = decision(run("reviewer_git_only.py", raw, REPO).stdout)
        yield got == "deny", f"{str(got):5} Rev   (bad input) {raw}"
    for raw in ["not json", "[]", '{"tool_input": {"command": 42}}', '{"tool_input": []}']:
        got = decision(run("guard_bash.py", raw, REPO).stdout)
        yield got == "deny", f"{str(got):5} Bash  (bad input) {raw}"
    # The review gate holds a PR it can't check (here: a cwd that isn't a path).
    got = decision(run("review_gate.py", {"cwd": 42, "tool_name": "Bash", "tool_input": {"command": "gh pr create"}}, REPO).stdout)
    yield got == "deny", f"{str(got):5} Gate  (can't check) gh pr create"
    for tool, tool_input, want in EDIT:
        got = decision(run("protect_paths.py", {"cwd": REPO, "tool_name": tool, "tool_input": tool_input}, REPO).stdout)
        yield got == want, f"{str(got):5} {tool:5} {json.dumps(tool_input).replace(BASE, '')}"
    for root, tool, tool_input, want in EDIT_PROFILES:
        got = decision(run("protect_paths.py", {"cwd": root, "tool_name": tool, "tool_input": tool_input}, root).stdout)
        yield got == want, f"{str(got):5} {tool:5} ({os.path.basename(root)} profile) {json.dumps(tool_input)}"


def worktree_cases():
    """Session started in the main checkout, work happens in a worktree below it."""
    main = os.path.join(BASE, "wt-main")
    os.makedirs(main)
    git(main, "init", "-q", "-b", "main")
    write(main, ".claude/sdlc.json", json.dumps({"sealedPaths": [SEALED]}))
    git(main, "add", ".")
    git(main, "commit", "-q", "-m", "profile")
    tree = os.path.join(main, ".claude", "worktrees", "wt")
    other = make_repo("wt-other", branch="other")
    git(main, "worktree", "add", "-q", "-b", "topic", tree)
    os.makedirs(os.path.join(tree, "src"))

    for cwd, path, want in [
        (tree, f"{tree}/docs/.sealed/x.md", "deny"), (tree, "docs/.sealed/x.md", "deny"),
        (tree, f"{main}/docs/.sealed/x.md", "deny"), (main, f"{tree}/docs/.sealed/x.md", "deny"),
        (tree, f"{tree}/.github/workflows/ci.yml", "ask"), (tree, f"{tree}/src/a.cs", None),
        (f"{tree}/src", "../docs/.sealed/x.md", "deny"),
    ]:
        got = decision(run("protect_paths.py", {"cwd": cwd, "tool_name": "Edit", "tool_input": {"file_path": path}}, main).stdout)
        yield got == want, f"{str(got):5} Tree  {path.replace(BASE, '')} (cwd {cwd.replace(BASE, '')})"

    for cwd, want in [(tree, "topic"), (f"{tree}/src", "topic"), (main, "main"), (other, "main")]:
        out = run("session_context.py", {"cwd": cwd, "source": "startup"}, main).stdout
        yield f"- Branch: {want};" in out, f"{want:5} Start {cwd.replace(BASE, '')}"

    import worktree
    before = os.environ.get("CLAUDE_PROJECT_DIR")
    os.environ["CLAUDE_PROJECT_DIR"] = main
    try:
        for cwd, want in [(tree, tree), (f"{tree}/src", tree), (main, main), (other, main), (BASE, main)]:
            yield worktree.work_root({"cwd": cwd}) == want, f"      Root  {cwd.replace(BASE, '') or '(outside)'}"
        got = worktree.locate({"cwd": main}, f"{tree}/src/a.cs")
        yield got == (tree, f"{tree}/src/a.cs"), "      File  worktree file, cwd main"
    finally:
        if before is None:
            del os.environ["CLAUDE_PROJECT_DIR"]
        else:
            os.environ["CLAUDE_PROJECT_DIR"] = before


FAKE_GH = r"""#!/usr/bin/env bash
# Fake gh for the bin/ scripts. FAKE_GH_MODE picks what `gh pr checks` says; everything else is canned.
offline() { echo 'Post "https://api.github.com/graphql": dial tcp: i/o timeout' >&2; exit 1; }
[[ $FAKE_GH_MODE == down ]] && offline
[[ $FAKE_GH_MODE == nocomments && "$1 $2" == "pr view" && " $* " == *comments* ]] && offline
[[ $FAKE_GH_MODE == noinline && "$*" == *pulls/7/comments* ]] && offline
[[ $FAKE_GH_MODE == noruns && "$*" == *actions/runs* ]] && offline
[[ $FAKE_GH_MODE == norights && "$*" == *actions/runs* ]] && { echo "gh: Resource not accessible (HTTP 403)" >&2; exit 1; }
[[ $FAKE_GH_MODE == ratelimit && "$*" == *actions/runs* ]] && { echo "gh: API rate limit exceeded (HTTP 403)" >&2; exit 1; }
[[ $FAKE_GH_MODE == nohead && "$*" == *headRefOid* ]] && offline
if [[ $FAKE_GH_MODE == retryheld && "$*" == *actions/runs* && ! -e "$FAKE_GH_STATE" ]]; then touch "$FAKE_GH_STATE"; offline; fi
[[ $FAKE_GH_MODE == nologs && "$1 $2" == "pr checks" && " $* " == *" --json "* ]] && offline
case "$1 $2" in
  "pr checks")
    if [[ " $* " == *" --json "* ]]; then [[ $FAKE_GH_MODE == fail ]] && echo 222; exit 0; fi
    case $FAKE_GH_MODE in
      green|partheld|retryheld|ratelimit|nohead) printf 'build\tpass\t1s\thttps://x/job/111\t\n'; exit 0 ;;
      fail|nologs) printf 'build\tfail\t1s\thttps://x/job/222\t\n'; exit 1 ;;
      mixed)  # one failed at once, another is pending for a few calls
        n=$(cat "$FAKE_GH_STATE" 2>/dev/null || echo 0); echo $((n + 1)) > "$FAKE_GH_STATE"
        (( n >= 4 )) && { printf 'build\tfail\t1s\thttps://x/job/222\t\nreview\tpass\t1s\thttps://x/job/444\t\n'; exit 1; }
        printf 'build\tfail\t1s\thttps://x/job/222\t\nreview\tpending\t0\thttps://x/job/444\t\n'; exit 1 ;;
      pending|slow) printf 'build\tpending\t0\thttps://x/job/333\t\n'; exit 8 ;;
      late)  # the first check passes, then a second one registers and stays pending for a few calls
        n=$(cat "$FAKE_GH_STATE" 2>/dev/null || echo 0); echo $((n + 1)) > "$FAKE_GH_STATE"
        (( n >= 4 )) && { printf 'build\tpass\t1s\thttps://x/job/111\t\n'; exit 0; }
        printf 'build\tpass\t1s\thttps://x/job/111\t\nreview\tpending\t0\thttps://x/job/444\t\n'; exit 8 ;;
      flaky|cutoff|once)  # a call fails: the third, while a check is pending; every one from the third on; only the first
        n=$(cat "$FAKE_GH_STATE" 2>/dev/null || echo 0); echo $((n + 1)) > "$FAKE_GH_STATE"
        case $FAKE_GH_MODE in
          flaky) (( n == 2 )) && offline ;;
          cutoff) (( n >= 2 )) && offline ;;
          once) (( n == 0 )) && offline ;;
        esac
        [[ $FAKE_GH_MODE == once ]] || (( n >= 4 )) && { printf 'build\tpass\t1s\thttps://x/job/111\t\n'; exit 0; }
        printf 'build\tpending\t0\thttps://x/job/333\t\n'; exit 8 ;;
      gone|laterheld)  # pending at first, then a new commit whose checks aren't listed
        n=$(cat "$FAKE_GH_STATE" 2>/dev/null || echo 0); echo $((n + 1)) > "$FAKE_GH_STATE"
        (( n >= 1 )) && { echo "no checks reported on the 'b' branch" >&2; exit 1; }
        printf 'build\tpending\t0\thttps://x/job/333\t\n'; exit 8 ;;
      nocomments|noinline|noruns|norights) printf 'build\tpass\t1s\thttps://x/job/111\t\n'; exit 0 ;;
      nopr) echo "GraphQL: Could not resolve to a PullRequest with the number of 7. (repository.pullRequest)" >&2; exit 1 ;;
      nochecks|held) echo "no checks reported on the 'b' branch" >&2; exit 1 ;;
      noauth) echo "To get started with GitHub CLI, please run:  gh auth login" >&2; exit 4 ;;
    esac ;;
  "pr view") [[ " $* " == *url* ]] && { echo https://x/pull/7; exit 0; }
    [[ " $* " == *headRefOid* ]] && echo abc1234 || echo "--- claude at t"; echo "Review text" ;;
  "pr list")
    if [[ " $* " == *" --state merged "* ]]; then
      echo '[{"number":7,"title":"A merged PR","mergedAt":"2026-12-12T10:00:00Z","headRefName":"7-a","files":[{"path":"docs/work/7-a/review.md"}]},
        {"number":8,"title":"A small one","mergedAt":"2026-12-12T11:00:00Z","headRefName":"8-b","files":[{"path":"src/a.py"}]},
        {"number":9,"title":"An undo","mergedAt":"2026-12-12T12:00:00Z","headRefName":"undo-7-a","files":[{"path":"docs/work/7-a/review.md"}]}]'
    elif [[ " $* " == *" --json "* ]]; then
      [[ $FAKE_GH_MODE == prjson ]] && echo '[{"number":9,"title":"Tags","state":"OPEN","closingIssuesReferences":[{"number":37,"title":"Tags"}]}]' || echo '[]'
    fi ;;
  "repo view") echo owner/repo ;;
  "run view") echo "FAILED LOG LINE" ;;
  "api repos/owner/repo/actions/runs?"*) [[ $FAKE_GH_MODE == *held ]] && echo 2 || echo 0 ;;
  "api repos/owner/repo/pulls/7/comments") echo "--- claude on a.cs:3" ;;
esac
"""
FAKE_BIN = os.path.join(BASE, "fake-bin")
write(FAKE_BIN, "gh", FAKE_GH)
os.chmod(os.path.join(FAKE_BIN, "gh"), 0o755)
FAKE_PATH = {"PATH": f"{FAKE_BIN}:{os.environ['PATH']}"}


def script_cases():
    """bin/ scripts against a fake gh, with the waits shortened."""
    env = {**os.environ, **FAKE_PATH, "PR_STATUS_TIMEOUT": "3", "PR_STATUS_FIRST_WAIT": "1", "PR_STATUS_POLL": "1"}
    cases = [
        ("green", ["7"], 0, "Review text"), ("green", ["7", "--now"], 0, "claude on a.cs:3"),
        ("fail", ["7"], 1, "FAILED LOG LINE"), ("pending", ["7", "--now"], 8, "still running"),
        ("slow", ["7"], 2, "Timed out"), ("nochecks", ["7"], 2, "No checks listed"),
        ("nochecks", ["7", "--now"], 2, "no checks reported"),
        ("held", ["7"], 2, "Approve workflows to run"), ("held", ["7", "--now"], 2, "https://x/pull/7"),
        ("partheld", ["7"], 2, "Approve workflows to run"),  # one check green, the others held and not listed
        ("noauth", ["7"], 2, "gh auth login"), ("green", ["x"], 2, "usage"),
        ("mixed", ["7"], 1, "review\tpass"),  # one failed: still waits for the others
        ("late", ["7"], 0, "Review text"),  # waits again for a check that registered late
        ("flaky", ["7"], 0, "Review text"),  # one call fails while a check is pending: asks again
        ("cutoff", ["7"], 2, "GitHub can't be reached"),  # not a failed check, and not "nothing pending"
        ("once", ["7"], 0, "Review text"), ("once", ["7", "--now"], 0, "Review text"),
        ("down", ["7"], 2, "GitHub can't be reached"), ("down", ["7", "--now"], 2, "GitHub can't be reached"),
        ("nocomments", ["7"], 2, "GitHub can't be reached"),  # all green, but the last calls fail
        ("noinline", ["7"], 2, "GitHub can't be reached"),
        ("noruns", ["7"], 2, "GitHub can't be reached"),  # green, but not known whether GitHub holds others
        ("norights", ["7"], 0, "Review text"),  # GitHub answered: this token may not read the runs
        ("ratelimit", ["7"], 2, "GitHub can't be reached"), ("nohead", ["7"], 2, "GitHub can't be reached"),
        ("retryheld", ["7"], 2, "Approve workflows to run"),  # the first question about held checks fails, the second doesn't
        ("nologs", ["7"], 1, "GitHub can't be reached"),  # a failed check stays one, also without its log
        ("gone", ["7"], 2, "No checks listed"), ("laterheld", ["7"], 2, "Approve workflows to run"),
        ("nopr", ["7"], 2, "Could not resolve to a PullRequest"),
    ]

    def pr_status(numbered):  # each case counts its calls in a file of its own, so they can run side by side
        i, (mode, args, code, text) = numbered
        # Room on a slow runner for the cases that must get past a wait.
        budget = {"PR_STATUS_TIMEOUT": "20", "PR_STATUS_FIRST_WAIT": "20"} if mode in ("late", "mixed", "flaky", "once") else {}
        r = subprocess.run([os.path.join(BIN, "sdlc-pr-status"), *args], capture_output=True, text=True, timeout=30,
                           env={**env, "FAKE_GH_MODE": mode, "FAKE_GH_STATE": os.path.join(BASE, f"fake-gh-state-{i}"), **budget})
        out = r.stdout + r.stderr
        return r.returncode == code and text in out, f"{r.returncode:<5} PR    {mode} {' '.join(args)}"

    with ThreadPoolExecutor(WORKERS) as pool:
        yield from pool.map(pr_status, enumerate(cases))

    repo = make_repo("retro")
    write(repo, "docs/process-log.md", "# Process log\n\n- 2026-12-12: an idea (x)\n")
    gather = [os.path.join(BIN, "sdlc-retro-gather"), "2026-12-01"]
    out = subprocess.run(gather, cwd=repo, capture_output=True, text=True, env={**os.environ, **FAKE_PATH}).stdout
    yield "an idea" in out and "A merged PR" in out and "a local copy: " in out, "      Retro without the plugin's source"
    # The first day counts from midnight, whatever the time is now, and without a date everything counts; an entry is printed whole.
    early = make_repo("retro-early")
    write(early, "CLAUDE.md", "x")
    write(early, "docs/process-log.md", "# Process log\n\nFormat: x\n\n## Open\n\n- 2026-12-12: an idea that\n  goes on here\n\n  - and has a point\n"
          "- 2026-12-13: the next one,\nnot indented\n\nNot an entry\n")
    git(early, "add", "-A")
    for zone in ("UTC", "Etc/GMT-14", "Etc/GMT+12"):
        now = {**os.environ, **FAKE_PATH, "TZ": zone}
        day = subprocess.run(["date", "+%F"], capture_output=True, text=True, env=now).stdout.strip()
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "--amend", "-m", "Just after midnight"], cwd=early,
                       env={**now, "GIT_AUTHOR_DATE": f"{day}T00:00:01", "GIT_COMMITTER_DATE": f"{day}T00:00:01"}, check=True)
        for args in ([day], []):
            out = subprocess.run([gather[0], *args], cwd=early, capture_output=True, text=True, env=now).stdout
            yield "Just after midnight" in out, f"      Retro {'the first day' if args else 'the whole history'}, time zone {zone}"
    yield "- 2026-12-12: an idea that\n  goes on here\n\n  - and has a point\n- 2026-12-13: the next one,\nnot indented\n" in out \
        and "Not an entry" not in out and "Format:" not in out, "      Retro process-log entries of several lines"
    marks = [line.endswith("(no review.md)") for line in out.splitlines() if re.match(r"#[789]  2026", line)]
    yield marks == [False, True, True], "      Retro marks the PRs whose reviews are only on the PR"
    write(repo, ".claude-plugin/marketplace.json",
          json.dumps({"name": "m", "plugins": [{"name": "sdlc", "source": "./plugins/sdlc"}]}))
    write(repo, "plugins/sdlc/.claude-plugin/plugin.json", '{"name": "sdlc"}')
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "Plugin change")
    out = subprocess.run(gather, cwd=repo, capture_output=True, text=True, env={**os.environ, **FAKE_PATH}).stdout
    yield "plugins/sdlc/ in this repo" in out and "Plugin change" in out, "      Retro with the plugin's source in the repo"
    # An installed copy: the marketplace says where it came from, gh whether the user can push there.
    away = make_repo("retro-away")
    copy = os.path.join(CONFIG, "plugins", "cache", "mine", "sdlc", "9.9.9", "bin")
    shutil.copytree(BIN, copy)
    fake = os.path.join(BASE, "fake-claude")
    for market, want in [({"name": "mine", "source": "github", "repo": "me/fork"}, "the repository me/fork (marketplace mine)"),
                         ({"name": "mine", "source": "git", "url": "https://github.com/me/fork.git"}, "the repository me/fork (marketplace mine)"),
                         ({"name": "mine", "source": "git", "url": "https://git.example.com/me/fork.git"}, "not on GitHub: https://git.example.com"),
                         ({"name": "mine", "source": "directory", "path": "/x/y"}, "not on GitHub: /x/y"), ({"name": "mine", "source": "git", "url": "https://me:tok3n@git.example.com/a.git"}, "not on GitHub: https://git.example.com/a.git\n"),
                         ({"name": "other", "repo": "a/b"}, "not known where it came from\n")]:
        write(fake, "claude", f"#!/bin/sh\necho '{json.dumps([market])}'\n")
        os.chmod(os.path.join(fake, "claude"), 0o755)
        out = subprocess.run([os.path.join(copy, "sdlc-retro-gather"), "2026-12-01"], cwd=away, capture_output=True, text=True,
                             env={**ENV, "PATH": f"{fake}:{FAKE_PATH['PATH']}"}).stdout
        yield want in out, f"      Retro an installed copy: {want.strip()}"
    fork = {"parent": {"name": "up", "owner": {"login": "them"}}, "visibility": "PUBLIC"}
    write(fake, "claude", "#!/bin/sh\necho '[{\"name\": \"mine\", \"repo\": \"me/fork\"}]'\n")
    loaded = os.path.join(make_repo("retro-copy"), "plugins", "sdlc", "bin")  # loaded from a folder: its remote counts
    shutil.copytree(BIN, loaded)
    for where, remote in [(copy, None), (loaded, "git@github.com:me/fork.git"), (loaded, "https://github.com/me/fork")]:
        if remote:
            subprocess.run(["git", "remote", "remove", "origin"], cwd=loaded, capture_output=True)
            git(loaded, "remote", "add", "origin", remote)
        for right, about, want in [("ADMIN", {**fork}, "push there: yes; visibility: PUBLIC; a fork of them/up"),
                                   ("READ", {"parent": None, "visibility": "PUBLIC"}, "push there: no; visibility: PUBLIC\n"),
                                   (None, None, "not known whether you can push there")]:
            answer = f"echo '{json.dumps({'viewerPermission': right, **about})}'" if about else "exit 1"
            write(fake, "gh", f'#!/bin/sh\n[ "$1 $2 $3" = "repo view me/fork" ] || exit 1\n{answer}\n')
            os.chmod(os.path.join(fake, "gh"), 0o755)
            out = subprocess.run([os.path.join(where, "sdlc-retro-gather"), "2026-12-01"], cwd=away, capture_output=True, text=True,
                                 env={**ENV, "PATH": f"{fake}:{os.environ['PATH']}"}).stdout
            yield want in out and "the repository me/fork" in out, f"      Retro {remote or 'installed'}: {want.strip()}"
    mem = os.path.join(CONFIG, "projects", re.sub(r"[^A-Za-z0-9]", "-", repo), "memory")
    write(mem, "a-fact.md", "x")
    out = subprocess.run(gather, cwd=repo, capture_output=True, text=True, env={**ENV, **FAKE_PATH}).stdout
    yield "a-fact.md" in out and "no memory folder" not in out, "      Retro memory under CLAUDE_CONFIG_DIR"
    r = subprocess.run([os.path.join(BIN, "sdlc-retro-gather"), "yesterday"], cwd=repo, capture_output=True, text=True)
    yield r.returncode == 2 and "usage" in r.stderr, "      Retro bad date"


def review_gate_cases():
    """review_record.py records the reviewed commit; review_gate.py holds `gh pr create` until it covers the branch."""
    repo = os.path.join(BASE, "gate")
    tree = os.path.join(repo, ".claude", "worktrees", "wt")
    os.makedirs(repo)

    def commit(cwd, path):
        os.makedirs(os.path.dirname(os.path.join(cwd, path)), exist_ok=True)
        with open(os.path.join(cwd, path), "a") as f:
            f.write("x\n")
        git(cwd, "add", path)
        git(cwd, "commit", "-q", "-m", path)

    def gate(command, cwd=repo):
        out = run("review_gate.py", {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}}, repo).stdout
        return decision(out)

    def review(cwd=repo, sha=None, report=None, field=False, agent=REVIEWER):
        """A code-reviewer stop. The report sits in its transcript as the hand-back call, as seen live."""
        sha = sha or git(cwd, "rev-parse", "HEAD")
        text = report if report is not None else f"No bugs found.\n\nReviewed commit: {sha}"
        event = {"cwd": cwd, "hook_event_name": "SubagentStop", "agent_type": agent}
        if field:
            event["last_assistant_message"] = text
        else:
            transcript = os.path.join(BASE, "agent.jsonl")
            with open(transcript, "w") as f:
                f.write(json.dumps({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Bash", "input": {"command": "git rev-parse HEAD"}}]}}) + "\n")
                f.write(json.dumps({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "SubagentHandback", "input": {"message": text}}]}}) + "\n")
            event["agent_transcript_path"] = transcript
        run("review_record.py", event, repo)

    def state():
        return os.path.join(git(repo, "rev-parse", "--path-format=absolute", "--git-common-dir"), "sdlc-reviewed.json")

    git(repo, "init", "-q", "-b", "main")
    commit(repo, "src/a.cs")
    git(repo, "switch", "-q", "-c", "31-x")
    commit(repo, "src/a.cs")
    pr = "gh pr create --title t --body-file b.md"
    yield gate(pr) is None, "None  Gate  project not set up: nothing is held"
    write(repo, ".claude/sdlc.json", "{}")
    yield gate(pr) == "deny", "deny  Gate  no review recorded"
    yield gate("git status") is None, "None  Gate  other commands pass"
    for cmd in ["git commit -m 'gate: hold gh pr create'", "cat >> n.md <<'EOF'\nthen gh pr create\nEOF",
                "python3 - <<'EOF'\nprint('$(gh pr create)')\nEOF"]:
        yield gate(cmd) is None, f"None  Gate  only mentioned: {cmd.splitlines()[0]}"
    review(report="Probe done.")
    yield gate(pr) == "deny", "deny  Gate  reply without 'Reviewed commit:' (probe, crash)"
    review(sha="0" * 40)
    yield gate(pr) == "deny", "deny  Gate  stated commit doesn't exist"
    review(field=True, agent="code-reviewer")
    yield gate(pr) == "deny", "deny  Gate  a stop of an agent that isn't the plugin's reviewer records nothing"
    review(field=True)
    yield gate(pr) is None, "None  Gate  reviewed HEAD (report in the event field)"
    # From here the branch is reviewed, so a deny can only come from the form of the line (review of de613f9).
    yield gate("gh pr create --title 'Fix: a && b' --body-file b.md") is None, "None  Gate  operators inside quotes"
    yield gate("cd src && gh pr create --fill") is None, "None  Gate  plain cd into the repo"
    yield gate("gh pr create --title x --body \"\"") is None, "None  Gate  empty argument"
    yield gate("gh pr create --title 'Fix `parser`, costs $5' --body-file b.md") is None, "None  Gate  $ and ` in single quotes"
    for cmd in ["gh pr create --title \"Costs $5\"", "gh pr create --title \"Fix `parser`\"",
                "env GH_PROMPT_DISABLED=1 gh pr create --fill",
                "if true; then gh pr create --fill; fi", "! gh pr create", "{ gh pr create; }",
                "echo \"$(gh pr create --fill)\"", "bash -c 'gh pr create --fill'", "gh pr create \"unclosed"]:
        yield gate(cmd) == "deny", f"deny  Gate  not the simple form: {cmd}"
    for cmd in [f"{pr} 2>&1", f"{pr} | cat", f"{pr}; echo done", f"git push && {pr}",
                "gh pr create --title \"$(cat t)\"", f"cd - && {pr}", f"cd ~ && {pr}", f"pushd src && {pr}"]:
        yield gate(cmd) == "deny", f"deny  Gate  not on its own: {cmd}"
    os.makedirs(os.path.join(BASE, "elsewhere"))
    yield gate(f"cd {BASE}/elsewhere && {pr}") == "deny", "deny  Gate  cd outside the repository"
    yield gate(f"cd nowhere && {pr}") == "deny", "deny  Gate  cd into a folder that doesn't exist"
    yield gate(f"GH_REPO=other/repo {pr}") == "deny", "deny  Gate  GH_REPO"
    yield gate(f"GH_PROMPT_DISABLED=1 {pr}") is None, "None  Gate  harmless VAR= prefix"
    for flag in ["-Rother/repo", "-R=other/repo", "--repo=other/repo"]:
        yield gate(f"{pr} {flag}") == "deny", f"deny  Gate  {flag}"
    for text in ["Plain text report.\n\nReviewed commit: SHA", "String content.\nReviewed commit: SHA"]:
        git(repo, "commit", "-q", "--allow-empty", "-m", "bump")
        sha = git(repo, "rev-parse", "HEAD")
        transcript = os.path.join(BASE, "plain.jsonl")
        content = text.replace("SHA", sha)
        with open(transcript, "w") as f:
            part = content if text.startswith("String") else [{"type": "text", "text": content}]
            f.write(json.dumps({"type": "assistant", "message": {"content": part}}) + "\n")
        run("review_record.py", {"cwd": repo, "agent_type": REVIEWER, "agent_transcript_path": transcript}, repo)
        stored = json.load(open(state()))["31-x"]
        yield stored == sha, f"      Rec   report as {text.split()[0].lower()} text"
    commit(repo, "docs/work/31-x/verify.md")
    yield gate(pr) is None, "None  Gate  docs-only commit after the review (default review-free path)"
    commit(repo, "src/move.cs")
    review()
    git(repo, "mv", "src/move.cs", "docs/move.cs")
    git(repo, "commit", "-q", "-m", "move")
    yield gate(pr) == "deny", "deny  Gate  file moved from src/ into docs/"
    review()
    before = git(repo, "rev-parse", "HEAD")
    commit(repo, "tests/b.cs")
    yield gate(pr) == "deny", "deny  Gate  test changed after the review"
    review(sha=before)
    yield gate(pr) == "deny", "deny  Gate  commit made while the review ran (reviewer states the older one)"
    review()
    yield gate(pr) is None, "None  Gate  reviewed again"
    git(repo, "switch", "-q", "main")
    commit(repo, "src/main-only.cs")
    git(repo, "switch", "-q", "31-x")
    git(repo, "merge", "-q", "--no-edit", "main")
    yield gate(pr) is None, "None  Gate  main merged in: not the branch's own work"
    commit(repo, "src/d.cs")
    review()
    git(repo, "commit", "-q", "--amend", "-m", "amended")
    yield gate(pr) == "deny", "deny  Gate  reviewed commit amended away"
    review()
    yield gate("gh pr create --repo other/repo --fill") == "deny", "deny  Gate  --repo another repository"
    git(repo, "branch", "33-never-reviewed")
    yield gate("gh pr create --head 33-never-reviewed") == "deny", "deny  Gate  --head names an unreviewed branch"
    yield gate("gh pr create -H33-never-reviewed") == "deny", "deny  Gate  -H attached to the value"
    yield gate("gh pr create --head=me:31-x") is None, "None  Gate  --head owner:branch, reviewed"
    # A branch that only changes the review-free paths needs no review.
    git(repo, "switch", "-q", "-c", "notes", "main")
    yield gate(pr) == "deny", "deny  Gate  no difference from the default branch: no review-free pass"
    commit(repo, "docs/notes/n.md")
    yield gate(pr) is None, "None  Gate  docs-only branch, never reviewed"
    yield gate(f"{pr} --base main") is None, "None  Gate  docs-only branch, --base names the default branch"
    yield gate(f"{pr} --base 31-x") == "deny", "deny  Gate  docs-only branch against another base"
    commit(repo, "docs/poznámky.md")
    yield gate(pr) is None, "None  Gate  docs-only branch, a file name with accents"
    git(repo, "switch", "-q", "-c", "notes-code")
    commit(repo, "src/e.cs")
    yield gate(pr) == "deny", "deny  Gate  docs and code, never reviewed"
    git(repo, "switch", "-q", "-c", "notes-move", "notes")
    git(repo, "mv", "src/main-only.cs", "docs/main-only.cs")
    git(repo, "commit", "-q", "-m", "move")
    yield gate(pr) == "deny", "deny  Gate  never reviewed, file moved from src/ into docs/"
    git(repo, "switch", "-q", "-c", "notes-merge2", "notes")
    commit(repo, "docs/notes/m.md")
    git(repo, "merge", "-q", "--no-edit", "notes-code")
    yield gate(pr) == "deny", "deny  Gate  docs-only commits, but a branch with code merged in"
    git(repo, "switch", "-q", "--orphan", "notes-orphan")
    commit(repo, "docs/o.md")
    yield gate(pr) == "deny", "deny  Gate  docs-only, but git can't compare it (no common history)"
    git(repo, "switch", "-q", "31-x")
    # The review-free paths come from the profile.
    write(repo, ".claude/sdlc.json", json.dumps({"paths": {"reviewFree": ["docs/", "notes/"]}}))
    commit(repo, "notes/n.md")
    yield gate(pr) is None, "None  Gate  change in a review-free path from the profile"
    write(repo, ".claude/sdlc.json", json.dumps({"paths": {"reviewFree": []}}))
    yield gate(pr) == "deny", "deny  Gate  profile with no review-free paths: notes/ needs a review"
    write(repo, ".claude/sdlc.json", "not json")
    yield gate(pr) == "deny", "deny  Gate  profile can't be read"
    write(repo, ".claude/sdlc.json", "{}")
    review()
    git(repo, "worktree", "add", "-q", "-b", "32-y", tree)
    write(tree, ".claude/sdlc.json", "{}")
    commit(tree, "src/c.cs")
    yield gate(pr, tree) == "deny", "deny  Gate  other branch in a worktree has no review"
    yield gate(f"cd {tree} && {pr}") == "deny", "deny  Gate  cd into that worktree first"
    review(tree)
    yield gate(pr, tree) is None and gate(pr) is None, "None  Gate  review in a worktree, both branches pass"
    yield gate(f"cd {tree} && {pr}") is None, "None  Gate  cd into the reviewed worktree"
    git(repo, "switch", "-q", "--detach")
    yield gate(pr) == "deny", "deny  Gate  detached HEAD"
    git(repo, "switch", "-q", "31-x")
    with open(state(), "w") as f:
        f.write("not json")
    yield gate(pr) == "deny", "deny  Gate  record file corrupt"


def stop_cases():
    """stop_tests.py runs the profile's test command when the watched files changed since the last green run."""
    runs, code = os.path.join(BASE, "runs.log"), os.path.join(BASE, "exit-code")
    test = f"echo run >> {runs}; printf 'FAIL: one\\nnoise\\n'; exit $(cat {code})"
    profile = {"commands": {"test": test}, "paths": {"code": ["src/"], "tests": ["tests/"]},
               "stopTests": {"failureLines": "^FAIL"}}
    repo = make_repo("stop", profile)
    write(repo, "src/a.cs", "a")

    def stop(active=False, root=repo):
        out = run("stop_tests.py", {"cwd": root, "stop_hook_active": active}, root).stdout
        return json.loads(out) if out.strip() else None

    def count():
        return open(runs).read().count("run") if os.path.exists(runs) else 0

    write(BASE, "exit-code", "0")
    yield stop() is None and count() == 1, "      Stop  green: may stop, tests ran once"
    stamp = os.path.join(git(repo, "rev-parse", "--absolute-git-dir"), "sdlc-last-green")
    yield os.path.isfile(stamp), "      Stop  stamp in the checkout's git folder"
    yield stop() is None and count() == 1, "      Stop  nothing changed: tests not run again"
    write(repo, "docs/notes.md", "x")
    yield stop() is None and count() == 1, "      Stop  only an unwatched file changed: not run"
    write(BASE, "exit-code", "1")
    write(repo, "src/a.cs", "b")
    got = stop()
    yield bool(got) and got["decision"] == "block" and got["reason"].split("\n\n", 1)[-1] == "FAIL: one", \
        "block Stop  red: blocked with the failure lines only"
    before = count()
    got = stop(active=True)
    yield bool(got) and "decision" not in got and "still red" in got["systemMessage"] and count() == before + 1, \
        "      Stop  the same code red again: run once more, then the turn ends with a warning"
    got = stop()
    yield bool(got) and "decision" not in got and "was red" in got["systemMessage"] and count() == before + 1, \
        "      Stop  ...in later turns the warning, without another run"
    write(repo, "src/a.cs", "c")
    got = stop(active=True)
    yield bool(got) and got.get("decision") == "block" and count() == before + 2, "block Stop  the code changed and is still red: blocked again"
    write(repo, "src/a.cs", "b")
    yield (stop() or {}).get("decision") == "block", "block Stop  code that was red before, after other code: blocked again"
    write(BASE, "exit-code", "0")
    yield stop() is None, "      Stop  fixed: may stop"
    everything = make_repo("stop-all", {"commands": {"test": test}})
    write(everything, "lib/x.py", "x")
    before = count()
    yield stop(root=everything) is None and count() == before + 1, "      Stop  no paths: every file outside docs/ counts"
    write(everything, "docs/y.md", "y")
    yield stop(root=everything) is None and count() == before + 1, "      Stop  no paths: docs/ change not run"
    yield stop(root=BARE) is None, "      Stop  no profile: does nothing"
    got = stop(root=BROKEN)
    yield bool(got) and "can't be read" in got["reason"], "block Stop  profile can't be read: says so once"
    yield stop(active=True, root=BROKEN) is None, "      Stop  ...and lets the turn end after that"


def own_change_cases():
    """stop_tests.py holds only a session that changed code itself (code_changes.py), not one beside it in the folder."""
    code = os.path.join(BASE, "own-exit")
    repo = make_repo("own", {"commands": {"test": f"exit $(cat {code})"}, "paths": {"code": ["src/"], "tests": ["tests/"]}})
    write(repo, "src/a.cs", "a")
    write(BASE, "own-exit", "1")

    def event(sid, **more):
        return {"cwd": repo, "session_id": sid, **more}

    def held(sid):
        out = run("stop_tests.py", event(sid), repo).stdout
        return bool(out.strip()) and json.loads(out).get("decision") == "block"

    def edit(sid, rel, tool="Edit", **more):
        run("code_changes.py", event(sid, hook_event_name="PostToolUse", tool_name=tool,
                                     tool_input={"file_path": os.path.join(repo, rel)}, **more), repo)

    def shell(sid, call, change=None, after="PostToolUse", **tool_input):
        bash = {"tool_name": "Bash", "tool_use_id": call, "tool_input": {"command": "x", **tool_input}}
        run("code_changes.py", event(sid, hook_event_name="PreToolUse", **bash), repo)
        if change:
            write(repo, *change)
        if after:
            run("code_changes.py", event(sid, hook_event_name=after, **bash), repo)

    yield not held("reader"), "      Own   red, but this session changed nothing: may stop"
    edit("reader", "docs/x.md")
    shell("reader", "r1")
    shell("reader", "r2", ("docs/y.md", "y"))
    yield not held("reader"), "      Own   ...nor after a docs edit and commands that change no code"
    edit("editor", "src/a.cs")
    yield held("editor") and not held("editor"), "block Own   edited code: held once, then a warning for the same code"
    edit("second", "src/a.cs")
    yield held("second"), "block Own   ...another session that changed code is held for itself"
    yield not held("reader"), "      Own   ...the session beside it still isn't"
    edit("tests", "tests/new.cs", tool="Write", agent_id="a1", agent_type="sdlc:test-writer")
    yield held("tests"), "block Own   a subagent's edit counts for its session"
    shell("sheller", "s1", ("src/a.cs", "changed by a command"))
    yield held("sheller"), "block Own   changed code with a shell command"
    shell("failed", "f1", ("src/b.cs", "b"), after="")
    yield held("failed"), "block Own   a command that failed after changing code (no PostToolUse)"
    shell("behind", "b1", run_in_background=True)
    write(repo, "src/c.cs", "written later, in the background")
    yield held("behind"), "block Own   a background command that changes code before the turn ends"
    shell("bystander", "y1", after="PostToolUseFailure")
    write(repo, "src/a.cs", "edited by another session in the same turn")
    yield not held("bystander"), "      Own   a failed command that changed nothing, then someone else's edit"
    shell("denied", "n1", after="")
    shell("denied", "n2", run_in_background=True)
    first = held("denied")
    write(repo, "src/a.cs", "edited by another session, turns later")
    yield not first and not held("denied"), "      Own   leftovers of a denied or background command end with the turn"
    write(repo, "src/a.cs", "a third version")
    run("code_changes.py", event("unsure", hook_event_name="PostToolUse", tool_name="Bash", tool_use_id="u1",
                                 tool_input={"command": "x"}), repo)
    yield held("unsure"), "block Own   nothing known from before the command: held, to be safe"
    shell("accents", "c1", ("src/Úkol.cs", "x"))
    yield held("accents"), "block Own   a file name with accents"
    shell("parallel", "p1", after="")
    shell("parallel", "p2", ("src/d.cs", "d"))
    yield held("parallel"), "block Own   two commands at once: the one that changed code counts"
    out = run("stop_tests.py", {"cwd": repo}, repo).stdout
    yield "block" in out, "block Own   no session id: held, to be safe"
    write(BASE, "own-exit", "0")
    yield not held("editor"), "      Own   fixed: may stop"
    write(BASE, "own-exit", "1")
    write(repo, "src/a.cs", "changed by someone else")
    yield not held("editor"), "      Own   its changes passed, then another session's turn red: not held"
    yield held("sheller"), "block Own   changes that haven't passed yet still hold their session"


def question_cases():
    """one_question.py: a question box holds one question."""
    one = {"question": "Fix or waive finding 1?", "header": "Finding 1", "options": [{"label": "Fix"}, {"label": "Waive"}]}
    for root, questions, want in [(REPO, [one], None), (REPO, [one, one], "deny"), (REPO, [one] * 4, "deny"), (REPO, [], None),
                                  (REPO, "odd", None), (BARE, [one, one], None), (BROKEN, [one, one], "deny")]:
        r = run("one_question.py", {"cwd": root, "tool_name": "AskUserQuestion", "tool_input": {"questions": questions}}, root)
        got = decision(r.stdout)
        yield got == want and not r.returncode, f"{str(got):5} Ask   {len(questions)} question(s) ({os.path.basename(root)})"
    r = run("one_question.py", "not json", REPO)
    yield not r.returncode and not r.stdout, "      Ask   input it can't read: goes on"


def other_repo_cases():
    """The gate can't check a PR in another repository: every way to ask for one gets the same advice, one that works."""
    root, other = make_repo("gate-here", {}), make_repo("gate-there", {})
    for cmd in ("gh pr create --repo a/b --title x", "gh pr create -R a/b", "GH_REPO=a/b gh pr create", f"cd {other} && gh pr create --title x"):
        out = run("review_gate.py", {"cwd": root, "tool_name": "Bash", "tool_input": {"command": cmd}}, root).stdout
        yield decision(out) == "deny" and "session started in that repository's folder" in out, f"deny  Gate  says what works: {cmd.replace(BASE, '')}"


def format_cases():
    """format_on_edit.py runs the profile's formatter for matching files and says when it changed one."""
    fmt = write(BASE, "fmt.py", "import sys\np = sys.argv[1]\ns = open(p).read()\nopen(p, 'w').write(s.upper())\n")
    repo = make_repo("fmt", {"commands": {"format": [{"match": r"\.txt$", "run": f"{sys.executable} {fmt} {{file}}"}]}})
    failing = make_repo("fmt-fail", {"commands": {"format": [{"match": r"\.txt$", "run": "exit 3"}]}})
    bad = make_repo("fmt-bad", {"commands": {"format": {"match": "x"}}})

    def edit(root, rel):
        return run("format_on_edit.py", {"cwd": root, "tool_name": "Edit", "tool_input": {"file_path": rel}}, root)

    write(repo, "a b.txt", "lower\n")
    yield "changed a b.txt" in context(edit(repo, "a b.txt").stdout), "      Fmt   formatter changed the file: re-read"
    yield edit(repo, "a b.txt").stdout == "", "      Fmt   already formatted: nothing to say"
    write(repo, "b.md", "lower\n")
    yield edit(repo, "b.md").stdout == "" and open(os.path.join(repo, "b.md")).read() == "lower\n", "      Fmt   no match"
    write(repo, "c.txt", "<<<<<<< ours\na\n=======\nb\n>>>>>>> theirs\n")
    yield edit(repo, "c.txt").stdout == "" and "ours" in open(os.path.join(repo, "c.txt")).read(), \
        "      Fmt   conflict markers: left alone"
    yield edit(repo, "/tmp/outside.txt").stdout == "", "      Fmt   outside the repo"
    write(failing, "a.txt", "x")
    r = edit(failing, "a.txt")
    yield r.returncode == 1 and "failed" in r.stderr, "      Fmt   formatter fails: hook error, edit stands"
    write(bad, "a.txt", "x")
    r = edit(bad, "a.txt")
    yield r.returncode == 1 and "must be a list" in r.stderr, "      Fmt   bad profile entry: hook error"


def rules_cases():
    """plugin_rules.py adds a rule's text the first time a conversation touches a matching file."""
    def touch(rel, session="s1", agent=None):
        event = {"cwd": REPO, "session_id": session, "tool_name": "Read", "tool_input": {"file_path": rel}}
        if agent:
            event["agent_id"] = agent
        return context(run("plugin_rules.py", event, REPO).stdout)

    first = touch("docs/work/1-x/spec.md")
    yield "rules/work-items.md" in first and "## Branch" in first, "      Rule  work item file: work-items rule added"
    yield "${CLAUDE_PLUGIN_ROOT}" not in first, "      Rule  plugin path filled in"
    yield touch("docs/work/2-y/plan.md") == "", "      Rule  same rule again in the session: not repeated"
    yield "## Branch" in touch("docs/work/1-x/spec.md", agent="a1"), "      Rule  a subagent gets it in its own context"
    yield "rules/github.md" in touch(".github/workflows/ci.yml"), "      Rule  workflow file: github rule"
    yield touch("src/a.cs") == "", "      Rule  no rule for other files"
    run("session_context.py", {"cwd": REPO, "source": "compact", "session_id": "s1"}, REPO)
    yield "## Branch" in touch("docs/features.md"), "      Rule  after compaction: added again"
    yield "## Branch" in touch("docs/features.md", session="s2"), "      Rule  another session: added"
    import plugin_rules
    for name, globs, body in plugin_rules.rules():
        yield bool(globs) and bool(body), f"      Rule  {name} has paths and a body"


def context_cases():
    """session_context.py and subagent_context.py: the process and the profile reach the conversation."""
    out = run("session_context.py", {"cwd": REPO, "source": "startup", "session_id": "c1"}, REPO).stdout
    yield "from the sdlc plugin" in out and "# The sdlc process" in out, "      Start instructions printed"
    yield f"Sealed paths (.claude/sdlc.json): {SEALED}" in out, "      Start sealed paths named"
    yield "${CLAUDE_PLUGIN_ROOT}" not in out and os.path.join(PLUGIN, "rules", "work-items.md") in out, \
        "      Start plugin path filled in"
    yield len(out) < 10000, f"      Start under the 10,000-character cap ({len(out)})"
    yield "# Unattended run" not in out, "      Start with a user: nothing about unattended runs"
    for value, want in [("1", True), ("true", True), ("0", False), ("", False)]:
        got = run("unattended_context.py", {"cwd": REPO, "source": "startup"}, REPO, {"SDLC_UNATTENDED": value}).stdout
        yield got.startswith("# Unattended run") if want else got == "", \
            f"      Start SDLC_UNATTENDED={value!r}: {'printed' if want else 'nothing'}"
        yield "${CLAUDE_PLUGIN_ROOT}" not in got, f"      Start SDLC_UNATTENDED={value!r}: plugin path filled in"
        yield len(got) < 10000, f"      Start SDLC_UNATTENDED={value!r} under the 10,000-character cap ({len(got)})"
    out = run("session_context.py", {"cwd": BARE}, BARE).stdout
    yield "isn't set up" in out and "/sdlc:setup" in out and out.count("\n") == 1, "      Start no profile: one line, no process text"
    yield "can't be used" in run("session_context.py", {"cwd": BROKEN}, BROKEN).stdout, "      Start bad profile: says so"
    repo = make_repo("sub", {"sealedPaths": [SEALED], "commands": {"build": "make", "test": "make test"},
                             "paths": {"code": ["src/"], "generated": ["src/gen/*.g.cs"]}})

    def sub(agent, root=repo):
        return context(run("subagent_context.py", {"cwd": root, "agent_type": agent}, root).stdout)

    got = sub(REVIEWER)
    yield all(t in got for t in ["Default branch: main", "Test: `make test`", "src/gen/*.g.cs", "docs/", SEALED]), \
        "      Sub   own agent: project facts and sealed paths"
    got = sub("Explore")
    yield SEALED in got and "Default branch" not in got, "      Sub   other agent: sealed paths only"
    yield sub("Explore", BARE) == "", "      Sub   other agent, no profile: nothing"
    yield sub("sdlc:test-writer", BARE) == "", "      Sub   own agent, no profile: nothing"
    yield "can't be used" in sub(REVIEWER, BROKEN), "      Sub   bad profile: says so"


def phase_cases():
    """phase.py: the work item's phase comes from its files only."""
    import phase
    root = make_repo("phase", {"sealedPaths": [SEALED]}, branch="37-due-date-filter")
    item = os.path.join(root, "docs", "work", "37-due-date-filter")
    ok, draft = "# X\n\nStatus: approved by A on 2026-12-15 (in chat)\n", "# X\n\nStatus: draft\n"
    steps = [
        ({}, "intent"), ({"intent": draft}, "intent"), ({"intent": ok}, "intent ✓"), ({"spec": draft}, "spec"),
        ({"spec": ok}, "spec ✓"), ({"plan": draft}, "plan"), ({"plan": ok}, "build"), ({"verify": draft}, "verify"),
        ({"verify": ok}, "verify ✓"), ({"review": "# R\n\nPR: #9\n"}, "review"),
        ({"review": "# R\n\nMerge approval: on GitHub, not enforced there (0 required), a person approves anyway, requested from @a on 2026-12-15\n"}, "approval"),
        ({"review": "# R\n\nApproved for merge by A on 2026-12-15\n"}, "done"),
        ({"verify": "# X\n\nStatus: re-approved by A on 2026-12-20 (in chat)\n"}, "done"),  # the likely slip
        ({"verify": "# X\n\nStatus: unattended, to be approved with the PR\n"}, "done"),  # a CI run did the stage
        ({"spec": "# X\n\nStatus: unattended, to be approved with the PR\n"}, "done"),
        ({"spec": draft}, "spec"),  # a late change sends an earlier stage back to draft
        ({"spec": "# X\n\nStatus: not approved yet\n"}, "spec"),
        ({"spec": "# X\n\nStatus:\napproved by A\n"}, "spec"),  # "approved" on the next line isn't the Status line
    ]
    steps[-3:-3] = [({"intent": "# X\n\nStatus: dropped on 2026-12-24: not worth it\n"}, "dropped"),  # whatever the later files say
                    ({"intent": draft}, "intent"), ({"intent": ok}, "done")]  # taken up again
    os.makedirs(item)
    for files, want in steps:
        for name, text in files.items():
            write(item, f"{name}.md", text)
        got = phase.label(root)
        yield got == f"[{want}] #37 due-date-filter", f"{want:8} Phase {got}"
    yield phase.label(root, "feat/37-due-date-filter").startswith("[spec] #37"), "      Phase branch with a prefix"
    yield phase.label(root, "main") == "", "      Phase no work item: no label"
    yield phase.label(root, "137-other") == "", "      Phase 137 isn't 37"
    yield phase.label(root, "claude/issue-37-20261224-1200").startswith("[spec] #37"), "      Phase the @claude action's branch"
    for name in ("step-37-done", "release-37-0", "v37-x"):
        yield phase.label(root, name) == "", f"      Phase a number further on isn't an issue: {name}"
    yield phase.label(BASE) == "", "      Phase outside a repo: no label"
    out = run("session_context.py", {"cwd": root, "source": "startup"}, root).stdout
    yield "- Work item: docs/work/37-due-date-filter/ (phase: spec)\n" in out, "      Start names the phase"
    kept = open(os.path.join(item, "intent.md")).read()
    write(item, "intent.md", "# X\n\nStatus: dropped on 2026-12-24: not worth it\n")
    out = run("session_context.py", {"cwd": root, "source": "startup"}, root).stdout
    yield "(phase: dropped). Don't go on with it" in out, "      Start a dropped item: not to go on with"
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "dropped")
    before = {"label": "[build] #37 due-date-filter", "branch": "37-due-date-filter", "over": ""}
    git(root, "switch", "-q", "-c", "elsewhere")
    yield phase.advance(root, before)["label"] == "[dropped] #37 due-date-filter", "      Phase dropped, then the branch left: shown"
    git(root, "switch", "-q", "37-due-date-filter")
    write(item, "intent.md", kept)

    desk = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}

    def title(tool, args, sid="t1", env=desk, **extra):
        ev = {"cwd": root, "session_id": sid, "tool_name": tool, "tool_input": args, **extra}
        return context(run("phase_title.py", ev, root, env).stdout)

    spec = os.path.join(item, "spec.md")
    yield '"[spec] #37 due-date-filter"' in title("Edit", {"file_path": spec}), "      Title work-item edit: set the title"
    yield title("Edit", {"file_path": spec}) == "", "      Title same phase again: nothing"
    write(item, "spec.md", ok)  # the later stages are approved already (above): straight to done
    yield "[done] #37" in title("Write", {"file_path": "docs/work/37-due-date-filter/spec.md"}), \
        "      Title phase changed (relative path): set it"
    yield title("Edit", {"file_path": os.path.join(root, "src", "a.cs")}, sid="t2") == "", "      Title edit outside docs/work: nothing"
    yield "[done] #37" in title("Bash", {"command": "sed -i 's/draft/approved/' docs/work/37-due-date-filter/spec.md"}, sid="t3"), \
        "      Title shell command (an edit with sed): set it"
    yield title("Bash", {"command": "git status"}, sid="t3") == "", "      Title shell command, same phase: nothing"
    yield title("Edit", {"file_path": spec}, sid="t5", env={"CLAUDE_CODE_ENTRYPOINT": "cli"}) == "", \
        "      Title terminal session: nothing"
    yield title("Edit", {"file_path": spec}, sid="t6", agent_id="a1") == "", "      Title inside a subagent: nothing"
    yield title("Edit", {"file_path": spec}, sid="t6") != "", "      Title ...then the main session gets it"
    main_repo = make_repo("phase-main", {"sealedPaths": [SEALED]})
    ev = {"cwd": main_repo, "session_id": "t7", "tool_name": "Bash", "tool_input": {"command": "git checkout main"}}
    yield context(run("phase_title.py", ev, main_repo, desk).stdout) == "", "      Title no work item: title left alone"
    def prompt(sid, env, text="continue"):
        ev = {"cwd": root, "session_id": sid, "hook_event_name": "UserPromptSubmit", "prompt": text}
        out = run("phase_title.py", ev, root, env).stdout
        return json.loads(out)["hookSpecificOutput"] if out.strip() else {}
    got = prompt("t8", desk)
    yield got.get("hookEventName") == "UserPromptSubmit" and '"[done] #37 due-date-filter"' in got.get("additionalContext", ""), \
        "      Title a session that continues the item: set it"
    for i, text in enumerate(["hi", "please release 1.2", "continue #38", "what does #371 say?", "discontinue the old export"]):
        yield prompt(f"else-{i}", desk, text) == {}, f"      Title the branch's item isn't what this is about: nothing ({text})"
    for i, text in enumerate(["Continue", "ok, continue", "continue with #37", "please look at #37", "Go on"]):
        yield prompt(f"it-{i}", desk, text) != {}, f"      Title about the branch's item: set it ({text})"
    prompt("look", desk, "hi")
    looking = [title("Bash", {"command": c}, sid="look") for c in ("git log", "cat docs/work/37-due-date-filter/spec.md", "git log --oneline | grep commit", "git show commit")]
    yield looking == [""] * 4, "      Title a session that only looks around: nothing"
    yield "[done] #37" in title("Bash", {"command": "git add -A && git commit -m x"}, sid="look"), "      Title ...until it commits to the item's branch"
    yield prompt("t8", desk) == {}, "      Title next prompt, same phase: nothing"
    yield prompt("t9", {"CLAUDE_CODE_ENTRYPOINT": "cli"}) == {}, "      Title prompt in a terminal: nothing"
    start = run("session_context.py", {"cwd": root, "source": "startup", "session_id": "t10"}, root, desk).stdout
    yield "session title" not in start, "      Start no title note (it comes with the first prompt)"

    def line(cmd, cwd, *args):
        data = json.dumps({"hook_event_name": "Status", "workspace": {"current_dir": cwd}, "model": {"id": "hello"}})
        r = subprocess.run([cmd, *args], input=data, capture_output=True, text=True, timeout=30, cwd=BASE, env=ENV)
        return r.returncode, r.stdout
    sl, want = os.path.join(BIN, "sdlc-statusline"), "\x1b[2m[done] #37 due-date-filter\x1b[0m"
    rs = "\x1b[0m"  # first: Claude Code trims the output's start, so the indent needs a code in front
    yield line(sl, root) == (0, rs + want + "\n"), "      Line  the phase"
    yield line(sl, os.path.join(item)) == (0, rs + want + "\n"), "      Line  from a subfolder"
    yield line(sl, main_repo) == (0, ""), "      Line  no work item: nothing"
    os.remove(os.path.join(item, "review.md"))  # back to "[verify ✓]": a non-ASCII label
    r = subprocess.run([sl], input=json.dumps({"workspace": {"current_dir": root}}).encode(), capture_output=True, cwd=BASE,
                       env={**ENV, "PYTHONIOENCODING": "cp1252"}, timeout=30)
    yield r.returncode == 0 and "[verify ✓] #37".encode() in r.stdout, "      Line  ✓ on a non-UTF-8 stdout"
    write(item, "review.md", "# R\n\nApproved for merge by A on 2026-12-15\n")
    yield line(sl, BASE) == (0, ""), "      Line  outside a repo: nothing"
    yield line(sl, root, "--then", "grep -o hello") == (0, f"{rs}{want}\nhello\n"), "      Line  --then: the phase, then theirs (same input)"
    yield line(sl, main_repo, "--then", "echo mine") == (0, "mine\n"), "      Line  --then, no work item: theirs only"
    yield line(sl, root, "--then", "exit 3") == (0, rs + want + "\n"), "      Line  --then failing: the phase still"
    yield line(sl, root, "--then", "printf '  a\\n    mine\\n'") == (0, f"{rs}  {want}\n  a\n    mine\n"), \
        "      Line  --then: lined up with their first line"
    yield line(sl, root, "--then", "printf '\\033[0m\\302\\240\\033[38;5;188mbar\\n'")[1].startswith(f"{rs}\u00a0{want}\n"), \
        "      Line  --then: their padding behind colour codes"
    yield line(sl, root, "--bogus")[0] == 2, "      Line  bad arguments: usage"
    stub = os.path.join(ENV["CLAUDE_PLUGIN_DATA"], "sdlc-statusline")
    yield os.access(stub, os.X_OK), "      Stub  written at session start, executable"
    yield line(stub, root, "--then", "echo mine") == (0, f"{rs}{want}\nmine\n"), "      Stub  runs the plugin's script"
    gone = write(BASE, "stub-gone", open(stub).read().replace(PLUGIN, os.path.join(BASE, "no-plugin")))
    os.chmod(gone, 0o755)
    yield line(gone, root, "--then", "echo mine") == (0, "mine\n"), "      Stub  plugin gone: still the user's own line"
    yield line(gone, root) == (0, ""), "      Stub  plugin gone, no --then: nothing"


def started_phase_cases():
    """A stage shows as soon as its skill starts, and a merged item gets its [done] on the default branch."""
    root = make_repo("phase-start", {}, branch="44-pkg")
    item = os.path.join(root, "docs", "work", "44-pkg")
    ok, draft = "# X\n\nStatus: approved by A on 2026-12-22 (in chat)\n", "# X\n\nStatus: draft\n"
    desk = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}
    sl = os.path.join(BIN, "sdlc-statusline")

    def hook(sid, env=desk, **event):
        out = run("phase_title.py", {"cwd": root, "session_id": sid, **event}, root, env).stdout
        got = re.search(r'"(\[.*?)"', context(out))
        return got.group(1) if got else ""

    def skill(name, args="44", sid="s1", **extra):
        return hook(sid, hook_event_name="PreToolUse", tool_name="Skill", tool_input={"skill": name, "args": args}, **extra)

    def typed(text, sid="s1", **extra):
        return hook(sid, hook_event_name="UserPromptSubmit", prompt=text, **extra)

    def bash(sid="s1"):
        return hook(sid, hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": "git status"})

    def line():
        r = subprocess.run([sl], input=json.dumps({"cwd": root}), capture_output=True, text=True, timeout=30, env=ENV)
        return r.stdout

    write(item, "intent.md", ok)
    write(item, "spec.md", ok)
    yield typed("continue") == "[spec ✓] #44 pkg", "      Begin nothing started: from the files"
    yield skill("sdlc:verify") == "", "      Begin a skill that isn't due: nothing"
    yield skill("other:plan-work") == "" and typed("/plan-work 44") == "", "      Begin another plugin's or an unprefixed skill: nothing"
    yield skill("sdlc:plan-work", agent_id="a1") == "" and bash() == "", "      Begin inside a subagent: nothing"
    yield skill("sdlc:plan-work") == "[plan] #44 pkg", "      Begin skill called by Claude: its stage at once"
    yield bash() == "" and "[plan] #44" in line(), "      Begin it stays, and the status line shows it"
    write(item, "plan.md", draft)
    yield bash() == "", "      Begin its file exists: the same stage, from the file"
    write(item, "plan.md", ok)
    yield bash() == "[build] #44 pkg", "      Begin approved: build (a skill out of turn, verify, wasn't kept)"
    yield typed("/sdlc:verify") == "[verify] #44 pkg", "      Begin typed, no number: the branch's item"
    yield bash() == "", "      Begin verify stays while there's no new commit"
    git(root, "commit", "-q", "--allow-empty", "-m", "build goes on")
    yield bash() == "[build] #44 pkg", "      Begin a commit after a verify that stopped early: build again"
    yield bash() == "" and "[build] #44" in line(), "      Begin ...and it stays, in the status line too"
    typed("/sdlc:verify")
    git(root, "switch", "-q", "-c", "elsewhere")
    typed("/sdlc:verify 44")
    git(root, "switch", "-q", "44-pkg")
    yield bash() == "" and "[verify] #44" in line(), "      Begin typed with the number on another branch: shown on the item's"
    write(item, "spec.md", draft)
    yield bash() == "[spec] #44 pkg", "      Begin an earlier stage reopened: the files win"
    write(item, "spec.md", ok)
    yield bash() == "[build] #44 pkg", "      Begin ...and the old start isn't kept for later"
    yield typed("/sdlc:verify #44 please", env={"CLAUDE_CODE_ENTRYPOINT": "cli"}) == "" and "[verify] #44" in line(), \
        "      Begin typed in a terminal: no title note, but the status line shows it"
    write(item, "verify.md", ok)
    write(item, "review.md", "# R\n\nMerge approval: on GitHub, 1 required, requested from @b on 2026-12-22\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "item")
    git(root, "branch", "main", "HEAD~1")
    git(root, "update-ref", "refs/remotes/origin/main", "main")
    yield bash() == "[approval] #44 pkg", "      Merge waiting for GitHub"
    git(root, "switch", "-q", "main")
    yield bash() == "", "      Merge on main, not merged: the title stays"
    git(root, "merge", "-q", "--no-ff", "--no-edit", "44-pkg")
    yield bash() == "", "      Merge merged here only, not in origin/main: the title stays"
    git(root, "update-ref", "refs/remotes/origin/main", "main")
    yield bash("s2") == "", "      Merge a session that had no item: nothing"
    yield bash() == "[done] #44 pkg", "      Merge merged and pulled: done"
    yield bash() == "", "      Merge ...told once"


def reopened_verify_cases():
    """A review that has started comes back after a fix reopened verify.md."""
    root = make_repo("phase-reopen", {}, branch="44-pkg")
    item = os.path.join(root, "docs", "work", "44-pkg")
    ok, draft = "# X\n\nStatus: approved by A on 2026-12-22 (in chat)\n", "# X\n\nStatus: draft\n"
    desk = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}

    def hook(**event):
        out = run("phase_title.py", {"cwd": root, "session_id": "r1", **event}, root, desk).stdout
        got = re.search(r'"(\[.*?)"', context(out))
        return got.group(1) if got else ""

    def skill(name):
        return hook(hook_event_name="PreToolUse", tool_name="Skill", tool_input={"skill": name, "args": "44"})

    def saved(name, content):
        path = write(item, name, content)
        return hook(hook_event_name="PostToolUse", tool_name="Edit", tool_input={"file_path": path})

    for name in ("intent.md", "spec.md", "plan.md"):
        write(item, name, ok)
    saved("verify.md", draft)
    yield skill("sdlc:review-work") == "" and saved("verify.md", ok) == "[verify ✓] #44 pkg", \
        "      Reopen a review started before verify was approved: not kept"
    yield skill("sdlc:review-work") == "[review] #44 pkg", "      Reopen the review starts"
    yield saved("verify.md", draft) == "[verify] #44 pkg", "      Reopen a fix reopens verify.md: verify"
    yield saved("verify.md", ok) == "[review] #44 pkg", "      Reopen approved again: back to review"
    yield skill("sdlc:verify") == "", "      Reopen the verify skill redoes the rows: still review until verify.md changes"
    yield saved("verify.md", draft) == "[verify] #44 pkg" and saved("verify.md", ok) == "[review] #44 pkg", \
        "      Reopen ...and back to review after it too"
    saved("verify.md", draft)
    skill("sdlc:review-work")
    yield saved("verify.md", ok) == "[review] #44 pkg", "      Reopen review-work started again meanwhile: still back to review"
    yield saved("spec.md", draft) == "[spec] #44 pkg" and saved("spec.md", ok) == "[verify ✓] #44 pkg", \
        "      Reopen an earlier stage reopened: the review starts over"
    skill("sdlc:review-work")
    saved("review.md", "# R\n\nPR: not opened yet\n")
    yield saved("verify.md", draft) == "[verify] #44 pkg" and saved("verify.md", ok) == "[review] #44 pkg", \
        "      Reopen with review.md there already: verify, then review"
    yield saved("review.md", "# R\n\nApproved for merge by A on 2026-12-22 (in chat)\n") == "[done] #44 pkg", \
        "      Reopen review.md takes over"


def intent_start_cases():
    """The intent skill has no work item yet: the title is the issue number it was given, until the folder exists."""
    root = make_repo("phase-intent", {})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "profile")
    desk = {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}
    ok, draft = "# X\n\nStatus: approved by A on 2026-12-22 (in chat)\n", "# X\n\nStatus: draft\n"

    def hook(sid, env=desk, **event):
        out = run("phase_title.py", {"cwd": root, "session_id": sid, **event}, root, env).stdout
        got = re.search(r'"(\[.*?)"', context(out))
        return got.group(1) if got else ""

    def typed(text, sid="i1", **extra):
        return hook(sid, hook_event_name="UserPromptSubmit", prompt=text, **extra)

    def skill(args, sid, **extra):
        return hook(sid, hook_event_name="PreToolUse", tool_name="Skill",
                    tool_input={"skill": "sdlc:intent", "args": args}, **extra)

    def bash(sid="i1", command="git status"):
        return hook(sid, hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": command})

    for i, (text, want) in enumerate([("/sdlc:intent", "[intent] new idea"), ("/sdlc:intent export to csv", "[intent] new idea"),
                                      ("/sdlc:intent 3 columns in the export", "[intent] new idea"), ("/sdlc:retro", "[retro]"),
                                      ("/sdlc:retro since 2026-12-01", "[retro]"), ("/sdlc:setup check", "[setup]"), ("/sdlc:maintenance", "")]):
        yield typed(text, f"n{i}") == want and typed("an answer", f"n{i}") == "", f"      Start {text}: {want or 'nothing'}"
    yield hook("n9", hook_event_name="PreToolUse", tool_name="Skill", tool_input={"skill": "sdlc:intent", "args": "export to csv"}) == "[intent] new idea", \
        "      Start an idea, called by Claude"
    fresh = {"cwd": BARE, "session_id": "n10", "hook_event_name": "UserPromptSubmit"}
    out = [context(run("phase_title.py", {**fresh, "prompt": text}, BARE, desk).stdout) for text in ("hi", "/sdlc:intent 4", "/sdlc:setup")]
    yield out[:2] == ["", ""] and '"[setup]"' in out[2], "      Start setup in a project that isn't set up: the only title there"
    def phase_label(sid):
        with open(os.path.join(ENV["CLAUDE_PLUGIN_DATA"], f"title-{sid}.json"), encoding="utf-8") as f:
            return json.load(f).get("label")

    yield typed("/intent 37") == "", "      Intent an unprefixed skill: nothing"
    yield typed("/sdlc:intent 37", env={"CLAUDE_CODE_ENTRYPOINT": "cli"}) == "", "      Intent in a terminal: nothing"
    yield skill("37", "i2", agent_id="a1") == "", "      Intent inside a subagent: nothing"
    yield typed("/sdlc:intent 37") == "[intent] #37", "      Intent typed: the issue number at once"
    yield skill("#37", "i2") == "[intent] #37", "      Intent called by Claude: the same"
    yield typed("some answer") == "" and bash() == "", "      Intent the title stays while questions are answered"
    git(root, "switch", "-q", "-c", "37-tabs")
    yield bash() == "", "      Intent ...and on the new branch, before the file"
    write(root, "docs/work/37-tabs/intent.md", draft)
    yield bash() == "[intent] #37 tabs", "      Intent the file exists: the full title"
    write(root, "docs/work/37-tabs/intent.md", ok)
    bash()
    typed("/sdlc:spec 37")
    typed("continue", "i3")
    yield typed("/sdlc:intent 37") == "" and phase_label("i3") == "[spec] #37 tabs", "      Intent started again later: the files and a started spec win"
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "item")
    git(root, "switch", "-q", "main")
    yield typed("/sdlc:intent 38") == "[intent] #38", "      Intent the next item in the same session"
    write(root, "docs/work/39-old/intent.md", ok)
    yield typed("/sdlc:intent 39") == "", "      Intent an item that already has its folder: nothing until its branch"
    git(root, "switch", "-q", "-c", "40-new")
    write(root, "docs/work/40-new/intent.md", ok)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "item 40")
    git(root, "switch", "-q", "main")
    typed("/sdlc:spec 40", "i4")
    git(root, "switch", "-q", "40-new")
    yield bash("i4") == "[spec] #40 new", "      Begin typed with the number on the default branch: shown on the item's"
    yield typed("hi", "i5") == "" and typed("/sdlc:intent", "i5") == "[spec] #40 new", "      Intent without a number on an item's branch: that item"
    yield typed("/sdlc:intent 42: more detail", "i6") == "[intent] #42", "      Intent a number and more words: the issue"
    yield typed("/sdlc:intent 41", "i4") == "[intent] #41", "      Intent from another item's branch: the new issue"
    yield bash("i4") == "" and typed("an answer", "i4") == "", "      Intent ...and it stays while that item doesn't move"
    write(root, "docs/work/40-new/spec.md", draft)
    write(root, "docs/work/40-new/spec.md", ok)
    yield bash("i4", "sed -i s/draft/approved/ docs/work/40-new/spec.md") == "[spec ✓] #40 new", "      Intent given up, the branch's item moves on: its title again"
    for name in ("plan.md", "verify.md"):
        write(root, f"docs/work/40-new/{name}", ok)
    write(root, "docs/work/40-new/review.md", "# R\n\nApproved for merge by A on 2026-12-22 (in chat)\n")
    yield typed("/sdlc:intent 41", "i4") == "[intent] #41", "      Intent the next one from a finished item's branch"
    git(root, "switch", "-q", "-c", "41-next")
    yield bash("i4") == "", "      Intent ...on its new branch, before the file: not back to the finished item"
    write(root, "docs/work/41-next/intent.md", draft)
    yield bash("i4") == "[intent] #41 next", "      Intent ...then its full title"


def small_change_cases():
    """An intent that turned into a small change: no folder ever comes, so the branch's first commit is the sign."""
    import phase
    root = make_repo("phase-small", {})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "profile")
    git(root, "update-ref", "refs/remotes/origin/main", "main")

    def step(state, **more):
        return phase.advance(root, state, **more)

    state = step({}, intent="37")
    git(root, "switch", "-q", "-c", "37-typo")
    state = step(state)
    yield state["label"] == "[intent] #37", "      Small the new branch, no commit yet: still the intent"
    git(root, "commit", "-q", "--allow-empty", "-m", "Fix the typo")
    yield step({}) == {} and step({"label": "[intent] #38", "branch": "", "over": ""})["label"] == "[intent] #38", \
        "      Small only for the issue whose intent this session showed"
    state = step(state)
    yield state["label"] == "[small] #37 typo", "      Small its first commit, without a folder"
    yield step(state) == state, "      Small ...and it stays"
    grew = step(step(state, intent="37"))
    yield grew["label"] == "[intent] #37", "      Small it grew: the intent stays while it's discussed, before its file"
    git(root, "switch", "-q", "main")
    grew = step(state, intent="37")
    git(root, "switch", "-q", "37-typo")
    yield step(grew)["label"] == "[intent] #37", "      Small ...also when the intent started on another branch"
    git(root, "switch", "-q", "main")
    yield step(state) == state, "      Small back on the default branch, not merged: the same"
    git(root, "merge", "-q", "--no-ff", "-m", "Merge", "37-typo")
    git(root, "update-ref", "refs/remotes/origin/main", "main")
    yield step(state)["label"] == "[done] #37 typo", "      Small merged and pulled: done"
    git(root, "commit", "-q", "--allow-empty", "-m", "Not pushed")
    git(root, "switch", "-q", "37-typo")
    ahead = step({}, intent="39")  # started on another branch than the one the new branch comes from
    git(root, "switch", "-q", "main")
    git(root, "switch", "-q", "-c", "39-other")
    ahead = step(ahead)
    yield ahead["label"] == "[intent] #39", "      Small a new branch from unpushed commits has none of its own yet"
    git(root, "commit", "-q", "--allow-empty", "-m", "Its own")
    yield step(ahead)["label"] == "[small] #39 other", "      Small ...until its first one"
    git(root, "switch", "-q", "-c", "37-typo-2", "main")
    git(root, "commit", "-q", "--allow-empty", "-m", "It grew")
    write(root, "docs/work/37-typo/intent.md", "# X\n\nStatus: draft\n")
    yield step({**state, "branch": "37-typo-2"})["label"] == "[intent] #37 typo", "      Small it grew: the folder wins"


def small_title_cases():
    """A small change that began as an idea, one that a new session continues, and a branch that only starts with a number."""
    root = make_repo("phase-small-title", {})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "profile")
    git(root, "update-ref", "refs/remotes/origin/main", "main")

    def hook(sid, **event):
        out = run("phase_title.py", {"cwd": root, "session_id": sid, **event}, root, {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"}).stdout
        got = re.search(r'"(\[.*?)"', context(out))
        return got.group(1) if got else ""

    def typed(sid, text):
        return hook(sid, hook_event_name="UserPromptSubmit", prompt=text)

    def shell(sid, *args):
        git(root, *args)
        return hook(sid, hook_event_name="PostToolUse", tool_name="Bash", tool_input={"command": f"git {' '.join(args)}"})

    yield typed("a", "/sdlc:intent the button has a typo") == "[intent] new idea", "      Small an idea"
    yield shell("a", "switch", "-q", "-c", "52-button-typo") == "", "      Small ...its branch, no commit yet: still the idea"
    yield shell("a", "commit", "-q", "--allow-empty", "-m", "Fix it") == "[small] #52 button-typo", "      Small ...its first commit"
    yield typed("b", "hi") == "" and typed("b", "continue") == "[small] #52 button-typo", "      Small continued in a new session"
    git(root, "switch", "-q", "main")
    yield typed("c", "continue #52") == "", "      Small continued from the default branch: not there yet"
    yield shell("c", "switch", "-q", "52-button-typo") == "[small] #52 button-typo", "      Small ...on its branch"
    git(root, "switch", "-q", "main")
    yield shell("d", "switch", "-q", "-c", "2024-cleanup") == "" and shell("d", "commit", "-q", "--allow-empty", "-m", "x") == "", \
        "      Small a branch that only starts with a number: nothing"
    # An item with a folder: a session about something else gets no title from the branch, one that switches to it does.
    write(root, "docs/work/60-tags/intent.md", "# X\n\nStatus: draft\n")
    git(root, "switch", "-q", "-c", "60-tags", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "intent")
    yield typed("e", "release 1.2") == "" and typed("e", "/sdlc:setup check") == "[setup]" and typed("e", "yes") == "", "      Title setup on an item's branch: [setup], not the item"
    def line(sid):
        r = subprocess.run([os.path.join(BIN, "sdlc-statusline")], capture_output=True, text=True, timeout=30, env=ENV, input=json.dumps({"cwd": root, "session_id": sid}))
        return re.sub(r"\x1b\[[0-9;]*m", "", r.stdout).strip()

    for i, (start, shown) in enumerate([("/sdlc:setup check", "[setup]"), ("/sdlc:retro", "[retro]"), ("/sdlc:intent an export", "[intent] new idea")]):
        sid = f"small-title-{i}"  # the groups run at the same time and share the state folder: no name twice
        yield typed(sid, start) == shown and line(sid) == "[intent] #60 tags", f"      Title {shown} on an item's branch: the status line still shows the item"
        yield typed(sid, "yes") == "" and typed(sid, "continue") == "[intent] #60 tags" and line(sid) == "[intent] #60 tags", \
            f"      Title ...and after {shown}, continue brings the item back"
    git(root, "switch", "-q", "main")
    yield typed("small-title-9", "/sdlc:retro") == "[retro]" and line("small-title-9") == "", "      Title [retro] on the default branch: nothing in the status line"
    typed("f", "let's look at the open work")
    yield shell("f", "switch", "-q", "60-tags") == "[intent] #60 tags", "      Title the session switches to the item's branch: set it"


def approver_cases():
    """The session is told the name for the approval lines."""
    root = make_repo("approver", {})
    def told():
        return next((line for line in run("session_context.py", {"cwd": root, "source": "startup"}, root).stdout.splitlines() if "Approver" in line), "")
    git(root, "config", "user.name", "Ada Example")
    yield "Ada" in told() and "Example" not in told(), "      Start the approver: the first name in user.name"
    git(root, "config", "sdlc.approver", "Grace H.")
    yield "Grace H." in told() and "Ada" not in told(), "      Start the approver: sdlc.approver wins, as it is"
    out = run("session_context.py", {"cwd": root, "source": "startup"}, root, {"SDLC_UNATTENDED": "1"}).stdout
    yield "Approver" not in out, "      Start the approver: not in an unattended run"


def same_label_cases():
    """The title and the status line of one session show the same stage after every step."""
    root = make_repo("phase-same", {})
    git(root, "commit", "-q", "--allow-empty", "-m", "first")
    ok, draft = "# X\n\nStatus: approved by A on 2026-12-22 (in chat)\n", "# X\n\nStatus: draft\n"
    item, title = "docs/work/37-tabs", ""

    def step(what, want, sid="same", **event):
        nonlocal title
        for entry in ("claude-desktop", "cli"):  # the same steps in an app session and in a terminal session
            out = run("phase_title.py", {"cwd": root, "session_id": f"{sid}-{entry}", **event}, root,
                      {"CLAUDE_CODE_ENTRYPOINT": entry}).stdout
            got = re.search(r'"(\[.*?)"', context(out))
            if entry == "claude-desktop":
                title = got.group(1) if got else title
            else:
                quiet = not got
        r = subprocess.run([os.path.join(BIN, "sdlc-statusline")], capture_output=True, text=True, timeout=30, env=ENV,
                           input=json.dumps({"cwd": root, "session_id": f"{sid}-cli"}))
        line = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout).strip()
        return title == line == want and quiet, f"      Same  {what}: {want or 'nothing'}" + \
            ("" if title == line == want else f" (title {title!r}, status line {line!r})")

    def typed(text):
        return {"hook_event_name": "UserPromptSubmit", "prompt": text}

    def skill(name):
        return {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": name, "args": "37"}}

    bash = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": "git status"}}

    yield step("no work item", "", **typed("hi"))
    yield step("intent typed", "[intent] #37", **typed("/sdlc:intent 37"))
    yield step("a question answered", "[intent] #37", **typed("yes"))
    run("session_context.py", {"cwd": root, "source": "startup", "session_id": "same-cli"}, root)
    bare = {k: v for k, v in ENV.items() if k != "CLAUDE_PLUGIN_DATA"}  # as the terminal runs it
    r = subprocess.run([os.path.join(ENV["CLAUDE_PLUGIN_DATA"], "sdlc-statusline")], capture_output=True, text=True,
                       timeout=30, env=bare, input=json.dumps({"cwd": root, "session_id": "same-cli"}))
    yield "[intent] #37" in r.stdout, "      Same  through the stub, which has to say where the state is"
    git(root, "switch", "-q", "-c", "37-tabs")
    yield step("its branch, no file yet", "[intent] #37", **bash)
    write(root, f"{item}/intent.md", draft)
    yield step("intent.md saved", "[intent] #37 tabs", **bash)
    write(root, f"{item}/intent.md", ok)
    yield step("intent approved", "[intent ✓] #37 tabs", **bash)
    yield step("spec started", "[spec] #37 tabs", **skill("sdlc:spec"))
    write(root, f"{item}/spec.md", ok)
    yield step("spec approved", "[spec ✓] #37 tabs", **bash)
    yield step("plan started", "[plan] #37 tabs", **skill("sdlc:plan-work"))
    write(root, f"{item}/plan.md", ok)
    yield step("plan approved", "[build] #37 tabs", **bash)
    yield step("verify started", "[verify] #37 tabs", **skill("sdlc:verify"))
    write(root, f"{item}/verify.md", ok)
    yield step("verify approved", "[verify ✓] #37 tabs", **bash)
    yield step("review started", "[review] #37 tabs", **skill("sdlc:review-work"))
    write(root, f"{item}/review.md", "# R\n\nMerge approval: on GitHub, 1 required, requested from @b on 2026-12-22\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "item")
    yield step("waiting for GitHub", "[approval] #37 tabs", **bash)
    git(root, "update-ref", "refs/remotes/origin/main", "main")
    git(root, "switch", "-q", "main")
    yield step("on the default branch, not merged", "[approval] #37 tabs", **bash)
    git(root, "merge", "-q", "--no-ff", "--no-edit", "37-tabs")
    git(root, "update-ref", "refs/remotes/origin/main", "main")
    yield step("merged and pulled", "[done] #37 tabs", **bash)
    yield step("the next intent", "[intent] #38", **typed("/sdlc:intent 38"))
    git(root, "switch", "-q", "37-tabs")
    yield step("another item's branch", "[done] #37 tabs", **{**bash, "tool_input": {"command": "git switch 37-tabs"}})
    yield step("an intent from there", "[intent] #39", **typed("/sdlc:intent 39"))
    yield step("another session, nothing started", "[done] #37 tabs", sid="other", **typed("continue"))


def team_phase_cases():
    """phase.py, team mode: the merge approval is on GitHub, so done is the branch merged, from local refs only."""
    import phase
    root = make_repo("phase-team", {"sealedPaths": [SEALED]}, branch="38-team")
    item = os.path.join(root, "docs", "work", "38-team")
    ok = "# X\n\nStatus: approved by A on 2026-12-20 (in chat)\n"
    for name in ("intent", "spec", "plan", "verify"):
        write(item, f"{name}.md", ok)
    write(item, "review.md", "# R\n\nPR: #9\nMerge approval: on GitHub, 1 required, requested from @bob on 2026-12-20\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "item")
    yield phase.label(root) == "[approval] #38 team", "      Team  GitHub line, no origin at all: approval"
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD~1")
    yield phase.label(root) == "[approval] #38 team", "      Team  origin/main without the branch's commits: approval"
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    yield phase.label(root) == "[done] #38 team", "      Team  branch in origin/main, no origin/HEAD: done"
    git(root, "update-ref", "-d", "refs/remotes/origin/main")
    git(root, "update-ref", "refs/remotes/origin/trunk", "HEAD")
    git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    yield phase.label(root) == "[done] #38 team", "      Team  default branch from origin/HEAD: done"
    out = run("session_context.py", {"cwd": root, "source": "startup"}, root).stdout
    yield "(phase: done)" in out, "      Team  session start sees it merged"
    write(item, "plan.md", "# X\n\nStatus: draft\n")
    git(root, "commit", "-qam", "late change")
    yield phase.label(root) == "[plan] #38 team", "      Team  an earlier stage reopened still wins"
    write(item, "plan.md", ok)
    git(root, "commit", "-qam", "re-approved")
    yield phase.label(root) == "[approval] #38 team", "      Team  a commit after the merge: approval again"
    git(root, "switch", "-q", "-c", "other")
    yield phase.label(root, "38-team") == "[approval] #38 team", "      Team  named branch: its own tip, not HEAD"
    git(root, "update-ref", "refs/remotes/origin/trunk", "38-team")
    yield phase.label(root, "38-team") == "[done] #38 team", "      Team  named branch merged: done"
    yield phase.label(root, "feat/38-team") == "[approval] #38 team", "      Team  named branch that doesn't exist: approval"
    git(root, "switch", "-q", "-c", "38-again", "38-team")  # a fresh branch off the merged item: nothing of its own
    yield phase.label(root) == "[done] #38 team", "      Team  new branch without commits of its own: done"
    write(item, "review.md", "# R\n\nApproved for merge by A on 2026-12-20 (in chat)\nMerge approval: on GitHub\n")
    yield phase.label(root, "feat/38-team") == "[done] #38 team", "      Team  the solo line still means done"


def gap_cases():
    """Edge cases across the hooks."""
    def stop(root):
        out = run("stop_tests.py", {"cwd": root}, root).stdout
        return json.loads(out) if out.strip() else None

    def tail(got):
        return got["reason"].split("\n\n", 1)[-1] if got else ""

    no_test = make_repo("gap-notest", {"paths": {"code": ["src/"]}})
    write(no_test, "src/a.cs", "a")
    yield stop(no_test) is None, "      Stop  no test command: does nothing"
    red = "printf 'head\\nFAIL: x\\nlast line\\n'; exit 1"
    plain = make_repo("gap-nolines", {"commands": {"test": red}})
    write(plain, "src/a.cs", "a")
    yield tail(stop(plain)) == "head\nFAIL: x\nlast line", "block Stop  no failureLines: the end of the output"
    bad_re = make_repo("gap-badre", {"commands": {"test": red}, "stopTests": {"failureLines": "["}})
    write(bad_re, "src/a.cs", "a")
    yield tail(stop(bad_re)) == "head\nFAIL: x\nlast line", "block Stop  bad failureLines regex: the end of the output"
    long = make_repo("gap-long", {"commands": {"test": f"{sys.executable} -c \"print('E' * 9000)\"; exit 1"}})
    write(long, "src/a.cs", "a")
    yield tail(stop(long)) == "E" * 4000, "block Stop  long output: cut at 4000 characters"

    def edit(root, rel):
        return run("format_on_edit.py", {"cwd": root, "tool_name": "Edit", "tool_input": {"file_path": rel}}, root)

    two = make_repo("gap-fmt", {"commands": {"format": [{"match": r"\.txt$", "run": "echo first > {file}"},
                                                        {"match": r"\.txt$", "run": "echo second > {file}"}]}})
    write(two, "a.txt", "x\n")
    edit(two, "a.txt")
    yield open(os.path.join(two, "a.txt")).read() == "first\n", "      Fmt   two entries match: only the first runs"
    bad_fmt = make_repo("gap-fmt-re", {"commands": {"format": [{"match": "[", "run": "true"}]}})
    write(bad_fmt, "a.txt", "x\n")
    r = edit(bad_fmt, "a.txt")
    yield r.returncode == 1 and "bad regex" in r.stderr, "      Fmt   bad regex: hook error naming it"

    data = ENV["CLAUDE_PLUGIN_DATA"]
    old, new = write(data, "rules-gap-old.json", "{}"), write(data, "rules-gap-new.json", "{}")
    old_title, new_title = write(data, "title-gap-old.json", "{}"), write(data, "title-gap-new.json", "{}")
    then = time.time() - 20 * 86400
    os.utime(old, (then, then))
    os.utime(old_title, (then, then))
    run("session_context.py", {"cwd": REPO, "source": "startup", "session_id": "gap"}, REPO)
    yield not os.path.exists(old) and os.path.exists(new), "      Rule  startup prunes state older than 14 days"
    yield not os.path.exists(old_title) and os.path.exists(new_title), "      Title startup prunes its state too"

    def touch(session):
        event = {"cwd": REPO, "session_id": session, "tool_name": "Read", "tool_input": {"file_path": "docs/work/1-x/a.md"}}
        return context(run("plugin_rules.py", event, REPO).stdout)

    touch("gap-r")
    out = run("session_context.py", {"cwd": REPO, "source": "resume", "session_id": "gap-r"}, REPO).stdout
    yield "Session context (resume)" in out and touch("gap-r") == "", "      Start resume: rules not added again"
    stub = os.path.join(data, "sdlc-statusline")
    write(data, "sdlc-statusline", "old")
    run("session_context.py", {"cwd": REPO, "source": "startup", "session_id": "gap-s"}, REPO)
    yield os.path.join(PLUGIN, "bin", "sdlc-statusline") in open(stub).read(), "      Stub  stale stub rewritten"
    tmp = os.path.join(BASE, "gap-tmp")
    os.makedirs(tmp)
    r = run("session_context.py", {"cwd": REPO, "source": "startup"}, REPO, {"CLAUDE_PLUGIN_DATA": "", "TMPDIR": tmp})
    yield r.returncode == 0 and "# The sdlc process" in r.stdout, "      Start no CLAUDE_PLUGIN_DATA: still runs"
    pr_repo = make_repo("gap-pr", {}, branch="37-tags")
    out = run("session_context.py", {"cwd": pr_repo, "source": "startup"}, pr_repo,
              {**FAKE_PATH, "FAKE_GH_MODE": "prjson"}).stdout
    yield "- PR #9 (open): Tags; closes #37 Tags" in out, "      Start the branch's PR named"

    known = {"ciCheck", "reviewCheck", "defaultBranch", "setup", "build", "test", "requiredApprovals", "lastPushApproval",
             "commands", "marketplaceUrl", "pluginTag", "plugin", "pluginFolder", "cron", "checks",
             "entityNumber", "description"}  # the last two: claude-code-action's own, in branch_name_template
    for path in sorted(glob.glob(os.path.join(PLUGIN, "templates", "**", "*"), recursive=True)):
        if not os.path.isfile(path):
            continue
        text = open(path).read()
        found = set(re.findall(r"(?<!\$)\{\{(\w+)\}\}", text))
        yield found <= known, f"      Tmpl  {os.path.relpath(path, PLUGIN)}: placeholders known" + \
            (f" (unknown {sorted(found - known)})" if found - known else "")
    ruleset = open(os.path.join(PLUGIN, "templates", "github", "ruleset.json")).read()
    for count, last_push in (("0", "false"), ("2", "true")):  # solo, team
        filled = ruleset.replace("{{requiredApprovals}}", count).replace("{{lastPushApproval}}", last_push)
        rules = json.loads(re.sub(r"\{\{\w+\}\}", "x", filled))["rules"]
        pr = next(r["parameters"] for r in rules if r["type"] == "pull_request")
        yield pr["required_approving_review_count"] == int(count) and pr["require_last_push_approval"] == (last_push == "true") \
            and pr["dismiss_stale_reviews_on_push"] is False, f"      Tmpl  ruleset.json is JSON once filled ({count} approvals)"


def set_up_cases():
    """A project counts as set up when its profile is here or on the default branch; otherwise the hooks stay silent."""
    def bash(root, cmd):
        return decision(run("guard_bash.py", {"cwd": root, "tool_name": "Bash", "tool_input": {"command": cmd}}, root).stdout)

    repo = make_repo("setup-old")
    git(repo, "branch", "old")
    write(repo, ".claude/sdlc.json", json.dumps({"sealedPaths": [SEALED], "commands": {"test": "true"}}))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "profile")
    git(repo, "switch", "-q", "old")
    yield not os.path.exists(os.path.join(repo, ".claude", "sdlc.json")), "      SetUp the older branch has no profile"
    yield bash(repo, "rm -rf x") == "deny" and bash(repo, f"cat {SEALED}/a") == "deny", "deny  SetUp profile on the default branch only: guarded"
    got = decision(run("protect_paths.py", {"cwd": repo, "tool_name": "Read", "tool_input": {"file_path": f"{SEALED}/a"}}, repo).stdout)
    yield got == "deny", "deny  SetUp ...by the file tools too"
    out = run("session_context.py", {"cwd": repo, "source": "startup"}, repo).stdout
    yield "# The sdlc process" in out and "use the one on the default branch" in out and SEALED in out, "      SetUp ...and the session is told"
    git(repo, "switch", "-q", "main")
    write(repo, ".claude/sdlc.json", "not json")
    git(repo, "commit", "-qam", "broken")
    git(repo, "switch", "-q", "old")
    yield bash(repo, "git status") == "ask", "ask   SetUp the default branch's profile can't be read: asks"
    git(repo, "update-ref", "refs/remotes/origin/main", "main~1")
    yield bash(repo, "git status") is None and bash(repo, "rm -rf x") == "deny", "deny  SetUp origin's state counts before the local branch"

    for script, event in [
        ("protect_paths.py", {"tool_name": "Write", "tool_input": {"file_path": f"{PLUG}/bin/sdlc-x"}}),
        ("protect_paths.py", {"tool_name": "Grep", "tool_input": {"pattern": "x"}}),
        ("review_gate.py", {"tool_name": "Bash", "tool_input": {"command": "gh pr create --fill"}}),
        ("plugin_rules.py", {"tool_name": "Read", "tool_input": {"file_path": ".github/workflows/ci.yml"}}),
        ("phase_title.py", {"hook_event_name": "UserPromptSubmit", "prompt": "/sdlc:intent 3"}),
        ("subagent_context.py", {"agent_type": "Explore"}), ("stop_tests.py", {}),
    ]:
        r = run(script, {"cwd": BARE, "session_id": "bare", **event}, BARE, {"CLAUDE_CODE_ENTRYPOINT": "claude-desktop"})
        yield r.returncode == 0 and r.stdout + r.stderr == "", f"      SetUp no profile, silent: {script} {event.get('tool_name', '')}"
    out = run("session_context.py", {"cwd": BARE, "source": "startup"}, BARE, {"SDLC_UNATTENDED": "1"}).stdout
    yield "# The sdlc process" in out, "      SetUp no profile, unattended run: still gets the process"
    yield "No project profile" in out and "use the one on the default branch" not in out, "      SetUp ...and is told that nothing guards it"


def record_cases():
    """review_record.py finds the reviewed branch by its commit, wherever the session runs."""
    repo = make_repo("record", {})
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "profile")
    tree = os.path.join(BASE, "record-tree")
    git(repo, "worktree", "add", "-q", "-b", "5-x", tree)
    write(tree, "src/a.cs", "a")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "a")
    first = git(tree, "rev-parse", "HEAD")

    def review(sha):
        run("review_record.py", {"cwd": repo, "agent_type": REVIEWER, "last_assistant_message": f"Fine.\n\nReviewed commit: {sha}"}, repo)

    def gate(command):
        return decision(run("review_gate.py", {"cwd": repo, "tool_name": "Bash", "tool_input": {"command": command}}, repo).stdout)

    pr = f"cd {tree} && gh pr create --fill"
    review(git(repo, "rev-parse", "HEAD"))
    yield gate(pr) == "deny", "deny  Rec   main's commit stated: no review of the branch"
    review(first)
    yield gate(pr) is None and gate("gh pr create --fill --head 5-x") is None, "None  Rec   branch in a worktree, session in the main checkout"
    state = json.load(open(os.path.join(repo, ".git", "sdlc-reviewed.json")))
    yield "main" not in state, "      Rec   nothing recorded for the default branch"
    write(tree, "src/b.cs", "b")
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "b")
    yield gate(pr) == "deny", "deny  Rec   a commit after it"
    review(git(tree, "rev-parse", "HEAD"))
    review(first)
    yield gate(pr) is None, "None  Rec   an older review that ends later doesn't undo the newer one"


def record_silent_cases():
    """review_record.py in a project without a profile: nothing is written."""
    repo = make_repo("record-bare", branch="main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "a")
    git(repo, "switch", "-q", "-c", "5-x")
    git(repo, "commit", "-q", "--allow-empty", "-m", "b")
    state = os.path.join(repo, ".git", "sdlc-reviewed.json")

    def review():
        return run("review_record.py", {"cwd": repo, "agent_type": REVIEWER,
                                        "last_assistant_message": f"Reviewed commit: {git(repo, 'rev-parse', 'HEAD')}"}, repo)

    r = review()
    yield r.returncode == 0 and r.stdout + r.stderr == "" and not os.path.exists(state), "      Rec   project not set up: silent, nothing written"
    write(repo, ".claude/sdlc.json", "{}")
    review()
    yield os.path.exists(state), "      Rec   ...with a profile: recorded"


def slow_stop_cases():
    """stop_tests.py: a command of its own, a time limit, odd output, no git."""
    def stop(root, active=False, sid=None, **env):
        event = {"cwd": root, "stop_hook_active": active, **({"session_id": sid} if sid else {})}
        r = run("stop_tests.py", event, root, env)
        return json.loads(r.stdout) if r.stdout.strip() else ("crash" if r.returncode else None)

    odd = make_repo("stop-odd", {"commands": {"test": "printf 'FAIL \\377\\376 x\\n'; exit 1"}})
    write(odd, "a.py", "a")
    got = stop(odd)
    yield got not in (None, "crash") and got["decision"] == "block" and "FAIL" in got["reason"], "block Stop  output that isn't UTF-8"
    quick = make_repo("stop-quick", {"commands": {"test": "exit 1"}, "stopTests": {"command": "true"}})
    write(quick, "a.py", "a")
    yield stop(quick) is None, "      Stop  stopTests.command runs instead of commands.test"

    mark = os.path.join(BASE, "slow-ran")
    slow = make_repo("stop-slow", {"commands": {"test": f"echo x >> {mark}; sleep 30"}})
    write(slow, "a.py", "a")
    start = time.time()
    got = stop(slow, SDLC_STOP_LIMIT="1")
    yield time.time() - start < 15 and got["decision"] == "block" and "NOT checked" in got["reason"] \
        and "stopTests.command" in got["reason"], "block Stop  out of time: says so once"
    got = stop(slow, active=True, SDLC_STOP_LIMIT="1")
    yield "decision" not in got and "systemMessage" in got and open(mark).read().count("x") == 1, \
        "      Stop  same code again: a warning, not another run"
    write(slow, "a.py", "b")
    got = stop(slow, active=True, SDLC_STOP_LIMIT="1")
    yield "decision" not in got and "NOT checked" in got["systemMessage"], "      Stop  other code, already blocked: a warning"

    bare = os.path.join(BASE, "stop-nogit")
    write(bare, ".claude/sdlc.json", json.dumps({"commands": {"test": "echo red; exit 1"}}))
    write(bare, "a.py", "a")
    env = {"GIT_CEILING_DIRECTORIES": BASE}
    yield stop(bare, sid="ng", **env) is None, "      Stop  no git, nothing edited: may stop"
    run("code_changes.py", {"cwd": bare, "session_id": "ng", "hook_event_name": "PostToolUse", "tool_name": "Edit",
                            "tool_input": {"file_path": "a.py"}}, bare, env)
    got = stop(bare, sid="ng", **env)
    yield got not in (None, "crash") and got["decision"] == "block", "block Stop  no git, code edited: the tests run"
    got = stop(bare, active=True, sid="ng", **env)
    yield got not in (None, "crash") and "decision" not in got and "still red" in got["systemMessage"], "      Stop  no git, red again: a warning"
    out = run("session_context.py", {"cwd": bare, "source": "startup"}, bare, env).stdout
    yield "Not a git repository" in out, "      Start no git: says so"


def runner_cases():
    """hooks/run.sh: without a working python3 a set-up project is blocked, and any other isn't bothered."""
    broken = os.path.join(BASE, "broken-python")
    write(broken, "python3", "#!/bin/sh\nexit 3\n")
    os.chmod(os.path.join(broken, "python3"), 0o755)
    none = os.path.join(BASE, "no-python")
    os.makedirs(none)
    for tool in ("sh", "git", "dirname"):
        os.symlink(shutil.which(tool), os.path.join(none, tool))

    def start(script, root, path):
        return subprocess.run([shutil.which("sh"), os.path.join(HOOKS, "run.sh"), script], input='{"cwd": "%s"}' % root, text=True,
                              capture_output=True, env={**ENV, "PATH": path, "CLAUDE_PROJECT_DIR": root})

    def reviewer(root, path, **event):
        event = {"cwd": root, "tool_name": "Bash", "tool_input": {"command": "ls \\n $x `x` \"agent_type\":\"sdlc:code-reviewer\""}, **event}
        return subprocess.run([shutil.which("sh"), os.path.join(HOOKS, "run.sh"), "reviewer_git_only.py"], input=json.dumps(event),
                              text=True, capture_output=True, env={**ENV, "PATH": path, "CLAUDE_PROJECT_DIR": root})

    os.symlink(shutil.which("cat"), os.path.join(none, "cat"))
    yield reviewer(BARE, none, agent_type=REVIEWER).returncode == 2, "block Run   the reviewer agent, no python3, project not set up"
    yield reviewer(BARE, f"{broken}:{none}", agent_type=REVIEWER).returncode == 3, "block Run   the reviewer agent, python3 fails, not set up"
    for path, kind in ((none, None), (f"{broken}:{none}", None), (none, "other:code-reviewer")):
        r = reviewer(BARE, path, **({"agent_type": kind} if kind else {}))
        yield r.returncode == 0 and r.stdout + r.stderr == "", "      Run   ...anyone else there: silent, also when the command names it"
    r = reviewer(BARE, ENV["PATH"], agent_type=REVIEWER)
    yield decision(r.stdout) == "deny", "deny  Run   the reviewer agent, all well, not set up"
    r = reviewer(BARE, ENV["PATH"], agent_type=REVIEWER, tool_input={"command": "git log --format='%h \\n'"})
    yield r.returncode == 0 and r.stdout == "", "None  Run   ...one git command: its input arrives unchanged"
    for script in ("protect_paths.py", "guard_bash.py", "review_gate.py", "reviewer_git_only.py"):
        r = start(script, REPO, none)
        yield r.returncode == 2 and "python3 isn't installed" in r.stderr, f"block Run   no python3: {script}"
    r = start("session_context.py", REPO, none)
    yield r.returncode == 0 and "python3 isn't installed" in r.stdout, "      Run   no python3: the session is told"
    r = start("format_on_edit.py", REPO, none)
    yield r.returncode == 0 and r.stdout + r.stderr == "", "      Run   no python3: other hooks stay quiet"
    yield start("guard_bash.py", REPO, broken).returncode == 3, "      Run   python3 fails: passed on (hooks.json blocks on it)"
    old = make_repo("run-old")
    git(old, "branch", "old")
    write(old, ".claude/sdlc.json", "{}")
    git(old, "add", "-A")
    git(old, "commit", "-q", "-m", "profile")
    git(old, "switch", "-q", "old")
    yield start("guard_bash.py", old, none).returncode == 2, "block Run   no python3, profile on the default branch only"
    for path, what in ((none, "no python3"), (broken, "python3 fails")):
        path = path if path == none else f"{path}:{none}"
        r = start("guard_bash.py", BARE, path)
        yield r.returncode == 0 and r.stdout + r.stderr == "", f"      Run   {what}, project not set up: silent"
    event = json.dumps({"cwd": REPO, "tool_name": "Bash", "tool_input": {"command": "rm -rf x"}})
    r = subprocess.run(["sh", os.path.join(HOOKS, "run.sh"), "guard_bash.py"], input=event, text=True, capture_output=True,
                       env={**ENV, "CLAUDE_PROJECT_DIR": REPO})
    yield r.returncode == 0 and decision(r.stdout) == "deny" and "Recursive force delete" in r.stdout, "deny  Run   the hook's input and answer pass through"


def protected_name_cases():
    """protectedPaths are paths in the checkout: the same name above it, or deeper in it, isn't one."""
    root = make_repo("src/proj", {"protectedPaths": ["src", "db/schema"]})
    os.makedirs(os.path.join(root, "lib"))
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "profile")
    tree, link = os.path.join(BASE, "src", "proj-tree"), os.path.join(BASE, "proj-link")
    git(root, "worktree", "add", "-q", "-b", "other", tree)
    os.symlink(root, link)
    for cwd, cmd, want in [
        (tree, f"rm {root}/src/a", "ask"), (root, f"rm {tree}/src/a", "ask"), (root, f"cd {tree} && rm src/a", "ask"),
        (tree, "rm src/a", "ask"), (tree, f"rm {root}/a.tmp", None), (root, f"rm {tree}/lib/src/a", None),
        (root, f"rm {link}/src/a", "ask"), (root, f"cd {link} && rm src/a", "ask"), (root, f"rm {link}/a.tmp", None),
        (root, "cp a --target-directory=src/", "ask"), (root, "cp a --target-directory=db/schema", "ask"), (root, "cp a -tsrc", "ask"),
        (root, "cp a -t src", "ask"), (root, "cp a --target-directory src", "ask"), (root, "cp src/a --target-directory=lib", None),
        (root, "cp -rt src a", "ask"), (root, "cp -t lib src/a", None), (root, "rsync -t a src/", "ask"), (root, "rsync -rt src/ lib", None),
        (tree, f"cp {root}/a \"$UNKNOWN_PLACE\"", None), (tree, f"cp {link}/a \"$UNKNOWN_PLACE\"", None),
        (tree, f"cp {root}/src/a \"$UNKNOWN_PLACE\"", None), (f"{root}/src", "cp a \"$UNKNOWN_PLACE\"", "ask"),
        (root, "cp a \"$UNKNOWN_PLACE\"", None), (root, f"cp {root}/a \"$UNKNOWN_PLACE\"", None),
        (root, "echo x > notes.md", None), (root, "rm a.tmp", None), (root, f"rm {root}/a.tmp", None), (root, "rm lib/src/a", None),
        (root, "rm src/a", "ask"), (root, f"rm {root}/src/a", "ask"), (root, "cd src && rm a", "ask"), (root, "rm /tmp/src/a", None),
        (f"{root}/lib", "rm ../src/a", "ask"), (f"{root}/lib", "rm src/a", None), (root, "cp a db/schema/b", "ask"),
        (root, "F=src/a; rm $F", "ask"),
        (root, "F=src/$name; rm $F", "ask"), (root, "OUT=src/gen/$f; echo x > $OUT", "ask"), (root, "F=src/a; F=src/b; rm $F", "ask"),
        (root, "F=lib/a; F=src/b; rm $F", "ask"), (root, "for f in src/*; do rm $f; done", "ask"), (root, "F=$(ls src); rm $F", "ask"),
        (root, "FILES='a.tmp src/b'; rm $FILES", "ask"), (root, "FILES='a.tmp src/'$x; rm $FILES", "ask"),
        (root, "export F=src/$x; rm $F", "ask"), (root, "F+=src/$x; rm $F", "ask"), (root, f"F={root}/src/$x; rm $F", "ask"),
        (root, "rm $PWD/src/a", "ask"), (root, 'rm "$(pwd)/src/a"', "ask"), (root, "cd lib && rm $PWD/../src/a", "ask"),
        (root, "echo x > $(git rev-parse --show-toplevel)/src/a", "ask"), (f"{root}/lib", "rm $CLAUDE_PROJECT_DIR/src/a", "ask"),
        (root, "rm $(some-command)/src/a", "ask"), (root, "echo x > `some-command`/src/a", "ask"), (root, "rm {src/a,b}", "ask"),
        (root, "rm {lib,src}/a", "ask"), (root, "touch lib/{a,b}", None), (root, "rm $PWD/a.tmp", None), (root, "rm $(pwd)/lib/src/a", None),
        (root, "find src -name a -exec rm {} +", "ask"), (root, 'cp a "$(mktemp -d)"', None),
        (root, "S=$PWD; cd src && cp a $S/notes", None), (root, "S=$PWD; cd lib && cp a $S/src/a", "ask"),
        (root, "echo '" + json.dumps([{"a": 1, "b": 2, "c": 3}] * 40, separators=(",", ":")) + "' > $OUT", None),  # in time
        (root, "(cd src && ls); touch lib/x", None), (root, "(cd lib && ls); rm src/a", "ask"), (root, "(cd src; rm a)", "ask"),
        (root, "sed -i 's/x/" + json.dumps([{"a": 1, "b": 2, "c": 3}] * 40, separators=(",", ":")) + "/' lib/a", None),  # in time
        (root, "sed -i 's/" + "\\\\s" * 3000 + "/x/' lib/a", None),  # in time
        (root, "echo '" + " ".join(['{"a":1,"b":{"c":2,"d":3}}'] * 2000) + "' > $OUT", None),
        (root, "python3 -c 'run(\"ls > src/a\")'", "ask"), (root, "cd $D/src && rm a", "ask"),
        (root, "find . -path '*/src/*' -delete", "ask"), (root, "find . -name a -path './src/*' -exec rm {} +", "ask"),
        (root, "find . -regex '.*/src/.*' -delete", "ask"), (root, "find . -path '*/lib/*' -delete", None),
        (root, "find . -name '*.tmp' -delete", None), (root, "cd $D && rm a", None),
        (root, "F=lib/$x; rm $F", None), (root, f"F={root}/lib/$x; rm $F", None), (root, "FILES='a.tmp b.tmp'; rm $FILES", None), (root, "cp src/a \"$UNKNOWN_PLACE\"", None),
        (root, "mv src/a \"$UNKNOWN_PLACE\"", "ask"), (root, "sed -n 'w src/a' b", "ask"), (root, "sed -i 's/a$/b/' src/a", "ask"),
    ]:
        got = decision(run("guard_bash.py", {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": cmd}}, root).stdout)
        yield got == want, f"{str(got):5} Prot  {cmd.replace(BASE, '')} (cwd {cwd.replace(BASE, '')})"


def interrupted_stop_cases():
    """When Claude Code stops the hook, the tests it started stop too, also when they are only just starting."""
    slow = os.path.join(BASE, "slow-start")  # Python loads this file by itself: the hook gets hold of its tests a second after they started
    write(slow, "sitecustomize.py", "import subprocess, time\nstart = subprocess.Popen._execute_child\n"
          "def late(self, args, *rest):\n    start(self, args, *rest)\n    if 'still-running' in str(args):\n        open(__file__ + '.used', 'w').close()\n        time.sleep(1)\n"
          "subprocess.Popen._execute_child = late\n")
    for name, env in (("", {}), (" while they start", {"PYTHONPATH": slow})):
        marker = os.path.join(BASE, f"still-running{len(env)}")
        root = make_repo(f"stop-killed{len(env)}", {"commands": {"test": f"echo x > {marker}.on; sleep 3; echo x > {marker}"}})
        write(root, "a.py", "a")
        hook = subprocess.Popen(["sh", os.path.join(HOOKS, "run.sh"), "stop_tests.py"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env={**ENV, "CLAUDE_PROJECT_DIR": root, **env})
        hook.stdin.write(json.dumps({"cwd": root}).encode())
        hook.stdin.close()
        until = time.time() + 20
        while not os.path.exists(f"{marker}.on") and time.time() < until:
            time.sleep(0.1)
        hook.terminate()
        hook.wait(timeout=10)
        time.sleep(4)
        started, survived = os.path.exists(f"{marker}.on"), os.path.exists(marker)
        wrong = "they went on" if survived else "they never started" if not started else \
            "the slow start wasn't used" if env and not os.path.exists(os.path.join(slow, "sitecustomize.py.used")) else ""
        yield not wrong, f"      Stop  hook stopped from outside{name}: its tests stop too" + (f" ({wrong})" if wrong else "")


def spelling_cases():
    """Every common way to write a command, times every common way to write a path: a write into a protected folder or an
    installed copy is always caught, reading from it never. In one process, since these are many."""
    sys.path.insert(0, HOOKS)
    import guard_bash
    root = make_repo("spelling", {"protectedPaths": ["vendor", ".envrc"]})
    # After a bare -i such a word is a Mac's suffix or, on Linux, the file.
    for cmd, want in [("sed 's/a/b/' -i .envrc", "ask"), ("sed -e 's/a/b/' -i .envrc", "ask"), ("sed -i .bak 's/a/b/' .envrc", "ask"), ("sed -i .bak 's/.envrc/b$/' a.md", None),
                      ("sed 's/.envrc/b$/' -i .other", None)]:
        yield decision(run("guard_bash.py", {"cwd": root, "tool_input": {"command": cmd}}, root).stdout) == want, f"{want}  Bash  {cmd}"
    copy = "~/.claude/plugins/cache/m/p"
    paths = ["vendor", "./vendor", "lib/../vendor", f"{root}/vendor", "$PWD/vendor", "${PWD}/vendor", "$(pwd)/vendor", "`pwd`/vendor",
             "$(git rev-parse --show-toplevel)/vendor", copy, copy.replace("~", "$HOME")]
    ends = ["", "/a", "/$x", "/*", "/{a,b}"]
    writes = ["rm @", "rm lib @", "echo x > @", "echo x >> @", "echo x &> @", "echo x | tee -a @", "mv a @", "mv @ a", "cp a @", "cp a -t @",
              "cp a --target-directory=@", "install -m 644 a @", "rsync -a a @", "sed -i s/a/b/ @", "touch @", "mkdir -p @", "F=@; rm $F",
              "F=@; echo x > $F", "for f in @; do rm $f; done", "if true; then rm @; fi", "bash -c 'rm @'", "find @ -delete",
              "find . -path '@/*' -delete", "find . -type f -path '@' -exec rm {} +", "find . -path @ -exec mv {} /tmp ';'",
              "find . \\( -path '@/*' -o -name x \\) -delete", "find . -name .git -prune -o -path '@/*' -delete",
              "find . -path @ -exec rm -r {} \\; -prune", "find . \\( -path @ -o -name x \\) -exec mv {} /tmp \\; -prune",
              "find . -path '@/*' -delete -o -name x -prune", "find . ! \\( ! -path '@/*' \\) -delete",
              "find . -path '@/*' -exec bash -c 'rm {}' ';'",
              "find @ -exec rm {} +", "git rm @", "git checkout -- @", "(cd lib && ls); rm @", "cat <<X > @\nhi\nX"]
    folder_writes = ["(cd @; case $x in a) rm f ;; esac)", "(cd @; case $(uname) in Linux) rm f ;; esac)",
                     "(cd @; case `uname` in L|M) rm f ;; esac)", "(cd @; case $x in a|b) ls ;; (c) rm f ;; esac)", "(cd @ && ls > a)",
                     "(cd @ && ls) | (cd @ && cat > a)", "cd @ && rm a", "(cd @; rm a)", "cd @ && cp /tmp/a ."]
    reads = ["cp @/a /tmp/x", "cp -r @ /tmp/x", "cp @/a lib/", "cp @/a $PWD/lib/", "cp @/a $(pwd)/x", "cp -t lib @/a", "cat @/a > lib/x",
             "cat @/a >> $PWD/x", "cat @/a 2>/dev/null", "cat @/a | tee lib/x", "sed s/a/b/ @/a > lib/x", "T=@; cp $T/a lib/",
             "T=@ && S=/tmp/s; cp $T/a $S/", "S=$PWD; cp @/a $S/", "S=$PWD; cd @ && cp a $S/x", "S=$(pwd); cd @; cat a > $S/x",
             "(cd @ && ls) > lib/x", "N=$(cd @ && ls | wc -l); echo $N > lib/x", "(cd @; case $x in a) ls ;; esac) 2>&1 | tee lib/x",
             "A=$(cd @ && ls); B=$(touch lib/x)", "cd @ && ls 2>&1", "sort < @/a > lib/x", "cd @ && cat a > /tmp/x", "(cd @ && ls); touch lib/x", "rm lib/x; cd @ && ls", "for f in @/*; do cp $f lib/; done",
             "find @ -exec cat {} +", "find . -path '@/*' -exec cat {} +", "find . -not -path '@/*' -name x -delete",
             "find . \\( -path @ -o -path ./.git \\) -prune -o -name x -exec rm {} +", "find . -not \\( -path ./.git -o -path @ \\) -delete",
             "find . -path @ -type d -prune -o -name x -delete", "find . \\( -path ./a -o \\( -type d -path @ \\) \\) -prune -o -name x -delete",
             "find . ! -path '@/*' -name x -delete", "find . -path @ -prune -o -name x -delete", "find . -path '@/*' -exec cp {} lib/ ';'", "bash -c 'cp @/a lib/'", "install -m 644 @/a lib/", "rsync -a @/ lib/"]
    for shapes, places, caught in ((writes, [p + e for p in paths for e in ends], True), (folder_writes, paths, True), (reads, paths, False)):
        for shape in shapes:
            commands = [shape.replace("@", p) for p in places]
            wrong = [c for c in commands if bool(guard_bash.check(c, [], ["vendor"], root, root)) != caught]
            yield not wrong, f"{'stop ' if caught else 'None '} Spell {shape} ({len(commands)} paths)" + "".join(f"\n     wrong: {c}" for c in wrong[:5])


def signal_cases():
    """The tests run with the usual signals, though a shell starts a background command with SIGINT ignored."""
    show = "import signal; print([signal.getsignal(s) == signal.SIG_IGN for s in (signal.SIGINT, signal.SIGQUIT)]); raise SystemExit(1)"
    root = make_repo("stop-signals", {"commands": {"test": f"{sys.executable} -c '{show}'"}})
    write(root, "a.py", "a")
    r = subprocess.run(["sh", os.path.join(HOOKS, "run.sh"), "stop_tests.py"], input=json.dumps({"cwd": root}), text=True,
                       capture_output=True, env={**ENV, "CLAUDE_PROJECT_DIR": root})
    yield "[False, False]" in r.stdout, "      Stop  the tests get SIGINT and SIGQUIT as usual"


def root_plugin_cases():
    """With the plugin at the root of its repo, its bin/ folder isn't every path with "bin" in it."""
    root = make_repo("root-plugin", {})
    for folder in ("hooks", "bin", ".claude-plugin"):
        shutil.copytree(os.path.join(PLUGIN, folder), os.path.join(root, folder), ignore=shutil.ignore_patterns("__pycache__"))
    for cmd, want in [("rm -r src/bin/x", None), ("mkdir -p combine", None), ("rm -r node_modules/.bin", None), ("echo x > robin.md", None),
                      ("echo x > bin/sdlc-a", "ask"), ("cp -t bin a", "ask"), ("chmod +x bin/new", "ask"), ("ls bin", None)]:
        r = subprocess.run([sys.executable, os.path.join(root, "hooks", "guard_bash.py")], capture_output=True, text=True,
                           input=json.dumps({"cwd": root, "tool_name": "Bash", "tool_input": {"command": cmd}}),
                           env={**ENV, "CLAUDE_PROJECT_DIR": root})
        yield decision(r.stdout) == want, f"{str(decision(r.stdout)):5} Root  {cmd}"


def template_cases():
    """The workflow templates that /sdlc:setup fills in."""
    folder = os.path.join(PLUGIN, "templates", "github")
    texts = {name: open(os.path.join(folder, name), encoding="utf-8").read() for name in os.listdir(folder)}
    for name in ("claude.yml", "claude-maintenance.yml"):
        text = texts[name]
        yield "--branch '{{pluginTag}}'" in text and "plugin_marketplaces: '${{ runner.temp }}/sdlc-plugin'" in text, \
            f"      Tmpl  {name}: the plugin comes from a fixed release"
        yield text.index("Get the sdlc plugin") < text.index("anthropics/claude-code-action"), f"      Tmpl  {name}: fetched before it's used"
    rules = re.findall(r"Bash\((git [^)]*)\)", texts["claude.yml"])
    yield "git branch *" not in rules and "git branch -a *" not in rules and "git branch --list *" in rules, \
        "      Tmpl  claude.yml: git branch may list, not delete"
    steps = re.split(r"\n      - name: ", texts["claude-code-review.yml"])[1:]
    yield all("if: env.NO_SECRETS " in step for step in steps) and "pull_request_target:" not in texts["claude-code-review.yml"], \
        "      Tmpl  claude-code-review.yml: every step knows PRs without secrets"

    # What the allow rules rest on: git refuses to delete together with these.
    repo = make_repo("tmpl-branch")
    git(repo, "branch", "keep")
    for args in ("--list keep -D", "--show-current -D keep", "-a --no-merged main -D keep"):
        subprocess.run(["git", "branch", *args.split(), "keep"], cwd=repo, capture_output=True, env=ENV)
        yield bool(git(repo, "branch", "--list", "keep")), f"      Tmpl  git branch {args}: deletes nothing"


def start_app_cases():
    """What an @claude run starts the app with: the script and the profile that the workflow puts next to each other before Claude starts."""
    import signal
    import socket
    folder = tempfile.mkdtemp()
    script = os.path.join(folder, "start_app.py")
    source = os.path.join(PLUGIN, "unattended", "start_app.py")
    if os.path.exists(source):
        shutil.copy(source, script)
    repo = make_repo("start-app", {"app": {"start": "echo the checkout > started"}})

    def free(number):  # by claiming it: a connection to a closed port can hang until its timeout
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", number))
                return True
            except OSError:
                return False

    port = next(p for p in range(20000, 30000, 7) if free(p) and free(p + 1))

    def profile(**app):
        with open(os.path.join(folder, "profile.json"), "w", encoding="utf-8") as f:
            json.dump({"app": app} if app else {}, f)

    def start(*args):
        return subprocess.run([sys.executable, script, *args], cwd=repo, capture_output=True, text=True, timeout=40, env={**ENV, "SDLC_START_WAIT": "8"})

    # Not http.server: it looks up the machine's name before it answers, which can take long on a Mac.
    write(repo, "serve.py", "import socket, sys, time\ns = socket.socket()\ns.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
          "s.bind(('127.0.0.1', int(sys.argv[1])))\ns.listen()\ntime.sleep(60)\n")
    serve = f"echo $DATA {{port}} > started; exec {sys.executable} serve.py {{port}}"
    profile(start=serve, env={"DATA": "{dataDir}/x.db"}, ports=f"{port}-{port + 50}")
    pids, folders = [], set()
    for number in ("1", "2"):
        r = start(number)
        got = _text(os.path.join(repo, "started")).split()
        own = port + int(number) - 1
        up = not free(own)
        good = r.returncode == 0 and up and f"http://localhost:{own}" in r.stdout and got[1:] == [str(own)]
        yield good, f"      App   instance {number}: started, and it goes on" + ("" if good else f" ({r.returncode}, {up}, {got}, {r.stdout + r.stderr!r})")
        pids += re.findall(r"process (\d+)", r.stdout)
        folders.add(os.path.dirname(got[0]) if got else "")
    yield len(folders) == 2 and all(os.path.isdir(f) and not os.listdir(f) for f in folders), "      App   each has an empty data folder of its own"
    yield start("1").returncode != 0, "      App   not a second time on the same port"
    for pid in pids:
        os.killpg(int(pid), signal.SIGTERM)
    if os.path.exists(os.path.join(repo, "started")):
        os.remove(os.path.join(repo, "started"))
    for args in ([], ["3"], ["0"], ["1", "2"], ["echo x > started"], ["1; echo x > started"], ["--help"], ["01"]):
        yield start(*args).returncode == 2 and not os.path.exists(os.path.join(repo, "started")), f"      App   arguments {args}: nothing starts"
    with socket.socket(socket.AF_INET6) as other:  # an app that listens on ::1 only, as some do for "localhost"
        try:
            other.bind(("::1", port))
            other.listen()
        except OSError:
            other = None  # no IPv6 here
        if other:
            profile(start="echo x > started; sleep 5", ports=f"{port}-{port + 50}")
            r = start("1")
            yield r.returncode == 1 and "in use" in r.stderr and not os.path.exists(os.path.join(repo, "started")), "      App   an app on the port over IPv6 only: in use"
    profile(start="echo no such thing >&2; exit 3", ports=f"{port}-{port + 50}")
    r = start("1")
    yield r.returncode == 1 and "no such thing" in r.stdout + r.stderr, "      App   one that ends at once: its output"
    profile()
    r = start("1")
    yield r.returncode == 1 and "app.start" in r.stderr and not os.path.exists(os.path.join(repo, "started")), "      App   no app on the default branch: the checkout's isn't used"

    flow = _text(os.path.join(PLUGIN, "templates", "github", "claude.yml"))
    rules = re.findall(r"Bash\(([^)]*start_app[^)]*)\)", flow)
    place = "${{ runner.temp }}/sdlc/start_app.py"
    yield rules == [f"python3 {place} 1", f"python3 {place} 2"], "      App   the workflow allows two exact commands, as python3 ..., not under a name of its own"
    step = flow.partition("Get what starts the app")[2].partition("- name:")[0]
    yield 'git show "refs/remotes/origin/$DEFAULT_BRANCH:.claude/sdlc.json"' in step and "github.event.repository.default_branch" in step \
        and flow.index("Get what starts the app") < flow.index("anthropics/claude-code-action"), "      App   the profile comes from the default branch, before Claude starts"
    told = run("unattended_context.py", {"cwd": repo, "source": "startup"}, repo, {"SDLC_UNATTENDED": "1", "RUNNER_TEMP": "/w/_temp"}).stdout
    yield "`python3 /w/_temp/sdlc/start_app.py 1`" in told and len(told) < 10000, "      App   an unattended run is told the command as it is allowed"
    others = [p for p in glob.glob(os.path.join(PLUGIN, "**", "*"), recursive=True) + [os.path.join(PLUGIN, "..", "..", ".claude", "settings.json")]
              if os.path.isfile(p) and "__pycache__" not in p and re.search(r"Bash\([^)\n]*start_app", _text(p)) and not p.endswith(("claude.yml", "test_hooks.py"))]
    yield not others, f"      App   nothing else allows it {others or ''}"


def setup_text_cases():
    """What /sdlc:setup writes and says fits the rest of the plugin."""
    skill = _text(os.path.join(PLUGIN, "skills", "setup", "SKILL.md"))
    ask = re.findall(r"`Bash\(([^)`]*)\)`", re.search(r"^- `permissions\.ask`:(.*?)(?:An older setup|^- `permissions\.deny`)", skill, re.S | re.M).group(1))
    allow = re.findall(r"`Bash\(([^)`]*)\)`", re.search(r"^- `permissions\.allow`:(.*?)^- `permissions\.ask`", skill, re.S | re.M).group(1))
    used = set()
    for folder in ("skills", "rules", "agents"):
        for path in glob.glob(os.path.join(PLUGIN, folder, "**", "*.md"), recursive=True):
            used |= set(re.findall(r"`(gh repo (?!create|delete|edit|rename|\*)[a-z-]+)", _text(path)))
    stopped = [c for c in used if any(c.startswith(rule.rstrip("* ")) for rule in ask)]
    yield "gh repo view" in used and not stopped, f"      Setup its own ask rules don't stop what the skills read {stopped or ''}"
    yield "gh repo view *" in allow and "gh api *" in ask and "gh run rerun --job *" in allow, "      Setup reading a repo is allowed, gh api asks"
    yield {"gh repo create *", "gh repo new *"} <= set(ask), "      Setup creating a repo asks, also by its alias"
    own = os.path.join(PLUGIN, "..", "..", ".claude", "settings.json")  # in the plugin's own repo
    rules = json.loads(_text(own) or "{}").get("permissions", {}).get("ask", [])
    yield not os.path.exists(own) or {r[5:-1] for r in rules} == set(ask), "      Setup this repo has the same ask rules"
    steps = re.findall(r"^\d\. \*\*(.+?)\*\*", re.search(r"^## The six steps(.*?)^## ", skill + "\n## ", re.S | re.M).group(1), re.M) if "## The six steps" in skill else []
    front = os.path.join(PLUGIN, "..", "..", "README.md")
    yield len(steps) == 6 and (not os.path.exists(front) or re.findall(r"^\d\. \*\*(.+?)\*\*", _text(front).split("/sdlc:setup\n```", 1)[1].split("**2. Start", 1)[0], re.M) == steps), \
        "      Setup the README names the same six steps"


def several_projects_cases():
    """A repo with two projects: one test command for both, whichever changed."""
    mark = os.path.join(BASE, "two-ran")
    root = make_repo("two", {"commands": {"test": f"echo x >> {mark}; sh web/test.sh && sh api/test.sh"},
                             "paths": {"code": ["web/src/", "api/src/"], "tests": ["web/test.sh", "api/test.sh"]}})
    write(root, "web/test.sh", "exit 0")
    write(root, "api/test.sh", "! grep -q bug api/src/a.py")
    write(root, "api/src/a.py", "bug")
    out = run("stop_tests.py", {"cwd": root}, root).stdout
    yield json.loads(out or "{}").get("decision") == "block", "block Stop  two projects: red in the second"
    write(root, "api/src/a.py", "ok")
    yield run("stop_tests.py", {"cwd": root}, root).stdout == "", "      Stop  ...green"
    write(root, "docs/a.md", "x")
    run("stop_tests.py", {"cwd": root}, root)
    yield open(mark).read().count("x") == 2, "      Stop  ...a change outside both: not run again"


def _text(path):
    """The file's text, "" when it's missing."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def package_cases():
    """The plugin's own files fit together."""
    with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")) as f:
        yield json.load(f)["name"] == "sdlc", "      Pkg   plugin name is sdlc (agent names sdlc:<agent>)"
    with open(os.path.join(HOOKS, "hooks.json")) as f:
        hooks = json.load(f)["hooks"]
    for event, groups in hooks.items():
        for group in groups:
            for h in group["hooks"]:
                script = re.fullmatch(r'sh "\$\{CLAUDE_PLUGIN_ROOT\}/hooks/run\.sh" (\w+\.py)', h["command"]).group(1)
                yield os.path.isfile(os.path.join(HOOKS, script)), f"      Pkg   {event}: {script} exists"
                guard = event == "PreToolUse" and script not in ("code_changes.py", "phase_title.py", "one_question.py")
                yield (h.get("onFailure") == "block") == guard, f"      Pkg   {event}: {script} {'blocks' if guard else 'goes on'} when it fails"
    titled = {(e, g.get("matcher", "")) for e, gs in hooks.items() for g in gs for h in g["hooks"]
              if "phase_title.py" in h["command"]}
    yield titled == {("UserPromptSubmit", ""), ("PreToolUse", "Skill"), ("PostToolUse", "Edit|Write|MultiEdit|Bash")}, \
        "      Pkg   phase_title runs on prompts, skills, edits and shell commands"
    noticed = {(e, g.get("matcher", "")) for e, gs in hooks.items() for g in gs for h in g["hooks"]
               if "code_changes.py" in h["command"]}
    yield noticed == {("PreToolUse", "Bash"), ("PostToolUse", "Edit|Write|MultiEdit|NotebookEdit|Bash"),
                      ("PostToolUseFailure", "Bash")}, \
        "      Pkg   code_changes runs around shell commands and after edits"
    asked = [h["command"] for g in hooks["PreToolUse"] if g["matcher"] == "AskUserQuestion" for h in g["hooks"]]
    yield len(asked) == 1 and "one_question.py" in asked[0], "      Pkg   one_question runs on question boxes"
    start = " ".join(h["command"] for group in hooks["SessionStart"] for h in group["hooks"])
    yield "session_context.py" in start and "unattended_context.py" in start, "      Pkg   both SessionStart hooks are wired"
    yield hooks["SubagentStop"][0]["matcher"] == f"^{REVIEWER}$", "      Pkg   review_record matches the plugin's reviewer"
    for folder in ("skills", "agents"):
        for path in sorted(os.popen(f"find {os.path.join(PLUGIN, folder)} -name '*.md'").read().split()):
            if os.path.basename(path) in ("CLAUDE.md", "template.md", "checklist.md", "ruleset.md", "remove.md"):
                continue
            text = open(path).read()
            front = re.match(r"---\n(.*?)\n---\n", text, re.S)
            fields = dict(re.findall(r"^([\w-]+):\s*(.*)$", front.group(1), re.M)) if front else {}
            ok = bool(fields.get("name")) and bool(fields.get("description")) and "hooks" not in fields
            ok = ok and not any(v.startswith(("[", "{")) for v in fields.values())  # YAML flow syntax: must be quoted
            yield ok, f"      Pkg   frontmatter of {os.path.relpath(path, PLUGIN)}"
    # A trigger test in a folder without a profile proves nothing: there the plugin tells Claude to leave its skills alone.
    evals = os.path.join(PLUGIN, "evals")
    cases = [os.path.join(evals, d) for d in sorted(os.listdir(evals)) if os.path.isfile(os.path.join(evals, d, "prompt.md"))]
    scripts = {_text(os.path.join(c, "project.sh")) for c in cases}
    yield len(cases) > 15 and len(scripts) == 1 and "sdlc.json" in scripts.pop(), "      Pkg   every trigger test gets the same project"
    yield all("scaffold_script: project.sh" in _text(os.path.join(c, "case.yaml")) for c in cases), "      Pkg   ...and runs its script"
    log = os.path.join(PLUGIN, "..", "..", "CHANGELOG.md")  # in the plugin's own repo; an installed copy has none
    with open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")) as f:
        manifest = json.load(f)
    yield not os.path.exists(log) or f"## {manifest['version']}\n" in _text(log), f"      Pkg   {manifest['version']} is in CHANGELOG.md"
    yield os.path.isfile(os.path.join(PLUGIN, manifest["icon"])), "      Pkg   the icon exists"
    # `gh issue view --comments` prints the comments without the issue's own text.
    bad = [p for p in os.popen(f"find {PLUGIN} -name '*.md' -not -path '*/evals/*'").read().split()
           if re.search(r"gh issue view[^`\n]*--comments", open(p).read())]
    yield not bad, f"      Pkg   issues are read with their text {bad or ''}"
    # Every relative link and ${CLAUDE_PLUGIN_ROOT} path in the plugin's markdown resolves.
    # Templates are left out: their links point at files next to the copy in a work item or project.
    for path in sorted(os.popen(f"find {PLUGIN} -name '*.md' -not -path '*/evals/*' -not -path '*/templates/*' "
                                "-not -name template.md").read().split()):
        text = open(path).read()
        targets = [os.path.join(os.path.dirname(path), t) for t in re.findall(r"\]\(([^)#:\s]+)\)", text)]
        targets += [os.path.join(PLUGIN, t) for t in re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]*[\w/])", text)]
        missing = [os.path.relpath(t, PLUGIN) for t in targets if not os.path.exists(t)]
        yield not missing, f"      Pkg   links in {os.path.relpath(path, PLUGIN)}" + (f": missing {missing}" if missing else "")
    # Only the user (or a workflow) starts these: losing the flag would let Claude start them unasked, without a word.
    for skill in ("retro", "setup", "maintenance"):
        text = open(os.path.join(PLUGIN, "skills", skill, "SKILL.md")).read()
        yield re.search(r"^disable-model-invocation:\s*true\s*$", text, re.M) is not None, \
            f"      Pkg   {skill} has disable-model-invocation"
    for path in [os.path.join(BIN, "sdlc-pr-status"), os.path.join(BIN, "sdlc-retro-gather"),
                 os.path.join(BIN, "sdlc-statusline")]:
        yield os.access(path, os.X_OK), f"      Pkg   {os.path.basename(path)} is executable"


GROUPS = [
    [guard_cases], [worktree_cases, script_cases], [review_gate_cases, record_cases, record_silent_cases], [stop_cases, slow_stop_cases], [own_change_cases],
    [question_cases, other_repo_cases], [format_cases, rules_cases, context_cases, set_up_cases], [phase_cases, gap_cases],  # these two share the status-line stub
    [started_phase_cases, reopened_verify_cases], [intent_start_cases, small_change_cases, same_label_cases], [small_title_cases, approver_cases], [team_phase_cases], [runner_cases],
    [root_plugin_cases, protected_name_cases], [interrupted_stop_cases], [signal_cases], [spelling_cases], [package_cases, template_cases, setup_text_cases], [start_app_cases], [several_projects_cases],
]
failures = 0
with ThreadPoolExecutor(WORKERS) as groups:  # each group has its own repos; printed in order
    for results in groups.map(lambda group: [case for cases in group for case in cases()], GROUPS):
        for ok, label in results:
            failures += not ok
            print("ok  " if ok else "FAIL", label.replace("\n", "\\n"))
print(f"{failures} failure(s)")
sys.exit(1 if failures else 0)
