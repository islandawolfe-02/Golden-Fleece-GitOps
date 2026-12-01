#!/usr/bin/env bash
# Repo hygiene checks (step 0). Exit 0 only if every check passes.
set -u
cd "$(dirname "$0")/.."

OWNER_NAME="islandawolfe-02"
OWNER_EMAIL="353726955+islandawolfe-02@users.noreply.github.com"
failures=0

fail() { echo "FAIL: $1"; failures=$((failures + 1)); }
pass() { echo "PASS: $1"; }

# 1. LF line endings are forced, so files made on Windows stay identical on the Mac.
if grep -qE '^\*[[:space:]].*eol=lf' .gitattributes 2>/dev/null; then
  pass ".gitattributes forces eol=lf"
else
  fail ".gitattributes missing or does not force eol=lf"
fi

# 2. Commits use the owner's noreply identity, set in this repo only.
if [ "$(git config --local user.name)" = "$OWNER_NAME" ] && [ "$(git config --local user.email)" = "$OWNER_EMAIL" ]; then
  pass "local git identity is the owner's noreply identity"
else
  fail "local git identity is not the owner's noreply identity"
fi

# 3. The owner publishes from the Mac; the work laptop must still have no remotes.
if [ "$(uname -s)" = "Darwin" ]; then
  pass "git remotes are allowed on the Mac"
elif [ -z "$(git remote -v)" ]; then
  pass "no git remote"
else
  fail "a git remote exists on the work laptop"
fi

# 4. .gitignore blocks key and credential files.
for pattern in '*.key' '*.pem' '*.crt' 'updater-key*' 'kubeconfig*'; do
  if grep -qxF "$pattern" .gitignore 2>/dev/null; then
    pass ".gitignore has $pattern"
  else
    fail ".gitignore lacks $pattern"
  fi
done

# 5. Evidence must stay tracked: it must not be ignored.
if git check-ignore -q evidence/step-00-green.txt; then
  fail ".gitignore ignores evidence/"
else
  pass "evidence/ is not ignored"
fi

if [ "$failures" -eq 0 ]; then echo "PASS check-repo-hygiene"; else echo "FAIL check-repo-hygiene: $failures failure(s)"; exit 1; fi
