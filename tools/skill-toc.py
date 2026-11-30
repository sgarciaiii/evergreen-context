#!/usr/bin/env python3
"""Write or refresh a contents list near the top of a long Markdown file in a skill folder.

Why: an assistant often reads only the first lines of a reference file to decide
whether to read the rest. A heading far down the file is invisible to that first
look. A SKILL.md usually points at its reference file by heading name, so the
contents list puts every heading name near the top.

Usage (run from the repo root):
  python3 tools/skill-toc.py FILE [FILE ...]          insert or refresh the list
  python3 tools/skill-toc.py --check FILE [FILE ...]  change nothing, exit 1 if a list is missing or out of date

  A FOLDER in place of a FILE means every .md under it that already has a list.
  A file gets its first list only when you name it yourself.

Examples:
  python3 tools/skill-toc.py .claude/skills/claude-cleaner/SKILL.md
  python3 tools/skill-toc.py --check .claude/skills

The list sits between two marker lines, so running the tool again replaces it in
place. Run it again after you add or rename a heading. Headings inside ``` fences
and inside the --- front matter at the top of a SKILL.md are ignored.
"""
import re
import sys
from pathlib import Path

START = "<!-- contents: generated from this file's headings; regenerate after adding one -->"
END = "<!-- /toc -->"
HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")


def body_start(lines):
    """Index of the first line after the front matter, or 0 if there is none."""
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                return i + 1
    return 0


def markers_ok(lines):
    """True when the file has no list, or exactly one well-formed list."""
    starts, ends = lines.count(START), lines.count(END)
    if starts == 0 and ends == 0:
        return True
    return starts == 1 and ends == 1 and lines.index(START) < lines.index(END)


def strip_block(lines):
    if START in lines and END in lines:
        a, b = lines.index(START), lines.index(END)
        rest = lines[:a] + lines[b + 1:]
        # drop the single blank line the list left behind
        if 0 < a < len(rest) and rest[a - 1] == "" and rest[a] == "":
            del rest[a]
        return rest
    return lines


def headings(lines, start):
    out, fenced = [], False
    for i in range(start, len(lines)):
        line = lines[i]
        if line.lstrip().startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = HEADING.match(line)
        if m:
            out.append((i, len(m.group(1)), m.group(2)))
    return out


def build(lines):
    """Return (insert_at, block_lines) for a file with no list in it."""
    start = body_start(lines)
    hs = headings(lines, start)
    first = start
    while first < len(lines) and lines[first] == "":
        first += 1
    # The title is a level-one heading on the first line of the body.
    # Every heading after it is a section.
    if hs and hs[0][0] == first and hs[0][1] == 1:
        at, sections = first + 1, hs[1:]
    else:
        at, sections = start, hs
    if not sections:
        return None, []
    top = min(level for _, level, _ in sections)
    items = [("  " * (level - top)) + f"- {text}" for _, level, text in sections]
    block = [START, "**Contents**", ""] + items + [END]
    # Insert after the title and any intro blockquote that directly follows it.
    while at < len(lines) and lines[at] == "":
        at += 1
    while at < len(lines) and lines[at].startswith(">"):
        at += 1
    return at, block


def render(text):
    lines = strip_block(text.split("\n"))
    at, block = build(lines)
    if not block:
        return text
    lead = [""] if at > 0 and lines[at - 1] != "" else []
    trail = [""] if at < len(lines) and lines[at] != "" else []
    return "\n".join(lines[:at] + lead + block + trail + lines[at:])


def has_list(path):
    try:
        return START in path.read_text(encoding="utf-8").split("\n")
    except (OSError, UnicodeDecodeError):
        return False


def main(argv):
    check = "--check" in argv
    args = [x for x in argv if x != "--check"]
    if not args:
        print(__doc__)
        return 2
    files = []
    for a in args:
        p = Path(a)
        if p.is_dir():
            found = sorted(str(f) for f in p.rglob("*.md") if has_list(f))
            if not found:
                print(f"none   {a}  (no .md file under it has a contents list yet)")
            files += found
        else:
            files.append(a)
    bad = 0
    for f in files:
        p = Path(f)
        try:
            text = p.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as err:
            print(f"ERROR  {f}  (cannot read: {err})")
            bad += 1
            continue
        if not markers_ok(text.split("\n")):
            print(f"BROKEN {f}  (marker lines are unpaired or repeated; fix by hand, nothing written)")
            bad += 1
            continue
        new = render(text)
        new_lines = new.split("\n")
        last = new_lines.index(END) + 1 if END in new_lines else 0
        if last == 0:
            print(f"skip   {f}  (no section headings, no list needed)")
        elif check:
            if new != text:
                print(f"STALE  {f}  (run: python3 tools/skill-toc.py {f})")
                bad += 1
            else:
                print(f"ok     {f}  (contents end at line {last})")
        else:
            if new != text:
                p.write_text(new, encoding="utf-8")
            print(f"{'wrote ' if new != text else 'same  '} {f}  (contents end at line {last})")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
