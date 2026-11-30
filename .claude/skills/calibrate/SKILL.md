---
name: calibrate
description: >-
  Tightens a skill's SKILL.md after a run. Works out from the session what went well and what caused friction, turns anything that failed twice into a script, moves bloat out into a reference file, and patches surgically. Use right after any skill run or when a skill misbehaved. Trigger: /calibrate [skill-name].
---

# /calibrate

**Solves:** upkeep of a skill right after it ran, by working out from the session what went well and what caused friction and then tightening that skill's `SKILL.md`, so skills get better with use and do not rot. **Does not cover:** producing any deliverable, rewriting a skill from scratch, or diagnosing a pasted error or problem report. **Failure if misapplied:** running it in a fresh session with no evidence and inventing friction to report, or answering a failure that has already happened twice with one more paragraph of rules when it needs a script that runs every time.

## Input

`/calibrate [skill-name]`

Examples:

- `/calibrate close-session`
- `/calibrate context-drift-check`

The skill name is the folder name under `.claude/skills/`.

If no name is given, read the last `/<skill>` line in `skills/run-log.md` and use that skill. Ask only if nothing ran today.

**Check the request first.** If the message came with pasted output, an error or numbers, and no clear request to tune a skill, it is a problem report. Diagnose the problem first. Do not start the steps below until the owner confirms they want the skill tuned.

## Step 1: Read the skill

Read `.claude/skills/[skill-name]/SKILL.md` in full. Know its current steps, their order and what each one should produce.

## Step 2: Look back at this session

Work out how the skill performed from what is in the current conversation. Do not ask the owner to answer these. Infer them:

- Which steps gave the best result with the least friction?
- What was missing or unclear, or caused extra back and forth?
- What did the owner have to correct or say twice that the skill should have known?
- Which shortcut or better order turned up during the run?
- Which file path, name or number in the skill no longer matches reality?

If this session holds no run of the skill, there is nothing to infer from. Use that skill's lines in `skills/run-log.md` as the evidence. If those are empty too, report "no evidence, nothing to change" and stop. Never invent friction to have something to report.

## Step 3: Recurrence and size check

Do this before proposing any new rule. Adding a paragraph is the easy move and it is the trap. A very long procedure gets skimmed, not followed. Two guards:

**1. A failure that came back needs enforcing, not documenting.** Take the friction you are about to write up and search for the same root cause in:

```bash
grep -n "/[skill-name]" skills/run-log.md
grep -n -i "[a word that names the failure]" decisions/log.md
```

Also read the skill's own `references/failures.md` if it has one. If the same root cause shows up **two or more times**, a third paragraph will not fix it. The fix is something that runs every time: a script, a hook, or a hard stop in the procedure that names the command to run and the result that must come back before the next step.

**2. Size guard.** Count the lines:

```bash
wc -l .claude/skills/[skill-name]/SKILL.md
```

Over about 250 lines, the calibration is extraction, not addition. Move the reasons and the history into `references/failures.md`, move repeatable logic into a script, and leave `SKILL.md` as the lean procedure. Never let a skill grow past about 250 lines by appending.

**Accepted baseline.** A skill that was already extracted may still sit over 250 lines when every line left is a step someone carries out. Log the accepted line count once in `decisions/log.md`. Later runs flag the file again only if it grows past that logged count. Growth past it calls for a planned restructure, such as one reference file per stage. That is its own task, decided and logged. It is never done by deleting steps, and never as a side effect of a calibration pass.

Carry one verdict per change into Step 4: `ADD-PROSE`, `EXTRACT` or `ENFORCE`.

## Step 4: Propose the changes

Write a short report:

```
CALIBRATION REPORT, /[skill-name]
Session: [today's date]

WHAT WORKED WELL:
- [a specific thing that ran cleanly]

PROPOSED CHANGES:
- [the change]: [the failure it prevents] ([ADD-PROSE | EXTRACT | ENFORCE])

STALE:
- [something in the skill that no longer matches reality]
```

- A failure that came back (Step 3) must carry `ENFORCE`. Propose the script or hook, not one more rule.
- A skill over about 250 lines must carry `EXTRACT`, unless it sits at or under a baseline logged in `decisions/log.md`. Then cite the baseline.
- One line per item, and make it specific. "In Step 2, read the class price from `context/work.md` before drafting" is a change. "Improve Step 2" is not.
- Each change names the failure it prevents, not just what was annoying.

## Step 5: Apply

Apply `ADD-PROSE` and `EXTRACT` changes right away. Git keeps the old text, so make no backup copy. Stop and ask before an `ENFORCE` change, because a new script or hook changes what runs without anyone watching. Also stop if the owner said to leave that skill alone.

- **ADD-PROSE:** a surgical edit to `SKILL.md`. Find something outdated to delete in the same edit.
- **EXTRACT:** move the reasons and the history into `.claude/skills/[skill-name]/references/failures.md`, one heading per topic. Move repeatable logic into a script. Where `SKILL.md` needs the reader to open the reference file, it names the file and the heading. Then write the contents list at the top of the reference file, so every heading name shows in its first lines:

  ```bash
  python3 tools/skill-toc.py .claude/skills/[skill-name]/references/failures.md
  ```

- **ENFORCE:** write the script in the skill's own folder, or the hook as described in `docs/setup.md`. Use only what a plain `python3` or `bash` install has, and paths relative to the repo root. Run it once and read the output before you wire the skill to call it. Then replace the prose rule it enforces with the one command. Do not keep both.

After applying, run all three and quote the results in your confirmation: the line count before and after, the lines added and removed, and the contents check.

```bash
wc -l .claude/skills/[skill-name]/SKILL.md
git diff --stat -- .claude/skills/[skill-name]
python3 tools/skill-toc.py --check .claude/skills/[skill-name]
```

The last command changes nothing. It exits 1 if a contents list no longer matches its file's headings. Fix that by running the tool on the named file.

## Step 6: Update the description

If the skill now behaves differently, update the `description:` field at the top of its `SKILL.md` so it still says what the skill does and when to use it.

## Step 7: Log the run

Append one line to `skills/run-log.md`:

```
[YYYY-MM-DD] /calibrate — pass | close-session: what changed and the root cause it fixes
```

If the calibrated skill's own run was never logged, add its line too, with the true outcome and what broke.

## Rules

- Never rewrite a skill from scratch. Surgical edits only.
- Never add a step the session did not point to. Record what was observed, not what might be nice.
- Leave `SKILL.md` tighter than you found it, not longer. Delete outdated content.
- This skill produces no deliverable. It produces a better skill.

## Common mistakes

- **Fixing the symptom, not the cause.** Say the skill copied an old class price from an earlier newsletter draft over the $95 the owner had just confirmed. Correcting the one number fixes nothing. The cause is a missing rule: read the price from `context/work.md`, never from an earlier draft.
- **Growing the skill one run at a time.** Every applied change adds lines, so "tighter, not longer" loses by default. Pair each addition with a deletion.
- **Calibrating from memory.** A new session, or one whose history was cleared, holds no evidence of the run. Use the run log, or stop.
- **Leaving the run log thin.** The next calibration works from the run log. A line that says only "pass" gives it nothing. Write what changed and why.
