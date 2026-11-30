#!/usr/bin/env bash
# append-run-log.sh: append one or more lines to skills/run-log.md.
#
# Why this is a script and not a heredoc typed into the shell:
#   Every skill run ends with a run-log line. The obvious way to write one is
#   `cat >> skills/run-log.md <<'EOF'`, but a heredoc is free-form shell, so it can
#   never be put on the allow list in .claude/settings.json. It would ask for
#   approval on every run. A named script can be allowed once:
#       "Bash(bash tools/append-run-log.sh:*)"
#
# Each argument becomes its own line, appended exactly as given.
#
# Put each line in SINGLE quotes. Inside double quotes the shell rewrites the text
# before this script sees it: a price like $85 loses its first digits, and anything
# in backticks gets run. Inside single quotes, dollar signs, pipes and backticks are
# plain text. If the note itself needs an apostrophe, reword it.
#
# Usage (from anywhere; the script finds the repo root from its own location):
#   bash tools/append-run-log.sh '[2026-11-09] /close-session — pass | 1 decision logged, sweep clear'
#   bash tools/append-run-log.sh 'line one' 'line two'
#
# The line format is written at the top of skills/run-log.md.
#
# Environment:
#   RUN_LOG=<path>   write to this file and not skills/run-log.md (for testing)

set -uo pipefail
cd "$(dirname "$0")/.." || { echo "ERROR: cannot find the repo root from $0" >&2; exit 1; }

LOG="${RUN_LOG:-skills/run-log.md}"

if [ "$#" -eq 0 ]; then
  echo "usage: bash tools/append-run-log.sh \"<line>\" [\"<line>\" ...]" >&2
  exit 2
fi

if [ ! -f "$LOG" ]; then
  echo "ERROR: $LOG not found. Nothing was written. Create the run log first (see the repo README)." >&2
  exit 1
fi

# The log is append-only. This script only ever adds to the end.
# If the file does not end with a newline, add one first so lines never join.
if [ -s "$LOG" ] && [ -n "$(tail -c 1 "$LOG")" ]; then
  printf '\n' >> "$LOG"
fi

added=0
for line in "$@"; do
  [ -z "$line" ] && continue
  printf '%s\n' "$line" >> "$LOG" || { echo "ERROR: could not write to $LOG" >&2; exit 1; }
  added=$((added+1))
done

echo "appended $added line(s) to $LOG"
echo "--- last 2 lines now ---"
tail -2 "$LOG" | cut -c1-140
