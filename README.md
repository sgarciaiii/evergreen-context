# evergreen-context

A folder system for Claude Code that keeps itself current.

https://github.com/user-attachments/assets/aa3f9338-7786-41db-8536-05edda67b315

*The 51-second demo: a price changes, one file misses it, and the skills catch it, fix it and prove it.*

Built by Jimmy Garcia III. Free to use and change (see `LICENSE`).

This is a folder of plain Markdown files that turns Claude Code into an assistant that knows who you are, what you are working on and what you have already decided. It also ships the part most setups skip: five skills that keep those files true as things change.

## The problem it solves

Writing your context into Markdown files is the easy half. The hard half comes three weeks later, when you change a price, drop a product or switch a tool. The old fact is still written in six files, and the assistant keeps acting on it. Nothing tells you. You find out when it hands you work built on something you killed.

This system treats that as the main job. A decision gets logged once, the old fact gets swept out of every file that states it, and a check proves none are left.

## What is in the folder

| Path | What it holds | Loaded |
|---|---|---|
| `CLAUDE.md` | Who the assistant works for, how the folder is laid out, the standing rules | Every message |
| `.claude/CLAUDE.md` | The working loop and the three-state rule for claims | Every message |
| `AGENTS.md` | A pointer file for other coding assistants. It holds no rules, only the reading order | Read by other assistants |
| `.claude/rules/` | Four short guardrail files | Every message |
| `context/` | Who you are, the work, this quarter's goals, what is on deck now | Every message |
| `memory/` | One fact per file, plus `MEMORY.md`, a one-line-per-file index | Index always, files on demand |
| `decisions/log.md` | Every decision, one line each. Append-only | On demand |
| `skills/run-log.md` | One line per skill run. Append-only | On demand |
| `todos.md` | The open work | On demand |
| `.claude/skills/` | The five upkeep skills | On demand |
| `tools/` | Small scripts the skills call | Never loaded, only run |
| `docs/setup.md` | Settings, hooks and second-machine setup | When you set up |
| `docs/cleanup-reports/` | One dated report per `/claude-cleaner` run. Created on the first run | Never loaded |

The files under `context/`, `memory/`, `decisions/`, `skills/run-log.md` and `todos.md` are examples about an invented person, Marisol Vega, who runs a one-person pottery studio. Read them to see what a good entry looks like, then replace them with your own.

## The five skills

| Skill | When you run it | What it does |
|---|---|---|
| `/close-session` | End of every working session | Pulls out the decisions, updates memory and context, reconciles todos, writes the log entry, commits |
| `/propagate-decision` | The moment a decision kills or replaces a fact | Finds every file that states the old fact, fixes them in one scripted pass, proves none remain |
| `/context-drift-check` | After a pivot, or when an answer does not match reality | Cross-checks the always-loaded files against the recent decision log |
| `/calibrate` | Right after a skill misbehaves | Tightens that skill's instructions from what just happened |
| `/claude-cleaner` | Weekly | Finds dead files, stale references, hardcoded paths and bloat in the always-loaded files |

## Try it in five minutes

The example files carry one planted stale fact, so you can watch the system catch it before you write anything of your own.

The example dates are from late 2026. If you are reading this much later, the age checks will call the example files old. That is correct, and it stops when you replace them with your own.

1. Open this folder in Claude Code.
2. Ask: "How much does a full Saturday class bring in?" Note the answer. One line in the files is out of date.
3. Run `/context-drift-check`. It finds the line that disagrees with the decision log, shows you both sides and fixes it.
4. Prove it: ask Claude to run the verify step of `/propagate-decision` for the old class price. The result should end in `PASS`. This is the check that skill runs after it sweeps a changed fact out of many files.
5. Ask the question from step 2 again. Then read `decisions/log.md` and `skills/run-log.md` to see what a session leaves behind.

## Make it yours

1. Rewrite the four files in `context/` about yourself. Keep them short. Every message pays for them.
2. Empty `memory/`, `decisions/log.md`, `skills/run-log.md` and `todos.md` down to their headers.
3. Edit the top of `CLAUDE.md`: your name, your one top priority.
4. Follow `docs/setup.md` for settings, hooks and a second machine.
5. Work. Run `/close-session` when you stop.

## Other coding assistants

The folder is built for Claude Code. `AGENTS.md` points other assistants at the same files, so nothing is written twice.

Tried in November 2026 with OpenCode and Google Antigravity, on one copy of this folder: OpenCode ran the drift check and fixed the planted line. Antigravity then opened the folder cold, worked out from the logs what had been done, carried a new decision through `/propagate-decision`, and closed the session with a commit. A fresh OpenCode session read all of it back from the files.

The handoff works because the state is in plain files, not in any assistant's memory. One difference to know: Claude Code loads the rules on every message. Other assistants read them once, at the start of a session.

## Three ideas the whole thing rests on

- **One home per fact.** A fact that lives in six files will be wrong in five of them. Give it one home and have the others point there.
- **Git is the archive.** Dead lines get deleted, not struck through or moved to an archive folder. Old text left in view keeps getting read as current.
- **A rule only works where it is loaded.** A rule inside a skill cannot fire if the skill is never opened. Rules that must always hold live in the always-loaded files.

## What is not here

No settings file, no hooks and no credentials are shipped. `docs/setup.md` tells you how to add your own.

Nothing in this folder calls an outside service, with one exception you control: `/close-session` checks that web addresses written in your own open todos still answer. Put `SWEEP_NO_NET=1` in front of its sweep command to skip that.
