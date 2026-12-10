#!/usr/bin/env bash
# Antigravity PreInvocation hook (0 tokens): snapshot dirty/untracked file hashes at turn start
# into "$(git rev-parse --git-dir)/agent-turn-agy.txt", so the Stop hook only judges this turn's edits.
# PreInvocation fires before every model call; capture only on the first one (invocationNum 0 or absent).
# Must print exactly `{}`: the PreInvocationHookResult schema rejects unknown keys.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PAYLOAD="$(cat)"
# Fast path: later model calls in the same turn skip the Python spawn.
if grep -Eq '"invocationNum"[[:space:]]*:[[:space:]]*[1-9]' <<<"$PAYLOAD"; then
  echo '{}'
  exit 0
fi
NUM="$(printf '%s' "$PAYLOAD" | python3 -c 'import json,sys
try:
    print(int(json.load(sys.stdin).get("invocationNum") or 0))
except Exception:
    print(0)' 2>/dev/null || echo 0)"
if [ "$NUM" = "0" ] && [ -f "$ROOT/scripts/turn-snapshot.py" ]; then
  python3 "$ROOT/scripts/turn-snapshot.py" capture agy "$ROOT" >/dev/null 2>&1 || true
fi
echo '{}'
exit 0
