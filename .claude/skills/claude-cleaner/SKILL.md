---
name: claude-cleaner
description: Weekly cleanup pass over this folder system. Finds skills that point at things that no longer exist, context files that have gone stale or contradict the decision log, memory that has drifted or outgrown its index, bloat in the always-loaded files, folder clutter and hardcoded home folder paths. Fixes small confirmed drift on the spot and writes a dated report for the rest. Use once a week, or when the folder feels cluttered. Trigger: /claude-cleaner.
---

# Claude Cleaner

> **Solves:** the weekly cleanup pass. It finds skills that name tools or facts that no longer exist, context files that are stale or contradict the decision log, memory that has drifted or outgrown its index, always-loaded files that have grown too large, folder clutter and hardcoded home folder paths, then scores the result and writes it to `docs/cleanup-reports/cleanup-report-YYYY-MM-DD.md`.
> **Does not cover:** deep repair. It fixes small, confirmed drift on the spot (Step 2) and reports the rest. Work that is parked on purpose and dated records (old reports, the two append-only logs) are never findings.
> **Failure if misapplied:** flagging its own search lists, or a guardrail that names a retired thing in order to forbid it, as live references. Or inverting a change and marking the current side stale: Marisol moved her shop from a marketplace to her own site, so the marketplace is the retired side and her own site is not. `context/work.md` says what is current. The retired-terms list does not.

---

## Run the scans with the named script, never with ad-hoc pipelines

Every read-only scan for Steps 1 to 4 lives in one script:

```bash
bash tools/claude-cleaner-scan.sh all
```

Sections can be run one at a time: `skills`, `context`, `memory`, `folders`.

**Do not write these commands back into this file.** A permission rule matches the command text literally. A pipeline typed fresh on each run is worded a little differently every time, so it can never be allowed once, and it asks for approval on every run. An inline heredoc is arbitrary code, so it can never be allowed at all. One named script is one rule.

The steps below tell you how to **judge** the script's output: what counts as a finding and what is a known false alarm.

**A `SKIP` line is not a pass.** The script prints why it skipped. A check that skips every week is a gap in coverage, and it goes in the report.

### The lists at the top of the script

`tools/claude-cleaner-scan.sh` opens with four lists and a block of limits. They are the only copy. Edit them there and nowhere else.

**Three of the lists ship empty.** Until you add your first retired name, the retired-term checks print `SKIP`, and so does the data-file check. On a new folder that is expected. Say it once in the report, then fill the lists as things get retired.

| List | What goes in it | Ships as |
|---|---|---|
| `RETIRED_TERMS` | Names of things that have been retired: a product dropped, a tool replaced, a platform left | Empty |
| `VENDORED_SKILLS` | Skill folders installed from someone else and not edited here | Empty |
| `DATA_FILES` | Data files a skill reads, such as a list of class dates | Empty |
| `ROOT_ALLOWED` | Files allowed to sit in the repo root | The five files this template ships |

Rules for `RETIRED_TERMS`:

- **Add a name in the same pass that retires it.** When Marisol stopped offering custom commissions, `custom commission` is the name that goes on the list. `/propagate-decision` sweeps the old fact out once. The list is what catches it if it comes back.
- **Anchor a short code with `\b`.** An unanchored three-letter code matches inside longer words and floods the scan.
- **List a name only when it is dead in every sense.** A name that is retired in one role and still live in another stays off the list. A plain search cannot tell the two apart, and a false alarm there teaches the next run to delete a live thing.
- **It is the retired side only.** If the list and `context/work.md` disagree about what is current, fix the list.

---

### Step 1: Skill audit

**Retired terms** (`STEP1a`): matches in `.claude/skills/` for the names in `RETIRED_TERMS`.

- A *live instruction* to use a retired thing is a finding. Example: a skill step that still says to copy each new mug onto the marketplace listing Marisol closed.
- A struck-through mention is also a finding. Dead lines are deleted outright (`CLAUDE.md`, "Delete, do not archive").
- A guardrail that names the retired thing in order to forbid it ("never offer a custom commission") is NOT a finding. Neither is anything in a dated record.
- Always innocent: this file (the scan leaves it out), the scan script's own lists, and any script whose test data contains retired terms on purpose.

**Tool paths** (`STEP1b`): every script path named in a skill, a rule, `CLAUDE.md`, `README.md` or `docs/` is checked against the disk. `MISSING` means an instruction points at a script that is not there.

- Fix it on the spot when the answer is clear: restore the script, or delete the mention.
- **When a tool is retired, delete every mention of it in the same pass.** A retired tool is not a broken path. It is an absence that is correct. A check that fails every week trains the reader to ignore the whole `MISSING` class.
- A made-up example path in prose will be flagged. Rewrite it with a placeholder such as `tools/<name>.sh`, which the check does not match.

**Scripts nothing names** (`STEP1c`): the mirror image of `STEP1b`. That check reads the docs and looks at the disk. This one reads the disk and looks at the docs.

- `UNREFERENCED` = a script in `tools/` that no skill, rule, doc or other tool names. It is either dead, or a tool that arrived and was never wired in.
- **This is the arrival class.** A search for a dead name finds a fact that changed. It cannot find a thing that arrived and was never written down, because there is no name to search for. You cannot search for the absence of an unknown thing. You can list what is on disk and subtract what the docs name.
- This closes only the half that can be listed. A new fact with no file behind it, such as a new price that never reached `context/work.md`, still needs the Step 2 read of decisions against context.
- A script that is not ready to be wired in is a report line, not an edit. Say so and let the owner decide.

**Skill structure** (`STEP1d`): the shape Claude reads a skill in.

- An out-of-date contents list (from `python3 tools/skill-toc.py --check`) means a heading was added below a generated list. **Fix on the spot:** run the command it prints. It rewrites only the list. A stale list is worse than none, because Claude trusts it.
- `LONG` = a `SKILL.md` over 500 lines. Action required: move detail to a reference file in the skill's folder. Never delete it.
- `NO-SKILL-MD` = a folder under `.claude/skills/` with no `SKILL.md`. It is not a skill yet. Report it.
- Linked folders and the names in `VENDORED_SKILLS` are skipped. They are someone else's to edit.

**Data files against the last change of direction** (`STEP1z`): some files are data a skill reads, not prose. They never raise an error when they go stale. They quietly produce wrong answers. The scan flags any file in `DATA_FILES` that was last changed before the most recent decision that stopped, moved, replaced or launched something.

- The signal is age against an event, not age alone. A six-month-old list of class dates is fine if nothing changed. A two-day-old one is suspect if something did.
- **Advisory. Expect false alarms.** Re-check each flagged file and clear it. Only the owner knows whether a given decision makes a given file wrong.

Collect flags as: `skill-name | line N | issue`.

---

### Step 2: Context drift audit

**Run `/context-drift-check` first.** Take its confirmed and possible findings into this report. The checks below add to it and still run afterwards.

- **Age** (`STEP2a`): a `Last updated` line more than 28 days old is flagged. A file with no dated line cannot be checked this way. The scan prints when it last changed.
- **Retired terms** (`STEP2b`): flag only *live* references in the always-loaded files. `context/work.md` says what is current.
- **Decisions** (`STEP2c`): read the recent entries. Flag any decision that contradicts what `context/current-priorities.md` or `context/work.md` now says.
- **Size** (`STEP2d`): every always-loaded file is paid for on every message. `LARGE` marks one file over its limit, and a `WARN` on the total means the set has grown too big. The fix is to move detail into a file that is read on demand and leave one line pointing at it. Never delete a fact to save space. The two limits are starting points set at the top of the script. Change them to fit.

**Fix small confirmed drift on the spot.** A context line that still gives the Saturday class at its old price after the decision log moved it to $95, a one-line claim the log refutes, a pointer to a file that is gone: edit it, then list it under "Fixed this run" in the report. Anything that needs judgment, a sign-in, or a deletion the owner should see first is reported, not fixed.

> **Findings go in the report, not in `todos.md`.** Do not file audit findings as todos unless the owner asks. Put them in the report and let the owner decide.

Collect flags as: `file | issue`.

---

### Step 3: Memory audit

Memory is the `memory/` folder. `memory/MEMORY.md` is its index.

- `STEP3a` **retired terms**: a list of memory files that contain a retired name. Most will be records of the retirement, which is the file doing its job. Only a live claim counts.
- `STEP3b` **age**: a `memory/project_*.md` file unchanged for more than 56 days. **A project that is parked or ended on purpose is not stale.** Note it as "parked, check it is still meant".
- `STEP3c` **index size**: `memory/MEMORY.md` stops loading in full past 24.4KB, and nothing warns you. Compact it at about 17.1KB. First enforce the one-line-per-entry rule, which loses nothing. Then delete record-only entries and their files. Git keeps them. `python3 tools/memory-compact.py` ranks the candidates and changes nothing. `python3 tools/memory-compact.py delete <name>` drops the index line and removes the file. The script ranks. You decide.
- `STEP3d` **link check**: orphans (a memory file with no index line, which no session ever opens) and dead links (an index line that points at nothing). The size check proves the index *loads*. This proves it is *complete*. They are different failures. Do not treat one as covering the other.
- `STEP3e` **live lines with a retired label**: an index line or a file description that names something retired and is not marked as a record. Fix it by rewording the label. Never fix it by deleting the rule, which is usually still live.
- `STEP3f` **memories only one skill reads**: `MOVE` lines from `python3 tools/memory-compact.py readers`. In memory, a rule costs an index line on every message. In the skill, it loads only when the skill runs. **The list is a hint and much of it will be wrong:** a general rule that mentions a skill once is not that skill's rule. Read the memory file. It is a move only when the whole rule is about what that one skill does. **Report, never move on this run.** A move ends in a deletion, and the owner sees those first. List at most five under "Action required" when the index is over its 17.1KB line. Otherwise give one line with the count. No points are taken off.

> **A stale index line silently overrides a correct file.** The index line is the only part loaded on every message. If the line gives the old class price and the file it points at says $95, every session starts from the old price. Check both.

Collect flags as: `memory-filename | issue`.

---

### Step 4: Folder audit

- `STEP4a` **root files**: anything in the repo root that is not in `ROOT_ALLOWED`. Dotfiles and `*.json` are always allowed.
- `STEP4b` **old reports**: cleanup reports more than 28 days old. The newest is never listed, so there is always one to compare against. Delete the listed ones with `git rm`. Git keeps them.
- `STEP4c` **duplicate file names**: images, media and data files only. **Check references before flagging.** A copy that a file in its own folder loads is not dead weight, and removing it breaks that file. Flag only a copy nothing references.
- `STEP4d` **tracked `.pyc` files**: flag each for `git rm --cached`, and add `__pycache__/` to `.gitignore`.

Collect flags as: `path | issue | suggested action`. **The suggested action is `git rm` for a tracked file, because git keeps it. An untracked file goes to the system trash, never plain `rm`, because git has no copy.**

---

### Step 5: Portable paths

```bash
python3 tools/check-portable-paths.py
```

- Exit 0 means clean.
- Exit 1 means at least one hardcoded home folder path. Every `file:line` it prints is action required, or a fix on the spot when the replacement is obvious. Replace `/Users/<name>/` or `/home/<name>/` with `$HOME`, `~`, `Path.home()` or a path relative to the script.
- It scans `tools/`, `.claude/skills/`, `.claude/hooks/` and `.claude/settings.json`, and says which of those are not present. A permission rule with a home folder path in it never matches on a second computer, which is why the settings file is in scope.
- A line of prose that quotes a bad path as an example can carry the marker `portable-path-ok`. Keep that rare. Never use it to silence a real path in something that runs.

---

### Step 6: Write the report

```bash
date +%Y-%m-%d
```
```bash
mkdir -p docs/cleanup-reports
```

Write to `docs/cleanup-reports/cleanup-report-YYYY-MM-DD.md`:

```
# Cleanup report: [DATE]

## Score: XX/100
Found N, fixed N this run, N left open.

Skills:  clean (25/25)  or  N open flags (25 minus 5 for each = Y/25)
Context: clean (25/25)  or  N open flags
Memory:  clean (25/25)  or  N open flags
Folders: clean (25/25)  or  N open flags

Portable paths: clean (N files scanned)  or  N hardcoded paths, see Action required.
Always-loaded size: N bytes in N files, under the limit  or  over, see Action required.
Skipped checks: none  or  the check and the reason it gave.

## Action required
- [only what the owner must decide or do]

## Fixed this run
- [what you already repaired, so it can be traced]

## Clean, no action
- [modules that passed]
```

**Scoring:** four modules at 25 points each. Take off 5 for each **open** flag, to a floor of 0 for the module. A finding fixed this run is listed under "Fixed this run" and takes nothing off. A flag the owner cannot clear, because it is already fixed, leaves them guessing what is still wrong. An always-loaded size flag counts under Context. Portable paths are reported on their own line and are outside the score.

Rules:

- Leave out empty sections. If all four modules are clean, say so in one line.
- Every flag is specific enough to act on with no further digging.
- **Lead with what the owner has to do.** Write it like a note a colleague left, not a system log.
- Keep it short.

Then tell the owner, in the chat, the score and the "Action required" list. Do not make them open the file to learn what they have to do.

---

### Step 7: Log the run

Append two lines to `skills/run-log.md`: one for `/claude-cleaner` and one for `/context-drift-check`, which Step 2 ran.

```bash
bash tools/append-run-log.sh '[YYYY-MM-DD] /claude-cleaner — pass (NN/100) | notes' '[YYYY-MM-DD] /context-drift-check — pass | run from /claude-cleaner'
```

Each line is passed as an argument, so quotes and pipes inside a note are harmless. Never use a heredoc for this.

---

## Notes

- Work that is parked on purpose is not an error. Do not flag it.
- If the repo path has a space in it, keep every path in a command quoted.
- The age checks use the last commit date when a file is committed and unchanged, because a fresh clone stamps every file with the clone time. Without git they fall back to the file system date.

## If you change this skill or its scripts

- **Prove a new check both ways before you rely on it.** Make it fire on a planted problem, then make it pass on a clean state. A check that cannot fire is worse than no check.
- **A check that fails every week gets fixed or removed.** Nobody reads a warning that is always on.
- **A lesson written only inside the file it is about changes nothing.** If the same miss happens twice, turn it into a check in the script. Do not add another paragraph here.
