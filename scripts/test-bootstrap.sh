#!/usr/bin/env bash
# Proves check-bootstrap.sh can fail (step 5): the real folder passes, and each deliberate break of a copy is caught.
set -u
cd "$(dirname "$0")/.."
WORK="$(mktemp -d "/tmp/bootstrap test.XXXX")"  # a space in the path on purpose
trap 'rm -rf "$WORK"' EXIT
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

# broken_copy <name> <file> <sed expression>: copies bootstrap/ and edits one file in the copy.
# A copy that failed or that the edit did not change would make the "is caught" checks vacuous, so it is a failure.
broken_copy() {
  mkdir -p "$WORK/$1" && cp -r bootstrap/. "$WORK/$1/" && sed -i.bak "$3" "$WORK/$1/$2" && ! cmp -s "bootstrap/$2" "$WORK/$1/$2"     || { echo "FAIL: could not make the broken copy $1"; failures=$((failures + 1)); }
}

expect_exit "the real bootstrap folder passes" 0 bash scripts/check-bootstrap.sh bootstrap
broken_copy extra-namespace namespaces.yaml 's/gf-egress/gf-extra/'
expect_exit "a wrong namespace name is caught" 1 bash scripts/check-bootstrap.sh "$WORK/extra-namespace"
broken_copy weak-psa namespaces.yaml 's/enforce: baseline/enforce: privileged/'
expect_exit "a weak Pod Security label is caught" 1 bash scripts/check-bootstrap.sh "$WORK/weak-psa"
broken_copy wrong-project root-app.yaml 's/project: p5-platform/project: default/'
expect_exit "a root app in the wrong project is caught" 1 bash scripts/check-bootstrap.sh "$WORK/wrong-project"
broken_copy root-in-p5 root-app.yaml 's/project: p5-platform/project: p5/'
expect_exit "the root app back in project p5 (step 5b) is caught" 1 bash scripts/check-bootstrap.sh "$WORK/root-in-p5"
# Put argocd into project p5's destinations (replace its last gf-* destination, so the list stays five long).
broken_copy p5-argocd projects.yaml 's/namespace: gf-observability}/namespace: argocd}/'
expect_exit "project p5 allowed to target argocd (step 5b) is caught" 1 bash scripts/check-bootstrap.sh "$WORK/p5-argocd"
broken_copy unpinned argocd/kustomization.yaml 's/?ref=[^ ]*/?ref=stable/'
expect_exit "an unpinned Argo CD base is caught" 1 bash scripts/check-bootstrap.sh "$WORK/unpinned"
broken_copy untrimmed argocd/kustomization.yaml 's/argocd-dex-server/argocd-dex-other/g'
expect_exit "a missing dex deletion is caught" 1 bash scripts/check-bootstrap.sh "$WORK/untrimmed"
# Only dex is really deleted; the other two names still appear in patches, but not as a Deployment delete (step 5a).
broken_copy dex-only argocd/kustomization.yaml '/name: argocd-dex-server/,$ s/\$patch: delete/$patch: merge/'
expect_exit "deleting only dex while naming the other two is caught" 1 bash scripts/check-bootstrap.sh "$WORK/dex-only"
broken_copy wrong-kind argocd/kustomization.yaml '/argocd-dex-server/,$ s/kind: Deployment/kind: Service/'
expect_exit "a victim patch that is not kind Deployment is caught" 1 bash scripts/check-bootstrap.sh "$WORK/wrong-kind"
expect_exit "a missing folder exits 2" 2 bash scripts/check-bootstrap.sh "$WORK/nowhere"

if [ "$failures" -eq 0 ]; then echo "PASS test-bootstrap"; else echo "FAIL test-bootstrap: $failures failure(s)"; exit 1; fi
