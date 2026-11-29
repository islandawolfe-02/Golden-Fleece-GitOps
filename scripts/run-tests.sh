#!/usr/bin/env bash
# Usage: scripts/run-tests.sh all
set -u
cd "$(dirname "$0")/.."
run_all() {
  local failed=0 script
  for script in check-repo-hygiene check-no-attribution check-no-secrets check-actions-pinned check-lf test-guards test-policy test-harness check-bootstrap test-bootstrap test-netpol test-components test-grafana test-egress test-promotion test-apps test-ci test-mac-helpers; do
    bash "scripts/$script.sh" || failed=1
  done
  return "$failed"
}
case "${1:-all}" in
  all) run_all ;;
  *) echo "usage: run-tests.sh all"; exit 2 ;;
esac
