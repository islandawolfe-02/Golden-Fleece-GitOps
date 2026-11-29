#!/usr/bin/env bash
# Usage: scripts/run-tests.sh [all|checks|gates]
#   checks  the guards, policy checks and self-tests (must all pass)
#   gates   the release-readiness gates (placeholders, Action SHAs, digests, tools, render, Image Updater)
#   all     both. Exit 0 only when every check AND every gate passes; exit 3 when a gate is PENDING (the repo is not
#           deployable yet, so `all` never reads as ready); exit 1 when a check or a gate is FAILING.
# GATE_LIST is a test seam: one "<command>|<pending exit codes>" per line, replacing the real list.
set -u
cd "$(dirname "$0")/.."
EXIT_PENDING=3

# One line per gate: the command, then the exit codes that mean "pending" (not yet possible), not "broken".
# Why each: placeholders and Image Updater exit 1 until real values are pinned; digests, tools and render exit 3
# when the tool or network is missing (and build-all exit 1 is a real render failure, so it is FAILING).
DEFAULT_GATES='bash scripts/check-no-placeholders.sh|1
bash scripts/check-action-shas-real.sh|1
bash scripts/check-digests.sh|3
bash scripts/install-tools.sh|3
bash scripts/build-all.sh|3
bash scripts/check-image-updater.sh|1'

run_checks() {
  local failed=0 script
  for script in check-repo-hygiene check-no-attribution check-no-secrets check-no-local-paths check-actions-pinned check-lf test-guards test-policy test-harness check-bootstrap test-bootstrap test-netpol test-components test-grafana test-egress test-promotion test-apps test-ci test-mac-helpers test-release-gates; do
    bash "scripts/$script.sh" || failed=1
  done
  return "$failed"
}

# Prints each gate as PASS, PENDING or FAILING, then the summary line. Returns 0, 3 (some pending) or 1 (some failing).
run_gates() {
  local list="${GATE_LIST-$DEFAULT_GATES}" line command pending_codes status output
  local not_passing=0 failing=0
  [ -n "$list" ] || { echo "FAIL: the gate list is empty (scanning nothing proves nothing)"; return 2; }
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    command="${line%|*}"; pending_codes="${line##*|}"
    output="$(bash -c "$command" 2>&1)"; status=$?
    if [ "$status" -eq 0 ]; then
      echo "PASS gate: $command"
    elif [[ " $pending_codes " == *" $status "* ]]; then
      echo "PENDING gate: $command (exit $status): $(printf '%s\n' "$output" | tail -1)"
      not_passing=$((not_passing + 1))
    else
      echo "FAILING gate: $command (exit $status): $(printf '%s\n' "$output" | tail -1)"
      not_passing=$((not_passing + 1)); failing=1
    fi
  done <<< "$list"
  if [ "$not_passing" -eq 0 ]; then echo "ALL GATES PASS"; return 0; fi
  echo "NOT DEPLOYABLE YET: $not_passing gates PENDING or FAILING"
  [ "$failing" -eq 0 ] && return $EXIT_PENDING || return 1
}

case "${1:-all}" in
  checks) run_checks ;;
  gates) run_gates ;;
  all)
    run_checks; checks_status=$?
    run_gates; gates_status=$?
    # A failing check is the worst news, then a failing gate, then pending.
    [ "$checks_status" -eq 0 ] || exit 1
    exit "$gates_status" ;;
  *) echo "usage: run-tests.sh [all|checks|gates]"; exit 2 ;;
esac
