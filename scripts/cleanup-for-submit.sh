#!/usr/bin/env bash
# Pre-submit sanity check and optional templates/ cleanup helper (unowned harness script).
# Usage: bash scripts/cleanup-for-submit.sh [--apply] [--skip-verify]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

APPLY=0
SKIP_VERIFY=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --apply)
      APPLY=1
      shift
      ;;
    --skip-verify)
      SKIP_VERIFY=1
      shift
      ;;
    -h|--help)
      cat <<'USAGE'
Usage: bash scripts/cleanup-for-submit.sh [OPTIONS]
  --apply        Remove templates/ once docs/SPEC.md, docs/GOALS.md, and README.md exist
  --skip-verify  Skip running VERIFY_SUBMIT=1 bash scripts/verify.sh
  -h, --help     Show this help message
USAGE
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option '$1'." >&2
      exit 1
      ;;
  esac
done

errors=0
warnings=0

echo "==> Running pre-submit cleanup checks..."

# 1. Leftover kit-meta/
if [ -e "kit-meta" ]; then
  echo "ERROR: kit-meta/ is present (kit-only folder; remove before submit)." >&2
  errors=$((errors + 1))
fi

# 2. Dangling .claude/worktrees/ or extra git worktrees
if [ -d ".claude/worktrees" ] && [ -n "$(ls -A .claude/worktrees 2>/dev/null || true)" ]; then
  echo "ERROR: Dangling .claude/worktrees/ entries exist; merge and remove worktrees before submit." >&2
  errors=$((errors + 1))
fi
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  wt_count="$(git worktree list --porcelain 2>/dev/null | grep -c '^worktree ' || true)"
  if [ "${wt_count:-0}" -gt 1 ]; then
    echo "ERROR: Extra git worktrees ($wt_count total) remain attached; remove them before submit." >&2
    errors=$((errors + 1))
  fi
fi

# 3. Uncommitted working tree changes (checked before --apply modifies templates/)
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  dirty="$(git status --porcelain 2>/dev/null || true)"
  if [ -n "$dirty" ]; then
    echo "ERROR: Uncommitted changes detected in git working tree; commit or clean before submit:" >&2
    printf '%s\n' "$dirty" >&2
    errors=$((errors + 1))
  fi
fi

# 4. Stale CLAUDE.md state/template lines
if [ -f "CLAUDE.md" ] && grep -qE 'docs/[^[:space:]/`]*TEMPLATE\.md|docs/audits/|\[TBD\]' CLAUDE.md; then
  echo "WARNING: CLAUDE.md contains stale kit/template/TBD lines." >&2
  warnings=$((warnings + 1))
fi

# 5. Leftover templates/ (warn in check mode; remove on --apply once SPEC/GOALS/README exist)
if [ -d "templates" ]; then
  if [ "$APPLY" = "1" ]; then
    if [ -s "docs/SPEC.md" ] && [ -s "docs/GOALS.md" ] && [ -s "README.md" ]; then
      rm -rf templates
      echo "    Removed templates/ (docs/SPEC.md, docs/GOALS.md, and README.md exist). Commit this cleanup before final push."
    else
      echo "ERROR: --apply refuses to remove templates/ until docs/SPEC.md, docs/GOALS.md, and README.md all exist and are non-empty." >&2
      errors=$((errors + 1))
    fi
  else
    echo "WARNING: templates/ is still present (run 'bash scripts/cleanup-for-submit.sh --apply' once docs/SPEC.md, docs/GOALS.md, and README.md exist)." >&2
    warnings=$((warnings + 1))
  fi
fi

if ls docs/*-TEMPLATE.md >/dev/null 2>&1; then
  echo "WARNING: Leftover docs/*-TEMPLATE.md files found." >&2
  warnings=$((warnings + 1))
fi

if [ "$errors" -gt 0 ]; then
  echo "==> CLEANUP CHECK FAILED ($errors error(s), $warnings warning(s))" >&2
  exit 1
fi

if [ "$SKIP_VERIFY" != "1" ]; then
  VERIFY_SUBMIT=1 bash scripts/verify.sh
fi

echo "==> CLEANUP CHECK PASSED (warnings=$warnings)"
