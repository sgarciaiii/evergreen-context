# Decision loop: the contracts on top of the working loop

The working loop itself is in `.claude/CLAUDE.md`. This file adds the rules that are specific to this folder system.

1. **Before executing,** skim the most recent entries in `decisions/log.md` and `todos.md`. Do not redo something already finished today. Check the request against `context/current-priorities.md`. If it is off-priority, say so before starting.

2. **A plan includes "done when".** One sentence for a small task, a short list for a larger one. The check must be visible: show the proof, do not just assert it.

3. **Executing means finishing.** Run the script, publish the file, send the thing. Building without shipping is inventory.

4. **Recurrence check, on any fix.** Before writing the log entry, search the decision log and the memory files for the same underlying problem. If this is the second time the same failure has been fixed, do not just log it again. Turn it into something durable at the point of highest risk: a comment at the exact line of code, a memory file rewritten as a checklist, or a new line in a rules file. A third occurrence with only a third log entry means the fix failed twice.

5. **A decision that kills or replaces a fact runs `/propagate-decision` in the same turn.** A new price replacing an old one, a tool swapped, a number shown to be wrong, a product dropped. Run the skill before doing anything else. Do not sweep by hand with a search, and do not leave it for `/close-session`. Close-session checks that the pass happened. It is not where the pass happens, and every skill run in between acts on stale instructions.

   This trigger lives here, in a file that is always loaded, on purpose. The skill carries the same rule, but a rule inside a skill cannot fire if the skill is never opened. A hand sweep that looks complete is the failure. Only the script's `verify` result is proof.

## Logging skill runs

After every skill run, append one line to `skills/run-log.md`:

`[YYYY-MM-DD] /skill-name — outcome (pass/fail/partial) | brief notes`

The command is always `/<skill-folder-name>`, exactly the folder name under `.claude/skills/`, with the leading slash. Never a nickname. Anything that reads the log later joins on that exact string.

If a skill failed or caused friction, write what broke. That line is what `/calibrate` works from.
