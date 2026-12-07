#!/usr/bin/env bash
# Promotion checks (step 17): the unit tests (allow-list, updater config, overlays, the three digest scripts with an
# imagetools stub), the promotion rules on a copy in a folder with a space in its name, and then the placeholder gate
# on the REAL repo, reported as PENDING while any placeholder digest is present. It is never a pass until the first
# digests are pinned on the Mac, and it never fails this test (the gate script failing is its job). No network.
set -u
cd "$(dirname "$0")/.."
SPACED="$(mktemp -d "/tmp/promotion test.XXXX")"  # a space in the path on purpose
trap 'rm -rf "$SPACED"' EXIT
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

expect_exit "promotion unit tests" 0 python3 -m unittest tests.test_promotion
mkdir -p "$SPACED/repo" && cp -r promotion overlays "$SPACED/repo/" && mkdir -p "$SPACED/repo/base" && cp -r base/image-updater "$SPACED/repo/base/"
expect_exit "check_promotion accepts the real files from a spaced folder" 0 python3 scripts/check_promotion.py "$SPACED/repo"
# The negative fixture must contain a placeholder even after the real repo is pinned.
python3 - "$SPACED/repo" <<'PY' || exit 1
from pathlib import Path
import sys
import yaml
path = Path(sys.argv[1]) / "overlays/mac/hint/kustomization.yaml"
document = yaml.safe_load(path.read_text())
document["images"][0]["digest"] = "sha256:" + "0" * 64
path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
PY
expect_exit "check-no-placeholders fails in a spaced folder while placeholders exist" 1 bash scripts/check-no-placeholders.sh "$SPACED/repo"
python3 - "$SPACED/repo" <<'PY' || exit 1
from pathlib import Path
import sys
for path in (Path(sys.argv[1]) / "overlays").rglob("kustomization.yaml"):
    path.write_text(path.read_text().replace("sha256:" + "0" * 64, "sha256:" + "b" * 64), encoding="utf-8")
PY
expect_exit "check-no-placeholders passes in a spaced folder once every digest is real" 0 bash scripts/check-no-placeholders.sh "$SPACED/repo"

# The real gate. Exit 1 = placeholders present = PENDING (the Mac pins them); 0 = PASS; anything else = a broken script.
output="$(bash scripts/check-no-placeholders.sh 2>&1)"; gate=$?
count="$(printf '%s\n' "$output" | grep -c 'sha256:0')"
case "$gate" in
  0) echo "PASS check-no-placeholders (every overlay digest is real)" ;;
  1) echo "PENDING check-no-placeholders: $count placeholder digest line(s) in overlays/ (pin on the Mac with scripts/pin-first-digests.sh; the root app must not be applied before this passes)" ;;
  *) echo "FAIL: check-no-placeholders gave exit $gate"; failures=$((failures + 1)) ;;
esac

if [ "$failures" -eq 0 ]; then echo "PASS test-promotion"; else echo "FAIL test-promotion: $failures failure(s)"; exit 1; fi
