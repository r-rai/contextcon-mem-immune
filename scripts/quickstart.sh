#!/usr/bin/env bash
# Offline walking-skeleton quickstart: installs deps, starts backend (replay mode, no keys)
# and frontend, verifies /api/health, /api/decisions, and :3000 HTTP 200, then cleans up
# (or stays running until Ctrl-C when --serve is passed).
set -euo pipefail

SERVE_MODE=0
for arg in "$@"; do
  case "$arg" in
    --serve) SERVE_MODE=1 ;;
    -h|--help)
      echo "Usage: bash scripts/quickstart.sh [--serve]"
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $arg" >&2
      exit 2
      ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -z "${CI:-}" ] && command -v git >/dev/null 2>&1 && git rev-parse --is-inside-work-tree >/dev/null 2>&1 && [ -d "$ROOT/.githooks" ]; then
  git config core.hooksPath .githooks || true
fi

# Ensure node/npm is visible in non-interactive shells
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  NVM_SCRIPT="${NVM_DIR:-$HOME/.nvm}/nvm.sh"
  if [ -s "$NVM_SCRIPT" ]; then
    set +u
    # shellcheck disable=SC1090
    . "$NVM_SCRIPT" >/dev/null 2>&1 || true
    set -u
  fi
fi

BACKEND_LOG="$(mktemp)"
FRONTEND_LOG="$(mktemp)"
BACKEND_PID=""
FRONTEND_PID=""

kill_tree() {
  local pid="$1"
  [ -n "$pid" ] || return 0
  # Backend and frontend are started via setsid so PGID == PID; signal the whole process group.
  kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
  for _ in 1 2 3 4 5; do
    if ! kill -0 -- "-$pid" 2>/dev/null && ! kill -0 "$pid" 2>/dev/null; then
      break
    fi
    sleep 0.2
  done
  kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}

cleanup() {
  local rc=$?
  set +e
  kill_tree "$FRONTEND_PID"
  kill_tree "$BACKEND_PID"
  if [ "$rc" -ne 0 ]; then
    echo "--- Backend log ---" >&2
    tail -n 40 "$BACKEND_LOG" >&2 || true
    echo "--- Frontend log ---" >&2
    tail -n 40 "$FRONTEND_LOG" >&2 || true
  fi
  rm -f "$BACKEND_LOG" "$FRONTEND_LOG"
  exit "$rc"
}
trap cleanup EXIT INT TERM

echo "==> [1/4] Setting up backend virtual environment..."
if [ ! -x "$ROOT/backend/.venv/bin/python" ]; then
  if command -v python3 >/dev/null 2>&1 && python3 -m venv "$ROOT/backend/.venv" 2>/dev/null; then
    :
  elif command -v uv >/dev/null 2>&1; then
    uv venv --seed "$ROOT/backend/.venv"
  else
    echo "ERROR: Could not create backend/.venv with python3 -m venv or uv." >&2
    exit 1
  fi
fi

VENV_PY="$ROOT/backend/.venv/bin/python"
if "$VENV_PY" -m pip --version >/dev/null 2>&1; then
  "$VENV_PY" -m pip install --quiet -r "$ROOT/backend/requirements.txt"
elif command -v uv >/dev/null 2>&1; then
  uv pip install --python "$VENV_PY" -r "$ROOT/backend/requirements.txt"
else
  echo "ERROR: Neither pip in backend/.venv nor uv is available to install backend requirements." >&2
  exit 1
fi

echo "==> [2/4] Installing and building frontend..."
if [ -f "$ROOT/frontend/package-lock.json" ]; then
  npm --prefix "$ROOT/frontend" ci --no-audit --no-fund
else
  npm --prefix "$ROOT/frontend" install --no-audit --no-fund
fi

if [ ! -d "$ROOT/frontend/.next" ]; then
  npm --prefix "$ROOT/frontend" run build
fi

echo "==> [3/4] Starting backend (MEKO_MODE=replay, keys unset) and frontend..."
setsid bash -c '
  cd "$1"
  exec env -u MEKO_API_KEY -u MINIMAX_API_KEY -u GEMINI_API_KEY -u DATABASE_URL \
    MEKO_MODE=replay \
    "$2" -m uvicorn app.main:app --host 127.0.0.1 --port 8000
' _ "$ROOT/backend" "$VENV_PY" >"$BACKEND_LOG" 2>&1 < /dev/null &
BACKEND_PID=$!

setsid npm --prefix "$ROOT/frontend" run start -- -H 127.0.0.1 -p 3000 >"$FRONTEND_LOG" 2>&1 < /dev/null &
FRONTEND_PID=$!

wait_for_url() {
  local name="$1" url="$2" pid="$3" timeout_s="${4:-45}"
  local elapsed=0
  while [ "$elapsed" -lt "$timeout_s" ]; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "ERROR: $name process exited prematurely before becoming healthy." >&2
      return 1
    fi
    if curl -fsS "$url" >/dev/null 2>&1; then
      return 0
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  echo "ERROR: Timed out after ${timeout_s}s waiting for $name at $url" >&2
  return 1
}

wait_for_url "backend" "http://127.0.0.1:8000/api/health" "$BACKEND_PID" 45
wait_for_url "frontend" "http://127.0.0.1:3000" "$FRONTEND_PID" 45

echo "==> [4/4] Verifying /api/decisions and frontend HTTP 200..."
DECISIONS_JSON="$(curl -fsS "http://127.0.0.1:8000/api/decisions")"
"$VENV_PY" - "$DECISIONS_JSON" <<'PY'
import json
import sys

payload = json.loads(sys.argv[1])
assert payload.get("fallbackUsed") is True, f"Expected top-level fallbackUsed=True, got {payload.get('fallbackUsed')!r}"
assert payload.get("runLabel") == "Recorded Run", f"Expected top-level runLabel='Recorded Run', got {payload.get('runLabel')!r}"

decisions = payload.get("decisions", [])
assert len(decisions) >= 3, f"Expected at least 3 decisions, got {len(decisions)}"
decision_nos = [d.get("decisionNo") for d in decisions]
assert {1, 10, 13}.issubset(set(decision_nos)), f"Expected {{1, 10, 13}} subset in {decision_nos!r}"

for d in decisions:
    assert d.get("fallbackUsed") is True, f"Decision {d.get('decisionNo')} fallbackUsed != True"
    assert d.get("runLabel") == "Recorded Run", f"Decision {d.get('decisionNo')} runLabel != 'Recorded Run'"

print(f"Verified {len(decisions)} decisions {decision_nos} with fallbackUsed=True and runLabel='Recorded Run'.")
PY

FRONTEND_STATUS="$(curl -sS -o /dev/null -w "%{http_code}" "http://127.0.0.1:3000")"
if [ "$FRONTEND_STATUS" != "200" ]; then
  echo "ERROR: Expected HTTP 200 from http://127.0.0.1:3000, got $FRONTEND_STATUS" >&2
  exit 1
fi
echo "Verified http://127.0.0.1:3000 returned HTTP 200."
echo "==> Quickstart PASSED."

if [ "$SERVE_MODE" = "1" ]; then
  echo "==> Serving MEM-IMMUNE (--serve): frontend http://127.0.0.1:3000 | backend http://127.0.0.1:8000 (Ctrl-C to stop)"
  wait "$FRONTEND_PID" "$BACKEND_PID"
fi
