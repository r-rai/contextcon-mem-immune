#!/usr/bin/env bash
# Idempotent Hour-0 hackathon kickoff bootstrapper.
# Safe to run multiple times with the same flags: never overwrites existing SPEC.md, GOALS.md, or README.md.
# Usage: bash scripts/kickoff.sh [--format 24h|48h|multiday] [--deliverable web-live-url|deck-video-repo|cli|notebook]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FORMAT="multiday"
DELIVERABLE="web-live-url"
FORMAT_SET=0
DELIVERABLE_SET=0

usage() {
  cat <<'USAGE'
Usage: bash scripts/kickoff.sh [OPTIONS]
  --format <24h|48h|multiday>                        Event duration profile (default: multiday — 3-5 day sprint)
  --deliverable <web-live-url|deck-video-repo|cli|notebook>
                                                     Submission deliverable profile (default: web-live-url)
  -h, --help                                         Show this help message
USAGE
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --format)
      [ "$#" -ge 2 ] || { echo "ERROR: --format requires a value." >&2; exit 1; }
      FORMAT="$2"
      FORMAT_SET=1
      shift 2
      ;;
    --format=*)
      FORMAT="${1#*=}"
      FORMAT_SET=1
      shift
      ;;
    --deliverable)
      [ "$#" -ge 2 ] || { echo "ERROR: --deliverable requires a value." >&2; exit 1; }
      DELIVERABLE="$2"
      DELIVERABLE_SET=1
      shift 2
      ;;
    --deliverable=*)
      DELIVERABLE="${1#*=}"
      DELIVERABLE_SET=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown option '$1'." >&2
      usage >&2
      exit 1
      ;;
  esac
done

case "$FORMAT" in
  24h|48h|multiday) ;;
  *) echo "ERROR: Invalid --format '$FORMAT' (expected 24h, 48h, or multiday)." >&2; exit 1 ;;
esac

case "$DELIVERABLE" in
  web-live-url|deck-video-repo|cli|notebook) ;;
  *) echo "ERROR: Invalid --deliverable '$DELIVERABLE' (expected web-live-url, deck-video-repo, cli, or notebook)." >&2; exit 1 ;;
esac

# Refuse if kit-only metadata folder was copied into the event repo
if [ -e "kit-meta" ]; then
  echo "ERROR: kit-meta/ is present. Copy the kit without kit-meta (rsync -a --exclude .git --exclude kit-meta --exclude .claude/worktrees <kit>/ .) before running kickoff.sh." >&2
  exit 1
fi

# First run only: refuse Claude worktrees copied from the kit source (event repos create their own later).
if [ ! -f "docs/.kickoff-profile" ] && [ -d ".claude/worktrees" ] && [ -n "$(ls -A .claude/worktrees 2>/dev/null)" ]; then
  echo "ERROR: .claude/worktrees/ was copied from the kit source. Delete it (or re-copy with --exclude .claude/worktrees) before running kickoff.sh." >&2
  exit 1
fi

if [ ! -d "templates" ] || [ ! -f "templates/SPEC-TEMPLATE.md" ] || [ ! -f "templates/GOALS-TEMPLATE.md" ] || [ ! -f "templates/README-TEMPLATE.md" ]; then
  echo "ERROR: templates/ (SPEC/GOALS/README-TEMPLATE.md) is missing; restore it from the kit." >&2
  exit 1
fi

# Adopt recorded profile for omitted flags; refuse only when an explicit flag differs once docs/SPEC.md exists
PROFILE_FILE="docs/.kickoff-profile"
if [ -f "$PROFILE_FILE" ]; then
  prev_format="$(grep -E '^format=' "$PROFILE_FILE" | head -n1 | cut -d= -f2- || true)"
  prev_deliv="$(grep -E '^deliverable=' "$PROFILE_FILE" | head -n1 | cut -d= -f2- || true)"
  [ "$FORMAT_SET" -eq 0 ] && [ -n "$prev_format" ] && FORMAT="$prev_format"
  [ "$DELIVERABLE_SET" -eq 0 ] && [ -n "$prev_deliv" ] && DELIVERABLE="$prev_deliv"
  if [ -f "docs/SPEC.md" ] && { [ "$prev_format" != "$FORMAT" ] || [ "$prev_deliv" != "$DELIVERABLE" ]; }; then
    echo "ERROR: docs/SPEC.md already exists with profile (--format $prev_format --deliverable $prev_deliv); refusing re-run with (--format $FORMAT --deliverable $DELIVERABLE)." >&2
    exit 1
  fi
fi

echo "==> [1/6] Cleaning Windows download metadata (*:Zone.Identifier)..."
find . -name '*:Zone.Identifier' -delete 2>/dev/null || true

echo "==> [2/6] Setting executable permissions on scripts & hooks..."
chmod +x scripts/*.sh .githooks/pre-commit .githooks/commit-msg
[ -d .claude/hooks ] && chmod +x .claude/hooks/*.sh 2>/dev/null || true
[ -d .agents/hooks ] && chmod +x .agents/hooks/*.sh 2>/dev/null || true

echo "==> [3/6] Initializing git repository & enabling .githooks/..."
# The kit source is itself a git repo whose commits carry this trailer. An event folder must start
# with fresh history, so refuse to run if the kit's .git was copied (or cloned) along with the files.
KIT_MARKER="Kit-Source: hackathon-agent-kit"
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if git log --all -1 --format=%H --grep="^$KIT_MARKER" 2>/dev/null | grep -q .; then
    echo "ERROR: this folder carries the starter kit's own git history ($KIT_MARKER)." >&2
    echo "  New event folder: delete the copied .git directory and re-run kickoff.sh." >&2
    echo "  Kit source itself: kickoff.sh is for event folders; dry-run in a copy made without .git." >&2
    exit 1
  fi
else
  git init -b main
fi
git config core.hooksPath .githooks

echo "==> [4/6] Materializing working docs from templates/ (format=$FORMAT, deliverable=$DELIVERABLE)..."
mkdir -p docs
materialize_if_missing() {
  local src="$1" dst="$2"
  if [ ! -f "$dst" ]; then
    python3 - "$src" "$dst" "$FORMAT" "$DELIVERABLE" <<'PY'
import pathlib, re, sys

src, dst, fmt, deliv = sys.argv[1:5]
text = pathlib.Path(src).read_text(encoding="utf-8")

def filter_markers(content: str, kind: str, keep: str) -> str:
    pattern = re.compile(
        rf"<!--\s*{kind}:([A-Za-z0-9_-]+)\s*-->\n?(.*?)<!--\s*/{kind}:\1\s*-->\n?",
        re.DOTALL,
    )
    def repl(m):
        return m.group(2) if m.group(1) == keep else ""
    return pattern.sub(repl, content)

text = filter_markers(text, "format", fmt)
text = filter_markers(text, "profile", deliv)
text = text.replace(
    "`[24h | 48h | multiday]` · `[web-live-url | deck-video-repo | cli | notebook]`",
    f"`{fmt}` · `{deliv}`",
)
text = re.sub(r"\n{3,}", "\n\n", text)
pathlib.Path(dst).write_text(text.rstrip() + "\n", encoding="utf-8")
PY
    echo "    Created $dst"
  else
    echo "    Kept existing $dst"
  fi
}

materialize_if_missing templates/SPEC-TEMPLATE.md docs/SPEC.md
materialize_if_missing templates/GOALS-TEMPLATE.md docs/GOALS.md
materialize_if_missing templates/README-TEMPLATE.md README.md

if [ ! -f "$PROFILE_FILE" ]; then
  printf 'format=%s\ndeliverable=%s\n' "$FORMAT" "$DELIVERABLE" > "$PROFILE_FILE"
fi

echo "==> [5/6] Checking local environment prerequisites (warnings only)..."
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  if [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
    echo "    INFO: node/npm not on default PATH; hooks will source ${NVM_DIR:-$HOME/.nvm}/nvm.sh."
  else
    echo "    WARNING: node/npm not found (install Node or nvm if building a JS/TS project)." >&2
  fi
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "    WARNING: python3 not found on PATH." >&2
elif ! command -v uv >/dev/null 2>&1; then
  echo "    INFO: uv not found (optional; python3 venv fallback will be used)."
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "    INFO: docker not found (optional unless containerized CLI/service is needed)."
fi
if command -v gh >/dev/null 2>&1; then
  if ! gh auth status >/dev/null 2>&1; then
    echo "    WARNING: gh CLI is installed but not authenticated (run 'gh auth login' before CP1 remote push)." >&2
  fi
else
  echo "    INFO: gh CLI not found (optional; needed for GitHub CLI PR/repo workflows)."
fi

echo "==> [6/6] Running harness gate self-test..."
if [ "${KICKOFF_SKIP_SELFTEST:-0}" != "1" ]; then
  bash scripts/test-gate.sh
fi

cat <<'EOF'

==> KICKOFF READY
Next steps:
  1. Commit the clean harness before writing any product code:
       git add -A && git commit -m "Import agent harness (no product code)"
  2. In Antigravity (Gemini Ultra 5x):
       Run /ideation-strategist (CP0), then /grill-me to draft docs/SPEC.md + 120s storyboard.
  3. In Claude Code (Claude Pro — Opus for planning/architect/review/judging):
       Run /hooks and /usage, then invoke `architect` (Opus) once to review & freeze docs/SPEC.md + docs/GOALS.md.
EOF
