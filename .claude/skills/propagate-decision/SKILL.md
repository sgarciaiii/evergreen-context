---
name: propagate-decision
description: >-
  Sweeps the repo when a decision kills or replaces a fact that is stated in many files. Finds every live reference, fixes the operative ones in one scripted pass, deletes the dead lines, proves none remain, and drafts the decision log entry. Use the moment the decision is made, not at the end of the session. Trigger: /propagate-decision, "this is dead everywhere", "make sure nothing still says X".
model: sonnet
---

# /propagate-decision

> **Intent block.**
> **Solves:** a decision changes a fact that many files state, and the repo keeps giving the old instruction until every live reference is found and fixed, which by hand takes dozens of edits and still misses one.
> **Does not cover:** making the decision (that is the owner's), judging whether the fact should change, rewriting the append-only logs (`decisions/log.md` and `skills/run-log.md` are never touched), or giving the fact one home (see "One home per fact" in `CLAUDE.md`).
> **Failure if misapplied:** running it on a fact that only looks repeated and rewriting true dated records so they read as current, or leaving it for the end of the session so that every skill run in between acts on the old fact.

The examples below use Marisol Vega, the invented potter in the example files.

---

## Run it right away, not at the end of the session

The moment a decision kills or replaces a fact, the repo is wrong. The next skill that reads the old line will act on it. Do not save this for `/close-session`. Run it in the same turn as the decision.

## Step 1: State the change in one line

Before touching anything, write down four things:

- **Dead fact.** The old state, in the words the files use. "A Saturday class seat is $85."
- **New state.** The replacement, or "ended". "$95 a seat for every new booking, from today."
- **Reason.** One clause. It goes into the log entry as written.
- **Scope.** What exactly died, and what survives. Name the survivors before you sweep.

If you cannot phrase the dead fact the way the files phrase it, you will miss references. Search first, then phrase.

### Scope trap: a name is rarely one thing

"The marketplace listing is closed" ended one place to buy. The shop survives on her own site, so a sweep for `shop` would damage live lines. "Custom commissions ended" ended new commissions. The two already open still get finished. "The class is $95" changed the price for new bookings. Seats already booked keep the price they paid, so a line that says so is true and stays.

Write the survivors down. If you cannot name them, ask the owner.

Short patterns collide with other text. `85` also matches `$850`, `1985` and `2026-08-5`. Anchor the pattern: `'\$85\b'`.

## Step 2: Ask the second-order question before sweeping

**A kill often removes one leg of a rule that stood on two.** If you sweep first, you write in an answer the owner never gave.

Example: suppose a rule says "Pieces with small flaws are sold only on the marketplace." Closing the marketplace does not just remove a link. It leaves that rule with nowhere to point. Are those pieces now sold on her own site, or not sold at all? That is a new decision. Ask.

Ask yourself: **which rule depended on the dead thing, and does removing it change what that rule means?** If yes, ask the owner. Name each choice by what it does. Never offer "Option A" and "Option B".

Then list the **orphans**: what only existed because of the dead thing? The todo "Retake the photos for the marketplace listing" is an orphan. An orphan is either ended too or given a new reason to exist. It never quietly stays.

Also list what was **computed from** the dead fact. "10 seats at $85 is $850" holds a second number that no search for `$85` will find.

## Step 3: Find every live reference

```bash
python3 .claude/skills/propagate-decision/sweep.py find '<regex>'
```

The script works from any folder inside the repo. It never reads the append-only logs (`decisions/log.md`, `skills/run-log.md`, `memory/CHANGELOG.md`) or this skill's own folder. It sorts every hit into a bin:

| Bin | Meaning | Fails `verify`? |
|---|---|---|
| operative | Would give a wrong instruction if read today | Yes |
| mixed | Says the thing is over, then still names it next to a directive word on the same line | Yes |
| handled | Carries a marker word (closed, ended, retired, do not, never, a ticked checkbox), or the file has a `HISTORICAL RECORD` banner in its first 12 lines | No |
| code | In a code or config file. A variable name is not an instruction, so a person checks these | No |

**One pattern is not a full pass.** The script only sees lines that match your regex. Run `find` again for each paraphrase ("the old shop", "the listing") and each computed number (`'\$850\b'`).

**The status-language trap.** A decision leaves two kinds of stale text, and the fact pattern finds only one. The other kind is prose that describes the decision as still open: "raising the class price is recommended", "waiting on Marisol", "not yet decided". Those lines do not contain the dead fact. After the fact sweep, search the files you touched, starting with any "Last updated" line:

```bash
grep -nE "recommended|awaiting|waiting on|still open|not yet decided|to be decided|pending" <touched files>
```

A hit that describes the decision you just carried through gets deleted like any other stale line. A hit about a different choice that really is open stays.

**Read the operative list before editing.** Look for two things:

- **Frontmatter is the highest-risk place.** The script flags it. A skill's `description:` is read at the start of every session, so a stale fact there is repeated constantly while nobody opens the file body that corrects it. Fix these first.
- **Prose that only mentions the fact as history** can land in operative. That is a judgment call. Leave true history alone.

If the script's always-loaded block and your own reading disagree, a plain search wins and the classifier is the bug:

```bash
grep -rn "<pattern>" --include="*.md" . | grep -v "^./decisions/log.md\|^./skills/run-log.md"
```

## Step 4: One scripted pass, explicit pairs, every miss reported

Do not hand-edit twenty files. Do not run a blind search-and-replace over prose. Write one script that lists each edit as a `(file, old, new)` pair and reports every pair it could not match. Save it outside the repo, in your system's temp folder, run it from the repo root, and delete it afterwards. It is a one-time tool and is never committed:

```python
from pathlib import Path

S = [
    # (file, old text exactly as it stands, new text)
    ("context/work.md",
     "- A full Saturday is 10 seats at $85, or $850 before clay costs.",
     "- A full Saturday is 10 seats at $95, or $950 before clay costs."),
]

texts, miss = {}, 0
for f, old, new in S:
    if f not in texts:
        texts[f] = Path(f).read_text() if Path(f).is_file() else None
    if texts[f] is None or old not in texts[f]:
        print(f"!! MISS {f} :: {old[:80]}")
        miss += 1
        continue
    texts[f] = texts[f].replace(old, new, 1)

if miss:
    print(f"missed {miss}: nothing was written. Fix the pairs and run again.")
    raise SystemExit(1)
else:
    for f, t in texts.items():
        Path(f).write_text(t)
    print(f"applied {len(S)} edit(s) in {len(texts)} file(s), missed 0")
```

A silent miss is the failure this prevents. `missed 0` is the only acceptable result. The script writes nothing until every pair matches, so you can fix a pair and run it again safely. To delete a line, give the whole line with its line break as `old` and an empty string as `new`.

**Editing rules:**

- **Operative lines** are rewritten to the new state, with the date. "The marketplace listing was closed on 2026-11-02."
- **Dead lines** (history, ended things, old states) are deleted outright. No strike-through and no note left behind. Git keeps the old text.
- **A dated record whose conclusion is overturned** (an old plan, a review) is deleted as a file. Git keeps it. A dated record that is still a true account of its day can stay, with `HISTORICAL RECORD` in its first lines.
- **The owner's exact words in quotes** are never edited. Correct the text around them.

## Step 5: Verify none remain

```bash
python3 .claude/skills/propagate-decision/sweep.py verify '<regex>'
```

It exits non-zero while any operative or mixed line survives. **This result is the proof.** "I think I got them all" is not a result. Run it once per pattern you swept in Step 3.

### The always-loaded block: read it, in both modes

`find` and `verify` both print an **ALWAYS-LOADED SURFACES** block. It lists every hit in the files that enter context on every message: `CLAUDE.md`, `.claude/CLAUDE.md`, everything in `.claude/rules/`, the four `context/*.md` files and `memory/MEMORY.md`. It prints before the verdict and shows the bin each line landed in.

**"handled" is not proof in these files.** These files describe their own history, so words like "closed", "ended" and "never" are everywhere in them. A line can carry one of those words and still state the dead fact. Read every line in the block and ask: is this still true?

Hits in the block do not fail `verify` by themselves, because a check that fails on every run gets ignored. When there are any, the verdict reads `PASS: 0 operative references remain (WITH n always-loaded line(s) above to read; ...)`. **Quote that verdict in full.** A bare "verify PASS" in the run log records a miss as clean. If an always-loaded file does not exist, the verdict says `NOT CHECKED` and names it. Quote that too.

`sweep.py self-test` fails when an always-loaded path stops existing, so a renamed file cannot quietly drop out of the block. Keep the `ALWAYS_LOADED` list at the top of `sweep.py` the same as the always-loaded files named in `CLAUDE.md`. The sweep never reads this skill's own folder, so if a decision renames a file named here, edit this file and those lists by hand.

**Some decisions cannot reach PASS.** A correct line can name the dead thing: a guardrail such as "The marketplace is closed. If a buyer asks for the marketplace link, reply using the shop link" reports as mixed, and another skill's worked example can report as operative. Never delete or bend a correct line to make the checker pass. Do this:

1. Sort every remaining line: dated record, guardrail, example, history, or live instruction.
2. `missed 0` on the scripted pass stays required.
3. Put the list in the log entry and say that `verify` does not pass and why. "3 lines remain, all sorted, none live" is a verified result.

## Step 6: Route

- **`decisions/log.md`:** one appended line in the log's format, `[YYYY-MM-DD] DECISION: ... | REASONING: ... | CONTEXT: ...`. CONTEXT carries the record of the pass: files touched, number of edits, what was left alone on purpose and why, any answer from Step 2 and any orphan. Never edit a past entry. If the decision is already in the log and this run only cleaned up after it, add no second entry. The record of the pass goes in the run log line.
- **The fact's one home:** if the fact belongs in one file, state it there and make the others point to it. Point only at an always-loaded file. A skill is loaded by itself, so a pointer from one skill to another file that is read on demand can lead nowhere.
- **`skills/run-log.md`:** one appended line, with the verdict quoted in full.

```bash
bash tools/append-run-log.sh '[YYYY-MM-DD] /propagate-decision — pass | <fact>: <N> edits in <M> files, missed 0, <verify verdict in full>'
```
