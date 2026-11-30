#!/usr/bin/env python3
"""check-portable-paths.py: fail on hardcoded home folder paths in files that run.

A path such as /Users/<name>/... or /home/<name>/... works on one computer and
for one user. Synced to a second computer, or cloned by someone else, it fails
without a clear error. Code that must travel uses $HOME, ~, Path.home() or a
path relative to the script.

What is scanned, when present:
  tools/                  scripts
  .claude/hooks/          hook scripts
  .claude/skills/         skills carry command blocks that get run
  .claude/settings.json   a permission rule with a home path in it never
                          matches on another computer

Context, memory, the decision log and docs are not scanned. They may name an
absolute path in prose.

To exempt one line, put the marker  portable-path-ok  on it. Keep that rare:
it is for prose that quotes a path as an example. Never use it to silence a
real path in something that runs. Fix that path.

Exit 0 = clean. Exit 1 = at least one hardcoded path (printed as file:line).

Usage, from anywhere:
  python3 tools/check-portable-paths.py              scan the default places
  python3 tools/check-portable-paths.py PATH [...]   scan these files or folders
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# /Users/<name> or /home/<name>, where <name> is a real folder name. A character
# before the slash that belongs to a longer path or a web address ($HOME/home/x,
# example.com/home/page) means this is not a home folder, so it is not a match.
BAD = re.compile(r"(?<![A-Za-z0-9._~$}-])/(?:Users|home)/([A-Za-z0-9._-]+)")

# Names that are not a person's home folder: the macOS shared folder and the
# usual stand-ins in written examples.
NOT_A_USER = {"Shared", "username", "yourname", "you", "name"}

ALLOW = "portable-path-ok"

SCAN = ["tools", ".claude/hooks", ".claude/skills", ".claude/settings.json"]

SUFFIXES = {".py", ".sh", ".bash", ".zsh", ".md", ".js", ".mjs", ".ts", ".json",
            ".yml", ".yaml", ".toml"}

SKIP_PARTS = {"__pycache__", "node_modules", ".git"}


def files_under(target: Path):
    if target.is_file():
        yield target
    elif target.is_dir():
        for f in sorted(target.rglob("*")):
            if f.is_file() and f.suffix in SUFFIXES \
                    and not any(part in SKIP_PARTS for part in f.parts):
                yield f


def shown(path: Path) -> str:
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def main() -> int:
    named = sys.argv[1:]
    targets = named or SCAN
    hits, scanned, absent = [], 0, []

    for t in targets:
        p = Path(t)
        if not p.is_absolute():
            p = REPO / p
        if not p.exists():
            absent.append(t)
            continue
        for f in files_under(p):
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except OSError as err:
                print(f"SKIP: could not read {shown(f)} ({err.strerror})")
                continue
            scanned += 1
            for num, line in enumerate(text.splitlines(), 1):
                if ALLOW in line:
                    continue
                if any(m.group(1) not in NOT_A_USER for m in BAD.finditer(line)):
                    hits.append((shown(f), num, line.strip()[:120]))

    for t in absent:
        print(f"SKIP: {t} not found")

    if named and scanned == 0:
        print("FAIL: none of the paths you named could be scanned.")
        return 1

    if hits:
        print(f"FAIL: {len(hits)} hardcoded home folder path(s) in {scanned} file(s) scanned:\n")
        for rel, num, snippet in hits:
            print(f"  {rel}:{num}\n    {snippet}")
        print("\nFix: replace /Users/<name>/ or /home/<name>/ with $HOME, ~, Path.home() "
              "or a path relative to the script.")
        return 1

    print(f"OK: no hardcoded home folder paths in {scanned} file(s) scanned.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
