#!/usr/bin/env bash
# Claude UserPromptSubmit hook: snapshot dirty/untracked file hashes at turn start
# into "$(git rev-parse --git-dir)/agent-turn-claude.txt" (works in linked worktrees).
set -uo pipefail

cat >/dev/null || true
ROOT="${CLAUDE_PROJECT_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"
[ -f "$ROOT/scripts/turn-snapshot.py" ] || exit 0
python3 "$ROOT/scripts/turn-snapshot.py" capture claude "$ROOT" || true
exit 0
