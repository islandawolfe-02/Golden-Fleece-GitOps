#!/usr/bin/env bash
# Checks for the Mac helpers (step 20) without a cluster and without a Mac: the docs tests, the netpol probe in
# --dry-run (it must print commands and run none) and with a FAKE kubectl, and capture-evidence with seams.
set -u
cd "$(dirname "$0")/.."
WORK="$(mktemp -d "/tmp/mac helpers.XXXX")"  # a space in the path on purpose
trap 'rm -rf "$WORK"' EXIT
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >"$WORK/last.txt" 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; sed 's/^/    /' "$WORK/last.txt" | head -5; failures=$((failures + 1)); fi
}
expect_text() { # expect_text <label> <text>: the last command output must contain the text
  if grep -qF -- "$2" "$WORK/last.txt"; then echo "PASS: $1"; else echo "FAIL: $1 (no '$2')"; failures=$((failures + 1)); fi
}

expect_exit "docs unit tests" 0 python3 -m unittest tests.test_docs

# --- netpol-probe.sh ---
# A fake kubectl: it records every call, and answers by the flow id inside the pod name (f = allowed, d = denied).
mkdir -p "$WORK/fake"
cat > "$WORK/fake/kubectl" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
case "$FAKE_MODE:$*" in
  drain:*)
    cat >/dev/null  # kubectl -i can consume the probe loop's remaining input
    case "$*" in *netpol-probe-f*) echo PROBE-REACHED ;; *) echo PROBE-BLOCKED ;; esac
    ;;
  silent:*) ;;
  allreach:*) echo PROBE-REACHED ;;
  right:*netpol-probe-f*) echo PROBE-REACHED ;;
  right:*netpol-probe-d*) echo PROBE-BLOCKED ;;
  exec:*) PROBE_ID="$2" PATH="$NC_PATH" /bin/sh -c "${@: -1}" ;;  # really runs the probe script, with stub tools
esac
FAKE
chmod +x "$WORK/fake/kubectl"
# Stub nc programs for the exec mode (no network is touched): one refuses (exit 1), one is broken (exit 2).
for stub in refuse:1 broken:2; do
  mkdir -p "$WORK/nc-${stub%%:*}"; printf '#!/bin/sh\nexit %s\n' "${stub##*:}" > "$WORK/nc-${stub%%:*}/nc"; chmod +x "$WORK/nc-${stub%%:*}/nc"
done
mkdir -p "$WORK/nc-none"
for directory in "$WORK"/nc-*; do
  printf '#!/bin/sh\nexit 0\n' > "$directory/nslookup"
  chmod +x "$directory/nslookup"
done
mkdir -p "$WORK/nc-dns-failure"
cat > "$WORK/nc-dns-failure/nc" <<'NC'
#!/bin/sh
case "$PROBE_ID" in *-d*) exit 1 ;; *) exit 0 ;; esac
NC
cat > "$WORK/nc-dns-failure/nslookup" <<'DNS'
#!/bin/sh
case "$1" in 1.1.1.1) exit 1 ;; esac
case "$PROBE_ID" in *-d3-*) exit 1 ;; *) exit 0 ;; esac
DNS
chmod +x "$WORK/nc-dns-failure/"*
probe_exec() { env PATH="$WORK/fake:$PATH" FAKE_LOG="$WORK/kubectl.log" FAKE_MODE=exec NC_PATH="$WORK/$1" PROBE_IMAGE=example.invalid/probe@sha256:fake bash scripts/netpol-probe.sh; }
probe() { env PATH="$WORK/fake:$PATH" FAKE_LOG="$WORK/kubectl.log" FAKE_MODE="$1" PROBE_IMAGE=example.invalid/probe@sha256:fake bash scripts/netpol-probe.sh; }

: > "$WORK/kubectl.log"
expect_exit "dry-run exits 0" 0 env PATH="$WORK/fake:$PATH" FAKE_LOG="$WORK/kubectl.log" bash scripts/netpol-probe.sh --dry-run
for id in F1 F2 F5 F6 D1 D3 D4 D8; do expect_text "dry-run prints a command for $id" "netpol-probe-$(echo "$id" | tr 'A-Z' 'a-z')-"; done
expect_text "dry-run prints kubectl commands" "kubectl run"
[ ! -s "$WORK/kubectl.log" ] && echo "PASS: dry-run called kubectl zero times" || { echo "FAIL: dry-run called kubectl"; failures=$((failures + 1)); }
grep -q "0\.0\.0\.0" "$WORK/last.txt" && { echo "FAIL: dry-run mentions 0.0.0.0"; failures=$((failures + 1)); } || echo "PASS: dry-run uses no wildcard address"

expect_exit "a real run without PROBE_IMAGE is refused" 2 env -u PROBE_IMAGE PATH="$WORK/fake:$PATH" bash scripts/netpol-probe.sh
expect_exit "a real run without kubectl is pending (needs the Mac), not a pass" 3 env PATH="/usr/bin:/bin" PROBE_IMAGE=x bash scripts/netpol-probe.sh
expect_exit "a probe that sees F reached and D blocked passes" 0 probe right
stray_call="$(grep -F 'run netpol-probe-d3-1 ' "$WORK/kubectl.log" | tail -1)"
if [[ "$stray_call" == *'--labels= --restart=Never'* &&
      "$stray_call" == *'nslookup session-store.gf-backend.svc.cluster.local '* &&
      "$stray_call" == *'nc -z -w 3 session-store.gf-backend.svc.cluster.local 8080;'* ]]; then
  echo "PASS: unlabelled caller preserves its empty labels and exact destination"
else
  echo "FAIL: unlabelled caller fields shifted"; failures=$((failures + 1))
fi
expect_exit "a probe where a denied flow is reached fails" 1 probe allreach
expect_exit "a probe that prints nothing is an error, not a pass" 1 probe silent

# A probe that cannot tell "blocked" from "nc is broken" would pass every deny flow with no policy enforced.
: > "$WORK/kubectl.log"
expect_exit "nc missing from the probe image is an error, never a pass" 1 probe_exec nc-none
expect_text "a missing nc is reported as an error verdict" "got error"
expect_exit "an nc that fails with a usage error is an error, never a pass" 1 probe_exec nc-broken
expect_text "a broken nc is reported as an error verdict" "got error"
expect_exit "a refused control probe aborts the whole run" 1 probe_exec nc-refuse
expect_text "the abort names the control probe" "control probe"
calls="$(wc -l < "$WORK/kubectl.log")"
[ "$calls" -eq 3 ] && echo "PASS: each aborted run made exactly one kubectl call (the control)" || { echo "FAIL: expected 3 kubectl calls over 3 aborted runs, saw $calls"; failures=$((failures + 1)); }
: > "$WORK/kubectl.log"
probe right > /dev/null 2>&1
head -1 "$WORK/kubectl.log" | grep -q -- "-control" && echo "PASS: the control probe runs first" || { echo "FAIL: the first kubectl call is not the control probe"; failures=$((failures + 1)); }
expect_exit "DNS failure on a denied flow is an error, never a passing deny" 1 probe_exec nc-dns-failure
expect_text "the denied-flow DNS failure is reported" "netpol-probe-d3-1 session-store.gf-backend.svc.cluster.local:8080 expected deny, got error"
if grep -qE '1\.1\.1\.1:[0-9]+ expected deny, got error' "$WORK/last.txt"; then
  echo "FAIL: IP targets must not require reverse DNS"; failures=$((failures + 1))
else
  echo "PASS: IP targets do not require reverse DNS"
fi

: > "$WORK/kubectl.log"
expect_exit "kubectl reading stdin still runs the full probe matrix" 0 probe drain
planned_calls="$(python3 scripts/netpol_probe_plan.py | awk 'END { print NR + 1 }')"
actual_calls="$(wc -l < "$WORK/kubectl.log" | tr -d ' ')"
if [ "$actual_calls" -eq "$planned_calls" ]; then
  echo "PASS: every planned probe plus the control ran ($actual_calls calls)"
else
  echo "FAIL: expected $planned_calls calls, saw $actual_calls"; failures=$((failures + 1))
fi

# --- capture-evidence.sh ---
cap() { env CAPTURE_OS=Darwin CAPTURE_DATE=2026-01-02 EVIDENCE_DIR="$WORK/mac" bash scripts/capture-evidence.sh "$@"; }
expect_exit "capture dry-run prints the target path and writes nothing" 0 cap --dry-run demo -- echo hi
expect_text "capture dry-run names the dated file" "2026-01-02-demo.txt"
[ ! -e "$WORK/mac" ] && echo "PASS: dry-run created nothing" || { echo "FAIL: dry-run created files"; failures=$((failures + 1)); }
expect_exit "capture writes the file and returns the command's own exit" 3 cap demo -- sh -c 'echo out; exit 3'
for text in "executed on Mac (2026-01-02)" "exit: 3" "out"; do
  grep -qF -- "$text" "$WORK/mac/2026-01-02-demo.txt" && echo "PASS: evidence file holds '$text'" || { echo "FAIL: evidence file lacks '$text'"; failures=$((failures + 1)); }
done
expect_exit "capture never overwrites an existing evidence file" 1 cap demo -- echo again
expect_exit "capture refuses to claim the Mac label on another OS" 2 env CAPTURE_OS=Linux EVIDENCE_DIR="$WORK/mac2" bash scripts/capture-evidence.sh other -- echo hi
expect_exit "capture refuses a command that would print a Secret" 2 cap leaky -- kubectl get secret harbour-tls -o yaml
expect_exit "capture refuses a name with a slash" 2 cap ../escape -- echo hi

# --- play.sh (one command to reach the game from the Mac) ---
# A fake kubectl that records its arguments and exits at once, as a dropped port-forward does.
cat > "$WORK/fake/kubectl-drop" <<'FAKE'
#!/usr/bin/env bash
echo "$*" >> "$FAKE_LOG"
exit 1
FAKE
chmod +x "$WORK/fake/kubectl-drop"
play() { env KUBECTL="$WORK/fake/kubectl-drop" FAKE_LOG="$WORK/play.log" PLAY_RETRY_SECONDS=0 "$@" bash scripts/play.sh; }
rm -f "$WORK/play.log"
expect_exit "play restarts a dropped tunnel and stops after the test limit" 1 play PLAY_MAX_RESTARTS=2
expect_text "play prints the address to open" "https://localhost:8443"
if [ "$(wc -l < "$WORK/play.log" 2>/dev/null || echo 0)" -eq 3 ]; then echo "PASS: play started the tunnel 3 times (1 + 2 restarts)"; else echo "FAIL: play did not start the tunnel 3 times"; failures=$((failures + 1)); fi
if grep -q -- "--address 127.0.0.1" "$WORK/play.log" 2>/dev/null && ! grep -q "0\.0\.0\.0" "$WORK/play.log" 2>/dev/null; then echo "PASS: play binds 127.0.0.1 only"; else echo "FAIL: play must bind 127.0.0.1 only"; failures=$((failures + 1)); fi
if grep -q -- "-n gf-frontend port-forward --address 127.0.0.1 svc/harbour 8443:443" "$WORK/play.log" 2>/dev/null; then echo "PASS: play forwards harbour 8443 to 443"; else echo "FAIL: play does not forward svc/harbour 8443:443"; failures=$((failures + 1)); fi
expect_exit "play refuses a non-number restart limit" 2 play PLAY_MAX_RESTARTS=abc

if [ "$failures" -eq 0 ]; then echo "PASS test-mac-helpers"; else echo "FAIL test-mac-helpers: $failures failure(s)"; exit 1; fi
