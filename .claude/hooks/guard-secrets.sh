#!/usr/bin/env bash
# Deterministic Claude Code PreToolUse guard (0 tokens). Exit 2 blocks the tool call.
set -uo pipefail

ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
PATTERNS="$ROOT/scripts/secret-patterns.txt"

if command -v python3 >/dev/null 2>&1 && [ -f "$ROOT/scripts/guard-check.py" ]; then
  PROJECT_ROOT="$ROOT" exec python3 "$ROOT/scripts/guard-check.py" --mode claude
fi

# Minimal fallback if python3 is unavailable
PAYLOAD="$(cat)"
if [ ! -f "$PATTERNS" ]; then
  echo "BLOCKED: $PATTERNS is missing, so the secret guard cannot run." >&2
  exit 2
fi
CLEAN_PATTERNS="$(mktemp)"
trap 'rm -f "$CLEAN_PATTERNS"' EXIT
grep -vE '^[[:space:]]*(#|$)' "$PATTERNS" > "$CLEAN_PATTERNS"
if grep -Eq -f "$CLEAN_PATTERNS" <<<"$PAYLOAD"; then
  echo "BLOCKED: Potential hardcoded API key or secret detected. Use .env and reference environment variables." >&2
  exit 2
fi
exit 0
