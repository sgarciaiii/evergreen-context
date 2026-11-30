#!/bin/bash
# claude-cleaner-scan.sh: every read-only scan for the weekly /claude-cleaner pass.
#
# Why this is one script and not commands written into SKILL.md:
#   A permission rule matches the command text literally. A pipeline typed fresh
#   on each run is worded a little differently every time, so it can never be
#   allowed once and for all, and it asks for approval on every run. One named
#   script needs one rule:
#       Bash(bash tools/claude-cleaner-scan.sh:*)
#   Do not move these commands back into SKILL.md.
#
# Read-only. It searches, lists and counts. It writes nothing and changes nothing.
#
# Usage, from anywhere:
#   bash tools/claude-cleaner-scan.sh [skills|context|memory|folders|all]
#
# Needs bash and python3. Git is optional: without it, dates come from the file
# system and the git-only check says it was skipped.

set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
SECTION="${1:-all}"

# ============================================================ lists you maintain
# These four lists are the only copy. Edit them here and nowhere else.

# Names of things you have retired: a product you dropped, a tool you replaced,
# a platform you left. One entry per name. Each entry is a search pattern, matched
# without regard to upper or lower case.
#   - Anchor a short code with \b so it cannot match inside a longer word.
#   - List a name only when it is dead in every sense. A name that is retired in
#     one role and still live in another does not belong here.
#   - This is the retired side only. context/work.md says what is current.
# Ships empty. Examples for a pottery studio:
RETIRED_TERMS=(
  # "custom commission"
  # "marketplace listing"
  # '\bWKND\b'
)

# Skill folders under .claude/skills/ that you installed from someone else and do
# not edit. They are left out of the size check. Folder names only.
VENDORED_SKILLS=(
  # "some-installed-skill"
)

# Data files a skill reads: a list of class dates, a keyword list, a list of
# suppliers. They never raise an error when they go stale, so STEP1z compares
# each one against the date of your last change of direction.
DATA_FILES=(
  # "docs/class-dates.md"
)

# Files allowed to sit in the repo root. Dotfiles and *.json are always allowed.
ROOT_ALLOWED=(CLAUDE.md AGENTS.md README.md LICENSE todos.md)

# ============================================================ limits you can tune
CONTEXT_STALE_DAYS=28          # a "Last updated" line older than this is flagged
PROJECT_MEMORY_STALE_DAYS=56   # a memory/project_*.md file unchanged this long is flagged
REPORT_STALE_DAYS=28           # an old cleanup report past this age is listed for deletion
SKILL_MD_MAX_LINES=500         # a SKILL.md longer than this should move detail to a reference file
MEMORY_INDEX_WARN=17100        # bytes: compact memory/MEMORY.md at this size
MEMORY_INDEX_LIMIT=24400       # bytes: past this the index stops loading in full
ALWAYS_LOADED_FILE_WARN=8000   # bytes: one always-loaded file this large is worth trimming
ALWAYS_LOADED_TOTAL_WARN=40000 # bytes: all always-loaded files together
REPORT_DIR="docs/cleanup-reports"

# Words that mark a decision as a change of direction (STEP1z).
PIVOT_WORDS='kill|killed|pivot|stopped|closed|dropped|retired|replaced|moved|launched'
# Words that mark a memory entry as a record of something dead (STEP3e).
TOMBSTONE_WORDS='historical|killed|dead|retired|rescoped|superseded|no longer|deleted'

# ====================================================================== helpers
hr()   { printf '\n=== %s ===\n' "$1"; }
skip() { printf 'SKIP: %s\n' "$1"; }

IN_GIT=0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 && IN_GIT=1

TMP=$(mktemp -d 2>/dev/null) || { echo "ERROR: could not create a temporary folder"; exit 1; }
trap 'rm -rf "$TMP"' EXIT

TERMS_RE=""
if [ "${#RETIRED_TERMS[@]}" -gt 0 ]; then
  TERMS_RE=$(IFS='|'; printf '%s' "${RETIRED_TERMS[*]}")
fi

in_list() {   # in_list <needle> <item>...
  local needle="$1" item
  shift
  for item in "$@"; do [ "$item" = "$needle" ] && return 0; done
  return 1
}

days_ago() {  # days_ago <n>  prints the date n days back as YYYY-MM-DD
  python3 -c 'import datetime, sys; print(datetime.date.today() - datetime.timedelta(days=int(sys.argv[1])))' "$1"
}

last_changed() {  # last_changed <file>  prints YYYY-MM-DD
  # A committed, unmodified file gets its last commit date. A fresh clone stamps
  # every file with the clone time, so the file system date alone would be wrong.
  local f="$1" d=""
  if [ "$IN_GIT" -eq 1 ] && [ -z "$(git status --porcelain -- "$f" 2>/dev/null)" ]; then
    d=$(git log -1 --format=%cd --date=short -- "$f" 2>/dev/null)
  fi
  if [ -z "$d" ]; then
    d=$(python3 -c 'import datetime, os, sys; print(datetime.date.fromtimestamp(os.path.getmtime(sys.argv[1])))' "$f" 2>/dev/null)
  fi
  printf '%s' "${d:-unknown}"
}

ref_files0() {  # ref_files0 <md|all>  prints, NUL-separated, the files that may name a tool
  # md:  instruction files only. Skills, rules, the root docs and docs/.
  # all: the same plus hooks, settings and the scripts themselves.
  # Old cleanup reports are dated records and are left out of both.
  local f
  if [ "$1" = "md" ]; then
    find .claude docs -type f -name '*.md' \
      -not -path '*/node_modules/*' -not -path "$REPORT_DIR/*" -print0 2>/dev/null
  else
    find .claude tools docs -type f \
      \( -name '*.md' -o -name '*.py' -o -name '*.sh' -o -name '*.json' \) \
      -not -path '*/__pycache__/*' -not -path '*/node_modules/*' \
      -not -path "$REPORT_DIR/*" -print0 2>/dev/null
  fi
  for f in CLAUDE.md README.md; do [ -f "$f" ] && printf '%s\0' "$f"; done
}

grep_refs() {  # grep_refs <md|all> <grep options...>
  local scope="$1"
  shift
  ref_files0 "$scope" | xargs -0 grep "$@" 2>/dev/null
}

# ---------------------------------------------------------------- Step 1: skills
scan_skills() {
  hr "STEP1a RETIRED TERMS IN SKILLS (.claude/skills/)"
  if [ ! -d .claude/skills ]; then
    skip ".claude/skills/ not found"
  elif [ -z "$TERMS_RE" ]; then
    skip "RETIRED_TERMS is empty. Add the names you have retired at the top of this script."
  else
    # The cleaner's own SKILL.md is left out: it names retired things as examples.
    grep -rEin -- "$TERMS_RE" .claude/skills/ 2>/dev/null \
      | grep -v '^\.claude/skills/claude-cleaner/SKILL\.md:' | cut -c1-200 | grep . || echo "(no matches)"
    echo "NOTE: a live instruction to use a retired thing is a finding. So is a struck-through mention."
    echo "NOTE: a guardrail that names it in order to forbid it is not. Neither is a dated record."
  fi

  hr "STEP1b TOOL PATHS NAMED IN SKILLS, RULES AND DOCS (do they exist?)"
  # A script path is tools/<file> or .claude/skills/<folder>/<file>, ending in .py or .sh.
  # A placeholder such as tools/<name>.sh does not match, so use one for made-up examples.
  # Only instruction files (.md) are read here. A script's own test data may name
  # made-up paths on purpose, and flagging those every week would be noise.
  local tool_re='(^|[^A-Za-z0-9._/~-])(tools|\.claude/skills)/[A-Za-z0-9._/-]+\.(py|sh)\b'
  grep_refs md -noE "$tool_re" | sed -E 's/^([^:]+:[0-9]+:)[^t.]/\1/' > "$TMP/mentions"
  if [ ! -s "$TMP/mentions" ]; then
    echo "(no script paths named anywhere: nothing to check)"
  else
    local missing=0 p first count
    while IFS= read -r p; do
      [ -n "$p" ] || continue
      [ -e "$p" ] && continue
      first=$(awk -F: -v p="$p" '$3 == p { print $1 ":" $2; exit }' "$TMP/mentions")
      count=$(awk -F: -v p="$p" '$3 == p { n++ } END { print n + 0 }' "$TMP/mentions")
      echo "  MISSING  $p  (first named at $first, $count mention(s))"
      missing=$((missing + 1))
    done < <(cut -d: -f3 "$TMP/mentions" | sort -u)
    local total
    total=$(cut -d: -f3 "$TMP/mentions" | sort -u | wc -l | tr -d ' ')
    if [ "$missing" -eq 0 ]; then
      echo "OK: all $total script paths named in skills, rules and docs exist"
    else
      echo "NOTE: $missing of $total named script paths do not exist. Restore the script or delete the mention."
    fi
  fi

  hr "STEP1c SCRIPTS IN tools/ THAT NOTHING NAMES"
  # The mirror image of STEP1b: that one checks doc to disk, this one checks disk to doc.
  # A search for a dead name cannot find a thing that arrived and was never written
  # down, because there is no name to search for. Listing what is on disk and
  # subtracting what the docs name can.
  if [ ! -d tools ]; then
    skip "tools/ not found"
  else
    local unref=0 t base
    while IFS= read -r t; do
      [ -n "$t" ] || continue
      base=$(basename "$t")
      if ! grep_refs all -lF -- "$base" | grep -vxF -- "$t" | grep -q .; then
        echo "  UNREFERENCED  $t  (no skill, rule, doc or other tool names it)"
        unref=$((unref + 1))
      fi
    done < <(find tools -maxdepth 1 -type f \( -name '*.py' -o -name '*.sh' \) 2>/dev/null | sort)
    if [ "$unref" -eq 0 ]; then
      echo "OK: every script in tools/ is named by a skill, rule, doc or another tool"
    else
      echo "NOTE: judge each. It is either dead, or a tool that arrived and was never wired in."
    fi
  fi

  hr "STEP1d SKILL STRUCTURE (contents lists and SKILL.md length)"
  if [ ! -d .claude/skills ]; then
    skip ".claude/skills/ not found"
  else
    if [ -f tools/skill-toc.py ]; then
      python3 tools/skill-toc.py --check .claude/skills \
        || echo "  NOTE: a contents list is missing or out of date. Run the command printed above."
    else
      skip "tools/skill-toc.py not found, contents lists not checked"
    fi
    local d n lines checked=0 long=0
    for d in .claude/skills/*/; do
      d=${d%/}
      [ -d "$d" ] || continue
      n=$(basename "$d")
      if [ -L "$d" ]; then
        echo "  skipped  $n  (a link to an install, not yours to edit)"
        continue
      fi
      in_list "$n" ${VENDORED_SKILLS[@]+"${VENDORED_SKILLS[@]}"} && continue
      if [ ! -f "$d/SKILL.md" ]; then
        echo "  NO-SKILL-MD  $d  (a skill folder with no SKILL.md)"
        continue
      fi
      checked=$((checked + 1))
      lines=$(wc -l < "$d/SKILL.md" | tr -d ' ')
      if [ "$lines" -gt "$SKILL_MD_MAX_LINES" ]; then
        echo "  LONG  $d/SKILL.md  ($lines lines, over $SKILL_MD_MAX_LINES: move detail to a reference file, never delete it)"
        long=$((long + 1))
      fi
    done
    echo "checked $checked of your own skills: $long over $SKILL_MD_MAX_LINES lines"
  fi

  hr "STEP1z DATA FILES vs YOUR LAST CHANGE OF DIRECTION"
  # The signal is age against an event, not age alone. An old file is fine if
  # nothing changed since. A recent one is suspect if something did.
  if [ "${#DATA_FILES[@]}" -eq 0 ]; then
    skip "DATA_FILES is empty. List the data files your skills read at the top of this script."
  elif [ ! -f decisions/log.md ]; then
    skip "decisions/log.md not found"
  else
    local last_pivot f changed
    last_pivot=$(grep -iE "^\[20[0-9]{2}-[0-9]{2}-[0-9]{2}\] DECISION:.*\b($PIVOT_WORDS)\b" decisions/log.md 2>/dev/null \
                   | grep -oE '^\[20[0-9]{2}-[0-9]{2}-[0-9]{2}\]' | tr -d '[]' | sort | tail -1)
    if [ -z "$last_pivot" ]; then
      echo "(no dated change-of-direction decision found in decisions/log.md: nothing to compare)"
    else
      echo "most recent change-of-direction decision: $last_pivot"
      for f in "${DATA_FILES[@]}"; do
        if [ ! -f "$f" ]; then
          echo "  MISSING  $f  (listed in DATA_FILES, not on disk: fix the list)"
          continue
        fi
        changed=$(last_changed "$f")
        if [[ "$changed" < "$last_pivot" ]]; then
          echo "  WARN  $f  (last changed $changed, before the $last_pivot decision: re-check it)"
        else
          echo "  ok    $f  (last changed $changed)"
        fi
      done
      echo "NOTE: advisory. Expect false alarms, re-check each one and clear it."
    fi
  fi
}

# --------------------------------------------------------------- Step 2: context
always_loaded_files() {
  # The files a session loads on every message. If your CLAUDE.md imports other
  # files, add them here.
  local f
  for f in CLAUDE.md .claude/CLAUDE.md .claude/rules/*.md context/*.md memory/MEMORY.md; do
    [ -f "$f" ] && printf '%s\n' "$f"
  done
}

scan_context() {
  hr "STEP2a CONTEXT AGE (\"Last updated\" lines older than $CONTEXT_STALE_DAYS days)"
  echo "today: $(days_ago 0)"
  if [ ! -d context ]; then
    skip "context/ not found"
  else
    local cutoff f marker seen=0
    cutoff=$(days_ago "$CONTEXT_STALE_DAYS")
    for f in context/*.md; do
      [ -f "$f" ] || continue
      seen=$((seen + 1))
      marker=$(grep -i -m1 'last updated' "$f" 2>/dev/null | grep -oE '20[0-9]{2}-[0-9]{2}-[0-9]{2}' | head -1)
      if [ -z "$marker" ]; then
        echo "  no marker  $f  (no dated \"Last updated\" line; last changed $(last_changed "$f"))"
      elif [[ "$marker" < "$cutoff" ]]; then
        echo "  STALE      $f  (Last updated $marker, more than $CONTEXT_STALE_DAYS days ago)"
      else
        echo "  ok         $f  (Last updated $marker)"
      fi
    done
    [ "$seen" -eq 0 ] && echo "(no .md files in context/)"
  fi
  for f in todos.md decisions/log.md; do
    if [ -f "$f" ]; then echo "  info       $f  (last changed $(last_changed "$f"))"
    else skip "$f not found"; fi
  done

  hr "STEP2b RETIRED TERMS IN THE ALWAYS-LOADED FILES"
  if [ -z "$TERMS_RE" ]; then
    skip "RETIRED_TERMS is empty. Add the names you have retired at the top of this script."
  else
    local hit=0 f
    while IFS= read -r f; do
      [ "$f" = "memory/MEMORY.md" ] && continue   # the index is checked in STEP3e
      grep -EinH -- "$TERMS_RE" "$f" 2>/dev/null | cut -c1-200 && hit=1
    done < <(always_loaded_files)
    [ "$hit" -eq 0 ] && echo "(no matches)"
    echo "NOTE: context/work.md says what is current. Never flag the current side of a change."
  fi

  hr "STEP2c RECENT DECISIONS (cross-check against what the context files claim)"
  if [ -f decisions/log.md ]; then
    grep -oE "^\[20[0-9]{2}-[0-9]{2}-[0-9]{2}\] DECISION: .{0,150}" decisions/log.md 2>/dev/null | tail -12 | grep . \
      || echo "(no dated DECISION lines found)"
  else
    skip "decisions/log.md not found"
  fi

  hr "STEP2d ALWAYS-LOADED SIZE (every message pays for these files)"
  local total=0 count=0 bytes f note
  while IFS= read -r f; do
    bytes=$(wc -c < "$f" | tr -d ' ')
    total=$((total + bytes))
    count=$((count + 1))
    note=""
    if [ "$f" = "memory/MEMORY.md" ]; then
      note="  (its own limit is checked in STEP3c)"
    elif [ "$bytes" -gt "$ALWAYS_LOADED_FILE_WARN" ]; then
      note="  LARGE: over $ALWAYS_LOADED_FILE_WARN bytes, move detail to a file that is read on demand"
    fi
    printf '  %6d bytes  %s%s\n' "$bytes" "$f" "$note"
  done < <(always_loaded_files)
  if [ "$count" -eq 0 ]; then
    skip "no always-loaded files found (CLAUDE.md, .claude/CLAUDE.md, .claude/rules/, context/, memory/MEMORY.md)"
  else
    echo "total: $total bytes in $count files, roughly $((total / 4)) tokens on every message"
    if [ "$total" -gt "$ALWAYS_LOADED_TOTAL_WARN" ]; then
      echo "WARN: over the $ALWAYS_LOADED_TOTAL_WARN byte total. Trim the largest files first."
    else
      echo "OK: under the $ALWAYS_LOADED_TOTAL_WARN byte total"
    fi
  fi
}

# ---------------------------------------------------------------- Step 3: memory
scan_memory() {
  if [ ! -d memory ]; then
    hr "STEP3 MEMORY"
    skip "memory/ not found, all memory checks skipped"
    return
  fi

  hr "STEP3a RETIRED TERMS IN MEMORY FILES"
  if [ -z "$TERMS_RE" ]; then
    skip "RETIRED_TERMS is empty. Add the names you have retired at the top of this script."
  else
    grep -rEil -- "$TERMS_RE" memory/ 2>/dev/null || echo "(no matches)"
    echo "NOTE: a file that records a retired thing as retired is working. Only a live claim counts."
  fi

  hr "STEP3b PROJECT MEMORY AGE (unchanged for more than $PROJECT_MEMORY_STALE_DAYS days)"
  local cutoff f changed seen=0
  cutoff=$(days_ago "$PROJECT_MEMORY_STALE_DAYS")
  for f in memory/project_*.md; do
    [ -f "$f" ] || continue
    seen=$((seen + 1))
    changed=$(last_changed "$f")
    if [[ "$changed" < "$cutoff" ]]; then
      echo "  OLD  $f  (last changed $changed)"
    else
      echo "  ok   $f  (last changed $changed)"
    fi
  done
  [ "$seen" -eq 0 ] && echo "(no memory/project_*.md files)"
  echo "NOTE: a project that is parked on purpose is not stale. Report it as \"parked, check it is still meant\"."

  if [ ! -f memory/MEMORY.md ]; then
    hr "STEP3c to STEP3e MEMORY INDEX"
    skip "memory/MEMORY.md not found, index size, link and label checks skipped"
  else
    hr "STEP3c MEMORY INDEX SIZE (stops loading in full past $MEMORY_INDEX_LIMIT bytes)"
    local bytes
    bytes=$(wc -c < memory/MEMORY.md | tr -d ' ')
    echo "memory/MEMORY.md = $bytes bytes"
    if [ "$bytes" -gt "$MEMORY_INDEX_LIMIT" ]; then
      echo "FAIL: over the $MEMORY_INDEX_LIMIT byte limit. Part of the index is not being loaded. Compact now."
    elif [ "$bytes" -gt "$MEMORY_INDEX_WARN" ]; then
      echo "WARN: over the $MEMORY_INDEX_WARN byte compaction line. Candidates: python3 tools/memory-compact.py"
    else
      echo "OK: under the $MEMORY_INDEX_WARN byte compaction line"
    fi

    hr "STEP3d MEMORY LINK CHECK (files no index line points at, and index lines that point at nothing)"
    # The size check proves the index loads. It says nothing about whether the
    # index is complete. A memory file with no index line is never opened.
    grep -ohE '\(([A-Za-z0-9_.-]+\.md)\)' memory/MEMORY.md 2>/dev/null | tr -d '()' | sort -u > "$TMP/linked"
    find memory -maxdepth 1 -type f -name '*.md' -exec basename {} \; 2>/dev/null \
      | grep -vxE 'MEMORY\.md|CONVENTIONS\.md|CHANGELOG\.md' | sort -u > "$TMP/files"
    local orphans dead="" ref
    orphans=$(comm -23 "$TMP/files" "$TMP/linked")
    # A dead link means the target is absent from disk, so test the disk. The
    # filtered list above leaves out structural files that the index may link to.
    while IFS= read -r ref; do
      [ -n "$ref" ] && [ ! -f "memory/$ref" ] && dead="$dead $ref"
    done < "$TMP/linked"
    echo "indexed: $(comm -12 "$TMP/files" "$TMP/linked" | wc -l | tr -d ' ') of $(wc -l < "$TMP/files" | tr -d ' ') memory files"
    if [ -n "$orphans" ]; then
      echo "WARN ORPHANS: on disk but in no index line, so no session ever opens them. Add a line for each:"
      printf '  %s\n' $orphans
    else
      echo "OK: 0 orphans, every memory file has an index line"
    fi
    if [ -n "$dead" ]; then
      echo "WARN DEAD LINKS: the index points at a file that does not exist:"
      printf '  %s\n' $dead
    else
      echo "OK: 0 dead links"
    fi

    hr "STEP3e LIVE INDEX LINES LABELLED WITH A RETIRED NAME"
    # STEP3a treats a retired name inside a memory file as history, which is right
    # for a record and is exactly how a live rule with a dead label hides. This
    # check reads both places a label lives: the file's own name and description
    # lines, and its index line. The index line is loaded on every message, so a
    # wrong one there outranks a correct file.
    if [ -z "$TERMS_RE" ]; then
      skip "RETIRED_TERMS is empty. Add the names you have retired at the top of this script."
    else
      local flagged="" line fm surface
      while IFS= read -r line; do
        ref=$(printf '%s\n' "$line" | grep -oE '\(([A-Za-z0-9_.-]+\.md)\)' | head -1 | tr -d '()')
        [ -n "$ref" ] && [ -f "memory/$ref" ] || continue
        fm=$(awk '/^---/ { n++; next } n == 1' "memory/$ref" 2>/dev/null | grep -iE '^(name|description):')
        for surface in "$fm" "$line"; do
          printf '%s\n' "$surface" | grep -qiE -- "$TERMS_RE" || continue
          printf '%s\n' "$surface" | grep -qiE -- "$TOMBSTONE_WORDS" && continue   # a working record, leave it
          case " $flagged " in *" $ref "*) ;; *) flagged="$flagged $ref" ;; esac
        done
      done < <(grep -E '^[[:space:]]*-[[:space:]]*\[' memory/MEMORY.md 2>/dev/null)
      if [ -n "$flagged" ]; then
        echo "WARN: loaded on every message, labelled with a retired name, and not marked as a record."
        echo "      Reword the label. Do not delete the file: the rule inside is usually still live."
        printf '  %s\n' $flagged
      else
        echo "OK: 0 live index lines labelled with a retired name"
      fi
    fi
  fi

  hr "STEP3f MEMORIES ONLY ONE SKILL READS (candidates to move into that skill)"
  if [ -f tools/memory-compact.py ]; then
    python3 tools/memory-compact.py readers \
      || echo "  NOTE: tools/memory-compact.py readers did not finish. Read its output above."
  else
    skip "tools/memory-compact.py not found"
  fi
}

# --------------------------------------------------------------- Step 4: folders
scan_folders() {
  hr "STEP4a FILES IN THE REPO ROOT THAT DO NOT BELONG THERE"
  local found=0 f
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    case "$f" in *.json) continue ;; esac
    in_list "$f" ${ROOT_ALLOWED[@]+"${ROOT_ALLOWED[@]}"} && continue
    echo "  $f"
    found=1
  done < <(find . -maxdepth 1 -type f -not -name '.*' 2>/dev/null | sed 's|^\./||' | sort)
  [ "$found" -eq 0 ] && echo "(none)"

  hr "STEP4b OLD CLEANUP REPORTS (older than $REPORT_STALE_DAYS days; the newest is never listed)"
  if [ ! -d "$REPORT_DIR" ]; then
    echo "(no $REPORT_DIR/ yet: nothing to flag)"
  else
    local cutoff newest stamp old=0
    cutoff=$(days_ago "$REPORT_STALE_DAYS")
    newest=$(find "$REPORT_DIR" -maxdepth 1 -type f -name 'cleanup-report-*.md' 2>/dev/null | sort | tail -1)
    while IFS= read -r f; do
      [ -n "$f" ] && [ "$f" != "$newest" ] || continue
      stamp=$(basename "$f" | grep -oE '20[0-9]{2}-[0-9]{2}-[0-9]{2}' | head -1)
      [ -n "$stamp" ] || continue
      if [[ "$stamp" < "$cutoff" ]]; then
        echo "  $f"
        old=1
      fi
    done < <(find "$REPORT_DIR" -maxdepth 1 -type f -name 'cleanup-report-*.md' 2>/dev/null | sort)
    [ "$old" -eq 0 ] && echo "(none)"
  fi

  hr "STEP4c DUPLICATE FILE NAMES (images, media and data files only)"
  # Names like SKILL.md and README.md repeat by design, so only real assets are listed.
  local list_cmd="find"
  if [ "$IN_GIT" -eq 1 ]; then
    # Tracked files plus untracked files that are not ignored. Ignored build
    # output never ships, so it is left out.
    git ls-files -co --exclude-standard -z -- . ':(exclude)*/node_modules/*' 2>/dev/null > "$TMP/allfiles"
    list_cmd="git"
  else
    find . -type f -not -path './.git/*' -not -path '*/node_modules/*' -print0 2>/dev/null > "$TMP/allfiles"
  fi
  xargs -0 -n1 basename < "$TMP/allfiles" 2>/dev/null | sort | uniq -d \
    | grep -Ei '\.(png|jpg|jpeg|gif|svg|webp|mp4|mov|csv|pdf)$' || echo "(no duplicate asset names)"
  [ "$list_cmd" = "find" ] && echo "NOTE: not a git repo, so ignored files could not be left out."
  echo "NOTE: a copy that a file in its own folder loads is not dead weight. Check references before flagging."
  echo "NOTE: suggested action is git rm for a tracked file and the system trash for an untracked one. Never plain rm."

  hr "STEP4d TRACKED .pyc FILES"
  if [ "$IN_GIT" -eq 1 ]; then
    git ls-files 2>/dev/null | grep '\.pyc$' || echo "(none)"
  else
    skip "not a git repo, tracked files cannot be listed"
  fi
}

case "$SECTION" in
  skills)  scan_skills ;;
  context) scan_context ;;
  memory)  scan_memory ;;
  folders) scan_folders ;;
  all)     scan_skills; scan_context; scan_memory; scan_folders ;;
  *) echo "usage: bash tools/claude-cleaner-scan.sh [skills|context|memory|folders|all]"; exit 2 ;;
esac

printf '\n=== SCAN COMPLETE (read-only: nothing was changed) ===\n'
