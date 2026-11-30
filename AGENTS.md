# AGENTS.md

This folder was built for Claude Code and also works in other coding assistants that read this file. It holds no rules of its own. It tells you where the rules are, so there is one copy of each.

## Before your first answer, read these in order

1. `CLAUDE.md`. It says who you work for, how the folder is laid out and the standing rules. Where it lists a file with an `@` in front, read that file too.
2. `.claude/CLAUDE.md`. The working loop and the three-state rule for claims.
3. Every file in `.claude/rules/`.
4. The four files in `context/`.
5. `memory/MEMORY.md`. It is the index of the memory files. Open a memory file when its line is relevant.

Claude Code loads all of these by itself on every message. You have to read them yourself, once, at the start of each session.

## Skills

A skill named `/name` is the file `.claude/skills/name/SKILL.md`. When asked to run one, open that file and carry out its steps as written, running the commands it names. The five that ship here are `/close-session`, `/propagate-decision`, `/context-drift-check`, `/calibrate` and `/claude-cleaner`.

## What carries over between assistants

Everything that matters is in plain files: decisions in `decisions/log.md`, skill runs in `skills/run-log.md`, open work in `todos.md`, and what was learned in `memory/`. Whichever assistant you are, write to those files the way the skills say, and the next assistant picks up where you stopped.

Run `/close-session` before you stop, so the files are current for whoever opens the folder next.
