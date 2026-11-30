#!/usr/bin/env python3
"""Find every live reference to a fact that a decision just killed or replaced.

Run it from anywhere inside the repo:

    python3 .claude/skills/propagate-decision/sweep.py find   "<regex>"
    python3 .claude/skills/propagate-decision/sweep.py verify "<regex>" [--safe "<regex>"]
    python3 .claude/skills/propagate-decision/sweep.py self-test

find      lists every hit, sorted into bins, so you can plan the edits.
verify    exits 1 while any operative or mixed line remains.
self-test checks the classifier on fixed cases and checks that every
          always-loaded path still exists.

The bins:

  operative  Prose that would give a wrong instruction if it were read today.
             Must reach 0.
  mixed      The line carries a marker word (closed, retired, do not) AND still
             names the dead term after it, next to a directive word. It reads
             as handled and is not. Fails verify exactly like operative.
  handled    The line carries a marker word, or the file has a banner in its
             first lines. Left alone.
  code       Hits in code and config files. A variable name is not an
             instruction, so these are listed for a human and never fail verify.

Why mixed exists: a marker used to clear the whole line. That made the most
dangerous shape look like the safest one, a line that announces the kill and
then instructs the killed behavior in the same sentence:

    Marketplace listing CLOSED. New mugs go up through the marketplace page.

Rule: if the dead term appears after the last marker on the line, together with
a directive word, the marker did not cover it. A false alarm costs one look. A
miss leaves a dead instruction live.

Limit, read this before trusting a PASS: every check here is built on the
regex you pass in. A line that paraphrases the dead fact ("the old shop", "the
listing") or states a number derived from it (10 seats at $85 is $850) contains
no match and is invisible. Sweep the paraphrases and the derived numbers too.
One regex per decision is not a full pass.
"""
import argparse
import os
import re
import sys
from collections import namedtuple
from pathlib import Path

# Where this script lives inside a repo. Used to find the repo root.
SCRIPT_REL = ".claude/skills/propagate-decision/sweep.py"

# Folders that are never walked.
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}

# Records, not instructions. A propagation pass never rewrites these, so the
# sweep never reads them. An entry ending in "/" is a folder prefix. Any other
# entry is one exact file. Paths are relative to the repo root.
EXCLUDED = (
    "decisions/log.md",                    # append-only decision log
    "skills/run-log.md",                   # append-only skill run log
    "memory/CHANGELOG.md",                 # append-only record of memory edits
    ".claude/skills/propagate-decision/",  # this skill: its examples name dead facts on purpose
)

# Files that enter context on every message. A dead fact here is not one stale
# line. It is a wrong instruction given again to every future session until
# someone notices. Every hit in these files is printed in full, whatever bin
# the classifier chose, because the marker words below are common in files
# that describe their own history. "handled" there means a marker word was on
# the line. It does not mean anyone checked that the line is still true.
#
# Hits here do not fail verify by themselves. They are printed before the
# verdict, and the verdict line says how many there were, so a bare "PASS"
# cannot be quoted while lines in these files went unread.
#
# Keep this list the same as the always-loaded files named in the root
# CLAUDE.md. An entry ending in "/" is a folder: every file in it counts.
# self-test fails when an entry stops existing, so a rename cannot quietly
# shrink the list.
ALWAYS_LOADED = (
    "CLAUDE.md",
    ".claude/CLAUDE.md",
    ".claude/rules/",
    "context/me.md",
    "context/work.md",
    "context/goals.md",
    "context/current-priorities.md",
    "memory/MEMORY.md",
)

SCAN_SUFFIXES = (".md", ".txt", ".html", ".json", ".yml", ".yaml", ".toml", ".py", ".sh")
CODE_SUFFIXES = (".json", ".yml", ".yaml", ".toml", ".py", ".sh")

# A line carrying one of these is treated as already reconciled: it says the
# thing is over, or it forbids it. Matched without regard to case, on whole
# words. A struck-through line is NOT safe: dead lines get deleted, so a struck
# line that still holds the dead term is unfinished work and reports operative.
# A ticked checkbox is safe: it records finished work, it does not ask for any.
DEFAULT_SAFE = (
    r"\b(KILL(ED)?|DEAD|CLOSED|RETIRED|REPLACED|SUPERSEDED|REVERSED|OVERTURNED"
    r"|STOPPED|ENDED|historical|formerly|no longer|do not|don['\u2019]t|never)\b"
    r"|- \[x\]"
)

# A file whose first lines carry one of these, in capitals, is a dated record
# kept on purpose. One note at the top stands in for an edit on every line, and
# the whole body counts as handled. Always-loaded files never get this pass:
# they are live instructions by definition.
BANNER = r"HISTORICAL RECORD|VERDICT OVERTURNED|SUPERSEDED BY"
BANNER_HEAD_LINES = 12

# Words that turn a mention into a directive. A sentence that only talks about
# a dead thing must not flag. A procedure that names it is the bug. Bare nouns
# that double as verbs ("run", "call", "pass") are left out on purpose: "the
# last marketplace run" is a noun, and each such word caused false alarms.
INSTRUCTION_CUE = (
    r"\b(use|using|produce[ds]?|generat(e|es|ed|ing)|render(s|ed|ing)?|invoke|route"
    r"|drop it|run it|run the|call the|via the|through the|with the)\b"
)

# One match. bin is operative, mixed, handled or code. why explains a mixed or
# handled bin. front is True when the line sits in a file's frontmatter.
Hit = namedtuple("Hit", "rel n text bin why front")


def find_root(explicit=None) -> Path:
    """Return the repo root without relying on any fixed location.

    Order: the --root argument, then this script's own position inside the
    repo, then the nearest folder above the current directory that holds both
    CLAUDE.md and .claude/, then the current directory.
    """
    if explicit:
        return Path(explicit).resolve()
    here = Path(__file__).resolve()
    parts = tuple(SCRIPT_REL.split("/"))
    if here.parts[-len(parts):] == parts:
        return here.parents[len(parts) - 1]
    cwd = Path.cwd().resolve()
    for cand in (cwd, *cwd.parents):
        if (cand / "CLAUDE.md").is_file() and (cand / ".claude").is_dir():
            return cand
    return cwd


def is_excluded(rel: str) -> bool:
    return any(rel.startswith(k) if k.endswith("/") else rel == k for k in EXCLUDED)


def is_always_loaded(rel: str) -> bool:
    return any(rel.startswith(k) if k.endswith("/") else rel == k for k in ALWAYS_LOADED)


def coverage(root: Path):
    """Return [(entry, state)] for ALWAYS_LOADED. state is ok, MISSING or EMPTY."""
    out = []
    for k in ALWAYS_LOADED:
        target = root / k
        if k.endswith("/"):
            if not target.is_dir():
                state = "MISSING"
            elif not any(p.is_file() for p in target.iterdir()):
                state = "EMPTY"
            else:
                state = "ok"
        else:
            state = "ok" if target.is_file() else "MISSING"
        out.append((k, state))
    return out


def frontmatter_end(lines) -> int:
    """Line number of the closing '---' of a leading frontmatter block, or 0."""
    if not lines or lines[0].strip() != "---":
        return 0
    for i, line in enumerate(lines[1:], 2):
        if line.strip() == "---":
            return i
    return 0


def marker_left_it_live(line: str, pat, safe_pat):
    """Return a short reason if the marker on the line did NOT cover the term.

    Two signals. Anything else is plain narrative and stays handled.

    1. Unclosed strikethrough. An odd number of '~~' means the strike never
       closes, so the tail shows as normal text when rendered while it looks
       struck in the raw file.
    2. A directive after the marker:
         "Marketplace: CLOSED, do not use"            term before marker -> handled
         "...CLOSED ... through the marketplace page"  directive after    -> mixed
    """
    if line.count("~~") % 2 == 1 and pat.search(line.rsplit("~~", 1)[-1]):
        return "unclosed ~~: the strike never closes, so the tail shows as live text"
    safe_hits = list(safe_pat.finditer(line))
    if not safe_hits:
        return None
    tail = line[safe_hits[-1].end():]
    if pat.search(tail) and re.search(INSTRUCTION_CUE, tail, re.I):
        return "directive naming the dead term after the marker"
    return None


def classify_file(rel: str, text: str, pat, safe_pat):
    """Return a Hit for every line of one file that matches pat."""
    lines = text.splitlines()
    suffix = os.path.splitext(rel)[1].lower()
    is_code = suffix in CODE_SUFFIXES
    bannered = (not is_always_loaded(rel)
                and any(re.search(BANNER, l) for l in lines[:BANNER_HEAD_LINES]))
    front_end = frontmatter_end(lines) if suffix == ".md" else 0
    hits = []
    for n, line in enumerate(lines, 1):
        if not pat.search(line):
            continue
        why = ""
        if is_code:
            kind = "code"
        elif bannered:
            kind, why = "handled", "file head banner"
        elif safe_pat.search(line):
            # The marker only covers what comes before it. A term named after
            # it, next to a directive, is a live instruction with a label on it.
            why = marker_left_it_live(line, pat, safe_pat)
            if why:
                kind = "mixed"
            else:
                kind, why = "handled", "marker word on the line"
        else:
            kind = "operative"
        hits.append(Hit(rel, n, line.strip(), kind, why or "", n <= front_end))
    return hits


def iter_files(root: Path):
    """Yield (path, relative posix path) for every file the sweep reads."""
    seen = set()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        real = os.path.realpath(dirpath)
        if real in seen:          # a linked folder that loops back
            dirnames[:] = []
            continue
        seen.add(real)
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            if p.suffix.lower() not in SCAN_SUFFIXES or not p.is_file():
                continue
            rel = p.relative_to(root).as_posix()
            if not is_excluded(rel):
                yield p, rel


def scan(root: Path, pattern: str, safe: str):
    pat = re.compile(pattern, re.I)
    safe_pat = re.compile(safe, re.I)
    hits = []
    for p, rel in iter_files(root):
        try:
            text = p.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        hits.extend(classify_file(rel, text, pat, safe_pat))
    return hits


# ---------------------------------------------------------------- self-test

# Marker cases, both directions on purpose. The True cases prove mixed still
# detects. The False cases prove it has not grown into a catch-all. Tightening
# INSTRUCTION_CUE for one direction can quietly break the other, and a detector
# that has gone quiet looks the same as one that works.
MARKER_CASES = [
    (True, "directive after the marker",
     "**Marketplace listing CLOSED.** New mugs are listed on her own site, "
     "or added through the marketplace seller page."),
    (True, "unclosed ~~",
     "The shop moved to her own site (the old listing is closed). "
     "~~Send seconds and samples to the marketplace listing.**"),
    (True, "strike closes early, term comes back in the live tail",
     "(**Marketplace listing: RETIRED.** ~~The fee review is in:~~ send wholesale "
     "buyers to the marketplace page using the old link.)"),
    (False, "narrative, past tense",
     "- **Marketplace listing: CLOSED.** Marisol moved the shop to her own site, "
     "which the marketplace fees had made the cheaper home. Don't propose a marketplace."),
    (False, "'run' as a noun is not a directive",
     "Marketplace listing CLOSED. (The why, from the last marketplace run of "
     "planters to the fee change, is in the decision log.)"),
    (False, "table row, term before the marker",
     "| Marketplace listing | **CLOSED**, moved to her own site. Don't list new work there. |"),
]

# A small repo held in memory, so the bins and the exclusions are checked
# without touching the disk. (path, text, expected bin or None for "not swept")
FIXTURE_PATTERN = r"\$85\b"
FIXTURE = [
    ("CLAUDE.md", "The Saturday class is $85 a seat.", "operative"),
    ("context/work.md", "The $85 price is RETIRED. A seat is $95.", "handled"),
    (".claude/rules/pricing.md",
     "The old price is RETIRED. Quote new students using the $85 rate.", "mixed"),
    ("context/goals.md", "- [x] Raise the class price from $85 to $95.", "handled"),
    ("todos.md", "- [ ] Reprint the class flyer that says $85.", "operative"),
    ("docs/plan-march.md",
     "> HISTORICAL RECORD: kept as written.\n\nThe plan assumed $85 a seat.", "handled"),
    ("tools/seats.py", "PRICE = 85  # the class is $85 a seat", "code"),
    (".claude/skills/booking/SKILL.md",
     "---\nname: booking\ndescription: Quotes the $85 class price.\n---\n", "operative"),
    ("decisions/log.md", "[2026-01-01] DECISION: class price $85 to $95", None),
    ("skills/run-log.md", "[2026-01-01] /propagate-decision: $85", None),
    ("memory/CHANGELOG.md", "2026-01-01 edited the $85 note", None),
    (".claude/skills/propagate-decision/SKILL.md", "Example: $85 to $95.", None),
]


def self_test() -> int:
    bad_marker = bad_fixture = 0

    print("Marker cases")
    pat = re.compile("marketplace", re.I)
    safe_pat = re.compile(DEFAULT_SAFE, re.I)
    for expect, label, line in MARKER_CASES:
        why = marker_left_it_live(line, pat, safe_pat)
        ok = bool(why) == expect
        bad_marker += not ok
        print(f"  {'PASS' if ok else 'FAIL'}  mixed={bool(why)!s:<5} {label}")

    print("\nBins and exclusions (in-memory fixture)")
    pat = re.compile(FIXTURE_PATTERN, re.I)
    for rel, text, expect in FIXTURE:
        if is_excluded(rel):
            got = None
        else:
            hits = classify_file(rel, text, pat, safe_pat)
            got = hits[0].bin if hits else "no hit"
        ok = got == expect
        bad_fixture += not ok
        shown = "not swept" if got is None else got
        print(f"  {'PASS' if ok else 'FAIL'}  {shown:<9} {rel}")
    front = classify_file(FIXTURE[7][0], FIXTURE[7][1], pat, safe_pat)
    ok = bool(front) and front[0].front
    bad_fixture += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  frontmatter hit is flagged")

    root = find_root()
    print(f"\nAlways-loaded paths under {root}")
    gaps = []
    for k, state in coverage(root):
        if state != "ok":
            gaps.append((k, state))
        print(f"  {'PASS' if state == 'ok' else state:<7}  {k}")

    print()
    if gaps:
        print(f"{len(gaps)} always-loaded path(s) are not there:")
        for k, state in gaps:
            print(f"  {state}: {k}")
        print("If the file was renamed, update ALWAYS_LOADED in this script and the")
        print("list in the root CLAUDE.md together. If it was never written, write")
        print("it. Do not remove the entry to make this pass: a shorter list means")
        print("the sweep stops reporting a file that still loads on every message.\n")
    bad = bad_marker + bad_fixture + len(gaps)
    summary = (f"{len(MARKER_CASES) - bad_marker}/{len(MARKER_CASES)} marker cases, "
               f"{len(FIXTURE) + 1 - bad_fixture}/{len(FIXTURE) + 1} fixture checks, "
               f"{len(ALWAYS_LOADED) - len(gaps)}/{len(ALWAYS_LOADED)} always-loaded paths")
    print(f"{'SELF-TEST FAIL' if bad else 'SELF-TEST PASS'}: {summary}")
    return 1 if bad else 0


# ------------------------------------------------------------------- output

def render_always(always, gaps) -> None:
    """Print the always-loaded block. Both modes call it before any verdict,
    because the verdict line is the one that gets copied into the run log."""
    if gaps:
        print("\nNOT CHECKED, always-loaded path(s) not there: "
              + ", ".join(f"{k} ({state})" for k, state in gaps))
    if not always:
        print("\nALWAYS-LOADED: 0 hits in the files that load on every message.")
        missing = {k for k, _ in gaps}
        print("  Looked in: " + ", ".join(k for k in ALWAYS_LOADED if k not in missing))
        return
    print(f"\n{'=' * 68}")
    print(f"ALWAYS-LOADED SURFACES: {len(always)} hit(s). READ EVERY LINE.")
    print("These files load on every message. A miss here reaches every future")
    print("session. 'handled' is not proof here: it only means a marker word")
    print("was on the line.")
    print("=" * 68)
    current = None
    for h in always:
        if h.rel != current:
            current = h.rel
            print(f"\n### {h.rel}")
        label = h.bin.upper() if h.bin in ("operative", "mixed") else f"{h.bin}: {h.why}"
        print(f"  [{label}] {h.n}: {h.text[:180]}")
    print("\n  ^ For each line: is it still true after the decision you just made?")
    print("    If it is dead, delete it. If it is a live instruction, fix it now.")


def print_grouped(hits, show_why=False) -> None:
    current = None
    for h in hits:
        if h.rel != current:
            current = h.rel
            print(f"\n### {h.rel}")
        flag = "  [FRONTMATTER: read at the start of every session]" if h.front else ""
        print(f"  {h.n}: {h.text[:200]}{flag}")
        if show_why:
            print(f"      ^ {h.why}")


def gap_note(gaps) -> str:
    if not gaps:
        return ""
    return (f" NOT CHECKED: {len(gaps)} always-loaded path(s) not there ("
            + ", ".join(k for k, _ in gaps) + ").")


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Find or verify references to a fact a decision killed or replaced.")
    ap.add_argument("mode", choices=["find", "verify", "self-test"])
    ap.add_argument("pattern", nargs="?", default=None,
                    help=r"regex for the dead fact, for example '\$85\b' or 'marketplace'")
    ap.add_argument("--safe", default=DEFAULT_SAFE,
                    help="regex that marks a line as already reconciled")
    ap.add_argument("--root", default=None,
                    help="repo root (default: found from this script's location)")
    args = ap.parse_args()

    if args.mode == "self-test":
        return self_test()
    if not args.pattern:
        ap.error("find and verify need a pattern")

    root = find_root(args.root)
    hits = scan(root, args.pattern, args.safe)
    operative = [h for h in hits if h.bin == "operative"]
    mixed = [h for h in hits if h.bin == "mixed"]
    handled = [h for h in hits if h.bin == "handled"]
    code = [h for h in hits if h.bin == "code"]
    always = [h for h in hits if is_always_loaded(h.rel)]
    gaps = [(k, s) for k, s in coverage(root) if s != "ok"]
    print(f"repo root: {root}")

    if args.mode == "verify":
        print(f"operative: {len(operative)}   mixed: {len(mixed)}   "
              f"handled: {len(handled)}   code: {len(code)}")
        for h in operative:
            print(f"  STILL LIVE  {h.rel}:{h.n} :: {h.text[:150]}")
        for h in mixed:
            print(f"  MIXED       {h.rel}:{h.n} :: {h.text[:130]}")
            print(f"              ^ {h.why}")
        if mixed:
            print("\n  ^ MIXED: the marker did not cover the whole line. Keep the")
            print("    statement that the thing is over and cut the live instruction.")
        if code:
            print(f"\n  ({len(code)} code line(s). Check by hand: a name is not an instruction.)")
            for h in code[:6]:
                print(f"    {h.rel}:{h.n} :: {h.text[:110]}")
            if len(code) > 6:
                print(f"    ...and {len(code) - 6} more")
        render_always(always, gaps)
        if operative or mixed:
            print(f"\nFAIL: the pass is not complete. {len(operative)} operative, "
                  f"{len(mixed)} mixed.{gap_note(gaps)}")
            return 1
        if always:
            # Still exit 0, but never let a bare "PASS" be the quotable result
            # while lines in the every-message files went unread.
            print(f"\nPASS: 0 operative references remain "
                  f"(WITH {len(always)} always-loaded line(s) above to read; "
                  f"quote this verdict in full, not as a bare PASS).{gap_note(gaps)}")
            return 0
        print("\nPASS: 0 operative references remain, 0 hits in the always-loaded "
              f"files that exist.{gap_note(gaps)}")
        return 0

    # find mode. Always-loaded goes first: it is the set that matters most.
    render_always(always, gaps)
    print(f"\n\nOPERATIVE ({len(operative)} line(s): these give a wrong instruction today)")
    print_grouped(operative)
    if mixed:
        print(f"\n\nMIXED ({len(mixed)} line(s): a marker AND a live instruction on one line.")
        print("They read as handled and are not. Cut the instruction.)")
        print_grouped(mixed, show_why=True)
    print(f"\n\nHANDLED: {len(handled)} line(s) with a marker word or under a file banner.")
    print(f"CODE:    {len(code)} line(s) in code and config files. Check by hand.")
    for h in code[:8]:
        print(f"    {h.rel}:{h.n} :: {h.text[:110]}")
    if len(code) > 8:
        print(f"    ...and {len(code) - 8} more")
    print("\nNever swept: " + ", ".join(EXCLUDED)
          + ", and the folders " + ", ".join(sorted(SKIP_DIRS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
