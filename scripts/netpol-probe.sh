#!/usr/bin/env bash
# Mac check V5 (plan 4.4): proves the CNI really enforces the NetworkPolicies. For every flow in tests/flows.yaml it
# starts a throwaway pod labelled like the caller and tries a TCP connection; F flows must connect, D flows must not.
# RUN ON THE MAC BY THE OWNER, never from the work laptop. Output is evidence: keep it with scripts/capture-evidence.sh.
#
# Usage: netpol-probe.sh [--dry-run]
#   --dry-run  prints the kubectl commands and runs none (this is all the work laptop ever does).
# Environment: PROBE_IMAGE  a digest-pinned image that has `nc` (TBD: chosen on the Mac and added to the third-party
#              list by hand, ADR 0017). It is required for a real run. PROBE_TIMEOUT seconds per connection (default 3).
# Exit: 0 every probe as expected, 1 a probe differed or did not run, 2 usage or missing PROBE_IMAGE,
#       3 pending (kubectl is not here).
# Honest limits: a throwaway pod carries the caller's label, so a Service selecting that label may send it a
# request while it lives (seconds). TBD (verify on the Mac, V5): kubectl run -i --rm prints the container output.
set -u
cd "$(dirname "$0")/.."
TIMEOUT="${PROBE_TIMEOUT:-3}"
dry_run=0
case "${1:-}" in
  "") ;;
  --dry-run) dry_run=1 ;;
  *) echo "usage: netpol-probe.sh [--dry-run]"; exit 2 ;;
esac

if [ "$dry_run" -eq 0 ]; then
  [ -n "${PROBE_IMAGE:-}" ] || { echo "FAIL: set PROBE_IMAGE to a digest-pinned image that has nc"; exit 2; }
  command -v kubectl >/dev/null 2>&1 || { echo "pending (Mac): kubectl is not available here"; exit 3; }
fi

plan="$(python3 scripts/netpol_probe_plan.py)" || { echo "FAIL: cannot plan the probes"; exit 2; }

# One probe command. The container prints a marker, so a pod that never ran is not mistaken for a blocked flow.
# nc exit 0 = connected, 1 = refused or timed out (the only "blocked" answers); a missing nc (127) or any other
# status (usage error, bad flag) prints PROBE-ERROR, so a broken probe image can never make a deny flow pass.
build_command() { # build_command <id> <namespace> <labels> <host> <port> -> sets COMMAND (an array)
  COMMAND=(kubectl run "$1" -n "$2" --image="${PROBE_IMAGE:-<PROBE_IMAGE>}" --labels="$3" --restart=Never --rm -i --quiet --command --
           sh -c "command -v nc >/dev/null 2>&1 || { echo PROBE-ERROR nc-missing; exit 0; }; nc -z -w $TIMEOUT $4 $5; rc=\$?; if [ \$rc -eq 0 ]; then echo PROBE-REACHED; elif [ \$rc -eq 1 ]; then echo PROBE-BLOCKED; else echo PROBE-ERROR nc-exit-\$rc; fi")
}

if [ "$dry_run" -eq 1 ]; then
  while IFS=$'\t' read -r id expect namespace labels host port; do
    build_command "$id" "$namespace" "$labels" "$host" "$port"
    printf '# %s expect=%s\n' "$id" "$expect"; printf '%q ' "${COMMAND[@]}"; printf '\n'
  done <<< "$plan"
  exit 0
fi

verdict_of() { # verdict_of <output> -> allow, deny or error (an error marker wins over any other text)
  case "$1" in
    *PROBE-ERROR*) echo error ;;
    *PROBE-REACHED*) echo allow ;;
    *PROBE-BLOCKED*) echo deny ;;
    *) echo error ;;
  esac
}

# A known-ALLOWED control probe first: if it does not reach, the probe image, DNS or the cluster is broken and every
# "blocked" answer after it would mean nothing, so the whole run stops.
first_allowed="$(printf '%s\n' "$plan" | awk -F'\t' '$2 == "allow" { print; exit }')"
IFS=$'\t' read -r id expect namespace labels host port <<< "$first_allowed"
build_command "$id-control" "$namespace" "$labels" "$host" "$port"
control="$(verdict_of "$("${COMMAND[@]}" 2>&1)")"
if [ "$control" != allow ]; then
  echo "FAIL: control probe $id-control $host:$port expected allow, got $control; nothing else was run"
  exit 1
fi
echo "PASS: control probe $id-control reached $host:$port"

failed=0
while IFS=$'\t' read -r id expect namespace labels host port; do
  build_command "$id" "$namespace" "$labels" "$host" "$port"
  verdict="$(verdict_of "$("${COMMAND[@]}" 2>&1)")"
  if [ "$verdict" = "$expect" ]; then echo "PASS: $id $host:$port expected $expect"
  else echo "FAIL: $id $host:$port expected $expect, got $verdict"; failed=1; fi
done <<< "$plan"
[ "$failed" -eq 0 ] && echo "PASS netpol-probe (declared by the simulator, now enforced: executed on Mac)" || { echo "FAIL netpol-probe"; exit 1; }
