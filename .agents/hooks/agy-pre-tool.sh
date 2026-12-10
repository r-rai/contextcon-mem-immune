#!/usr/bin/env bash
# Deterministic Antigravity PreToolUse guard (0 tokens). Outputs JSON decision on stdout.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PROJECT_ROOT="$ROOT" exec python3 "$ROOT/scripts/guard-check.py" --mode agy
