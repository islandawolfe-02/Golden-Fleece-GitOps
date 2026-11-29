#!/usr/bin/env bash
# A stand-in for `docker buildx imagetools` (plan 3.5, step 17 test seam). Scripts call it through the IMAGETOOLS
# variable, so the tests never need Docker or a network. It answers only the two calls the scripts make:
#   inspect --raw <ref>            prints a manifest list naming the platforms in STUB_ARCHS (default amd64,arm64)
#   inspect <name>:release ...     prints the digest in STUB_RELEASE_DIGEST (default: sixty-four letter a)
# STUB_FAIL=1 makes every call fail, like a registry that is down.
set -u
[ "${STUB_FAIL:-0}" = "1" ] && { echo "stub: registry unavailable" >&2; exit 1; }
DEFAULT_DIGEST="sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
[ "${1:-}" = "inspect" ] || { echo "stub: only inspect is supported" >&2; exit 2; }
shift
if [ "${1:-}" = "--raw" ]; then
  printf '{"manifests": ['
  separator=""
  IFS=',' read -ra archs <<< "${STUB_ARCHS:-amd64,arm64}"
  for arch in "${archs[@]}"; do
    printf '%s{"platform": {"architecture": "%s", "os": "linux"}}' "$separator" "$arch"; separator=","
  done
  printf ']}\n'
  exit 0
fi
case "${1:-}" in
  *:release) echo "${STUB_RELEASE_DIGEST:-$DEFAULT_DIGEST}" ;;
  *) echo "stub: unexpected reference ${1:-}" >&2; exit 2 ;;
esac
