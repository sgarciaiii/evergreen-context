# Setup

This folder ships no settings file, no hooks and no credentials. Those depend on your machine and your accounts. This page tells you how to add each one. All of it is optional: the folder works the moment you open it in Claude Code.

Do the steps in order. Stop after any of them.

## 1. Put the folder under git

The system leans on git as its archive. Dead lines get deleted because the old version is always one command away.

```bash
git init
git add -A
git commit -m "Start from the template"
```

A private remote is worth having. Your context files describe your work and your plans.

## 2. Add a `.gitignore`

At minimum:

```
.env
.claude/settings.local.json
.DS_Store
__pycache__/
```

Never commit a token, a password or a sign-in file. If a script needs one, it reads it from `.env`.

## 3. Keep memory inside the folder

Claude Code keeps a memory folder for each project under your home folder, outside the project. To have memory travel with this folder in git, replace that folder with a link to `memory/` here.

Claude Code names the per-project folder after the project's full path, with every character that is not a letter or a digit turned into a dash. Open the project once so the folder exists, then run this from the root of this folder:

```bash
KEY=$(printf '%s' "$PWD" | sed 's/[^A-Za-z0-9]/-/g')
PROJ="$HOME/.claude/projects/$KEY"
ls -d "$PROJ"          # must exist. If it does not, open the project in Claude Code first
```

If `$PROJ/memory` already holds files, move them into `memory/` here first. Then:

```bash
rmdir "$PROJ/memory" 2>/dev/null
ln -s "$PWD/memory" "$PROJ/memory"
ls -la "$PROJ/memory"   # should show an arrow pointing at this folder's memory/
```

Once the link is in place, Claude Code loads `memory/MEMORY.md` by itself. Delete the `@memory/MEMORY.md` line from `CLAUDE.md` so the index is not loaded twice.

This naming is how Claude Code worked when this was written. If the `ls -d` line fails after you have opened the project, look inside `~/.claude/projects/` for the folder that matches and use that.

## 4. Settings

Create `.claude/settings.json` when you want to stop approving the same safe commands over and over. Start small and add a line each time a prompt annoys you:

```json
{
  "permissions": {
    "allow": [
      "Bash(git status:*)",
      "Bash(git log:*)",
      "Bash(git diff:*)",
      "Bash(python3 tools/check-portable-paths.py:*)",
      "Bash(python3 tools/memory-compact.py:*)",
      "Bash(bash tools/claude-cleaner-scan.sh:*)",
      "Bash(bash tools/append-run-log.sh:*)",
      "Bash(bash .claude/skills/close-session/reality-sweep.sh:*)",
      "Bash(python3 .claude/skills/propagate-decision/sweep.py:*)"
    ]
  }
}
```

Keep paths in permission lines relative. A line with your home folder path in it will not match on another computer.

## 5. Hooks

Two hooks are worth adding once the folder is in daily use. Both go in `.claude/settings.json` under `"hooks"`, and both point at a small script you write in `.claude/hooks/`.

**Pull when a session starts.** If you work on two computers, this stops you from starting on yesterday's files. The script runs `git pull --ff-only` and exits quietly if it fails.

**Snapshot when a session ends.** If a session ends with uncommitted work, the script commits it with a message like `WIP session-end snapshot` and pushes. It is the safety net behind `/close-session`, for the days you forget to run it. Have it skip any file over 50 MB so a stray video never lands in history.

```json
{
  "hooks": {
    "SessionStart": [
      { "hooks": [ { "type": "command", "command": "bash \"$CLAUDE_PROJECT_DIR/.claude/hooks/session-start-pull.sh\"" } ] }
    ],
    "SessionEnd": [
      { "hooks": [ { "type": "command", "command": "bash \"$CLAUDE_PROJECT_DIR/.claude/hooks/session-end-snapshot.sh\"" } ] }
    ]
  }
}
```

A hook must never block. End each script with `exit 0` on every path.

## 6. A second computer

1. Clone the repo.
2. Repeat step 3 on that computer. The link is per machine.
3. Sign in to whatever your scripts need. Sign-ins do not travel with git.
4. Read `.claude/rules/per-machine-truth.md`. It is the rule that stops the assistant from assuming the second computer has what the first one has.

## 7. The routine

| When | Run |
|---|---|
| You stop working | `/close-session` |
| A decision changes a fact | `/propagate-decision`, in the same turn |
| After a change of direction, or an answer that does not match reality | `/context-drift-check` |
| A skill did something wrong | `/calibrate <skill-name>` |
| Once a week | `/claude-cleaner` |
