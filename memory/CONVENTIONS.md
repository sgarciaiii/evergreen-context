# Memory File Conventions

How a memory file is named, what goes at the top of it, and how one memory points at another.

Three files in `memory/` are not memory files and carry no frontmatter: `MEMORY.md` (the index), `CHANGELOG.md` (the log of changes) and this file.

## One subject per file

A memory file holds one subject. New findings about that subject are added to its file. A new file is for a new subject, not a new finding.

## File names

The file name starts with its type, then a short name in lowercase with underscores.

| Prefix | Holds | Example |
|---|---|---|
| `user_` | A lasting fact about the person: schedule, background, preferences | `user_working_week.md` |
| `feedback_` | A correction the person gave about how to work with them | `feedback_no_discount_suggestions.md` |
| `project_` | The running state of one piece of work | `project_saturday_class.md` |
| `reference_` | Where something lives or how something outside the folder works | `reference_where_the_numbers_live.md` |

## Frontmatter

Every memory file opens with this block:

```yaml
---
name: feedback_no_discount_suggestions
description: One sentence that says what the file holds and when to open it.
metadata:
  type: feedback
---
```

- `name` is the file name without `.md`. Links resolve against it, so the two must match.
- `description` is one sentence. Write it for a reader deciding whether to open the file.
- `metadata: type:` is one of `user`, `feedback`, `project`, `reference`, and matches the file name prefix.

## Body

- A `feedback_` file states the rule first, then a line starting `**Why:**` and a line or list starting `**How to apply:**`. Quote the person's own words where you have them, with the date.
- A `project_` file states the current status first, with a date. Numbers carry their source and the date they were read.
- A `reference_` file says where the thing is and how to check it. It never stores a password, key or token.
- A `user_` file is short. A fact and, when it matters, what to do about it.

## Links

Point at another memory file with double square brackets around its name: `[[project_saturday_class]]`. No path and no `.md`.

Add a link when following one file without the other would give a wrong answer. Most files need none.

When a file is renamed or deleted, search `memory/` for its old name in double square brackets and fix every link in the same change.

## The index and the changelog

- Every memory file has exactly one line in `MEMORY.md`, under the heading for its type. A file that is not in the index will not be found.
- Creating, updating or deleting a memory file adds one line to `CHANGELOG.md`.

## Optional: edges

When the link between two files is load-bearing, it can also be declared in the frontmatter:

```yaml
metadata:
  type: feedback
  edges:
    depends_on: project_saturday_class.md
```

| Edge | Meaning |
|---|---|
| `depends_on` | This file only holds while the other one does. If the other changes, check this one. |
| `derived_from` | The other file explains why this rule exists. |
| `contradicts` | The two conflict. The newer one wins. Say so when you use either. |
| `preceded_by` | This file replaced the other. Do not combine them. |
