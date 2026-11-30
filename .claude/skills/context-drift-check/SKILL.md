---
name: context-drift-check
description: >-
  Finds stale or contradicted facts in the always-loaded context files and todos.md by cross-checking them against the last 90 days of decisions/log.md, then fixes confirmed drift in place and reports the rest. Use at the start of a session where decisions will be made, after a change of direction, a dropped product or a changed price, and when a suggestion does not match reality. Trigger: /context-drift-check.
---

# /context-drift-check

**Solves:** it finds facts in the context files and the todo list that a later logged decision has made untrue, before one of them causes a wrong answer. **Does not cover:** checking anything outside this folder, such as a live shop listing, a website or an account setting. **Failure if misapplied:** treating age as staleness, so that an old line that is still true gets "fixed" while a line written last week that a decision has since contradicted is left alone.

## When to run

- At the start of a session where you will make decisions from the context files.
- After a change of direction, a dropped product, a changed price or a swapped tool.
- Weekly. `/claude-cleaner` can call it.
- When something is off: a suggestion did not match reality, or the owner corrected a fact you read from a context file.

## Step 1: Read the files and note when each last changed

Run from the repo root:

```bash
for f in context/me.md context/work.md context/goals.md context/current-priorities.md todos.md decisions/log.md; do
  echo "$(git log -1 --format=%ad --date=short -- "$f") $f"
done
```

A blank date means the file has never been committed. Say so in the report and do not guess its age.

Then read all six files in full. Do not skim. You are looking for two things: a file that disagrees with itself, and a file that disagrees with the decision log.

A todo is its title line plus the indented lines beneath it. Read those lines too. A next step can be stale even when the title is fine.

## Step 2: Pull the last 90 days of decisions

Read `decisions/log.md` and take every entry dated in the last 90 days. Run `date +%F` for today's date. Do not work it out from memory.

If the newest entry in the log is itself more than 90 days old, take the 20 most recent entries instead. A log that has been quiet is not a log with nothing to check.

These entries are the ground truth for what changed. Any line in a context file that describes how things stood before one of them may be stale.

Build a short list as you go, one line per decision, each with its entry date: "On [date] the Saturday class price went up to $95."

## Step 3: Cross-check the files against the decisions

For each decision on the list, ask: does a context file or a todo still describe how things stood before it?

Flag every place that has not caught up. Common patterns:

- **A changed number.** `context/work.md` still gives the Saturday class at its old price. The log records the change to $95.
- **A dropped offer still listed.** The log records that custom commissions stopped. `context/work.md` still lists them as something the studio sells.
- **A todo for work that no longer exists.** The log records that the marketplace listing was closed. `todos.md` still has "Retake the photos for the marketplace listing".
- **A moved thing at its old address.** The shop moved to its own site. `context/current-priorities.md` still sends newsletter readers to the marketplace.
- **A goal that was reset.** `context/goals.md` states a target that a later decision replaced.
- **An old name.** Something was renamed and the old name is still in a file.

Drift is confirmed only when you can quote both sides: the line in the file and the log entry that contradicts it. Without the log entry it is possible drift, not confirmed drift.

## Step 4: Staleness by age, a weaker signal

Flag a file that last changed more than 60 days ago only if it also holds content of a kind that moves:

- Dates, counts or prices that could have changed, such as seats sold, reader counts or a class price.
- "Currently" or "right now" wording.
- A tool described as on trial, such as "testing a new booking form".
- An item described as "next" that may have been finished or replaced since.

Age alone is not drift. A line written a year ago that is still true needs no change. Everything this step finds goes under possible drift, never confirmed.

## Step 5: Write the drift report

```
DRIFT REPORT, [date]

CONFIRMED DRIFT (fix now):
- [file, section]: [what it says] vs [what the decision log says, with the entry date]. [The fix in one line.]

POSSIBLE DRIFT (the owner decides):
- [file, section]: [why it may be stale]. [What would settle it.]

CLEAN:
- [files that checked out]

NOT CHECKED:
- [anything you could not read or date, and why]
```

## Step 6: Fix confirmed drift in place

Make each confirmed fix right away. Do not create a todo for a two-line edit. After each edit, say what you changed and which log entry it rests on.

Rules for the fixes:

- **Replace the stale line. Do not annotate it.** No strike-through and no "it used to be" note left behind. Git keeps the old text.
- **Never edit `decisions/log.md` to make a contradiction go away.** It is append-only. If a log entry is itself wrong, tell the owner and let them append a correction.
- **A todo that a decision made pointless gets deleted,** not ticked. It was never done.
- **Search the repo for the stale value before you close the item.** `CLAUDE.md` and `memory/MEMORY.md` are always loaded too and may repeat it. If it sits in several files, run `/propagate-decision` for it and do not edit them one by one by hand.
- **Possible drift goes in the report and stops there.** Show it to the owner and let them decide. Do not file it as a todo, and do not "fix" it from your own guess of what is probably true now.

## After the run

Append one line to `skills/run-log.md` with the script:

```bash
bash tools/append-run-log.sh '[YYYY-MM-DD] /context-drift-check — pass | 2 confirmed and fixed, 1 possible, 0 not checked'
```

Use `partial` if a file could not be read or dated, and say which.

Do not add an entry to `decisions/log.md`. Fixing drift is upkeep, not a decision. The one exception is a finding that makes the owner change direction. Then the owner's new decision gets its own entry.
