#!/usr/bin/env bash
# Opens the game on the Mac in one command: bash scripts/play.sh, then open https://localhost:8443.
# minikube on macOS runs behind its own network, so a tunnel is needed while playing. This keeps one
# port-forward to harbour open, bound to 127.0.0.1 only (nothing on the home network can reach it),
# and starts it again when it drops (it drops whenever the harbour pod restarts). Stop with Ctrl-C.
set -u

GAME_URL="https://localhost:8443"
NAMESPACE="gf-frontend"
SERVICE="svc/harbour"
LOCAL_PORT=8443
SERVICE_PORT=443
LISTEN_ADDRESS="127.0.0.1"  # loopback only, never a wildcard address

KUBECTL="${KUBECTL:-kubectl}"                      # the tests pass a fake kubectl here
RETRY_SECONDS="${PLAY_RETRY_SECONDS:-2}"           # a short pause, so a broken cluster does not spin the CPU
MAX_RESTARTS="${PLAY_MAX_RESTARTS:-}"              # empty means keep going until Ctrl-C; the tests set a limit

# Refuses a restart limit that is not a whole number, so a typo never means "forever" by accident.
check_restart_limit() {
  if [ -n "$MAX_RESTARTS" ] && ! [[ "$MAX_RESTARTS" =~ ^[0-9]+$ ]]; then
    echo "PLAY_MAX_RESTARTS must be a whole number, got '$MAX_RESTARTS'"
    exit 2
  fi
}

# Runs one port-forward until it ends (a dropped tunnel or a stopped cluster).
open_tunnel_once() {
  "$KUBECTL" -n "$NAMESPACE" port-forward --address "$LISTEN_ADDRESS" "$SERVICE" "$LOCAL_PORT:$SERVICE_PORT"
}

check_restart_limit
trap 'echo; echo "Tunnel closed. The game keeps running in the cluster."; exit 0' INT TERM
echo "Open $GAME_URL in the browser. Press Ctrl-C to stop."

restarts=0
while true; do
  open_tunnel_once
  if [ -n "$MAX_RESTARTS" ] && [ "$restarts" -ge "$MAX_RESTARTS" ]; then
    echo "The tunnel dropped $((restarts + 1)) times; stopping (limit $MAX_RESTARTS restarts)."
    exit 1
  fi
  restarts=$((restarts + 1))
  echo "The tunnel dropped (for example, harbour restarted). Opening it again in $RETRY_SECONDS s."
  sleep "$RETRY_SECONDS"
done
