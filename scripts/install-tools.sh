#!/usr/bin/env bash
# Downloads the pinned kustomize and kubeconform (ADR 0017) into the git-ignored .tools/ and checks each
# archive's SHA-256 against tools.lock BEFORE anything is unpacked. A wrong checksum is refused.
# Exit 0 installed, 1 refused or failed, 3 pending (a checksum in tools.lock is still TBD).
# Test seams (never needed in real use): TOOLS_LOCK, TOOLS_DIR, TOOLS_PLATFORM, and TOOLS_MIRROR (a folder
# holding the archives, used instead of the network).
set -u
cd "$(dirname "$0")/.."
LOCK="${TOOLS_LOCK:-tools.lock}"
DEST="${TOOLS_DIR:-.tools}"
EXIT_REFUSED=1
EXIT_PENDING=3

platform() {
  local os arch
  os=$(uname -s | tr '[:upper:]' '[:lower:]'); arch=$(uname -m)
  case "$arch" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; esac
  echo "${TOOLS_PLATFORM:-${os}_${arch}}"
}

sha_of() { # the Mac has shasum, not sha256sum
  if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

fetch() { # fetch <url> <file>
  if [ -n "${TOOLS_MIRROR:-}" ]; then cp "$TOOLS_MIRROR/$(basename "$1")" "$2"
  else curl -fsSL --proto '=https' --tlsv1.2 -m 300 -o "$2" "$1"; fi
}

install_one() { # install_one <name> <version> <sha256> <url>; returns 0 installed, 1 refused, 3 pending
  local name=$1 version=$2 expected=$3 url=$4 work actual
  if [ "$expected" = "TBD" ]; then echo "pending: $name $version has no checksum in $LOCK (TBD, blocked: network)"; return $EXIT_PENDING; fi
  work=$(mktemp -d) || return $EXIT_REFUSED
  if ! fetch "$url" "$work/archive.tar.gz"; then echo "REFUSED: could not fetch $url"; rm -rf "$work"; return $EXIT_REFUSED; fi
  actual=$(sha_of "$work/archive.tar.gz")
  if [ "$actual" != "$expected" ]; then
    echo "REFUSED: $name $version checksum is $actual, tools.lock says $expected"; rm -rf "$work"; return $EXIT_REFUSED
  fi
  tar -xzf "$work/archive.tar.gz" -C "$work" "$name" && mkdir -p "$DEST" && mv "$work/$name" "$DEST/$name"
  local status=$?
  rm -rf "$work"
  [ "$status" -eq 0 ] && echo "installed: $name $version into $DEST/" || echo "REFUSED: $name archive has no '$name' file"
  return $status
}

main() {
  local want found=0 pending=0 name version plat sha url status
  want=$(platform)
  while read -r name version plat sha url; do
    case "$name" in ""|"#"*) continue ;; esac
    [ "$plat" = "$want" ] || continue
    found=1
    install_one "$name" "$version" "$sha" "$url"; status=$?
    if [ "$status" -eq $EXIT_PENDING ]; then pending=1; elif [ "$status" -ne 0 ]; then return $EXIT_REFUSED; fi
  done < "$LOCK"
  [ "$found" -eq 1 ] || { echo "REFUSED: $LOCK has no entry for platform $want"; return $EXIT_REFUSED; }
  [ "$pending" -eq 0 ] || return $EXIT_PENDING
}
main
