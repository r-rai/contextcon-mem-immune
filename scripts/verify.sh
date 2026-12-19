#!/usr/bin/env bash
# Universal 0-token verification gate: Antigravity Stop hook, Claude Stop hook, git pre-commit, CI.
#   bash scripts/verify.sh                      full gate (milestones, freeze, CI)
#   VERIFY_FAST=1 bash scripts/verify.sh        skips production builds (Stop hooks + pre-commit)
#   VERIFY_SECRETS_ONLY=1 bash scripts/verify.sh  runs secret scan only (docs-only Stop hooks)
#   VERIFY_SUBMIT=1 bash scripts/verify.sh      full gate + pre-submit README placeholder/asset/Verified-Metrics-artifact/env/LICENSE checks
#   Inline opt-out: append "verify:allow-placeholder" on a line to exempt intentional test regexes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
PATTERNS="scripts/secret-patterns.txt"
FAST="${VERIFY_FAST:-0}"
SUBMIT="${VERIFY_SUBMIT:-0}"
SECRETS_ONLY="${VERIFY_SECRETS_ONLY:-0}"
[ "$SUBMIT" = "1" ] && FAST="0"
TOTAL_STEPS=3
[ "$SUBMIT" = "1" ] && TOTAL_STEPS=4

SKIP_DIRS=(node_modules .git .next .nuxt .svelte-kit dist build out .venv venv __pycache__ .turbo coverage .cache .claude .worktrees)
EXCLUDES=()
for d in "${SKIP_DIRS[@]}"; do EXCLUDES+=("--exclude-dir=$d"); done

# ---------------------------------------------------------------- 1. secrets
echo "==> [1/$TOTAL_STEPS] Scanning for hardcoded secrets..."
if [ ! -f "$PATTERNS" ]; then
  echo "ERROR: $PATTERNS is missing; restore it from the kit." >&2
  exit 1
fi
CLEAN_PATTERNS="$(mktemp)"
trap 'rm -f "$CLEAN_PATTERNS"' EXIT
grep -vE '^[[:space:]]*(#|$)' "$PATTERNS" > "$CLEAN_PATTERNS"
set +e
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  # Tracked files plus untracked files that are not gitignored.
  git grep -nIE --untracked -f "$CLEAN_PATTERNS" -- . ":!$PATTERNS" >&2
else
  grep -rnIE "${EXCLUDES[@]}" --exclude='.env' --exclude='.env.*' --exclude="$(basename "$PATTERNS")" \
    -f "$CLEAN_PATTERNS" . >&2
fi
rc=$?
set -e
if [ "$rc" -eq 0 ]; then
  echo "ERROR: Potential hardcoded secret found (see above). Move it to .env and ensure .env is in .gitignore." >&2
  exit 1
elif [ "$rc" -gt 1 ]; then
  echo "ERROR: Secret scan itself failed (exit $rc)." >&2
  exit 1
fi

# HANDOFF.md structural section guard (runs in secrets-only, VERIFY_FAST=1, full, and VERIFY_SUBMIT=1)
if [ -f "docs/HANDOFF.md" ]; then
  for heading in \
    "^## Current Milestone" \
    "^## Active 3-Worker Swarm Locks" \
    "^## Requests" \
    "^## Recent Decisions"; do
    if ! grep -qE "$heading" "docs/HANDOFF.md"; then
      echo "ERROR: docs/HANDOFF.md is missing required section heading matching '$heading'. Restore it instead of deleting sections." >&2
      exit 1
    fi
  done
  handoff_lines="$(wc -l < "docs/HANDOFF.md" | tr -d ' ')"
  if [ "$handoff_lines" -gt 80 ]; then
    echo "WARNING: docs/HANDOFF.md has $handoff_lines lines (>80). Move historical items to docs/AGENT-LOG.md without deleting required sections." >&2
  fi
fi

if [ "$SECRETS_ONLY" = "1" ]; then
  echo "==> VERIFY PASSED (secrets-only)"
  exit 0
fi

# ---------------------------------------------------------------- 2. placeholders
echo "==> [2/$TOTAL_STEPS] Checking placeholder strings in app source..."
DIRS=()
for d in src app frontend backend api lib server components pages seed scripts/app tests; do
  [ -e "$d" ] && DIRS+=("$d")
done
if [ -f ".verify-paths" ]; then
  while IFS= read -r vp; do
    vp="${vp%%#*}"
    vp="${vp#"${vp%%[![:space:]]*}"}"
    vp="${vp%"${vp##*[![:space:]]}"}"
    [ -n "$vp" ] && [ -e "$vp" ] && DIRS+=("$vp")
  done < ".verify-paths"
fi
if [ "${#DIRS[@]}" -gt 0 ]; then
  set +e
  ph_matches="$(grep -rnIEi "${EXCLUDES[@]}" --exclude-dir=fixtures --exclude='*fixture*' \
    "([\"'\`](asdf|foo|test123|changeme|your_api_key|your-api-key|insert_key_here)[\"'\`]|lorem ipsum|(john|jane)[[:space:]]+doe|user@example\.com|todo:[[:space:]]*implement)" \
    "${DIRS[@]}" 2>&1)"
  rc=$?
  set -e
  if [ "$rc" -gt 1 ]; then
    printf '%s\n' "$ph_matches" >&2
    echo "ERROR: Placeholder scan itself failed (exit $rc)." >&2
    exit 1
  elif [ "$rc" -eq 0 ]; then
    ph_filtered="$(printf '%s\n' "$ph_matches" | grep -vF 'verify:allow-placeholder' || true)"
    if [ -n "$ph_filtered" ]; then
      printf '%s\n' "$ph_filtered" >&2
      echo "ERROR: Placeholder demo data detected. Replace with realistic fixtures from seed/demo-data.json." >&2
      exit 1
    fi
  fi
fi

# ---------------------------------------------------------------- 3. stack checks
echo "==> [3/$TOTAL_STEPS] Running stack lint / format / typecheck / build / smoke tests (fast=$FAST)..."

# Worktree fallback root (when running inside `git worktree add` without local .venv / node_modules)
MAIN_ROOT=""
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  common_dir="$(git rev-parse --git-common-dir 2>/dev/null || true)"
  if [ -n "$common_dir" ]; then
    common_abs="$(cd "$common_dir" 2>/dev/null && pwd || true)"
    if [ -n "$common_abs" ] && [ "$(basename "$common_abs")" = ".git" ]; then
      candidate_root="$(dirname "$common_abs")"
      [ "$candidate_root" != "$ROOT" ] && MAIN_ROOT="$candidate_root"
    fi
  fi
fi

# Ensure node/npm is visible in non-interactive hook shells
if [ -n "${NODE_BIN:-}" ] && [ -d "$NODE_BIN" ]; then
  export PATH="$NODE_BIN:$PATH"
elif ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  NVM_SCRIPT="${NVM_DIR:-$HOME/.nvm}/nvm.sh"
  if [ -s "$NVM_SCRIPT" ]; then
    set +u
    # shellcheck disable=SC1090
    . "$NVM_SCRIPT" >/dev/null 2>&1 || true
    set -u
  fi
fi

has_script() {
  if command -v node >/dev/null 2>&1; then
    (cd "$1" && node -e 'const s=(require("./package.json").scripts||{});process.exit(s[process.argv[1]]?0:1)' "$2")
  else
    python3 -c 'import json,sys;sys.exit(0 if json.load(open(sys.argv[1])).get("scripts",{}).get(sys.argv[2]) else 1)' "$1/package.json" "$2"
  fi
}

run_node_script() {
  local dir="$1" script="$2"
  local extra_path=""
  if [ -n "$MAIN_ROOT" ]; then
    [ -d "$MAIN_ROOT/$dir/node_modules/.bin" ] && extra_path="$MAIN_ROOT/$dir/node_modules/.bin:"
    [ -d "$MAIN_ROOT/node_modules/.bin" ] && extra_path="${extra_path}$MAIN_ROOT/node_modules/.bin:"
  fi
  if [ -f "$dir/pnpm-lock.yaml" ] || { [ "$dir" != "." ] && [ -f "pnpm-lock.yaml" ]; }; then
    if command -v pnpm >/dev/null 2>&1; then (cd "$dir" && PATH="${extra_path}$PATH" pnpm --silent run "$script"); return; fi
  fi
  if [ -f "$dir/bun.lock" ] || [ -f "$dir/bun.lockb" ] || { [ "$dir" != "." ] && { [ -f "bun.lock" ] || [ -f "bun.lockb" ]; }; }; then
    if command -v bun >/dev/null 2>&1; then (cd "$dir" && PATH="${extra_path}$PATH" bun run --silent "$script"); return; fi
  fi
  if [ -f "$dir/yarn.lock" ] || { [ "$dir" != "." ] && [ -f "yarn.lock" ]; }; then
    if command -v yarn >/dev/null 2>&1; then (cd "$dir" && PATH="${extra_path}$PATH" yarn --silent run "$script"); return; fi
  fi
  if command -v npm >/dev/null 2>&1; then
    (cd "$dir" && PATH="${extra_path}$PATH" npm run --silent "$script")
    return
  fi
  echo "ERROR: $dir/package.json exists but no Node package manager (npm/pnpm/bun/yarn) is on PATH." >&2
  exit 1
}

# Sets PY / USE_UV for Python dir $1: its .venv, root .venv, backend/.venv (root only),
# the same under MAIN_ROOT (linked worktree), then uv (when a uv.lock exists), then python3.
pick_python() {
  local d="$1" c
  USE_UV=0
  PY=python3
  local cands=("$d/.venv/bin/python" ".venv/bin/python")
  [ "$d" = "." ] && cands+=("backend/.venv/bin/python")
  for c in "${cands[@]}"; do
    if [ -x "$c" ]; then PY="$ROOT/${c#./}"; return; fi
  done
  if [ -n "$MAIN_ROOT" ]; then
    for c in "${cands[@]}"; do
      if [ -x "$MAIN_ROOT/$c" ]; then PY="$MAIN_ROOT/${c#./}"; return; fi
    done
  fi
  if { [ -f "$d/uv.lock" ] || [ -f "uv.lock" ]; } && command -v uv >/dev/null 2>&1; then
    USE_UV=1
  fi
}

# run_pytest <run dir> <uv project dir> <extra PYTHONPATH> [pytest args...]
# Exit 5 = no tests collected yet; allowed early in the event.
run_pytest() {
  local run_dir="$1" uv_dir="$2" pp="$3" rc
  shift 3
  set +e
  if [ "$USE_UV" = "1" ]; then
    (cd "$uv_dir" && PYTHONPATH="$pp${PYTHONPATH:+:$PYTHONPATH}" uv run --with pytest pytest -q "$@")
    rc=$?
  else
    if ! "$PY" -m pytest --version >/dev/null 2>&1; then
      echo "ERROR: Python tests exist under $run_dir but pytest is not installed for $PY (pip install pytest)." >&2
      exit 1
    fi
    (cd "$run_dir" && PYTHONPATH="$pp${PYTHONPATH:+:$PYTHONPATH}" "$PY" -m pytest -q "$@")
    rc=$?
  fi
  set -e
  if [ "$rc" -ne 0 ] && [ "$rc" -ne 5 ]; then exit "$rc"; fi
}

# run_ruff <project dir> <comma-separated extend-exclude>
run_ruff() {
  local dir="$1" excl="$2"
  if [ "$USE_UV" = "1" ]; then
    (cd "$dir" && uv run --with ruff ruff check --extend-exclude "$excl" .)
    (cd "$dir" && uv run --with ruff ruff format --check --extend-exclude "$excl" .)
    return
  fi
  local ruff_bin=""
  local py_dir
  py_dir="$(dirname "$PY")"
  if [ -x "$py_dir/ruff" ]; then
    ruff_bin="$py_dir/ruff"
  elif command -v ruff >/dev/null 2>&1; then
    ruff_bin="$(command -v ruff)"
  fi
  if [ -n "$ruff_bin" ]; then
    (cd "$dir" && "$ruff_bin" check --extend-exclude "$excl" .)
    (cd "$dir" && "$ruff_bin" format --check --extend-exclude "$excl" .)
    return
  fi
  if "$PY" -m ruff --version >/dev/null 2>&1; then
    (cd "$dir" && "$PY" -m ruff check --extend-exclude "$excl" .)
    (cd "$dir" && "$PY" -m ruff format --check --extend-exclude "$excl" .)
    return
  fi
  echo "ERROR: Python project under $dir requires ruff (pip install ruff)." >&2
  exit 1
}

ran=0
for d in . frontend backend; do
  [ -d "$d" ] || continue
  if [ -f "$d/package.json" ]; then
    ran=1
    echo "--- Node project: $d"
    if has_script "$d" lint; then run_node_script "$d" lint; fi
    if has_script "$d" format:check; then run_node_script "$d" format:check; fi
    if has_script "$d" typecheck; then run_node_script "$d" typecheck; fi
    if [ "$FAST" != "1" ] && has_script "$d" build; then run_node_script "$d" build; fi
    if has_script "$d" test:smoke; then run_node_script "$d" test:smoke; fi
  fi
  if [ -f "$d/pyproject.toml" ] || [ -f "$d/requirements.txt" ]; then
    ran=1
    echo "--- Python project: $d"
    pick_python "$d"

    # Avoid scanning/testing backend/ or frontend/ twice when both root and sub-app have Python manifests.
    PRUNE_SUB=()
    IGNORE_SUB=()
    RUFF_EXCL="node_modules,.venv,venv,.git,.next,dist,build,out,.cache,.claude,.worktrees"
    if [ "$d" = "." ]; then
      for sub in backend frontend; do
        if [ -f "$sub/pyproject.toml" ] || [ -f "$sub/requirements.txt" ]; then
          PRUNE_SUB+=(-o -path "./$sub")
          IGNORE_SUB+=("--ignore=$sub")
          RUFF_EXCL="$RUFF_EXCL,$sub"
        fi
      done
    fi

    if [ "$USE_UV" = "1" ]; then
      (cd "$d" && uv run python -m compileall -q -x '(node_modules|\.venv|venv|\.git|\.cache|\.claude|\.worktrees)/' .)
    else
      "$PY" -m compileall -q -x '(node_modules|\.venv|venv|\.git|\.cache|\.claude|\.worktrees)/' "$d"
    fi

    run_ruff "$d" "$RUFF_EXCL"

    test_files="$(find "$d" \( -name node_modules -o -name .venv -o -name venv -o -name .git -o -name .cache -o -name .claude -o -name .worktrees "${PRUNE_SUB[@]}" \) -prune -o \
      -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print 2>/dev/null)"
    if [ -n "$test_files" ]; then
      extra=""
      while IFS= read -r f; do
        p="$(dirname "$f")"
        while [ "$p" != "." ] && [ "$(basename "$p")" != "tests" ]; do p="$(dirname "$p")"; done
        if [ "$(basename "$p")" = "tests" ]; then p="$(dirname "$p")"; else p="$(dirname "$f")"; fi
        case ":$extra:" in
          *":$ROOT/$p:"*) ;;
          *) extra="$extra:$ROOT/$p" ;;
        esac
      done <<<"$test_files"
      run_pytest "$d" "$d" "${extra#:}" "${IGNORE_SUB[@]}"
    fi
  fi
done

# Worker 3's root tests/ (cross-cutting contract tests) when there is no root Python manifest,
# e.g. the frontend/ + backend/ split. Uses backend's interpreter so backend imports resolve.
if [ ! -f pyproject.toml ] && [ ! -f requirements.txt ] && [ -d tests ]; then
  root_tests="$(find tests \( -name node_modules -o -name .venv -o -name venv -o -name __pycache__ -o -name fixtures \) -prune -o \
    -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print 2>/dev/null)"
  if [ -n "$root_tests" ]; then
    ran=1
    echo "--- Python tests (no root manifest): tests/"
    pick_python backend
    pp="$ROOT"
    [ -d backend ] && pp="$pp:$ROOT/backend"
    uv_dir="."
    [ -f backend/uv.lock ] && uv_dir="backend"
    run_pytest . "$uv_dir" "$pp" "$ROOT/tests"
  fi
fi
if [ "$ran" -eq 0 ]; then
  echo "No package.json / pyproject.toml / requirements.txt in ., frontend/ or backend/ (and no Python tests in tests/) yet; skipping stack checks."
fi

# ---------------------------------------------------------------- 4. pre-submit check (VERIFY_SUBMIT=1)
if [ "$SUBMIT" = "1" ]; then
  echo "==> [4/4] Running pre-submit submission readiness checks..."
  if [ ! -s "README.md" ]; then
    echo "ERROR: README.md is missing or empty." >&2
    exit 1
  fi
  python3 - <<'PY'
import re, sys, pathlib, os, subprocess


def find_placeholders(path: pathlib.Path):
    """Unfilled `[bracket]` placeholders outside fenced code blocks and HTML comments.

    Not placeholders: links `[t](u)` / `[t][r]` / `[r]:` definitions / shortcut refs, images `![`,
    task boxes `[ ]` `[x]`, footnotes `[^1]`, alerts `[!NOTE]`, indexing `arr[0]`, escaped `\\[`.
    Lines with `verify:allow-placeholder` are skipped.
    """
    text = path.read_text(encoding="utf-8", errors="ignore")
    ref_labels = {m.group(1).strip().lower() for m in re.finditer(r"(?m)^ {0,3}\[([^\]]+)\]:\s*\S", text)}
    hits, fence, in_comment = [], None, False
    for no, line in enumerate(text.splitlines(), 1):
        fm = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if fm and fm.group(1)[0] == fence[0] and len(fm.group(1)) >= len(fence):
                fence = None
            continue
        if fm:
            fence = fm.group(1)
            continue
        if "verify:allow-placeholder" in line:
            continue
        if re.search(r"<!--\s*Copied (?:to|from) ", line):
            hits.append((no, "kickoff template header comment"))
        visible, rest = "", line
        while rest:
            if in_comment:
                i = rest.find("-->")
                if i < 0:
                    break
                rest, in_comment = rest[i + 3:], False
            else:
                i = rest.find("<!--")
                if i < 0:
                    visible += rest
                    break
                visible, rest, in_comment = visible + rest[:i], rest[i + 4:], True
        for m in re.finditer(r"(?<![\w\]\\!])\[([^\[\]\n]+)\](?![(\[:])", visible):
            inner = m.group(1).strip()
            if (
                inner.lower() == "x"
                or inner[:1] in ("^", "!")
                or not re.search(r"[A-Za-z]", inner)
                or inner.lower() in ref_labels
            ):
                continue
            hits.append((no, m.group(0)))
    return hits


doc_targets = [pathlib.Path("README.md")]
if pathlib.Path("docs/DEVPOST-SUBMISSION.md").is_file():
    doc_targets.append(pathlib.Path("docs/DEVPOST-SUBMISSION.md"))
ph_hits = [(str(p), no, tok) for p in doc_targets for no, tok in find_placeholders(p)]
if ph_hits:
    for fname, no, tok in ph_hits:
        sys.stderr.write(f"{fname}:{no}: {tok}\n")
    sys.stderr.write(
        f"ERROR: Unfilled template placeholders remain in {', '.join(str(p) for p in doc_targets)} (see above). "
        "Fill them, or append 'verify:allow-placeholder' to a line that is intentionally bracketed.\n"
    )
    sys.exit(1)


readme = pathlib.Path("README.md").read_text(encoding="utf-8")
missing = []
for m in re.finditer(r'!\[[^\]]*\]\(([^)]+)\)', readme):
    target = m.group(1).strip().split()[0]
    if target.startswith(("http://", "https://", "data:")):
        continue
    p = pathlib.Path(target)
    if not p.is_file() or p.stat().st_size == 0:
        missing.append(target)
if missing:
    sys.stderr.write(f"ERROR: README.md references missing or empty local images: {', '.join(missing)}\n")
    sys.exit(1)

# Evidence integrity: every `## Verified Metrics` row must cite a committed, non-empty artifact.
in_git = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], capture_output=True).returncode == 0
metric_errors, metric_warnings = [], []
in_section, header_seen, artifact_col = False, False, None
for no, line in enumerate(readme.splitlines(), 1):
    if re.match(r"^#{1,6}\s", line):
        in_section = bool(re.match(r"^#{1,6}\s+Verified Metrics\b", line, re.IGNORECASE))
        header_seen, artifact_col = False, None
        continue
    if not in_section or not line.strip().startswith("|"):
        continue
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if not header_seen:
        header_seen = True
        artifact_col = next((i for i, c in enumerate(cells) if "artifact" in c.lower()), None)
        continue
    if all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c) or artifact_col is None:
        continue
    cell = cells[artifact_col] if artifact_col < len(cells) else ""
    targets = re.findall(r"`([^`]+)`", cell) or ([cell] if cell else [])
    if not targets:
        metric_errors.append(f"README.md:{no}: Verified Metrics row has no artifact path")
    for t in targets:
        t = re.sub(r"(?::\d+(?:-\d+)?|#.*)$", "", t.strip())
        if re.match(r"^[a-z][a-z0-9+.-]*://", t, re.IGNORECASE):
            continue
        tp = pathlib.Path(t)
        if not tp.exists() or (tp.is_file() and tp.stat().st_size == 0) or (tp.is_dir() and not any(tp.iterdir())):
            metric_errors.append(f"README.md:{no}: artifact '{t}' is missing or empty")
        elif in_git and subprocess.run(["git", "check-ignore", "-q", t]).returncode == 0:
            metric_errors.append(f"README.md:{no}: artifact '{t}' is gitignored, so judges cannot see it")
        elif in_git and subprocess.run(["git", "ls-files", "--error-unmatch", t], capture_output=True).returncode != 0:
            metric_warnings.append(f"README.md:{no}: artifact '{t}' is not committed yet")
for w in metric_warnings:
    sys.stderr.write(f"WARNING: {w}\n")
if metric_errors:
    sys.stderr.write("\n".join(f"ERROR: {e}" for e in metric_errors) + "\n")
    sys.exit(1)

if not pathlib.Path("scripts/quickstart.sh").is_file():
    sys.stderr.write(
        "WARNING: scripts/quickstart.sh is missing, so the CI quickstart job is skipped. "
        "Confirm the README Quickstart passed the CP3 fresh-clone dry run in /tmp/fresh-check.\n"
    )

# Root LICENSE check when README.md or docs/SPEC.md declares an open-source license
license_pattern = re.compile(
    r"(?im)^(?:#+\s*License\b|\*\*License:?\*\*|License:|Licensed under\b|.*?\breleased under the\b)[\s\S]{0,160}\b(MIT|Apache[- ]2\.0|Apache License|GPLv?[23]|GPL[- ]?[23]\.0|GNU General Public License|BSD[- ]?[23]-Clause|ISC|MPL[- ]?2\.0)\b"
)
declares_oss = False
for doc in (pathlib.Path("README.md"), pathlib.Path("docs/SPEC.md")):
    if doc.is_file():
        txt = doc.read_text(encoding="utf-8", errors="ignore")
        if license_pattern.search(txt):
            declares_oss = True
            break
if declares_oss:
    has_license = any(
        pathlib.Path(name).is_file() and pathlib.Path(name).stat().st_size > 0
        for name in ("LICENSE", "LICENSE.md", "LICENSE.txt")
    )
    if not has_license:
        sys.stderr.write("ERROR: README.md or docs/SPEC.md declares an open-source license, but root LICENSE is missing.\n")
        sys.exit(1)

# .env.example parity check (warn by default, fail if VERIFY_ENV_STRICT=1)
allowlist = set()
for af in (pathlib.Path("scripts/env-parity-allowlist.txt"), pathlib.Path(".verify-env-allowlist")):
    if af.is_file():
        for line in af.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.split("#", 1)[0].strip()
            if line:
                allowlist.add(line)

documented = set()
env_example = pathlib.Path(".env.example")
if env_example.is_file():
    for line in env_example.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k = line.split("=", 1)[0].strip()
        if k.startswith("export "):
            k = k[7:].strip()
        if k:
            documented.add(k)

skip_dirs = {"node_modules", ".git", ".next", ".nuxt", ".svelte-kit", "dist", "build", "out", ".venv", "venv", "__pycache__", ".turbo", "coverage", ".cache", ".claude", ".worktrees", "tests", "fixtures"}
scan_roots = ["src", "app", "frontend", "backend", "api", "lib", "server", "components", "pages", "scripts/app"]
code_exts = {".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", ".vue", ".svelte", ".astro"}
env_patterns = [
    re.compile(r"\bos\.getenv\(\s*['\"]([A-Z][A-Z0-9_]{1,})['\"]"),
    re.compile(r"\bos\.environ(?:\.get)?[\[(]\s*['\"]([A-Z][A-Z0-9_]{1,})['\"]"),
    re.compile(r"\bprocess\.env\.([A-Z][A-Z0-9_]{1,})\b"),
    re.compile(r"\bprocess\.env\[['\"]([A-Z][A-Z0-9_]{1,})['\"]\]"),
    re.compile(r"\bimport\.meta\.env\.([A-Z][A-Z0-9_]{1,})\b"),
    re.compile(r"\bimport\.meta\.env\[['\"]([A-Z][A-Z0-9_]{1,})['\"]\]"),
]
referenced = set()
for sr in scan_roots:
    p = pathlib.Path(sr)
    if not p.is_dir():
        continue
    for dirpath, dirnames, filenames in os.walk(p):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for fn in filenames:
            fp = pathlib.Path(dirpath) / fn
            if fp.suffix not in code_exts or "fixture" in fn.lower():
                continue
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            for pat in env_patterns:
                referenced.update(pat.findall(txt))

missing_env = sorted(v for v in referenced if v not in documented and v not in allowlist)
if missing_env:
    msg = f".env.example is missing referenced env vars: {', '.join(missing_env)}"
    if os.environ.get("VERIFY_ENV_STRICT") == "1":
        sys.stderr.write(f"ERROR: {msg}\n")
        sys.exit(1)
    else:
        sys.stderr.write(f"WARNING: {msg}\n")
PY
fi

echo "==> VERIFY PASSED"
