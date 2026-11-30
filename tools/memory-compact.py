#!/usr/bin/env python3
"""memory-compact: find what can leave memory/MEMORY.md, and remove it cleanly.

WHY THIS EXISTS
---------------
memory/MEMORY.md is loaded on every message, and Claude Code reads only the first
part of it. Past the hard limit below, the entries at the bottom stop loading and
nothing warns you. So the index has to be compacted before it gets there.

The repeatable part of compaction is mechanical: the size, hooks that run long, and
"is this entry's fact already carried in a file a session reads anyway?" The
judgment (what is dormant, what to keep) stays with the session. This script ranks.
It never decides.

Compaction deletes. An entry that leaves the index takes its file with it through
`git rm`, so nothing is left behind without an index line. Git keeps the old version.

The two size numbers are the constants THRESHOLD and HARD_LIMIT below. Check the
hard limit against the Claude Code version you run and change it if yours differs.

USAGE (from anywhere; the script finds the repo root from its own location)
-----
  python3 tools/memory-compact.py                 # read-only report (the common case)
  python3 tools/memory-compact.py delete NAME...  # drop NAME's index line and git rm memory/NAME.md
  python3 tools/memory-compact.py delete NAME --dry-run
  python3 tools/memory-compact.py readers         # read-only: which skill reads each memory

GRADES (report)
  CANDIDATE  its distinctive terms already live in a skill or an always-loaded file, or
             its own description marks it as historical, and no carrier file cites it
             by name.
  KEEP       its terms are carried nowhere else: the index entry is the fact's only way in.
  CITED      a skill, context or rules file points at it by name. Deleting it leaves that
             pointer dangling, so retarget the pointer first.

READERS
  The report only finds a memory whose fact is already carried elsewhere. `readers`
  finds the other kind: a rule that is carried nowhere else but matters to one skill
  only. That rule belongs in the skill (loaded when the skill runs) and not behind the
  index (paid for on every message). For each feedback and reference memory it names
  the skills that read it: a skill the memory names, or a skill whose files cite the
  memory.
    MOVE    exactly one skill reads it: a candidate to move into that skill, then delete.
    SHARED  two or more skills read it: it stays in memory. That is what memory is for.
    GLOBAL  no skill reads it, or an always-loaded file (CLAUDE.md, context/,
            .claude/rules/) cites it: it is about the owner or the whole system. It
            stays. Without this guard, a rule every skill depends on gets offered to
            a single skill just because that skill happens to mention it.
  Same contract as the report: it ranks, the session decides. Name matching cannot tell
  "this rule is for one skill" from "this rule mentions that skill once".
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEM = ROOT / "memory"
THRESHOLD, HARD_LIMIT, HOOK_MAX = 17_100, 24_400, 150
STRUCTURAL = {"MEMORY.md", "CHANGELOG.md", "CONVENTIONS.md"}   # never deleted by this tool
# An index entry: "- [Title](file.md) - hook". The separator may be a hyphen or a long dash.
# The long dashes are built with chr() so this file holds no such character itself.
DASHES = chr(0x2014) + chr(0x2013) + "-"
ENTRY = re.compile(r"^- \[(?P<title>[^\]]+)\]\((?P<file>[A-Za-z0-9_.\-]+\.md)\)"
                   r"(?:\s*[" + DASHES + r"]\s*(?P<hook>.*))?$")
# A historical memory LEADS its description with the marker. The same word later in a
# live description is context, not a death marker.
HISTORICAL = re.compile(r"^\W*(HISTORICAL|KILLED|SUPERSEDED|RETIRED|record-only|DEAD|DEPRECATED)\b", re.I)
MAX_CARRIERS = 4      # a term found in more carrier files than this is generic, not evidence
MIN_TERM = 5
GENERIC = {"memory/", "MEMORY.md", "todos.md", "CLAUDE.md", "decisions/log.md", "skills/run-log.md",
           "context/me.md", "context/work.md", "context/goals.md", "context/current-priorities.md"}
READER_PREFIXES = ("feedback_", "reference_")   # user_ and project_ files are never one skill's
SKILL_LONG = 250      # past this many lines, a moved rule goes in a reference file beside SKILL.md
LOGS = {"decisions/log.md", "skills/run-log.md", "memory/CHANGELOG.md"}   # history, never "pointers"
TEXT_SUFFIXES = {".md", ".py", ".sh", ".json", ".txt", ".yml", ".yaml", ".toml"}


def read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def rel(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:                      # outside the repo (tests)
        return str(path)


def load_index() -> str | None:
    """The index text, or None after printing a plain message when it is missing."""
    idx = MEM / "MEMORY.md"
    if not idx.is_file():
        print(f"{rel(idx)} not found. Nothing to check. "
              "Create the memory index first (see the repo README).", file=sys.stderr)
        return None
    return idx.read_text(encoding="utf-8", errors="replace")


def git(*args: str) -> subprocess.CompletedProcess | None:
    """Run git in the repo root. None when git is not installed."""
    try:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    except OSError:
        return None


def carriers() -> dict[Path, str]:
    """Files a session reads anyway: the always-loaded layer, rules, skills, tools."""
    paths = [ROOT / "CLAUDE.md", ROOT / ".claude" / "CLAUDE.md"]
    for pat in ("context/*.md", ".claude/rules/*.md",
                ".claude/skills/**/*.md", ".claude/skills/**/*.py", ".claude/skills/**/*.sh",
                "tools/*.py", "tools/*.sh"):
        paths += sorted(ROOT.glob(pat))
    return {p: read(p) for p in paths if p.is_file()}


def frontmatter_description(text: str) -> str:
    m = re.match(r"---\n(.*?)\n---", text, re.S)
    if not m:
        return ""
    d = re.search(r"^description:\s*(.*)$", m.group(1), re.M)
    return d.group(1).strip().strip('"') if d else ""


def terms(*chunks: str) -> list[str]:
    """Distinctive tokens: backticked spans and quoted phrases of three or more words."""
    found = []
    for c in chunks:
        found += re.findall(r"`([^`]{3,60})`", c)
        found += [q for q in re.findall(r"\"([^\"]{8,80})\"", c) if len(q.split()) >= 3]
    seen, out = set(), []
    for t in found:
        t = t.strip()
        if len(t) >= MIN_TERM and t not in seen and t not in GENERIC and not t.endswith(".md"):
            seen.add(t)
            out.append(t)
    return out


def last_commit_days(path: Path) -> int | None:
    try:
        r = git("log", "-1", "--format=%cs", "--", str(path.relative_to(ROOT)))
    except ValueError:                      # outside the repo (tests)
        return None
    s = r.stdout.strip() if r else ""
    try:
        return (dt.date.today() - dt.date.fromisoformat(s)).days if s else None
    except ValueError:
        return None


def entries(index_text: str):
    for n, line in enumerate(index_text.split("\n"), 1):
        m = ENTRY.match(line)
        if m:
            yield n, line, m.group("title"), m.group("file"), (m.group("hook") or "")


def cmd_report(_a) -> int:
    idx = load_index()
    if idx is None:
        return 1
    size = len(idx.encode("utf-8"))
    state = "OVER the hard limit: the bottom of the index is NOT loading" if size > HARD_LIMIT else \
            "over the compaction threshold: compact now" if size > THRESHOLD else \
            "under the compaction threshold"
    print(f"memory/MEMORY.md = {size:,} B, {state} (threshold {THRESHOLD:,} / hard limit {HARD_LIMIT:,})\n")

    long_hooks = [(n, f, len(h)) for n, _, _, f, h in entries(idx) if len(h) > HOOK_MAX]
    print(f"LOSSLESS FIRST: hooks over {HOOK_MAX} characters: {len(long_hooks)}")
    for n, f, ln in long_hooks:
        print(f"  L{n}  {f}  ({ln} characters)")

    car = carriers()
    rows = []
    no_file = []
    for n, line, title, fname, hook in entries(idx):
        if fname in STRUCTURAL:
            continue
        f = MEM / fname
        if not f.exists():
            no_file.append((n, fname))
        body = read(f) if f.exists() else ""
        desc = frontmatter_description(body)
        stem = fname[:-3]
        cited = sorted({rel(p) for p, t in car.items() if re.search(rf"\b{re.escape(stem)}\b", t)})
        ts = terms(hook, desc)
        where = {t: sorted({rel(p) for p, txt in car.items() if t in txt}) for t in ts}
        hit = {t: w[:2] for t, w in where.items() if len(w) <= MAX_CARRIERS}   # generic terms drop out
        ts = list(hit)
        carried = [t for t, w in hit.items() if w]
        hist = bool(HISTORICAL.match(desc))
        share = (len(carried) / len(ts)) if ts else 0.0
        if cited:
            grade = "CITED"
        elif hist or (len(carried) >= 2 and share >= 0.5):
            grade = "CANDIDATE"
        else:
            grade = "KEEP"
        rows.append((grade, len(line.encode("utf-8")) + 1, n, fname, share, len(ts), hist,
                     last_commit_days(f) if f.exists() else None, cited, hit))

    if no_file:
        print(f"\nDEAD ENTRIES: {len(no_file)} index line(s) point at a file that does not exist:")
        for n, fname in no_file:
            print(f"  L{n}  {fname}")

    order = {"CANDIDATE": 0, "CITED": 1, "KEEP": 2}
    rows.sort(key=lambda r: (order[r[0]], -r[4], -r[1]))
    saved = sum(r[1] for r in rows if r[0] == "CANDIDATE")
    print(f"\nENTRIES: {len(rows)} graded: CANDIDATE {sum(r[0]=='CANDIDATE' for r in rows)} "
          f"(frees about {saved:,} B if all go), CITED {sum(r[0]=='CITED' for r in rows)}, "
          f"KEEP {sum(r[0]=='KEEP' for r in rows)}")
    print("The grade ranks. The session decides. Read a candidate's file before deleting it.\n")
    for grade, b, n, fname, share, nt, hist, age, cited, hit in rows:
        if grade == "KEEP":
            continue
        why = []
        if hist:
            why.append("its description leads with a historical marker")
        if nt:
            why.append(f"{sum(1 for w in hit.values() if w)}/{nt} terms carried")
        if cited:
            why.append("cited by " + ", ".join(cited[:3]) + (" ..." if len(cited) > 3 else ""))
        age_s = f"{age}d" if age is not None else "?"
        print(f"  {grade:9} L{n:<3} {fname:<52} {b:>4} B  last commit {age_s:>4}  {'; '.join(why)}")
        for t, w in hit.items():
            if w and grade == "CANDIDATE":
                print(f"              `{t[:50]}` is in {', '.join(w)}")
    print(f"\nKEEP: {sum(r[0]=='KEEP' for r in rows)} entries (their facts live only behind the index). "
          f"Delete with: python3 tools/memory-compact.py delete <name>")
    return 0


def skill_files() -> dict[str, dict[Path, str]]:
    out = {}
    skills_dir = ROOT / ".claude" / "skills"
    if not skills_dir.is_dir():
        return out
    for d in sorted(skills_dir.iterdir()):
        if d.is_dir():
            out[d.name] = {p: read(p) for p in d.rglob("*")
                           if p.is_file() and p.suffix in {".md", ".py", ".sh"}}
    return out


def names_skill(text: str, skill: str) -> bool:
    """A one-word skill name (calibrate) is an ordinary word: require the slash."""
    if re.search(rf"(?<![\w/])/{re.escape(skill)}(?![\w-])", text):
        return True
    return "-" in skill and re.search(rf"(?<![\w-]){re.escape(skill)}(?![\w-])", text) is not None


def cmd_readers(_a) -> int:
    idx = load_index()
    if idx is None:
        return 1
    skills = skill_files()
    if not skills:
        print(".claude/skills/ holds no skills, so no memory can be read by one. Nothing to rank.")
        return 0
    always = [ROOT / "CLAUDE.md", ROOT / ".claude" / "CLAUDE.md",
              *sorted(ROOT.glob("context/*.md")), *sorted(ROOT.glob(".claude/rules/*.md"))]
    always_text = "\n".join(read(p) for p in always if p.is_file())
    rows = []
    for n, line, title, fname, hook in entries(idx):
        if fname in STRUCTURAL or not fname.startswith(READER_PREFIXES):
            continue
        f = MEM / fname
        body = read(f) if f.exists() else ""
        stem = fname[:-3]
        if re.search(rf"\b{re.escape(stem)}\b", always_text):
            rows.append((n, fname, title, 0, set(), set()))      # GLOBAL by the guard
            continue
        named = {s for s in skills if names_skill(hook + "\n" + body, s)}
        citing = {s for s, files in skills.items()
                  if any(re.search(rf"\b{re.escape(stem)}\b", t) for t in files.values())}
        rows.append((n, fname, title, len(line.encode("utf-8")) + 1, named, citing))

    move = [r for r in rows if len(r[4] | r[5]) == 1]
    shared = sum(1 for r in rows if len(r[4] | r[5]) > 1)
    print(f"READERS: {len(rows)} feedback and reference memories: MOVE {len(move)} "
          f"(index lines total {sum(r[3] for r in move):,} B), SHARED {shared}, "
          f"GLOBAL {len(rows) - len(move) - shared}")
    print("MOVE = exactly one skill reads it. Read the memory before moving it: a rule that "
          "only MENTIONS a skill is not that skill's rule.\n")
    # Strongest evidence first: the memory names the skill AND the skill cites it back.
    for n, fname, title, b, named, citing in sorted(
            move, key=lambda r: (not (r[4] and r[5]), sorted(r[4] | r[5]), r[1])):
        skill = next(iter(named | citing))
        how = "names it and is cited by it" if named and citing else \
              "names it" if named else "is cited by it"
        sk = ROOT / ".claude" / "skills" / skill / "SKILL.md"
        lines = len(read(sk).split("\n")) if sk.exists() else 0
        dest = "a reference file (SKILL.md is long)" if lines > SKILL_LONG else "SKILL.md"
        print(f"  MOVE  L{n:<3} {fname:<50} {b:>4} B  to /{skill}  ({how}; into {dest})")
        print(f"              {title}")
    print("\nTo move one: write the rule into the skill, repoint anything that cites the "
          "memory, then python3 tools/memory-compact.py delete <name>")
    return 0


def trash_dir() -> Path | None:
    """The user's trash folder, when this system has one we can move a file into."""
    xdg = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")) / "Trash" / "files"
    for d in (Path.home() / ".Trash", xdg):
        if d.is_dir():
            return d
    return None


def is_tracked(path: Path) -> bool:
    try:
        r = git("ls-files", "--error-unmatch", str(path.relative_to(ROOT)))
    except ValueError:                      # outside the repo (tests): never tracked
        return False
    return r is not None and r.returncode == 0


def remove(path: Path, dry: bool) -> tuple[str, str]:
    """Remove one memory file. Returns (message, how) where how is git, trash or kept."""
    shown = rel(path)
    if is_tracked(path):
        if dry:
            return f"would git rm {shown}", "git"
        r = git("rm", "-q", "-f", str(path.relative_to(ROOT)))
        if r is None or r.returncode != 0:
            return f"!! git rm failed for {shown}: {(r.stderr.strip() if r else 'git not found')}. File kept.", "kept"
        return f"git rm {shown}", "git"
    trash = trash_dir()
    if trash is None:
        return (f"!! {shown} is not tracked by git and no trash folder was found, so git has no copy "
                "and this tool will not delete it. Commit it first, or remove it yourself. File kept."), "kept"
    if dry:
        return f"would move {shown} to the trash (git does not track it, so git has no copy)", "trash"
    dest = trash / f"{path.stem}-{dt.date.today().isoformat()}{path.suffix}"
    n = 1
    while dest.exists():
        n += 1
        dest = trash / f"{path.stem}-{dt.date.today().isoformat()}-{n}{path.suffix}"
    shutil.move(str(path), str(dest))
    return f"moved {shown} to the trash (git does not track it, so git has no copy)", "trash"


def pointers(name: str) -> list[str]:
    """Lines elsewhere in the repo that still name this memory. Logs are history and are skipped."""
    pat = re.compile(rf"(?<![\w-]){re.escape(name)}(?![\w-])")
    own = MEM / f"{name}.md"
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in {".git", "node_modules", "__pycache__"}]
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if p.suffix not in TEXT_SUFFIXES or p == own or rel(p) in LOGS:
                continue
            for i, line in enumerate(read(p).split("\n"), 1):
                if pat.search(line):
                    out.append(f"{rel(p)}:{i}:{line.strip()}")
    return out


def cmd_delete(a) -> int:
    if load_index() is None:
        return 1
    idx_path = MEM / "MEMORY.md"
    lines = idx_path.read_text(encoding="utf-8").split("\n")
    bad = [n for n in a.names if f"{n.removesuffix('.md')}.md" in STRUCTURAL]
    if bad:
        print(f"refused: {bad}. The index, the changelog and the conventions file are never compacted away.",
              file=sys.stderr)
        return 2
    rc = 0
    for raw in a.names:
        name = raw.removesuffix(".md")
        f = MEM / f"{name}.md"
        hits = [i for i, l in enumerate(lines) if f"]({name}.md)" in l]
        if not hits and not f.exists():
            print(f"!! {name}: not in the index and not on disk. Skipped.", file=sys.stderr)
            rc = 1
            continue
        how = "git"
        if f.exists():
            msg, how = remove(f, a.dry_run)
            print(msg)
            if how == "kept":               # the file stays, so its index line stays too
                rc = 1
                continue
        for i in reversed(hits):
            print(("would drop" if a.dry_run else "dropped") + f" index L{i + 1}: {lines[i][:90]}")
            if not a.dry_run:
                del lines[i]
        # The index line itself is the one being dropped, so it is not a leftover pointer.
        refs = [r for r in pointers(name)
                if not (r.startswith(f"{rel(idx_path)}:") and f"]({name}.md)" in r)]
        if refs:
            print(f"  {len(refs)} pointer(s) to {name} still exist. Retarget or delete them:")
            for r in refs[:8]:
                print(f"    {r[:140]}")
        if not a.dry_run:
            where = "git keeps the old version" if how == "git" else "not tracked by git, moved to the trash"
            print(f"  add this line to memory/CHANGELOG.md: "
                  f"[{dt.date.today().isoformat()}] DELETED: {name}.md - compaction ({where})")
    if not a.dry_run:
        idx_path.write_text("\n".join(lines), encoding="utf-8")
        print(f"memory/MEMORY.md is now {len(idx_path.read_bytes()):,} B")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd")
    d = sub.add_parser("delete", help="drop an index line and remove its memory file")
    d.add_argument("names", nargs="+")
    d.add_argument("--dry-run", action="store_true")
    sub.add_parser("readers", help="read-only: which skill reads each memory")
    global MEM
    ap.add_argument("--memory-dir", help=argparse.SUPPRESS)   # testing only
    a = ap.parse_args()
    if a.memory_dir:
        MEM = Path(a.memory_dir).resolve()
    if a.cmd == "readers":
        return cmd_readers(a)
    return cmd_delete(a) if a.cmd == "delete" else cmd_report(a)


if __name__ == "__main__":
    sys.exit(main())
