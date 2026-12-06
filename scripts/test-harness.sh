#!/usr/bin/env bash
# Proves the render harness can fail (plan section 11 step 4). Nothing here uses the network or the real tools:
# install-tools.sh reads a locally made archive through its TOOLS_MIRROR seam.
set -u
cd "$(dirname "$0")/.."
SAMPLES=tests/golden/selftest
WORK="$(mktemp -d "/tmp/harness test.XXXX")"  # a space in the path on purpose (the guards once broke on one)
trap 'rm -rf "$WORK"' EXIT
failures=0

# expect_exit <label> <wanted exit> <command...>: also prints the command output on a mismatch.
expect_exit() {
  local label=$1 wanted=$2; shift 2
  local output status
  output=$("$@" 2>&1); status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted: $output"; failures=$((failures + 1)); fi
}

expect_exit "Image Updater policy and schema unit tests" 0 python3 -m unittest tests.test_image_updater

# A tiny archive holding one file named faketool, and lock files that point at it.
mkdir -p "$WORK/mirror" "$WORK/src"
echo "echo fake" > "$WORK/src/faketool"
tar -czf "$WORK/mirror/faketool.tar.gz" -C "$WORK/src" faketool
good_sha=$(sha256sum "$WORK/mirror/faketool.tar.gz" | cut -d' ' -f1)
wrong_sha=0000000000000000000000000000000000000000000000000000000000000000
printf 'faketool 1.0 testplat %s https://example.invalid/faketool.tar.gz\n' "$wrong_sha" > "$WORK/wrong.lock"
printf 'faketool 1.0 testplat %s https://example.invalid/faketool.tar.gz\n' "$good_sha" > "$WORK/good.lock"
printf 'faketool 1.0 testplat TBD https://example.invalid/faketool.tar.gz\n' > "$WORK/tbd.lock"

install() { TOOLS_LOCK="$1" TOOLS_DIR="$WORK/dest-$2" TOOLS_MIRROR="$WORK/mirror" TOOLS_PLATFORM=testplat bash scripts/install-tools.sh; }
expect_exit "install-tools refuses a wrong checksum" 1 install "$WORK/wrong.lock" wrong
[ ! -e "$WORK/dest-wrong/faketool" ] && echo "PASS: nothing was unpacked after the refusal" || { echo "FAIL: a refused archive was unpacked"; failures=$((failures + 1)); }
expect_exit "install-tools accepts the right checksum" 0 install "$WORK/good.lock" good
[ -f "$WORK/dest-good/faketool" ] && echo "PASS: the tool was installed" || { echo "FAIL: the tool was not installed"; failures=$((failures + 1)); }
expect_exit "install-tools reports a TBD checksum as pending, not installed" 3 install "$WORK/tbd.lock" tbd
expect_exit "install-tools refuses a platform missing from the lock" 1 env TOOLS_LOCK="$WORK/good.lock" TOOLS_PLATFORM=otherplat bash scripts/install-tools.sh

mkdir -p "$WORK/no-overlays"
expect_exit "build-all fails with no overlay" 1 env OVERLAYS_DIR="$WORK/no-overlays" bash scripts/build-all.sh
if [ ! -x .tools/kustomize ]; then
  mkdir -p "$WORK/one/mac/dev" && echo "resources: []" > "$WORK/one/mac/dev/kustomization.yaml"
  expect_exit "build-all is pending (not passed) without the tools" 3 env OVERLAYS_DIR="$WORK/one" bash scripts/build-all.sh
fi

# build-all with stub tools (TOOLS_DIR and GOLDEN_DIR seams): it must not pass without a golden file,
# and it must not tell kubeconform to ignore missing schemas (that lets an unknown kind pass unchecked).
mkdir -p "$WORK/stub" "$WORK/two/mac/dev" "$WORK/two/mac/web" "$WORK/golden-empty" "$WORK/golden-ok" "$WORK/golden-half" "$WORK/flat/dev"
echo "resources: []" > "$WORK/two/mac/dev/kustomization.yaml"
echo "resources: []" > "$WORK/two/mac/web/kustomization.yaml"
echo "resources: []" > "$WORK/flat/dev/kustomization.yaml"
printf '#!/bin/sh\nif [ -n "${HARNESS_RENDER_FIXTURE:-}" ]; then cat "$HARNESS_RENDER_FIXTURE"; else echo "kind: ConfigMap"; fi\n' > "$WORK/stub/kustomize"
printf '#!/bin/sh\nfor a in "$@"; do [ "$a" = "-ignore-missing-schemas" ] && { echo "forbidden flag"; exit 9; }; done\ncat >/dev/null\n' > "$WORK/stub/kubeconform"
chmod +x "$WORK/stub/kustomize" "$WORK/stub/kubeconform"
echo "kind: ConfigMap" > "$WORK/golden-ok/dev.yaml"; echo "kind: ConfigMap" > "$WORK/golden-ok/web.yaml"
echo "kind: ConfigMap" > "$WORK/golden-half/dev.yaml"
stub_build() { env TOOLS_DIR="$WORK/stub" OVERLAYS_DIR="$WORK/two" GOLDEN_DIR="$1" bash scripts/build-all.sh; }
expect_exit "build-all fails when an overlay has no golden file" 1 stub_build "$WORK/golden-empty"
# Layout is overlays/<installation>/<component>: every component must be rendered, so one missing golden file fails.
expect_exit "build-all renders every component (a second component without a golden file fails)" 1 stub_build "$WORK/golden-half"
expect_exit "build-all does not accept the old flat layout (overlays/<name>/kustomization.yaml)" 1 env TOOLS_DIR="$WORK/stub" OVERLAYS_DIR="$WORK/flat" GOLDEN_DIR="$WORK/golden-ok" bash scripts/build-all.sh
expect_exit "build-all passes with a golden file and no ignore-missing-schemas flag" 0 stub_build "$WORK/golden-ok"

# --bless (step 20b): writes the golden files only when asked; the default never writes one.
mkdir -p "$WORK/golden-new" "$WORK/golden-none" "$WORK/golden-unwritten"
expect_exit "build-all --bless writes a golden file per overlay" 0 env TOOLS_DIR="$WORK/stub" OVERLAYS_DIR="$WORK/two" GOLDEN_DIR="$WORK/golden-new" bash scripts/build-all.sh --bless
[ -s "$WORK/golden-new/dev.yaml" ] && [ -s "$WORK/golden-new/web.yaml" ] && echo "PASS: --bless wrote both golden files" || { echo "FAIL: --bless did not write both golden files"; failures=$((failures + 1)); }
expect_exit "build-all passes against the files it just blessed" 0 stub_build "$WORK/golden-new"
expect_exit "build-all refuses to bless a tag-only workload even if its schema passes" 1 env HARNESS_RENDER_FIXTURE=tests/fixtures/policy/bad-image-digest.yaml TOOLS_DIR="$WORK/stub" OVERLAYS_DIR="$WORK/two" GOLDEN_DIR="$WORK/golden-bad" bash scripts/build-all.sh --bless
[ ! -e "$WORK/golden-bad/dev.yaml" ] && echo "PASS: an unpinned render was not blessed" || { echo "FAIL: an unpinned render was blessed"; failures=$((failures + 1)); }
expect_exit "build-all accepts a workload that passes policy" 0 env HARNESS_RENDER_FIXTURE=tests/fixtures/policy/good.yaml TOOLS_DIR="$WORK/stub" OVERLAYS_DIR="$WORK/two" GOLDEN_DIR="$WORK/golden-policy-good" bash scripts/build-all.sh --bless

expect_exit "build-all without --bless still fails on a missing golden file" 1 stub_build "$WORK/golden-unwritten"
[ -z "$(ls -A "$WORK/golden-unwritten")" ] && echo "PASS: the default run wrote no golden file" || { echo "FAIL: the default run wrote a golden file"; failures=$((failures + 1)); }
expect_exit "build-all refuses an unknown option" 2 env TOOLS_DIR="$WORK/stub" OVERLAYS_DIR="$WORK/two" GOLDEN_DIR="$WORK/golden-none" bash scripts/build-all.sh --bles
if [ ! -x .tools/kustomize ]; then
  expect_exit "build-all --bless is pending (not blessed) without the tools" 3 env OVERLAYS_DIR="$WORK/one" GOLDEN_DIR="$WORK/golden-none" bash scripts/build-all.sh --bless
  [ -z "$(ls -A "$WORK/golden-none")" ] && echo "PASS: nothing was blessed without the tools" || { echo "FAIL: files written without the tools"; failures=$((failures + 1)); }
fi

expect_exit "golden: only a digest differs, so it passes" 0 bash scripts/golden-diff.sh "$SAMPLES/demo.yaml" "$SAMPLES/demo-new-digest.yaml"
expect_exit "golden: a non-digest line differs, so it fails" 1 bash scripts/golden-diff.sh "$SAMPLES/demo.yaml" "$SAMPLES/demo-other-line.yaml"

if [ "$failures" -eq 0 ]; then echo "PASS test-harness"; else echo "FAIL test-harness: $failures failure(s)"; exit 1; fi
