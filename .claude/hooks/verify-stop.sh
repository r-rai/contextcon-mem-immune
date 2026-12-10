#!/usr/bin/env bash
# Deterministic Stop hook (0 tokens). Runs the FAST gate (or secrets-only on docs-only/no-change turns).
# Blocks with exit 2 + stderr (no hand-built JSON). Skips on the retry after a block
# so one external failure costs Claude at most one extra turn.
set -uo pipefail

PAYLOAD="$(cat)"
ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
cd "$ROOT" || exit 0

if grep -q '"stop_hook_active"[[:space:]]*:[[:space:]]*true' <<<"$PAYLOAD"; then
  exit 0
fi

if [ ! -f scripts/verify.sh ]; then
  echo "scripts/verify.sh is missing; restore it from the kit." >&2
  exit 2
fi

has_manifest=0
for d in . frontend backend; do
  if [ -f "$d/package.json" ] || [ -f "$d/pyproject.toml" ] || [ -f "$d/requirements.txt" ]; then
    has_manifest=1
  fi
done

turn_mode="no-git"
if [ -f scripts/turn-snapshot.py ]; then
  turn_mode="$(python3 scripts/turn-snapshot.py classify claude "$ROOT" 2>/dev/null || echo "no-git")"
fi

if [ "$turn_mode" = "none" ] || [ "$turn_mode" = "docs" ] || [ "$has_manifest" -eq 0 ]; then
  if ! OUTPUT="$(VERIFY_SECRETS_ONLY=1 bash scripts/verify.sh 2>&1)"; then
    {
      echo "Secret scan failed (VERIFY_SECRETS_ONLY=1 bash scripts/verify.sh)."
      printf '%s\n' "$OUTPUT" | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | tail -n 25
    } >&2
    exit 2
  fi
  exit 0
fi

if ! OUTPUT="$(VERIFY_FAST=1 bash scripts/verify.sh 2>&1)"; then
  {
    echo "Verification gate failed (VERIFY_FAST=1 bash scripts/verify.sh)."
    echo "If you caused it, fix it. If it comes from Antigravity's in-progress work, log it in docs/HANDOFF.md and stop; do not fix it."
    printf '%s\n' "$OUTPUT" | sed 's/\x1b\[[0-9;]*[A-Za-z]//g' | tail -n 25
  } >&2
  exit 2
fi

exit 0
