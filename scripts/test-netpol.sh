#!/usr/bin/env bash
# Network policy checks (steps 6-7): the unit tests, the policy checker on the policies, and the simulator run
# from a folder whose name contains a space (as the real repo does). Declared, not proven: the Mac proves the CNI (V5).
set -u
cd "$(dirname "$0")/.."
POLICIES=base/network-policies
FLOWS=tests/flows.yaml
# Step 6 checked only the denied flows (the allow rules did not exist yet); step 7 adds the allowed ones.
TEST_CLASSES="tests.test_netpol.TestDenied tests.test_netpol.TestSimulator tests.test_netpol.TestSimulatorRejectsUnsupportedFields"
ONLY_ARGS="--only deny"
SPACED="$(mktemp -d "/tmp/netpol test.XXXX")"  # a space in the path on purpose
trap 'rm -rf "$SPACED"' EXIT
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

expect_exit "netpol unit tests" 0 python3 -m unittest $TEST_CLASSES
expect_exit "policy_check accepts the policies" 0 python3 scripts/policy_check.py "$POLICIES"

mkdir -p "$SPACED/scripts" "$SPACED/tests" && cp scripts/check_netpol.py "$SPACED/scripts/" && cp -r "$POLICIES" "$SPACED/policies" && cp "$FLOWS" "$SPACED/tests/"
# shellcheck disable=SC2086
expect_exit "simulator passes from a spaced folder" 0 python3 "$SPACED/scripts/check_netpol.py" "$SPACED/policies" "$SPACED/tests/flows.yaml" $ONLY_ARGS

# The simulator must be able to fail: remove the default-deny policies and the denied flows must be reported.
mkdir -p "$SPACED/open" && cp "$SPACED"/policies/kustomization.yaml "$SPACED/open/"
expect_exit "simulator fails when there is no policy" 1 python3 "$SPACED/scripts/check_netpol.py" "$SPACED/open" "$SPACED/tests/flows.yaml" --only deny

# An unsupported field is refused loudly (exit 2), never ignored.
mkdir -p "$SPACED/ipblock"
cat > "$SPACED/ipblock/p.yaml" <<'EOF'
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: {name: p, namespace: gf-backend}
spec:
  podSelector: {}
  policyTypes: [Egress]
  egress:
    - to:
        - ipBlock: {cidr: 10.0.0.0/8}
EOF
expect_exit "an ipBlock rule is refused loudly" 2 python3 "$SPACED/scripts/check_netpol.py" "$SPACED/ipblock" "$SPACED/tests/flows.yaml"
expect_exit "a missing policy folder exits 2" 2 python3 "$SPACED/scripts/check_netpol.py" "$SPACED/nowhere" "$SPACED/tests/flows.yaml"

if [ "$failures" -eq 0 ]; then echo "PASS test-netpol"; else echo "FAIL test-netpol: $failures failure(s)"; exit 1; fi
