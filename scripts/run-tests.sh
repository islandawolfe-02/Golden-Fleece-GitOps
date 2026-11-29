#!/usr/bin/env bash
# Usage: scripts/run-tests.sh all
set -u
cd "$(dirname "$0")/.."
case "${1:-all}" in
  all) bash scripts/check-repo-hygiene.sh ;;
  *) echo "usage: run-tests.sh all"; exit 2 ;;
esac
