#!/usr/bin/env bash
set -euo pipefail

NO_BROWSER=0
if [[ "${1:-}" == "--no-browser" ]]; then
  NO_BROWSER=1
fi

DEMO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PARENT_DIR="$(cd "$DEMO_DIR/.." && pwd)"
if [[ -f "$PARENT_DIR/api/main.py" ]]; then
  REPO_DIR="$PARENT_DIR"
else
  REPO_DIR="$PARENT_DIR/end-to-end-business-analytics"
fi

if [[ ! -f "$REPO_DIR/api/main.py" ]]; then
  echo "[ERROR] Repository root not found from: $DEMO_DIR"
  exit 1
fi

if [[ -x "$REPO_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$REPO_DIR/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_BIN="$(command -v python3)"
else
  echo "[ERROR] Python 3 not found. Create $REPO_DIR/.venv and run: pip install -r requirements.txt"
  exit 1
fi

if ! "$PYTHON_BIN" -c "import fastapi, uvicorn, streamlit" >/dev/null 2>&1; then
  echo "[ERROR] Missing dependencies in $PYTHON_BIN."
  echo "        Run inside $REPO_DIR:"
  echo "          python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt"
  exit 1
fi

LOG_DIR="$DEMO_DIR/logs"
PID_FILE="$LOG_DIR/demo_pids.env"
mkdir -p "$LOG_DIR"

API_URL="http://127.0.0.1:8000"
DASH_URL="http://127.0.0.1:8501"

wait_for_http() {
  local url="$1"
  local timeout="${2:-30}"
  local elapsed=0
  while (( elapsed < timeout )); do
    if "$PYTHON_BIN" -c "import urllib.request; r = urllib.request.urlopen('$url', timeout=2); assert r.status == 200" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  return 1
}

cd "$REPO_DIR"
export PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}"
export API_BASE_URL="$API_URL"

echo "Starting FastAPI inference server on $API_URL ..."
nohup "$PYTHON_BIN" -m uvicorn api.main:app --host 127.0.0.1 --port 8000 >"$LOG_DIR/api.log" 2>&1 &
API_PID=$!

if ! wait_for_http "$API_URL/health" 30; then
  echo "[ERROR] FastAPI failed health check within 30s. See $LOG_DIR/api.log"
  kill "$API_PID" >/dev/null 2>&1 || true
  exit 1
fi
echo "FastAPI healthy (PID $API_PID)."

echo "Starting Streamlit dashboard on $DASH_URL ..."
nohup "$PYTHON_BIN" -m streamlit run dashboard/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true >"$LOG_DIR/dashboard.log" 2>&1 &
DASHBOARD_PID=$!

if ! wait_for_http "$DASH_URL/_stcore/health" 30; then
  echo "[ERROR] Streamlit failed health check within 30s. See $LOG_DIR/dashboard.log"
  kill "$DASHBOARD_PID" "$API_PID" >/dev/null 2>&1 || true
  exit 1
fi
echo "Streamlit healthy (PID $DASHBOARD_PID)."

cat >"$PID_FILE" <<EOF
API_PID=$API_PID
DASHBOARD_PID=$DASHBOARD_PID
EOF

if [[ "$NO_BROWSER" -eq 0 ]]; then
  if command -v open >/dev/null 2>&1; then
    open "$DASH_URL" >/dev/null 2>&1 || true
    open "$API_URL/docs" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$DASH_URL" >/dev/null 2>&1 || true
    xdg-open "$API_URL/docs" >/dev/null 2>&1 || true
  fi
fi

echo ""
echo "DEMO READY FOR DEFENSE:"
echo "  Dashboard (Streamlit) : $DASH_URL"
echo "  API Swagger UI        : $API_URL/docs"
echo "  Stop servers          : bash \"$DEMO_DIR/stop_demo.sh\""