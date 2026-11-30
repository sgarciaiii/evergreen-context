#!/usr/bin/env bash
# reality-sweep.sh: check what the docs claim against what is actually on disk.
#
# The close-session skill runs this before it reconciles todos.md and again before
# it prints "session closed". It is a script and not a paragraph in SKILL.md because
# a written reminder gets skipped on a busy day and a script does not.
#
# What it checks:
#   1. The files this layout expects are present.
#   2. Every file path named in todos.md, the CLAUDE.md files, context/*.md and
#      memory/MEMORY.md exists.
#   3. todos.md shape: no finished items left behind, no empty sections, every open
#      todo has a next step line.
#   4. memory/MEMORY.md lists exactly the memory files that exist.
#   5. "Last updated" lines are not behind the edits made to their files.
#   6. Web addresses in open todos (status code only, never flagged).
#   7. Uncommitted changes (reported, never flagged).
#
# It only checks things a machine can check. Whether an open todo was already done
# in an earlier session is a judgment call: SKILL.md Step 0C covers that.
#
# Usage (from the repo root):
#   bash .claude/skills/close-session/reality-sweep.sh [repo_root]
#   bash .claude/skills/close-session/reality-sweep.sh --self-test
#
# Environment:
#   SWEEP_NO_NET=1   skip check 6 (no network calls)
#
# A sweep always exits 0 and ends with REALITY_SWEEP_FLAGGED=<count>.
# --self-test exits 1 if any check has stopped detecting.
#
# To exempt one line of a doc from check 2 (an example path, say), put the text
# sweep-ok anywhere on that line.

set -o pipefail   # no "set -u": bash 3.2 (the macOS default) trips on empty arrays under it

SELF="$0"
STALE_DAYS=21     # a file a todo says to change, untouched this long, is suspect

# ---------------------------------------------------------------------------
# Self-test: build a scratch repo, prove a clean one reads clean, then break it
# and prove each break is caught. A check that only ever goes quiet proves nothing.
# ---------------------------------------------------------------------------
self_test() {
  local tmp out fails=0 today
  tmp=$(mktemp -d 2>/dev/null) || { echo "self-test: cannot create a temp folder"; exit 1; }
  today=$(date +%F)
  mkdir -p "$tmp/context" "$tmp/memory" "$tmp/decisions" "$tmp/skills" "$tmp/tools"
  printf '# Instructions\n\nRead `context/me.md` first.\n' > "$tmp/CLAUDE.md"
  for f in me work goals current-priorities; do
    printf '# %s\n\n**Last updated:** 2026-01-05\n' "$f" > "$tmp/context/$f.md"
  done
  printf '# Memory index\n\n- [Class pricing](project_class_pricing.md) - Saturday class is $95\n- [Changelog](CHANGELOG.md) - log of memory changes\n' > "$tmp/memory/MEMORY.md"
  printf 'Saturday class is $95.\n' > "$tmp/memory/project_class_pricing.md"
  printf '# Memory changelog\n' > "$tmp/memory/CHANGELOG.md"
  printf '[2026-01-05] DECISION: Class price is $95 | REASONING: costs rose | CONTEXT: glaze order\n' > "$tmp/decisions/log.md"
  printf '# Run log\n' > "$tmp/skills/run-log.md"
  printf 'print("ok")\n' > "$tmp/tools/count-seats.py"
  printf '# Todos\n\n**Last updated:** 2026-01-05\n\n### Classes\n\n- [ ] Update the class page price\n  Next: run `tools/count-seats.py`, then edit the page.\n' > "$tmp/todos.md"

  local have_git=0
  if command -v git >/dev/null 2>&1 && git -C "$tmp" init -q 2>/dev/null; then
    git -C "$tmp" add -A >/dev/null 2>&1
    git -C "$tmp" -c user.name=sweep -c user.email=sweep@example.invalid commit -q -m "fixture" >/dev/null 2>&1 && have_git=1
  fi

  expect() {   # $1 = label, $2 = text that must appear in $out
    if printf '%s\n' "$out" | grep -qF -- "$2"; then
      echo "  ok    $1"
    else
      echo "  FAIL  $1 (expected to see: $2)"; fails=$((fails+1))
    fi
  }

  echo "reality-sweep self-test"
  out=$(SWEEP_NO_NET=1 bash "$SELF" "$tmp" 2>&1)
  if [ "$have_git" = 1 ]; then
    expect "clean repo reads clean" "REALITY_SWEEP_FLAGGED=0"
  else
    echo "  skip  clean-repo check (git not available, so the sweep rightly flags that)"
  fi

  # Break it.
  printf '\n- [ ] Fix the kiln log\n  Next: rewrite `tools/gone.py`.\n- [ ] Order glaze\n\n### Newsletter\n\n- [x] Send the March issue\n' >> "$tmp/todos.md"
  printf -- '- [Ghost](ghost.md) - points at nothing\n' >> "$tmp/memory/MEMORY.md"
  printf 'Not in the index.\n' > "$tmp/memory/unlisted.md"
  printf '\nA new line, but the date above was not moved.\n' >> "$tmp/context/work.md"
  printf '# Goals\n\n**Last updated:** 2999-01-01\n' > "$tmp/context/goals.md"
  rm -f "$tmp/context/me.md"

  out=$(SWEEP_NO_NET=1 bash "$SELF" "$tmp" 2>&1)
  expect "missing expected file"            "MISSING  context/me.md"
  expect "path named in a doc is gone"      "tools/gone.py"
  expect "finished item left in todos.md"   "finished item(s) still in todos.md"
  expect "empty section"                    "section has no open todo: ### Newsletter"
  expect "todo with no next step"           "no next step line: Order glaze"
  expect "index entry with no file"         "index lists ghost.md"
  expect "memory file not in the index"     "unlisted.md exists but the index does not list it"
  expect "date in the future"               "context/goals.md says 2999-01-01"
  if [ "$have_git" = 1 ]; then
    expect "edited file, date not moved"    "context/work.md was edited but still says 2026-01-05"
  fi
  case "$out" in *"REALITY_SWEEP_FLAGGED=0"*) echo "  FAIL  broken repo read clean"; fails=$((fails+1)) ;; esac

  rm -rf "$tmp"
  if [ "$fails" -gt 0 ]; then
    echo "SELF-TEST FAILED: $fails check(s) no longer detect. Do not trust a clean sweep until fixed."
    exit 1
  fi
  echo "SELF-TEST PASSED ($today)"
  exit 0
}

[ "${1:-}" = "--self-test" ] && self_test

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------
if [ -n "${1:-}" ]; then
  ROOT="$1"
else
  ROOT="$(cd "$(dirname "$SELF")/../../.." 2>/dev/null && pwd)"
fi
if [ -z "$ROOT" ] || [ ! -d "$ROOT" ]; then
  echo "reality-sweep: repo root not found: ${1:-$(dirname "$SELF")/../../..}"
  echo "REALITY_SWEEP_FLAGGED=1"
  exit 0
fi
ROOT="$(cd "$ROOT" && pwd)"
cd "$ROOT" || { echo "reality-sweep: cannot enter $ROOT"; echo "REALITY_SWEEP_FLAGGED=1"; exit 0; }

TODAY=$(date +%F)
NOW=$(date +%s)
flagged=0
flag() { flagged=$((flagged+1)); }

GIT_OK=0
if command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1; then GIT_OK=1; fi

echo "----------------------------------------------------------------"
echo "REALITY SWEEP ($TODAY): verify before calling any todo open or closed"
echo "----------------------------------------------------------------"

# ---------------------------------------------------------------------------
# 1) Expected files
# ---------------------------------------------------------------------------
echo ""
echo "> 1. Files this layout expects"
missing_expected=0
for f in CLAUDE.md todos.md context/me.md context/work.md context/goals.md \
         context/current-priorities.md memory/MEMORY.md decisions/log.md skills/run-log.md; do
  if [ ! -f "$f" ]; then
    echo "  MISSING  $f   (checks that read it are skipped, which is not the same as passing)"
    missing_expected=$((missing_expected+1)); flag
  fi
done
[ "$missing_expected" = 0 ] && echo "  (all present)"

# ---------------------------------------------------------------------------
# 2) File paths named in the docs
# ---------------------------------------------------------------------------
echo ""
echo "> 2. File paths named in the docs (only missing or stale ones are listed)"
seen_paths=" "; fresh=0; path_flags=0

check_doc_paths() {   # $1 = doc, relative to the repo root
  local doc="$1" line lineno text tok first target shown last age
  [ -f "$doc" ] || return 0
  while IFS= read -r line; do
    lineno="${line%%:*}"; text="${line#*:}"
    case "$text" in *sweep-ok*) continue ;; esac
    while IFS= read -r tok; do
      [ -z "$tok" ] && continue
      case "$tok" in *'...'*) continue ;; esac
      tok="${tok%%#*}"                                   # drop a "#heading" suffix
      while :; do                                        # drop trailing punctuation
        case "$tok" in *.|*,|*\;|*:|*\)|*\"|*\') tok="${tok%?}" ;; *) break ;; esac
      done
      case "$tok" in *:[0-9]*) tok="${tok%%:*}" ;; esac  # drop a ":12" line number
      case "$tok" in '~/'*) tok="$HOME/${tok#\~/}" ;; esac
      case "$tok" in ./*) tok="${tok#./}" ;; esac
      # Placeholders, globs and shell variables are patterns, not files.
      case "$tok" in ''|*'*'*|*'<'*|*'>'*|*'|'*|*'$'*|*'{'*|*'['*|*'('*|*'='*) continue ;; esac
      case "$tok" in */*) : ;; *) continue ;; esac       # a bare name is not a path
      case "$tok" in
        "$HOME"/*) target="$tok"; shown="~/${tok#"$HOME"/}" ;;
        /*) continue ;;                                  # slash command or outside path
        *)
          first="${tok%%/*}"
          [ -d "$first" ] || continue                    # first part must be a real top-level folder
          target="$tok"; shown="$tok" ;;
      esac
      case "$seen_paths" in *" $shown "*) continue ;; esac
      seen_paths="$seen_paths$shown "
      if [ -e "$target" ]; then
        age=""
        if [ "$doc" = "todos.md" ] && [ "$GIT_OK" = 1 ] \
           && printf '%s' "$text" | grep -qiE 'fix|edit|build|write|create|update|rewrite|rebuild'; then
          last=$(git log -1 --format=%ct -- "$target" 2>/dev/null)
          [ -n "$last" ] && age=$(( (NOW - last) / 86400 ))
        fi
        if [ -n "$age" ] && [ "$age" -ge "$STALE_DAYS" ]; then
          printf '  STALE    %s (%s line %s)\n           the todo says to change it, but it has not changed in %s days. Already done? Wrong file?\n' \
            "$shown" "$doc" "$lineno" "$age"
          path_flags=$((path_flags+1)); flag
        else
          fresh=$((fresh+1))
        fi
      else
        printf '  MISSING  %s (%s line %s)   gone: is the work done, or is the path wrong?\n' "$shown" "$doc" "$lineno"
        path_flags=$((path_flags+1)); flag
      fi
    done < <(printf '%s\n' "$text" \
              | sed -E 's#https?://[^ )>`]+##g' \
              | grep -oE '`[^`]+`|[A-Za-z0-9_./~-]+\.(md|html|json|py|sh|png|jpe?g|txt|csv|js|ts|ya?ml|toml)' \
              | tr -d '`' | tr ' ' '\n')
  done < <(grep -nE '`|/' "$doc")
}

for doc in todos.md CLAUDE.md .claude/CLAUDE.md context/*.md memory/MEMORY.md; do
  check_doc_paths "$doc"
done
if [ "$path_flags" = 0 ]; then
  echo "  (none missing or stale; $fresh path(s) checked)"
else
  echo "  ($fresh other path(s) exist)"
fi

# ---------------------------------------------------------------------------
# 3) todos.md shape
# ---------------------------------------------------------------------------
echo ""
echo "> 3. todos.md shape"
if [ ! -f todos.md ]; then
  echo "  (skipped: todos.md is missing)"
else
  todo_flags=0
  while IFS="$(printf '\t')" read -r kind ln rest; do
    case "$kind" in
      DONE)    printf '  %s finished item(s) still in todos.md (first at line %s). Delete them: the decision log is the record.\n' "$rest" "$ln" ;;
      EMPTY)   printf '  line %-4s section has no open todo: %s   Delete the section.\n' "$ln" "$rest" ;;
      NOSTEP)  printf '  line %-4s no next step line: %s\n            Add an indented line beneath it naming the next concrete step.\n' "$ln" "$rest" ;;
      NOSEC)   printf '  line %-4s open todo is not under a ### section: %s\n' "$ln" "$rest" ;;
      *) continue ;;
    esac
    todo_flags=$((todo_flags+1)); flag
  done < <(awk '
    function close_sec() { if (sec != "" && open_in_sec == 0) printf "EMPTY\t%d\t%s\n", sec_ln, sec }
    function check_pending() { if (pending) { printf "NOSTEP\t%d\t%s\n", pending_ln, pending_title; pending = 0 } }
    /^```/ { fence = !fence; next }
    fence { next }
    {
      if (pending) {
        if ($0 ~ /^[ \t]+[^ \t]/) pending = 0      # an indented line right beneath it: the next step
        else check_pending()
      }
    }
    /^### / { close_sec(); sec = $0; sec_ln = NR; open_in_sec = 0; next }
    /^##? / { close_sec(); sec = ""; next }
    /^[ \t]*- \[[xX]\]/ { done_n++; if (!done_ln) done_ln = NR }
    /^[ \t]*- \[ \]/ { open_in_sec++ }
    /^- \[ \]/ {
      title = $0; sub(/^- \[ \] */, "", title); title = substr(title, 1, 70)
      if (sec == "") printf "NOSEC\t%d\t%s\n", NR, title
      pending = 1; pending_ln = NR; pending_title = title
    }
    END {
      check_pending(); close_sec()
      if (done_n) printf "DONE\t%d\t%d\n", done_ln, done_n
    }' todos.md)
  [ "$todo_flags" = 0 ] && echo "  (clean: $(grep -cE '^[[:space:]]*- \[ \]' todos.md) open todo(s))"
fi

# ---------------------------------------------------------------------------
# 4) Memory index lists exactly the memory files that exist
# ---------------------------------------------------------------------------
echo ""
echo "> 4. Memory index against the memory folder"
if [ ! -f memory/MEMORY.md ]; then
  echo "  (skipped: memory/MEMORY.md is missing)"
else
  mem_flags=0
  listed=$(grep -oE '\]\([A-Za-z0-9_.-]+\.md\)' memory/MEMORY.md | sed -E 's/^\]\(//; s/\)$//' | sort -u)
  for name in $listed; do
    if [ ! -f "memory/$name" ]; then
      echo "  index lists $name but memory/$name does not exist. Restore the file or drop the line."
      mem_flags=$((mem_flags+1)); flag
    fi
  done
  n_files=0
  for f in memory/*.md; do
    [ -f "$f" ] || continue
    base="${f#memory/}"
    # The index, the format notes and the changelog are not memory files.
    case "$base" in MEMORY.md|CONVENTIONS.md|CHANGELOG.md) continue ;; esac
    n_files=$((n_files+1))
    if ! printf '%s\n' "$listed" | grep -qxF "$base"; then
      echo "  memory/$base exists but the index does not list it. Add a line or delete the file."
      mem_flags=$((mem_flags+1)); flag
    fi
  done
  [ "$mem_flags" = 0 ] && echo "  (match: $n_files memory file(s), all listed, no dead entries)"
fi

# ---------------------------------------------------------------------------
# 5) "Last updated" lines
# ---------------------------------------------------------------------------
echo ""
echo "> 5. \"Last updated\" lines"
[ "$GIT_OK" = 1 ] || echo "  (git not available here: cannot tell which files were edited, so only the dates are read)"
newest_decision=""
[ -f decisions/log.md ] && newest_decision=$(grep -oE '^\[20[0-9]{2}-[0-9]{2}-[0-9]{2}\]' decisions/log.md | tr -d '[]' | sort | tail -1)
for f in todos.md context/*.md; do
  [ -f "$f" ] || continue
  d=$(grep -iE 'last updated' "$f" | head -1 | grep -oE '20[0-9]{2}-[0-9]{2}-[0-9]{2}|[2-9][0-9]{3}-[0-9]{2}-[0-9]{2}' | head -1)
  if [ -z "$d" ]; then
    echo "  $f: no dated \"Last updated\" line"
    continue
  fi
  edited=0
  [ "$GIT_OK" = 1 ] && git status --porcelain -- "$f" 2>/dev/null | grep -q . && edited=1
  if [[ "$d" > "$TODAY" ]]; then
    echo "  $f says $d, which is in the future. Fix the date."
    flag
  elif [ "$edited" = 1 ] && [ "$d" != "$TODAY" ]; then
    echo "  $f was edited but still says $d. Set it to $TODAY."
    flag
  elif [ -n "$newest_decision" ] && [[ "$newest_decision" > "$d" ]]; then
    n_days=$(grep -oE '^\[20[0-9]{2}-[0-9]{2}-[0-9]{2}\]' decisions/log.md | tr -d '[]' | awk -v d="$d" '$0 > d' | sort -u | grep -c .)
    echo "  $f: $d. Decisions were logged on $n_days later day(s). Did any of them change this file's facts? (not flagged)"
  else
    echo "  $f: $d (ok)"
  fi
done

# ---------------------------------------------------------------------------
# 6) Web addresses in open todos
# ---------------------------------------------------------------------------
echo ""
echo "> 6. Web addresses in open todos (status code only, never flagged)"
if [ ! -f todos.md ]; then
  echo "  (skipped: todos.md is missing)"
elif [ "${SWEEP_NO_NET:-0}" = "1" ]; then
  echo "  (skipped: SWEEP_NO_NET is set)"
elif ! command -v curl >/dev/null 2>&1; then
  echo "  (skipped: curl is not installed, so no address was checked)"
else
  url_found=0
  while IFS= read -r line; do
    lineno="${line%%:*}"; text="${line#*:}"
    for url in $(printf '%s\n' "$text" | grep -oE 'https?://[A-Za-z0-9._~:/?#@!$&()*+,;=%-]+' | sed 's/[).,]*$//'); do
      url_found=1
      code=$(curl -s -o /dev/null -m 8 -w '%{http_code}' -I "$url" 2>/dev/null)
      [ -z "$code" ] || [ "$code" = "000" ] && code="no answer"
      printf '  line %-4s [%s] %s\n' "$lineno" "$code" "$url"
    done
  done < <(grep -nE '^[[:space:]]*- \[ \]' todos.md)
  [ "$url_found" = 0 ] && echo "  (none)"
fi

# ---------------------------------------------------------------------------
# 7) Uncommitted changes
# ---------------------------------------------------------------------------
echo ""
echo "> 7. Uncommitted changes (reported, never flagged: confirm each one is this session's work)"
if [ "$GIT_OK" = 1 ]; then
  n_changes=$(git status --short --untracked-files=all -- . 2>/dev/null | grep -c .)
  if [ "$n_changes" = 0 ]; then
    echo "  (none: the working tree is clean)"
  else
    git status --short --untracked-files=all -- . 2>/dev/null | head -25 | sed 's/^/  /'
    [ "$n_changes" -gt 25 ] && echo "  ... and $((n_changes-25)) more"
    echo "  ($n_changes changed path(s))"
  fi
else
  echo "  NOT CHECKED: this folder is not a git repository, or git is not installed."
  echo "  That is unverified, not clean."
  flag
fi

echo ""
echo "> Open todos already done in an earlier session: not scripted. See SKILL.md Step 0C."

echo ""
echo "----------------------------------------------------------------"
if [ "$flagged" -gt 0 ]; then
  echo "RESULT: $flagged item(s) need a checked answer before the closeout."
  echo "Do not print \"session closed\" or \"current\" over these."
else
  echo "RESULT: nothing flagged. Clear to close."
fi
echo "REALITY_SWEEP_FLAGGED=$flagged"
echo "----------------------------------------------------------------"
exit 0
