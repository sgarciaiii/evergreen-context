---
name: close-session
description: >-
  End-of-session closeout. Pulls out the decisions made, updates the memory files and the context files, reconciles todos.md, checks what the docs claim against what is on disk, writes the decision-log entry, appends the run-log line, and commits. Use at the end of every working session. Trigger: /close-session.
when_to_use: End of every working session, before closing Claude Code. Also on "close out the session", "close the session", "wrap up the session".
---

# /close-session

**Solves:** a clean end to a working session, so the next one starts from records that were checked and not assumed: todos swept against reality, memory and context updated, decisions logged, the work committed. **Does not cover:** doc updates in the middle of a session, or diagnosing a problem the owner has just pasted in. **Failure if misapplied:** run mid-session or over an unresolved sweep flag, it deletes open work early and stamps "session closed, everything current" on a state nobody verified.

The order is: reconcile reality, write the record, commit, confirm. All paths below are relative to the repo root. Run every command from the repo root and quote any path that has a space in it.

One check is a script that runs every time, not prose you might skip: `reality-sweep.sh`, in this folder. If a closeout failure ever happens a second time, add a check to that script. Do not add a paragraph here. A long procedure gets skimmed, a script gets run.

---

## Preflight: confirm this is a closeout

Run this before anything else.

- If the message came with pasted state or data (an error, a sales report, a list of numbers), it is a **problem report**. Look into what was pasted. Do not start the closeout.
- If the intent is unclear, ask one line: "Closing out, or is this a problem to look at first?" Then wait.
- Go past this gate only on a plain request to close, with nothing to investigate.

---

## Guards

```bash
date "+TODAY: %Y-%m-%d %A %H:%M %Z"
git branch --show-current
git status --short
```

- **Date.** Every dated line you write below uses the date this command printed. Do not use a date you remember from earlier in the session. A long session can cross midnight.
- **Branch.** Note it. The commit lands on this branch. If it is not the branch the owner normally works on, say so in the closing box.
- **Changes you do not recognize.** If `git status` shows changes this session did not make, do not guess whose they are. Check `git log` or ask.

**Scoped closeout.** When the owner says another session is open ("only close this one"), or the tree holds work you do not recognize: stage and commit only this session's files, and skip the todo reconcile if the other session owns `todos.md`.

---

## Phase 1: Extract

From this session, list four things:

- **Completed.** What got done.
- **Decisions.** Strategy, product, price, things dropped, things parked, changes of direction. Not implementation detail.
- **Memory changes.** Facts learned that a later session will need.
- **Pending.** What is still open.

Then run four checks before writing anything.

**1. Shipped but still described the old way.** If something shipped, went live or changed state, search for the old wording in all four context files, not just the one you already have open. They repeat some of the same status facts, so a fix in one leaves the others stale.

```bash
grep -n '<the old wording>' context/*.md
```

Example: Marisol raised the price of the Saturday class this session. If `context/current-priorities.md` carries the new price and the search finds the old one still in `context/work.md`, fix every copy in the same pass.

**2. A new decision that contradicts a standing rule.** For each new decision, search its topic in `memory/`, `context/` and `.claude/skills/`. Logging a decision does not update the rule it changes. That rule sits in its own file and will not update itself. Example: Marisol stopped offering custom commissions, but a memory file still says to answer commission requests within two days. Either rewrite the rule in its home, or flag the conflict and ask which one wins.

**3. Ground in reality, not in the docs.** When sources disagree, trust them in this order:

1. What the owner said this session ("it shipped", "it is live").
2. What you verified this session (a file you read, a command result you saw).
3. What the docs say.

If a doc contradicts 1 or 2, the doc is stale. List it under **Conflicts** and ask before any Phase 3 write. Never copy a doc's stale status forward. Items with no conflict need no approval. Proceed.

**4. Propagation.** For each decision that killed or replaced a fact, prove the repo no longer states the dead one:

```bash
python3 .claude/skills/propagate-decision/sweep.py verify '<regex for the dead fact>'
```

If it reports hits, run `/propagate-decision` now, before Phase 3. Do not fix them by hand here and do not put it off. A stale instruction in a skill fires on that skill's next run, not at the next closeout.

**Repeated workflow check.** For any multi-step workflow done by hand this session, search `skills/run-log.md` and `decisions/log.md` for the same shape. On the third occurrence, name it and add a todo proposing a skill: folder name, trigger, what it automates. Propose only. Never build a skill during a closeout.

---

## Phase 2: Reconcile `todos.md`

**Step 0: Reality sweep (scripted).**

```bash
bash .claude/skills/close-session/reality-sweep.sh
```

It checks that the expected files exist, that every file path named in the docs exists, that `todos.md` is well formed, that `memory/MEMORY.md` lists exactly the memory files that exist, and that "Last updated" lines match the edits. It also reports web addresses in open todos and uncommitted changes. Add `SWEEP_NO_NET=1` in front to skip the web address check.

**Everything it flags needs a checked answer before Phase 4.** Never write "assumed open" or "current" over a flagged item. A check the script skipped (a missing file, no git) is unverified. It did not pass.

The script covers only what a machine can check. Steps 0B and 0C are the judgment checks.

**Step 0B: Run-log cross-check, this session.**

```bash
tail -20 skills/run-log.md
```

For every skill that ran today, scan the open todos for one that matches that work. If the work is done, the todo is done. Do not leave it open because nobody said "mark it done."

**Step 0C: Decision-log cross-check, earlier sessions.** You do this one by reading. It is not scripted.

Read the last 15 or so entries of `decisions/log.md`. Then read every open todo title and ask of each: has an earlier session already logged the thing this todo asks for? Name every match and close it, citing the date of the entry that proves it.

Judge the **action**, not the object. A log entry saying "the Saturday class is $95 for new bookings" does not close "Email past students that December seats are open at $95". The price changed. The email is still unsent.

Three kinds of todo survive every other check, so look for them:

- **Approval, review and decision todos.** They name no file and no web address, so the sweep cannot see them and they never age out.
- **Todos whose condition was met inside another todo.** The closure does not travel up by itself.
- **Todos whose next step keeps getting rewritten.** Constant edits make a dead item look alive.

Do not try to script Step 0C. Log entries describe outcomes and todo titles name actions, so string matching both misses real matches and invents false ones.

**Then reconcile.** Edit `todos.md` directly.

- Delete every finished item. `todos.md` is never a record of done work. The decision log is.
- Delete any `###` section that has no open `- [ ]` line, header and body both. Test for the absence of open items, not for a "done" mark in the header.
- A section whose header says shipped or done must hold no open todo. Move leftovers to the section where they belong, then delete the done section.
- Parked items go under one `## Parked` section as `- [ ]` lines. An inline "parked" tag on a line gets missed. Delete the section when it is empty.
- The format of a todo is set by the block at the top of `todos.md`. Follow it. The `- [ ]` line is a short title. The indented line beneath it is the next concrete step.
- For every todo this session moved forward, rewrite its next-step line so it is true now and makes sense to someone starting cold.
- If `todos.md` changed this session, set its "Last updated" line to the date only: `**Last updated:** YYYY-MM-DD`. No session summary. Summaries go in the decision log. If the file did not change, leave the line alone.

---

## Phase 3: Write the record

1. **Decision log.** Append to the END of `decisions/log.md`. Newest last. Never edit a past entry. One line per meaningful decision. Zero is a valid count.

   `[YYYY-MM-DD] DECISION: ... | REASONING: ... | CONTEXT: ...`

   Example: `[2026-11-09] DECISION: The Saturday class is $95 a seat for every new booking | REASONING: materials per student rose and the price had not changed since the class began | CONTEXT: booking page changed by Marisol; context/work.md updated`

2. **Memory changelog.** Append one line to `memory/CHANGELOG.md` for every memory file created, updated or deleted this session. Zero is valid.

   `[YYYY-MM-DD] CREATED|UPDATED|DELETED: file_name.md - what changed, in a few words`

3. **Memory files.** Update only the files in `memory/` that this session's work touched, and only the sections that changed. A session that changed nothing writes nothing.
   - One subject per file. Add to the existing file for that subject. Do not start a new file for a new finding. File naming is in `memory/CONVENTIONS.md`.
   - One home per fact. Product, price and status facts live in `context/work.md`. A memory file keeps a one-line note and points there. It does not keep a second copy.
   - A new memory file gets one line in `memory/MEMORY.md`: a hook of 150 characters or less.
   - Then check the size of the index:

     ```bash
     python3 tools/memory-compact.py
     ```

     If it says the index is over the threshold, compact now. Read each candidate's file before deleting it. The script ranks. You decide.

4. **Context files.** Delete finished items and sections from `context/current-priorities.md`. Git keeps them, so nothing moves to an archive file. If the file changed, update its "Last updated" line and replace the old one. Do not stack a second one. A file that did not change keeps its date. Touch `context/work.md` and `context/goals.md` only where a fact changed.

5. **Run log.** Append this run's line. Use the script, not a heredoc:

   ```bash
   bash tools/append-run-log.sh '[YYYY-MM-DD] /close-session — pass | 2 decisions logged, sweep clear'
   ```

   Write the real outcome: pass, fail or partial. If a step caused friction, say what broke. `/calibrate` works from that line.

6. **Commit, then push if there is a remote.** First ask whether any file is still open and unsaved in an editor. An unsaved change is not on disk and will not be in the commit. If nobody is there to answer, go on, and say in the closing box that unsaved files were not checked. Then stage the specific files this session changed. Never use `git add -p`. It waits for input and hangs.

   ```bash
   git add <this session's paths>
   git commit --only -m "chore: session closeout YYYY-MM-DD" -- <the same paths>
   git remote | grep -q . && git push
   ```

   - `--only` matters. A plain `git commit` takes everything staged, including changes another open session staged.
   - If the repo has a remote, the session is not closed until the push succeeds. An unpushed commit leaves the remote behind, and anything that reads the remote works from old files. If the push fails, say so plainly and mark the remote BEHIND in the closing box.
   - If another session pushed first and the rebase conflicts, keep both sides. Do not drop a stash that may hold the other session's work.

---

## Phase 4: Confirm (the done gate)

Run the sweep again, after the commit:

```bash
bash .claude/skills/close-session/reality-sweep.sh
```

Do not print the closing box until every flagged item is resolved, or carried forward with a note that says what was checked. "Current" means verified. It does not mean assumed. The uncommitted-changes section should now list nothing from this session.

Print the **Session Recap**:

- Built or shipped
- Decisions
- Cleaned or fixed
- Todos closed
- Still pending. Mark each one **[verified open]** or **[assumed open]**
- Parked

Then the box:

```
+------------------------------------------------------------+
|  SESSION CLOSED: [DATE]                                    |
+------------------------------------------------------------+
|  Decisions logged:   [N]                                   |
|  Memory updated:     [files, or none]                      |
|  Todos:              [N closed / N open]                   |
|  Reality sweep:      [clear | N flagged, all resolved]     |
|  Next session:       [from pending and priorities]         |
|  Branch / Remote:    [branch] / [pushed | BEHIND | none]   |
+------------------------------------------------------------+
```

---

## If you change the sweep script

Run its self-test. It builds a scratch repo, proves a clean one reads clean, then breaks it and proves each break is caught.

```bash
bash .claude/skills/close-session/reality-sweep.sh --self-test
```

A check that goes quiet has not necessarily passed. When you add a rule that hides a false alarm, add a case to the self-test that proves the check still catches a real one.
