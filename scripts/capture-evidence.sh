#!/usr/bin/env bash
# Runs one command ON THE MAC and keeps its output as a labelled evidence file (plan 11, step 20).
# Usage: capture-evidence.sh [--dry-run] <name> -- <command...>
# Writes evidence/mac/<date>-<name>.txt: label, repo commit, the command, its exit and its output. It never
# overwrites a file (a re-run needs a new name) and keeps the output of a FAILING command too: failure evidence
# is kept. Exit: the command's own exit; 1 the file exists; 2 usage, a refused command, or not on the Mac.
# Seams for tests only: CAPTURE_OS, CAPTURE_DATE, EVIDENCE_DIR.
set -u
cd "$(dirname "$0")/.."
OS="${CAPTURE_OS:-$(uname -s)}"
DATE="${CAPTURE_DATE:-$(date +%Y-%m-%d)}"
DIR="${EVIDENCE_DIR:-evidence/mac}"

dry_run=0
[ "${1:-}" = "--dry-run" ] && { dry_run=1; shift; }
name="${1:-}"; shift || true
[ "${1:-}" = "--" ] && shift || { echo "usage: capture-evidence.sh [--dry-run] <name> -- <command...>"; exit 2; }
[ "$#" -gt 0 ] || { echo "usage: capture-evidence.sh [--dry-run] <name> -- <command...>"; exit 2; }
case "$name" in
  ""|*[!A-Za-z0-9._-]*|.*) echo "FAIL: the name may hold only letters, digits, dot, dash and underscore"; exit 2 ;;
esac

# Why: the label says "executed on Mac"; it must be true.
[ "$dry_run" -eq 1 ] || [ "$OS" = "Darwin" ] || { echo "FAIL: this writes the label 'executed on Mac' and this is not a Mac"; exit 2; }
# Why: a Secret printed into an evidence file would be committed. Refuse the obvious cases.
case "$*" in
  *[Ss]ecret*) echo "FAIL: refused: the command mentions a Secret, and its output could hold key material"; exit 2 ;;
esac

target="$DIR/$DATE-$name.txt"
if [ "$dry_run" -eq 1 ]; then echo "would write $target"; exit 0; fi
[ ! -e "$target" ] || { echo "FAIL: $target exists; use a new name"; exit 1; }
mkdir -p "$DIR"

commit="$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
output="$("$@" 2>&1)"; status=$?
{
  echo "executed on Mac ($DATE)"
  echo "repo commit: $commit"
  echo "command: $*"
  echo "exit: $status"
  echo "--- output ---"
  printf '%s\n' "$output"
} > "$target"
echo "wrote $target (command exit $status)"
exit "$status"
