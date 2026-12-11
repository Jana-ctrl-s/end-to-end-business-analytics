#!/usr/bin/env bash
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$DEMO_DIR/logs/demo_pids.env"

if [[ -f "$PID_FILE" ]]; then
  # shellcheck disable=SC1090
  source "$PID_FILE"
  for pid in "${API_PID:-}" "${DASHBOARD_PID:-}"; do
    if [[ -n "$pid" ]] && kill -0 "$pid" >/dev/null 2>&1; then
      kill "$pid" >/dev/null 2>&1 || true
      echo "Stopped PID $pid."
    fi
  done
  rm -f "$PID_FILE"
else
  echo "No demo_pids.env found; nothing to stop."
fi

echo "Demo cleanup complete."