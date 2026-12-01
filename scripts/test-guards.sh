#!/usr/bin/env bash
# Proves each guard can fail: runs it on a bad fixture and expects exit 1.
# A guard that passes on a bad fixture (or is missing) is itself a failure.
# Also proves the guards still scan when the folder name contains a space (step 1a).
set -u
cd "$(dirname "$0")/.."
F=tests/fixtures
failures=0

# expect_fail <name> <command...>
expect_fail() {
  local name="$1"; shift
  "$@" >/dev/null 2>&1
  local exit_code=$?
  # Exit 1 is the guards' "found a problem" code. 127 (script missing) must not count as a rejection.
  if [ "$exit_code" -eq 1 ]; then
    echo "PASS: $name rejects its bad fixture"
  else
    echo "FAIL: $name gave exit $exit_code on a bad fixture (expected 1)"; failures=$((failures + 1))
  fi
}

# expect_pass <name> <command...>
expect_pass() {
  local name="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "PASS: $name accepted"; else echo "FAIL: $name was rejected"; failures=$((failures + 1)); fi
}

expect_fail "attribution (co-author line)" bash scripts/check-no-attribution.sh $F/attribution-coauthor.txt
expect_fail "attribution (generated-with line)" bash scripts/check-no-attribution.sh $F/attribution-generated.txt
expect_fail "attribution (tracked file)"   bash scripts/check-no-attribution.sh $F/attribution-files
expect_fail "secrets (Secret manifest)"     bash scripts/check-no-secrets.sh $F/secret-kind
expect_fail "secrets (private key block)"  bash scripts/check-no-secrets.sh $F/secret-key
expect_fail "secrets (ghp_ token)"         bash scripts/check-no-secrets.sh $F/secret-ghp
expect_fail "secrets (github_pat_ token)"  bash scripts/check-no-secrets.sh $F/secret-pat
expect_fail "secrets (stringData)"         bash scripts/check-no-secrets.sh $F/secret-stringdata
expect_fail "actions pinned (@v4)"         bash scripts/check-actions-pinned.sh $F/unpinned
expect_fail "actions pinned (docker://tag)" bash scripts/check-actions-pinned.sh $F/unpinned-docker
expect_pass "actions pinned (quoted SHA)"  bash scripts/check-actions-pinned.sh $F/pinned-quoted
expect_fail "LF (CRLF file)"               bash scripts/check-lf.sh $F/crlf
# Step 20b: tracked text must not hold a personal folder path (generic patterns only).
expect_fail "local paths (Windows user folder)" bash scripts/check-no-local-paths.sh $F/local-paths-windows
expect_fail "local paths (WSL user folder)"     bash scripts/check-no-local-paths.sh $F/local-paths-wsl
expect_fail "local paths (/home/<name>/)"       bash scripts/check-no-local-paths.sh $F/local-paths-home
expect_fail "local paths (macOS /Users/<name>/)"     bash scripts/check-no-local-paths.sh $F/local-paths-mac
expect_pass "local paths (placeholders only)"   bash scripts/check-no-local-paths.sh $F/local-paths-ok
expect_pass "local paths (this repo, the guard must not match itself)" bash scripts/check-no-local-paths.sh

# Spaced-folder proof: the guards once printed PASS without scanning when the path had a space.
# Each bad fixture is copied under a folder whose name contains a space; the guard must still exit 1.
SPACED="$(mktemp -d "/tmp/guard test.XXXX")"
trap 'rm -rf "$SPACED"' EXIT

# The Mac publishes; the work laptop's no-remote rule must remain enforced.
HYGIENE="$SPACED/hygiene"
mkdir -p "$HYGIENE/scripts" "$HYGIENE/fake"
cp scripts/check-repo-hygiene.sh "$HYGIENE/scripts/"
cp .gitattributes .gitignore "$HYGIENE/"
git init --quiet "$HYGIENE"
git -C "$HYGIENE" config --local user.name "islandawolfe-02"
git -C "$HYGIENE" config --local user.email "353726955+islandawolfe-02@users.noreply.github.com"
git -C "$HYGIENE" remote add origin https://example.invalid/deploy.git
printf '#!/bin/sh\nprintf "%%s\\n" "$HYGIENE_KERNEL"\n' > "$HYGIENE/fake/uname"
chmod +x "$HYGIENE/fake/uname"
hygiene_check() { env PATH="$HYGIENE/fake:$PATH" HYGIENE_KERNEL="$1" bash "$HYGIENE/scripts/check-repo-hygiene.sh"; }
expect_pass "Mac hygiene with a remote" hygiene_check Darwin
expect_fail "work laptop hygiene with a remote" hygiene_check Linux
git -C "$HYGIENE" remote remove origin
expect_pass "work laptop hygiene without a remote" hygiene_check Linux

# spaced_fail <guard> <fixture-folder>
spaced_fail() {
  local copy="$SPACED/$2"
  mkdir -p "$copy" && cp -r "$F/$2/." "$copy/"
  expect_fail "$1 in a spaced folder ($2)" bash "scripts/$1.sh" "$copy"
}
spaced_fail check-no-secrets secret-kind
spaced_fail check-no-secrets secret-key
spaced_fail check-no-secrets secret-ghp
spaced_fail check-no-secrets secret-pat
spaced_fail check-no-secrets secret-stringdata
spaced_fail check-lf crlf
spaced_fail check-actions-pinned unpinned
spaced_fail check-actions-pinned unpinned-docker
spaced_fail check-no-attribution attribution-files

# The step-2 policy checker, same test: a bad fixture must exit 1 and name its rule; the good one must exit 0.
mkdir -p "$SPACED/policy" && cp "$F/policy/bad-privileged.yaml" "$F/policy/good.yaml" "$SPACED/policy/"
policy_out="$(python3 scripts/policy_check.py "$SPACED/policy/bad-privileged.yaml" 2>&1)"; policy_exit=$?
if [ "$policy_exit" -eq 1 ] && printf '%s' "$policy_out" | grep -q "rule=privileged"; then
  echo "PASS: policy checker rejects a bad fixture in a spaced folder"
else
  echo "FAIL: policy checker gave exit $policy_exit in a spaced folder (expected 1 naming rule=privileged)"; failures=$((failures + 1))
fi
expect_pass "policy checker (good.yaml in a spaced folder)" python3 scripts/policy_check.py "$SPACED/policy/good.yaml"

# The step-3 Argo rules, same test: every bad Argo fixture must exit 1 and name its rule from a spaced folder.
cp "$F"/policy/bad-app-*.yaml "$F"/policy/bad-project-*.yaml "$F"/policy/bad-unknown-kind*.yaml "$F"/policy/bad-malformed-item*.yaml "$F"/policy/bad-unsupported-kind*.yaml "$F/policy/good-argo.yaml" "$SPACED/policy/"
for fixture in "$SPACED"/policy/bad-app-*.yaml "$SPACED"/policy/bad-project-*.yaml "$SPACED"/policy/bad-unknown-kind*.yaml "$SPACED"/policy/bad-malformed-item*.yaml "$SPACED"/policy/bad-unsupported-kind*.yaml; do
  rule=$(basename "$fixture" .yaml); rule=${rule#bad-}; rule=${rule%%--*}
  argo_out="$(python3 scripts/policy_check.py "$fixture" 2>&1)"; argo_exit=$?
  if [ "$argo_exit" -eq 1 ] && printf '%s' "$argo_out" | grep -q "rule=$rule"; then
    echo "PASS: policy checker rejects $rule in a spaced folder"
  else
    echo "FAIL: policy checker gave exit $argo_exit for $rule in a spaced folder"; failures=$((failures + 1))
  fi
done
expect_pass "policy checker (good-argo.yaml in a spaced folder)" python3 scripts/policy_check.py "$SPACED/policy/good-argo.yaml"

# ---- Step 1b: evidence is scanned again, except exact allowlisted files ----
# expect_code <name> <wanted exit> <command...>: like expect_fail, for any exit code (2 = the guard itself broke).
expect_code() {
  local name="$1" wanted="$2"; shift 2
  "$@" >/dev/null 2>&1; local exit_code=$?
  if [ "$exit_code" -eq "$wanted" ]; then echo "PASS: $name (exit $exit_code)"; else echo "FAIL: $name gave exit $exit_code (expected $wanted)"; failures=$((failures + 1)); fi
}

EV="$SPACED/ev root"
ALLOW="$SPACED/allowlist.txt"
# allow_file <relative path>: writes one allowlist line, "<sha256>  <path>", for the file's current content.
allow_file() { printf '%s  %s\n' "$(sha256sum "$EV/$1" | cut -d' ' -f1)" "$1" >> "$ALLOW"; }
# Each case: guard, a line of text the guard rejects.
for case in "check-no-secrets|kind: Secre""t" "check-lf|$(printf 'crlf line\r')" "check-no-attribution|co-authored-b""y: someone"; do
  guard="${case%%|*}"; bad_line="${case#*|}"
  rm -rf "$EV"; mkdir -p "$EV/evidence"; : > "$ALLOW"
  printf 'recorded output\n%s\n' "$bad_line" > "$EV/evidence/listed.txt"
  export EVIDENCE_ALLOWLIST="$ALLOW"
  expect_fail "$guard scans an unlisted evidence file" bash "scripts/$guard.sh" "$EV"
  allow_file evidence/listed.txt
  expect_pass "$guard accepts an allowlisted evidence file that is unchanged" bash "scripts/$guard.sh" "$EV"
  printf 'another\n%s\n' "$bad_line" > "$EV/evidence/new.txt"
  expect_fail "$guard scans a NEW evidence file next to an allowlisted one" bash "scripts/$guard.sh" "$EV"
  rm "$EV/evidence/new.txt"
  printf '%s\n' "$bad_line" >> "$EV/evidence/listed.txt"
  expect_fail "$guard scans an allowlisted evidence file whose content changed" bash "scripts/$guard.sh" "$EV"
  unset EVIDENCE_ALLOWLIST
done
# A planted real-looking token appended to an allowlisted file must fail even though the file is listed.
rm -rf "$EV"; mkdir -p "$EV/evidence"; : > "$ALLOW"
echo "kind: Secre""t" > "$EV/evidence/listed.txt"; allow_file evidence/listed.txt
printf 'ghp_%s\n' "abcdefghijklmnopqrstuvwxyz0123456789" >> "$EV/evidence/listed.txt"
expect_code "secrets: a token appended to an allowlisted file is caught" 1 env EVIDENCE_ALLOWLIST="$ALLOW" bash scripts/check-no-secrets.sh "$EV"

# ---- Step 1b: a guard must exit 2 when the command that feeds it fails ----
expect_code "attribution guard exits 2 when git fails" 2 env GIT_DIR=/nonexistent/not-a-repo bash scripts/check-no-attribution.sh
if [ "$(id -u)" -ne 0 ]; then  # root can read a mode-000 folder, so the failure cannot be made
  mkdir -p "$SPACED/locked/inner"; echo ok > "$SPACED/locked/ok.txt"; chmod 000 "$SPACED/locked/inner"
  for guard in check-no-secrets check-lf check-no-attribution; do
    expect_code "$guard exits 2 when find cannot read a folder" 2 bash "scripts/$guard.sh" "$SPACED/locked"
  done
  chmod 755 "$SPACED/locked/inner"  # so the cleanup trap can remove it
fi

# ---- Step 1b: a scan root that contains glob characters ----
# "[ab]" in a root once made the prune patterns match nothing, so tests/fixtures was scanned.
GLOBROOT="$SPACED/glob [ab] root"
mkdir -p "$GLOBROOT/tests/fixtures"
echo "kind: Secre""t" > "$GLOBROOT/tests/fixtures/bad.txt"; echo clean > "$GLOBROOT/clean.txt"
expect_pass "secrets guard still prunes tests/fixtures when the root contains [ab]" bash scripts/check-no-secrets.sh "$GLOBROOT"

if [ "$failures" -eq 0 ]; then echo "PASS test-guards"; else echo "FAIL test-guards: $failures failure(s)"; exit 1; fi
