#!/usr/bin/env bash
# Self-test for the kit's 0-token gates: scripts/verify.sh, scripts/guard-check.py,
# Claude hooks (.claude/hooks/*), Antigravity hooks (.agents/hooks/*), .githooks/pre-commit, and kickoff.sh.
# Fake keys & cloud DB URLs are assembled dynamically so this file never contains a secret literal.
set -uo pipefail

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
W="$(mktemp -d)"
trap 'rm -rf "$W"' EXIT

mkdir -p "$W/bin"
if ! command -v npm >/dev/null 2>&1; then
  cat > "$W/bin/npm" <<'EOF'
#!/usr/bin/env bash
[ "$1" = run ] || exit 1; shift; [ "${1:-}" = --silent ] && shift
cmd=$(python3 -c 'import json,sys;print(json.load(open("package.json"))["scripts"][sys.argv[1]])' "$1") || exit 1
sh -c "$cmd"
EOF
  chmod +x "$W/bin/npm"
fi

# Always put a lightweight pnpm stub in $W/bin if pnpm isn't installed so lockfile routing is tested.
if ! command -v pnpm >/dev/null 2>&1; then
  cat > "$W/bin/pnpm" <<'EOF'
#!/usr/bin/env bash
[ "${1:-}" = --silent ] && shift
[ "${1:-}" = run ] && shift
cmd=$(python3 -c 'import json,sys;print(json.load(open("package.json"))["scripts"][sys.argv[1]])' "$1") || exit 1
PNPM_USED=1 sh -c "$cmd"
EOF
  chmod +x "$W/bin/pnpm"
fi
export PATH="$W/bin:$PATH"

rep() { printf "%${2}s" | tr ' ' "$1"; }
hexrep() { printf "%${2}s" | tr ' ' "$1"; }
pass=0; fail=0
check() { if [ "$2" = "$3" ]; then echo "PASS  $1"; pass=$((pass+1)); else echo "FAIL  $1 (got '$2', want '$3')"; fail=$((fail+1)); fi; }

# ------------------------------------------------------------------ kit structure & JSON schemas
python3 -c "import json;json.load(open('$KIT/.claude/settings.json'))" 2>/dev/null; check ".claude/settings.json is valid JSON" "$?" 0
python3 -c "import json;json.load(open('$KIT/.agents/hooks.json'))" 2>/dev/null; check ".agents/hooks.json is valid JSON" "$?" 0
python3 -c "import json;json.load(open('$KIT/.agents/permissions-recommended.json'))" 2>/dev/null; check ".agents/permissions-recommended.json is valid JSON" "$?" 0
[ -s "$KIT/GEMINI.md" ]; check "GEMINI.md exists and is non-empty" "$?" 0
[ -s "$KIT/CLAUDE.md" ]; check "CLAUDE.md exists and is non-empty" "$?" 0
[ ! -d "$KIT/.agent" ]; check "legacy .agent/ directory removed" "$?" 0
grep -q '^model:[[:space:]]*opus$' "$KIT/.claude/agents/architect.md"; check "architect subagent uses model: opus" "$?" 0
grep -q '^model:[[:space:]]*opus$' "$KIT/.claude/agents/judge-auditor.md"; check "judge-auditor subagent uses model: opus" "$?" 0
grep -q '^model:[[:space:]]*opus$' "$KIT/.claude/agents/reviewer.md"; check "reviewer subagent uses model: opus" "$?" 0
[ ! -e "$KIT/.claude/agents/surgical-debugger.md" ]; check "retired surgical-debugger subagent removed" "$?" 0
grep -q 'agy-turn-start\.sh' "$KIT/.agents/hooks.json" && [ -x "$KIT/.agents/hooks/agy-turn-start.sh" ]
check "PreInvocation hook agy-turn-start.sh configured and executable" "$?" 0
for s in ideation-strategist backend-engineer frontend-engineer design-specialist sponsor-integrator qa-browser-tester presentation-producer architect reviewer judge-auditor; do
  [ -s "$KIT/.agents/skills/$s/SKILL.md" ] && grep -q "^name: $s$" "$KIT/.agents/skills/$s/SKILL.md"
  check ".agents/skills/$s/SKILL.md valid" "$?" 0
  [ -d "$KIT/.claude/skills/$s" ] && [ -L "$KIT/.claude/skills/$s/SKILL.md" ] && [ -s "$KIT/.claude/skills/$s/SKILL.md" ]
  check ".claude/skills/$s/SKILL.md symlink resolves" "$?" 0
done

# ------------------------------------------------------------------ Claude guard-secrets.sh
G="$KIT/.claude/hooks/guard-secrets.sh"
guard() { printf '%s' "$1" | CLAUDE_PROJECT_DIR="$KIT" bash "$G" 2>/dev/null; echo $?; }

P1="sk-""ant-api03-$(rep B 40)"
P2="sk-""proj-$(rep A 40)"
P3="github""_pat_$(rep C 45)"
P4="sk_""live_$(rep D 30)"
P5="hf""_$(rep E 34)"
P6="AI""za$(rep F 35)"
P7="AK""IA$(rep Q 16)"
P8="gh""p_$(rep G 36)"
P9="sk-""$(rep H 48)"
P10="gsk""_$(rep J 44)"
P11="pplx""-$(rep K 42)"
P12="tvly""-dev-$(rep L 28)"
P13="fc""-$(hexrep a 32)"
P14="r8""_$(rep M 36)"
P15="re""_$(rep N 28)"
P16="sbp""_$(hexrep b 40)"
P17="csk""-$(rep P 42)"
P18="postgresql://neondb_owner:npg_""SecretPass99@ep-cool-sky.neon.tech/neondb"

for k in "$P1" "$P2" "$P3" "$P4" "$P5" "$P6" "$P7" "$P8" "$P9" "$P10" "$P11" "$P12" "$P13" "$P14" "$P15" "$P16" "$P17" "$P18"; do
  check "claude guard blocks ${k:0:12}..." "$(guard "{\"content\":\"KEY=$k\"}")" 2
done
check "claude guard blocks key after JSON-escaped newline" "$(guard "{\"content\":\"a\\n$P9\"}")" 2
check "claude guard blocks key in 300KB payload" "$(guard "{\"content\":\"$P7 $(rep x 300000)\"}")" 2
check "claude guard allows id ending in s-k-dash" "$(guard "{\"content\":\"ta""sk-$(rep a 40)\"}")" 0
check "claude guard allows env-var reference" "$(guard '{"content":"const apiKey = process.env.ANTHROPIC_API_KEY"}')" 0
check "claude guard allows localhost DB URL" "$(guard '{"content":"postgresql://postgres:postgres@localhost:5432/dev"}')" 0
check "claude guard allows env-templated cloud DB URL" "$(guard '{"content":"postgresql://user:${DB_PASS}@ep-x.neon.tech/db"}')" 0

# Secret-scan scoping: outer prompt/context ignored, tool arguments & raw payloads blocked
check "claude guard allows key-shaped text in outer prompt when tool_input is clean" \
  "$(guard "{\"prompt\":\"$P1\",\"tool_input\":{\"command\":\"ls -la\"}}")" 0
check "claude guard blocks secret in Bash tool_input.command" \
  "$(guard "{\"prompt\":\"clean\",\"tool_input\":{\"command\":\"echo $P1\"}}")" 2
check "claude guard blocks secret in Write tool_input.content" \
  "$(guard "{\"tool_input\":{\"file_path\":\"src/a.ts\",\"content\":\"$P1\"}}")" 2
check "claude guard blocks secret in Edit tool_input.new_string" \
  "$(guard "{\"tool_input\":{\"file_path\":\"src/a.ts\",\"old_string\":\"a\",\"new_string\":\"$P1\"}}")" 2
check "claude guard blocks secret in raw non-envelope payload" \
  "$(guard "KEY=$P1")" 2

guard_cmd() {
  python3 -c 'import json,sys;print(json.dumps({"tool_input":{"command":sys.argv[1]}}))' "$1" | CLAUDE_PROJECT_DIR="$KIT" bash "$G" 2>/dev/null
  echo $?
}

# Destructive git/rm, hook bypass, and .env snooping
for bad in \
  'git push --force origin main' \
  'git push -f origin main' \
  'git reset --hard origin/main' \
  'rm -rf /' \
  'rm -rf ~/' \
  'git commit --no-verify -m "wip"' \
  'git commit -nm "wip"' \
  'git -c core.hooksPath=/tmp commit -m "wip"' \
  'cat .env' \
  'grep SECRET .env.local' \
  'tr a-z A-Z < .env'; do
  check "claude guard blocks cmd: $bad" "$(guard_cmd "$bad")" 2
done

check "claude guard blocks direct Read of .env" "$(guard '{"tool_input":{"file_path":"/repo/.env"}}')" 2
check "claude guard allows Read of .env.example" "$(guard '{"tool_input":{"file_path":"/repo/.env.example"}}')" 0

for ok in \
  'git push origin main' \
  'git push -u origin feature-fix' \
  'git commit -m "fix -n flag handling"' \
  'git config core.hooksPath .githooks' \
  'cat .env.example' \
  'cp .env.example .env' \
  'rm -rf node_modules' \
  'rm -rf /tmp/build-cache' \
  'rm -rf ~/proj/build' \
  'git reset --hard HEAD~1'; do
  check "claude guard allows cmd: $ok" "$(guard_cmd "$ok")" 0
done

# Per-segment matching: flags in a later command or inside a commit message are not git push/commit flags
HD_COMMIT=$'git commit -m "$(cat <<\'EOF\'\nguard: stop blocking git push --force in messages\n\nAlso names -n, --no-verify, bash -c, eval and ssh.\nEOF\n)"'
HD_VAR_EXEC=$'x="$(cat <<\'EOF\'\ngit push --force origin main\nEOF\n)"\nbash -c "$x"'
check "claude guard blocks heredoc captured into a variable then run via bash -c" "$(guard_cmd "$HD_VAR_EXEC")" 2
check "claude guard blocks heredoc captured into a variable then run via eval" "$(guard_cmd "${HD_VAR_EXEC/bash -c/eval}")" 2
for ok in \
  $'git commit -m "feat: api"\ngit log -n 5' \
  'git push origin main && npx jest --forceExit' \
  'git push origin main && rm -f build.log' \
  'git commit -m "docs: block git push --force"' \
  "$HD_COMMIT"; do
  check "claude guard allows cmd: ${ok%%$'\n'*}" "$(guard_cmd "$ok")" 0
done
for bad in \
  "bash -c 'git push --force origin main'" \
  'ssh host "git push -f origin main"' \
  'git push "--force" origin main' \
  'git -C app push --force' \
  'git commit -m "wip" -n'; do
  check "claude guard blocks cmd: $bad" "$(guard_cmd "$bad")" 2
done

# Edit "find" text (Claude old_string / Antigravity Target) is not secret-scanned, so a flagged line can be removed
check "claude guard allows removing a secret via Edit old_string" \
  "$(guard "{\"tool_input\":{\"file_path\":\"src/a.ts\",\"old_string\":\"k = '$P1'\",\"new_string\":\"k = process.env.KEY\"}}")" 0
check "claude guard allows removing a secret via MultiEdit edits[].old_string" \
  "$(guard "{\"tool_input\":{\"file_path\":\"src/a.ts\",\"edits\":[{\"old_string\":\"$P1\",\"new_string\":\"x\"}]}}")" 0

# ------------------------------------------------------------------ Antigravity agy-pre-tool.sh
AGY_PRE="$KIT/.agents/hooks/agy-pre-tool.sh"
agy_pre() {
  printf '%s' "$1" | bash "$AGY_PRE" 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("decision","ERR"))'
}

check "agy pre-tool denies secret in write_file" "$(agy_pre "{\"toolCall\":{\"name\":\"write_file\",\"args\":{\"Path\":\"src/a.ts\",\"Content\":\"$P10\"}}}")" "deny"
check "agy pre-tool allows key-shaped text in outer context when toolCall args are clean" \
  "$(agy_pre "{\"context\":\"$P1\",\"toolCall\":{\"name\":\"read_file\",\"args\":{\"Path\":\"README.md\"}}}")" "allow"
check "agy pre-tool denies read_file on .env" "$(agy_pre '{"toolCall":{"name":"read_file","args":{"Path":"/repo/.env.local"}}}')" "deny"
check "agy pre-tool allows read_file on .env.example" "$(agy_pre '{"toolCall":{"name":"read_file","args":{"Path":"/repo/.env.example"}}}')" "allow"
check "agy pre-tool denies git commit --no-verify" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"git commit --no-verify -m x"}}}')" "deny"
check "agy pre-tool denies cat .env" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"cat .env"}}}')" "deny"
check "agy pre-tool asks on BypassSandbox=true" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"npm test","BypassSandbox":true}}}')" "ask"
check "agy pre-tool allows clean sandboxed run_command" "$(agy_pre '{"toolCall":{"name":"run_command","args":{"CommandLine":"npm test","BypassSandbox":false}}}')" "allow"
check "agy pre-tool allows removing a secret via edit_file Target" \
  "$(agy_pre "{\"toolCall\":{\"name\":\"edit_file\",\"args\":{\"Path\":\"src/a.ts\",\"Edits\":[{\"Target\":\"$P1\",\"Replacement\":\"process.env.KEY\"}]}}}")" "allow"
check "agy pre-tool denies a secret in edit_file Replacement" \
  "$(agy_pre "{\"toolCall\":{\"name\":\"edit_file\",\"args\":{\"Path\":\"src/a.ts\",\"Edits\":[{\"Target\":\"x\",\"Replacement\":\"$P1\"}]}}}")" "deny"

[ -s "$KIT/scripts/secret-prefixes.txt" ]; check "scripts/secret-prefixes.txt exists" "$?" 0
while IFS= read -r prefix; do
  prefix="${prefix%%#*}"
  prefix="${prefix//[[:space:]]/}"
  [ -n "$prefix" ] || continue
  syn="${prefix}$(rep B 36)"
  check "claude guard blocks prefix ${prefix}" "$(guard "{\"content\":\"KEY=$syn\"}")" 2
  check "agy pre-tool blocks prefix ${prefix}" "$(agy_pre "{\"toolCall\":{\"name\":\"write_file\",\"args\":{\"Path\":\"src/k.ts\",\"Content\":\"$syn\"}}}")" "deny"
done < "$KIT/scripts/secret-prefixes.txt"

agy_pre_cmd() {
  python3 -c 'import json,sys;print(json.dumps({"toolCall":{"name":"run_command","args":{"CommandLine":sys.argv[1],"BypassSandbox":False}}}))' "$1" | bash "$AGY_PRE" 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("decision","ERR"))'
}

# B1 heredoc checks (Claude + Antigravity)
HD_PROSE=$'cat > docs/notes.md <<\'EOF\'\ngit push --force origin main\nrm -rf /\nEOF'
HD_TEE=$'tee -a docs/notes.md <<EOF\ngit reset --hard origin/main\nEOF'
HD_SECRET="cat > docs/notes.md <<'EOF'"$'\n'"KEY=$P1"$'\nEOF'
HD_BASH=$'bash <<\'EOF\'\ngit push --force origin main\nEOF'
HD_SH=$'sh <<EOF\nrm -rf /\nEOF'
HD_PY=$'python3 - <<EOF\n# git push --force origin main\nEOF'
HD_SSH=$'ssh host <<EOF\ngit push -f origin main\nEOF'
HD_PIPE=$'cat <<EOF | bash\ngit push --force origin main\nEOF'
HD_HERESTR=$'cat > /tmp/x <<< hi\ngit push --force origin main'

check "claude guard allows prose in cat > heredoc" "$(guard_cmd "$HD_PROSE")" 0
check "agy pre-tool allows prose in cat > heredoc" "$(agy_pre_cmd "$HD_PROSE")" "allow"
check "claude guard allows prose in tee heredoc" "$(guard_cmd "$HD_TEE")" 0
check "agy pre-tool allows prose in tee heredoc" "$(agy_pre_cmd "$HD_TEE")" "allow"
check "claude guard blocks secret inside cat > heredoc" "$(guard_cmd "$HD_SECRET")" 2
check "agy pre-tool blocks secret inside cat > heredoc" "$(agy_pre_cmd "$HD_SECRET")" "deny"
check "claude guard blocks git push --force inside bash heredoc" "$(guard_cmd "$HD_BASH")" 2
check "agy pre-tool blocks git push --force inside bash heredoc" "$(agy_pre_cmd "$HD_BASH")" "deny"
check "claude guard blocks rm -rf / inside sh heredoc" "$(guard_cmd "$HD_SH")" 2
check "claude guard blocks dangerous cmd inside python3 heredoc" "$(guard_cmd "$HD_PY")" 2
check "claude guard blocks dangerous cmd inside ssh heredoc" "$(guard_cmd "$HD_SSH")" 2
check "claude guard blocks piped cat heredoc to bash" "$(guard_cmd "$HD_PIPE")" 2
check "agy pre-tool blocks piped cat heredoc to bash" "$(agy_pre_cmd "$HD_PIPE")" "deny"
check "claude guard blocks cmd after here-string <<< hi" "$(guard_cmd "$HD_HERESTR")" 2
check "agy pre-tool blocks cmd after here-string <<< hi" "$(agy_pre_cmd "$HD_HERESTR")" "deny"
check "agy pre-tool blocks heredoc captured into a variable then run via bash -c" "$(agy_pre_cmd "$HD_VAR_EXEC")" "deny"

# B2 .githooks deletion protection (block delete only, allow edits/chmod)
for del in 'rm .githooks/commit-msg' 'rm -rf .githooks' 'git rm .githooks/pre-commit' 'rm ".githooks/commit-msg"'; do
  check "claude guard blocks deletion: $del" "$(guard_cmd "$del")" 2
  check "agy pre-tool blocks deletion: $del" "$(agy_pre_cmd "$del")" "deny"
done
check "claude guard allows chmod +x .githooks/commit-msg" "$(guard_cmd 'chmod +x .githooks/commit-msg')" 0

# ------------------------------------------------------------------ verify.sh
setup() {
  rm -rf "$W/r"; mkdir -p "$W/r"
  # Never copy attached Claude worktrees (full checkouts under .claude/worktrees/) into the sandbox.
  local paths=(./scripts ./.claude ./.agents ./.githooks ./docs ./.gitignore ./GEMINI.md ./CLAUDE.md)
  [ -d "$KIT/templates" ] && paths+=(./templates)
  (cd "$KIT" && tar cf - --exclude='./.claude/worktrees' "${paths[@]}") | (cd "$W/r" && tar xf -)
  rm -rf "$W/r/docs/assets" "$W/r/docs/SPEC.md" "$W/r/docs/GOALS.md" "$W/r/docs/.kickoff-profile" "$W/r/scripts/quickstart.sh" "$W/r/scripts/app"
  cd "$W/r"
}
v() { bash scripts/verify.sh >/dev/null 2>&1; echo $?; }

setup; mkdir src; echo 'const x = "asdf";' > src/a.ts
check "placeholder 'asdf' in src/ fails" "$(v)" 1
setup; mkdir backend; echo "name = 'foo'" > backend/a.py
check "single-quoted 'foo' in backend/ fails" "$(v)" 1
setup; mkdir src; echo 'const user = "John Doe";' > src/a.ts
check "placeholder 'John Doe' in src/ fails" "$(v)" 1
setup; mkdir src; echo 'const email = "user@example.com";' > src/a.ts
check "placeholder 'user@example.com' in src/ fails" "$(v)" 1
setup; mkdir src; echo 'const chartType = "bar"; const city = "Bengaluru";' > src/a.ts
check "legitimate chart type 'bar' and clean source passes" "$(v)" 0
setup; git init -q .; mkdir lib; echo "k = \"$P1\"" > lib/x.ts
check "secret in untracked file (git) fails" "$(v)" 1
setup; git init -q .; mkdir lib; echo "db = \"$P18\"" > lib/db.ts
check "cloud DB URL secret in untracked file (git grep ERE) fails" "$(v)" 1
setup; git init -q .; echo "ANTHROPIC_API_KEY=$P1" > .env
check ".env with key is ignored via .gitignore" "$(v)" 0
setup; echo "ANTHROPIC_API_KEY=$P1" > .env
check ".env skipped outside git" "$(v)" 0
setup; echo "x = '$P2'" > leak.py
check "secret outside git fails" "$(v)" 1
setup; git init -q .; grep -E '^[[:space:]]*#' "$KIT/scripts/secret-patterns.txt" > docs/notes.md
check "secret-patterns.txt comment text does not fail verify.sh inside git" "$(v)" 0
setup; grep -E '^[[:space:]]*#' "$KIT/scripts/secret-patterns.txt" > docs/notes.md
check "secret-patterns.txt comment text does not fail verify.sh outside git" "$(v)" 0
setup; mkdir frontend; echo '{"scripts":{"typecheck":"exit 1"}}' > frontend/package.json
check "frontend/ manifest: failing typecheck fails" "$(v)" 1
setup; touch pnpm-lock.yaml; echo '{"scripts":{"test:smoke":"exit 0"}}' > package.json
check "pnpm-lock.yaml routes cleanly through pnpm" "$(v)" 0
setup; echo '{"scripts":{"build":"exit 1","test:smoke":"exit 0"}}' > package.json
check "full mode runs build" "$(v)" 1
check "VERIFY_FAST=1 skips build" "$(VERIFY_FAST=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0
setup; echo '{"scripts":{"lint":"exit 1"}}' > package.json
check "node lint script failing fails verify.sh" "$(v)" 1
check "VERIFY_FAST=1 runs node lint script (failing fails)" "$(VERIFY_FAST=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
setup; echo '{"scripts":{"lint":"exit 0","format:check":"exit 1"}}' > package.json
check "node format:check script failing fails verify.sh" "$(v)" 1
check "VERIFY_FAST=1 runs node format:check script (failing fails)" "$(VERIFY_FAST=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
setup; echo '{"scripts":{"lint":"exit 0","format:check":"exit 0"}}' > package.json
check "node passing lint and format:check passes verify.sh" "$(v)" 0
setup; mkdir backend; touch backend/requirements.txt; echo 'def f(:' > backend/app.py
check "python syntax error in backend/ fails" "$(v)" 1
setup; mkdir backend; touch backend/requirements.txt; printf 'import os\n\nx = 1\n' > backend/app.py
check "python ruff lint error (unused import) in backend/ fails" "$(v)" 1
setup; mkdir backend; touch backend/requirements.txt; printf 'x=1+2\n' > backend/app.py
check "python ruff format error in backend/ fails" "$(v)" 1
setup; mkdir backend; touch backend/requirements.txt; printf 'x = 1 + 2\n' > backend/app.py
check "python clean formatted file in backend/ passes ruff checks" "$(v)" 0
check "VERIFY_FAST=1 passes clean python file with ruff" "$(VERIFY_FAST=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0
setup; touch requirements.txt; mkdir -p backend/tests; printf 'def test_x():\n    assert False\n' > backend/tests/test_x.py
check "root python project with failing (or unrunnable) nested tests fails" "$(v)" 1
PYTEST_BIN="python3"
[ -x "$KIT/.venv/bin/python" ] && PYTEST_BIN="$KIT/.venv/bin/python"
if "$PYTEST_BIN" -m pytest --version >/dev/null 2>&1; then
  setup; touch requirements.txt; mkdir -p backend/app backend/tests; touch backend/app/__init__.py
  printf 'def health():\n    return {"ok": True}\n' > backend/app/main.py
  printf 'from app.main import health\n\n\ndef test_h():\n    assert health()["ok"]\n' > backend/tests/test_smoke.py
  check "pytest: backend/tests can import app from a root project" "$(v)" 0
else
  echo "SKIP  pytest not installed: nested-import pass case (CI runs it)"
fi

# Worker 3's root tests/ run even without a root Python manifest (frontend/ + backend/ split)
setup; mkdir tests; printf 'def test_contract():\n    assert False\n' > tests/test_contract.py
check "root tests/ without any Python manifest still run (failing test fails)" "$(v)" 1
setup; mkdir -p backend tests frontend; touch backend/requirements.txt; echo '{}' > frontend/package.json
printf 'def test_contract():\n    assert False\n' > tests/test_contract.py
check "root tests/ run in frontend/ + backend/ split (failing test fails)" "$(v)" 1
if "$PYTEST_BIN" -m pytest --version >/dev/null 2>&1; then
  PYDIR="$(dirname "$PYTEST_BIN")"
  setup; mkdir -p backend/app backend/tests tests; touch backend/requirements.txt backend/app/__init__.py
  printf 'def health():\n    return {"ok": True}\n' > backend/app/main.py
  printf 'from app.main import health\n\n\ndef test_contract():\n    assert health()["ok"]\n' > tests/test_contract.py
  check "pytest: root tests/ import backend app without a root manifest" "$(PATH="$PYDIR:$PATH" v)" 0
  setup; printf '[tool.ruff]\ntarget-version = "py312"\n' > pyproject.toml
  mkdir -p backend/tests tests; touch backend/requirements.txt
  printf 'import pathlib\n\n\ndef test_once():\n    with open(pathlib.Path(__file__).parent / "runs.log", "a") as f:\n        f.write("x\\n")\n' > backend/tests/test_once.py
  printf 'def test_root():\n    assert True\n' > tests/test_root.py
  PATH="$PYDIR:$PATH" v >/dev/null
  check "pytest: root tool-only pyproject does not re-run backend/tests" "$(wc -l < backend/tests/runs.log | tr -d ' ')" 1
else
  echo "SKIP  pytest not installed: root tests/ pass cases (CI runs them)"
fi

# Placeholder path rules (Fix #1): scripts/app/ scanned, tests/fixtures/ excluded, .verify-paths respected
setup; mkdir -p scripts/app; echo 'const x = "asdf";' > scripts/app/seed.ts
check "placeholder in scripts/app/ fails" "$(v)" 1
setup; mkdir -p tests/fixtures; echo 'const x = "asdf";' > tests/fixtures/sample.ts
check "placeholder in tests/fixtures/ is excluded" "$(v)" 0
setup; mkdir -p tests; echo 'const re = "asdf"; // verify:allow-placeholder' > tests/test_re.ts
check "verify:allow-placeholder exempts line in tests/" "$(v)" 0
setup; mkdir -p tests; echo 'const bad = "asdf";' > tests/test_bad.ts
check "placeholder without verify:allow-placeholder in tests/ fails" "$(v)" 1
setup; mkdir -p custom_dir; echo 'const x = "asdf";' > custom_dir/a.ts; echo 'custom_dir' > .verify-paths
check "placeholder in .verify-paths custom dir fails" "$(v)" 1

# .cache / .claude / .worktrees pruned from placeholder & python compileall scans
setup; touch requirements.txt
mkdir -p .cache .claude .worktrees src
echo 'def broken(:' > .cache/bad.py
echo 'def broken(:' > .claude/bad.py
echo 'def broken(:' > .worktrees/bad.py
echo 'const x = "asdf";' > .cache/a.ts
check ".cache/.claude/.worktrees pruned from compileall & placeholder scan" "$(v)" 0

# Linked git worktree .venv fallback
setup; git init -q .; touch requirements.txt; echo 'print("ok")' > app.py
mkdir -p .venv/bin
cat > .venv/bin/python <<'PYWRAP'
#!/usr/bin/env bash
touch "$(dirname "$0")/used_main_venv"
exec python3 "$@"
PYWRAP
chmod +x .venv/bin/python
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "init" >/dev/null 2>&1
git worktree add -q "$W/wt" -b wt-branch >/dev/null 2>&1
(cd "$W/wt" && bash scripts/verify.sh >/dev/null 2>&1)
check "linked worktree verify.sh succeeds using main .venv" "$?" 0
[ -f "$W/r/.venv/bin/used_main_venv" ]; check "linked worktree actually invoked main .venv/bin/python" "$?" 0
git worktree remove --force "$W/wt" >/dev/null 2>&1 || true

# HANDOFF.md section guard in VERIFY_FAST=1 + >80-line non-blocking warning
setup
printf '# Handoff\n\n## Current Milestone & Live Links\nok\n' > docs/HANDOFF.md
VERIFY_FAST=1 bash scripts/verify.sh >/dev/null 2>&1
check "VERIFY_FAST=1 fails when HANDOFF.md deletes required sections" "$?" 1
setup
{
  cat docs/HANDOFF.md
  for i in $(seq 1 70); do echo "- line $i"; done
} > docs/HANDOFF.tmp && mv docs/HANDOFF.tmp docs/HANDOFF.md
VERIFY_FAST=1 bash scripts/verify.sh 2>"$W/hwarn" >/dev/null
check "VERIFY_FAST=1 passes when HANDOFF.md >80 lines with all sections intact" "$?" 0
grep -q "WARNING: docs/HANDOFF.md has" "$W/hwarn"; check "VERIFY_FAST=1 warns when HANDOFF.md >80 lines" "$?" 0

# VERIFY_SUBMIT=1 pre-submit checks
setup
if [ -f templates/README-TEMPLATE.md ]; then
  cp templates/README-TEMPLATE.md README.md
else
  printf '# [Project Name]\n\n[One-line pitch]\n' > README.md
fi
check "VERIFY_SUBMIT=1 fails on unfilled README-TEMPLATE" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
setup; printf '# PulseGuard\n\n![Hero](docs/assets/01-hero.png)\n' > README.md
check "VERIFY_SUBMIT=1 fails on missing local screenshot" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
mkdir -p docs/assets; printf 'PNGDATA' > docs/assets/01-hero.png
check "VERIFY_SUBMIT=1 passes when README filled & screenshot exists" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0

# VERIFY_SUBMIT=1 LICENSE check
printf '\n## License\nMIT License\n' >> README.md
VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1
check "VERIFY_SUBMIT=1 fails when README declares MIT without root LICENSE" "$?" 1
echo "MIT License" > LICENSE
VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1
check "VERIFY_SUBMIT=1 passes when root LICENSE exists" "$?" 0

# VERIFY_SUBMIT=1 .env.example parity check (warn default, allowlist silent, strict fails)
mkdir -p src
printf 'const a = process.env.MY_APP_SECRET_KEY;\nconst b = process.env.PROJECT_ROOT;\nconst c = process.env.CUSTOM_INTERNAL_FLAG;\n' > src/cfg.ts
printf '# env\n' > .env.example
VERIFY_SUBMIT=1 bash scripts/verify.sh 2>"$W/ewarn" >/dev/null
check "VERIFY_SUBMIT=1 warns (non-blocking) on missing .env.example var" "$?" 0
grep -q "MY_APP_SECRET_KEY" "$W/ewarn"; check "parity warning names missing var MY_APP_SECRET_KEY" "$?" 0
! grep -q "PROJECT_ROOT" "$W/ewarn"; check "parity allowlist suppresses PROJECT_ROOT" "$?" 0
echo "CUSTOM_INTERNAL_FLAG" > .verify-env-allowlist
VERIFY_SUBMIT=1 VERIFY_ENV_STRICT=1 bash scripts/verify.sh >/dev/null 2>&1
check "VERIFY_ENV_STRICT=1 fails when MY_APP_SECRET_KEY missing from .env.example" "$?" 1
echo "MY_APP_SECRET_KEY=" >> .env.example
VERIFY_SUBMIT=1 VERIFY_ENV_STRICT=1 bash scripts/verify.sh >/dev/null 2>&1
check "VERIFY_ENV_STRICT=1 passes once .env.example & .verify-env-allowlist cover vars" "$?" 0
printf '<script>const u = import.meta.env.VITE_API_BASE; const d = import.meta.env.DEV;</script>\n' > src/App.svelte
VERIFY_SUBMIT=1 bash scripts/verify.sh 2>"$W/ewarn2" >/dev/null
grep -q "VITE_API_BASE" "$W/ewarn2" && ! grep -q "\bDEV\b" "$W/ewarn2"
check "parity scan catches import.meta.env.VITE_* in .svelte and allowlists DEV" "$?" 0
grep -q "scripts/quickstart.sh is missing" "$W/ewarn2"; check "VERIFY_SUBMIT=1 warns when scripts/quickstart.sh is missing" "$?" 0

# VERIFY_SUBMIT=1 catches every README-TEMPLATE placeholder, not only the original 8 tokens
if [ -d "$KIT/templates" ]; then
  for prof in web-live-url deck-video-repo cli notebook; do
    setup; KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh --deliverable "$prof" >/dev/null 2>&1
    sed -i -e '1d' -e 's/\[\(Project Name\|URL\|YouTube URL\|repo URL\|Sponsor\|TBD\|Model used at runtime\|Names and roles\)\]/Filled/g' README.md
    echo "MIT License" > LICENSE; mkdir -p docs/assets; printf 'PNGDATA' > docs/assets/01-hero.png  # only placeholders may fail it
    check "VERIFY_SUBMIT=1 fails on half-filled $prof README" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
  done
else
  echo "SKIP  half-filled README-TEMPLATE placeholder checks (templates/ already removed by cleanup-for-submit.sh)"
fi
setup; mkdir -p docs/assets; printf 'PNGDATA' > docs/assets/01-hero.png
cat > README.md <<'MD'
# PulseGuard
[![Hero](docs/assets/01-hero.png)](https://pulseguard.app) See [the docs][docs] and [MIT](LICENSE) [^1].
> [!NOTE]
> Works offline.
- [x] seeded demo
- [ ] mobile layout
Index `rows[0]` and `list[str]`. Press [Enter] to run. <!-- verify:allow-placeholder -->
<!-- reviewer note: [internal] -->
```mermaid
flowchart LR
  A["Input"] --> B[Engine]
```
[docs]: https://pulseguard.app/docs
[^1]: Footnote.
MD
check "VERIFY_SUBMIT=1 ignores links, refs, task boxes, alerts, indexing, comments, fences and opt-outs" \
  "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0

# VERIFY_SUBMIT=1 checks ## Verified Metrics artifact paths (missing / gitignored fail, committed passes)
setup; git init -q .; printf 'docs/assets/ignored/\n' >> .gitignore
printf '# PulseGuard\n\n## Verified Metrics\n| Metric | Value | Artifact Path | Regenerator Command |\n| :--- | :--- | :--- | :--- |\n| Recall | 0.91 | `docs/assets/eval.json` | `python scripts/app/eval.py --check` |\n' > README.md
check "VERIFY_SUBMIT=1 fails when a Verified Metrics artifact is missing" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
mkdir -p docs/assets/ignored; echo '{"recall":0.91}' > docs/assets/ignored/eval.json
sed -i 's#docs/assets/eval.json#docs/assets/ignored/eval.json#' README.md
check "VERIFY_SUBMIT=1 fails when a Verified Metrics artifact is gitignored" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 1
echo '{"recall":0.91}' > docs/assets/eval.json; sed -i 's#docs/assets/ignored/eval.json#docs/assets/eval.json#' README.md
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "metrics" >/dev/null 2>&1
check "VERIFY_SUBMIT=1 passes when the Verified Metrics artifact is committed" "$(VERIFY_SUBMIT=1 bash scripts/verify.sh >/dev/null 2>&1; echo $?)" 0

# ------------------------------------------------------------------ Claude verify-stop.sh & Antigravity agy-stop.sh
S() { printf '%s' "$1" | CLAUDE_PROJECT_DIR="$W/r" bash .claude/hooks/verify-stop.sh 2>"$W/stderr"; echo $?; }
AGY_STOP() {
  printf '%s' "$1" | bash .agents/hooks/agy-stop.sh 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("decision","ERR"))'
}

setup; chmod -x scripts/verify.sh; mkdir src; printf 'const p = "C:\\\\x\\\\y"; const z = "asdf";\n' > src/a.ts; echo '{}' > package.json
check "claude stop hook blocks even if verify.sh not executable" "$(S '{}')" 2
grep -q "Placeholder" "$W/stderr"; check "claude stop hook stderr carries the reason" "$?" 0
check "claude stop hook skips on stop_hook_active retry" "$(S '{"stop_hook_active": true}')" 0
check "agy stop hook continues on failing fast gate" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "continue"
check "agy stop hook stops on continuationActive=true" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":true}')" "stop"
check "agy stop hook stops on USER_CANCELED" "$(AGY_STOP '{"terminationReason":"USER_CANCELED","continuationActive":false}')" "stop"
setup; check "claude stop hook skips with no manifest" "$(S '{}')" 0
check "agy stop hook stops with no manifest" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "stop"

# B3 settings.json check (no docs/assets deny; UserPromptSubmit configured)
! grep -q 'docs/assets' "$KIT/.claude/settings.json"; check ".claude/settings.json dropped docs/assets deny" "$?" 0
grep -q 'UserPromptSubmit' "$KIT/.claude/settings.json"; check ".claude/settings.json configures UserPromptSubmit" "$?" 0
grep -q 'Read(\*\*/bun.lock)' "$KIT/.claude/settings.json"; check ".claude/settings.json denies reading bun.lock" "$?" 0
grep -q 'bun install --frozen-lockfile' "$KIT/.github/workflows/verify.yml" && grep -q 'uv pip install --quiet pytest' "$KIT/.github/workflows/verify.yml"
check "verify.yml installs bun lockfiles and pytest into the uv venv" "$?" 0
grep -q 'uv pip install --quiet pytest ruff' "$KIT/.github/workflows/verify.yml" && grep -q 'python -m pip install --quiet pytest ruff' "$KIT/.github/workflows/verify.yml"
check "verify.yml installs ruff alongside pytest" "$?" 0

# Diff-aware Stop hooks + hash-based turn-start snapshot (Claude + Antigravity + linked worktree)
setup; git init -q .; echo '{"scripts":{"typecheck":"exit 1"}}' > package.json
mkdir -p src; echo 'export const ok = 1;' > src/a.ts
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "init" >/dev/null 2>&1
printf '{}' | CLAUDE_PROJECT_DIR="$W/r" bash .claude/hooks/turn-start.sh
echo '# docs update' > docs/notes.md
check "claude stop hook passes docs-only turn even when package.json typecheck fails" "$(S '{}')" 0
printf 'KEY=%s\n' "$P1" >> docs/notes.md
check "claude stop hook blocks docs-only turn containing a secret" "$(S '{}')" 2
git checkout -- docs/notes.md 2>/dev/null || rm -f docs/notes.md
sed -i '/^## Requests/d' docs/HANDOFF.md
check "claude stop hook blocks docs-only turn that deletes ## Requests from HANDOFF.md" "$(S '{}')" 2
git checkout -- docs/HANDOFF.md

# Pre-existing dirty code file untouched this turn vs re-edited this turn (hash-object check)
echo 'const bad = "asdf";' > src/a.ts
printf '{}' | CLAUDE_PROJECT_DIR="$W/r" bash .claude/hooks/turn-start.sh
echo '# docs edit' > docs/notes.md
check "claude stop hook skips pre-existing dirty code file untouched in this turn" "$(S '{}')" 0
echo 'const worse = "asdf";' > src/a.ts
check "claude stop hook blocks when pre-existing dirty code file is edited again this turn" "$(S '{}')" 2
git checkout -- src/a.ts && rm -f docs/notes.md

# Linked worktree turn-start snapshot (.git is a file)
git worktree add -q "$W/wt-stop" -b wt-stop >/dev/null 2>&1
(
  cd "$W/wt-stop"
  printf '{}' | CLAUDE_PROJECT_DIR="$W/wt-stop" bash .claude/hooks/turn-start.sh
  echo '# wt docs' > docs/wt.md
  printf '{}' | CLAUDE_PROJECT_DIR="$W/wt-stop" bash .claude/hooks/verify-stop.sh 2>/dev/null
)
check "linked worktree turn-start + verify-stop works when .git is a file" "$?" 0
git worktree remove --force "$W/wt-stop" >/dev/null 2>&1 || true

# Antigravity agy-stop.sh in git repo (no-snapshot runs fast gate + captures baseline for next Stop)
setup; git init -q .; echo '{"scripts":{"test:smoke":"exit 1"}}' > package.json
echo 'print("ok")' > app.py
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "init" >/dev/null 2>&1
echo 'print("edited")' > app.py
check "agy stop hook without snapshot runs fast gate and fails on failing test:smoke" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "continue"
[ -f ".git/agent-turn-agy.txt" ]; check "agy stop hook captured baseline snapshot on Stop" "$?" 0
echo '# agy docs after captured baseline' > docs/agy.md
check "agy stop hook after baseline stops on docs-only edit even with failing test:smoke" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "stop"
printf 'KEY=%s\n' "$P1" > docs/leak.md
check "agy stop hook blocks docs-only edit containing a secret" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "continue"
rm -f docs/leak.md
echo 'const bad2 = "asdf";' > app.py
check "agy stop hook continues when code file modified since Stop baseline" "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "continue"

# Antigravity PreInvocation turn-start snapshot (first model call of the turn only; output must be {})
AGY_TS() { printf '%s' "$1" | bash .agents/hooks/agy-turn-start.sh 2>/dev/null; }
rm -f .git/agent-turn-agy.txt
check "agy turn-start prints exactly {} on invocationNum 2" "$(AGY_TS '{"invocationNum":2}')" "{}"
[ ! -f .git/agent-turn-agy.txt ]; check "agy turn-start skips capture after the first model call" "$?" 0
AGY_TS '{"invocationNum":0}' >/dev/null
[ -f .git/agent-turn-agy.txt ]; check "agy turn-start captures on invocationNum 0" "$?" 0
rm -f .git/agent-turn-agy.txt; AGY_TS '{}' >/dev/null
[ -f .git/agent-turn-agy.txt ]; check "agy turn-start captures when invocationNum is omitted (protojson zero)" "$?" 0
# An edit made between turns (human / other worker) is not blamed on a docs-only Antigravity turn
echo 'print("edited between turns")' > app.py
AGY_TS '{"invocationNum":0}' >/dev/null
echo '# agy docs' > docs/agy2.md
check "agy stop hook after turn-start snapshot ignores between-turn code edits on a docs-only turn" \
  "$(AGY_STOP '{"terminationReason":"NO_TOOL_CALL","continuationActive":false}')" "stop"
grep -q 'PreInvocation' "$KIT/.agents/hooks.json"; check ".agents/hooks.json registers the PreInvocation turn-start hook" "$?" 0

# Batched turn-snapshot.py across multiple untracked/dirty files (including spaces)
setup; git init -q .; git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "init" >/dev/null 2>&1
mkdir -p src; echo 'const x = 1;' > src/a.ts; echo 'const s = 1;' > "src/with space.ts"
python3 scripts/turn-snapshot.py capture claude "$W/r"
check "batched turn-snapshot classifies unchanged dirty multi-file tree as none" "$(python3 scripts/turn-snapshot.py classify claude "$W/r")" "none"
echo 'const s = 2;' > "src/with space.ts"
check "batched turn-snapshot detects edit to file with spaces in name" "$(python3 scripts/turn-snapshot.py classify claude "$W/r")" "code"

# ------------------------------------------------------------------ pre-commit, commit-msg & kickoff.sh
setup; git init -q .; git config core.hooksPath .githooks; mkdir src; echo 'const x = "test123";' > src/a.ts; git add -A
git -c user.email=gate@test -c user.name=gate commit -qm t >/dev/null 2>&1; check "pre-commit blocks placeholder commit" "$?" 1

setup; git init -q .; echo 'export const ok = 1;' > README.md; git add -A
GIT_DIR=/nonexistent GIT_WORK_TREE=/nonexistent bash .githooks/pre-commit >/dev/null 2>&1
check "pre-commit scrubs inherited GIT_DIR/GIT_WORK_TREE" "$?" 0

setup; git init -q .; git config core.hooksPath .githooks
mkdir -p src; echo 'export const a = 1;' > src/a.ts; git add -A
git -c user.email=gate@test -c user.name=gate commit -qm "init" >/dev/null 2>&1
check "commit-msg passes without freeze tag" "$?" 0

git tag freeze
echo 'export const a = 2;' > src/a.ts; git add src/a.ts
git -c user.email=gate@test -c user.name=gate commit -qm "feat: tweak" 2>"$W/cm-warn"
check "commit-msg warns (non-blocking) when freeze tag active without P0:" "$?" 0
grep -q "WARNING:" "$W/cm-warn"; check "commit-msg freeze warning printed to stderr" "$?" 0

echo 'export const a = 3;' > src/a.ts; git add src/a.ts
FREEZE_STRICT=1 git -c user.email=gate@test -c user.name=gate commit -qm "feat: tweak" >/dev/null 2>&1
check "commit-msg blocks under FREEZE_STRICT=1 without P0:" "$?" 1

FREEZE_STRICT=1 git -c user.email=gate@test -c user.name=gate commit -qm "P0: fix tweak" >/dev/null 2>&1
check "commit-msg allows under FREEZE_STRICT=1 with P0: prefix" "$?" 0

echo '# note' >> docs/HANDOFF.md; git add docs/HANDOFF.md
FREEZE_STRICT=1 git -c user.email=gate@test -c user.name=gate commit -qm "docs update" >/dev/null 2>&1
check "commit-msg allows docs-only commit under FREEZE_STRICT=1 without P0:" "$?" 0

if [ -d "$KIT/templates" ]; then
setup
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1; check "kickoff.sh exits 0" "$?" 0
check "kickoff.sh sets core.hooksPath=.githooks" "$(git config core.hooksPath)" ".githooks"
[ -f docs/SPEC.md ] && [ -f docs/GOALS.md ] && [ -f README.md ]; check "kickoff.sh materializes SPEC/GOALS/README" "$?" 0
[ -d templates ] && [ ! -f docs/REQUEST.md ]; check "kickoff.sh retains templates/ and does not materialize docs/REQUEST.md" "$?" 0
[ -x .githooks/commit-msg ]; check "kickoff.sh sets +x on .githooks/commit-msg" "$?" 0
grep -q '^format=multiday$' docs/.kickoff-profile && grep -q '^deliverable=web-live-url$' docs/.kickoff-profile
check "kickoff.sh writes default docs/.kickoff-profile (multiday)" "$?" 0
grep -q 'CP2 (Days 2–3 Mid-Sprint — \[date\])' docs/GOALS.md && ! grep -q 'H46' docs/GOALS.md
check "default multiday profile includes 3-5d CP calendar and prunes 48h H-table" "$?" 0
grep -q 'Paper-to-Toy Provenance' docs/SPEC.md
check "kickoff.sh materializes Research / Paper-to-Toy Provenance in docs/SPEC.md" "$?" 0
echo "# Custom Spec" > docs/SPEC.md
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
check "kickoff.sh preserves existing docs/SPEC.md on same-flag re-run" "$(cat docs/SPEC.md)" "# Custom Spec"
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh --format 24h --deliverable cli >/dev/null 2>&1
check "kickoff.sh refuses re-run with mismatched flags once docs/SPEC.md exists" "$?" 1

setup
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh --format multiday --deliverable deck-video-repo >/dev/null 2>&1
check "kickoff.sh multiday + deck-video-repo exits 0" "$?" 0
grep -q 'CP2 (Days 2–3 Mid-Sprint — \[date\])' docs/GOALS.md && ! grep -q 'H46' docs/GOALS.md
check "multiday profile keeps CP calendar table and prunes 48h H-table" "$?" 0
grep -q 'Official deck template exported' docs/GOALS.md && ! grep -q 'Live Demo:' README.md
check "deck-video-repo keeps deck gate and prunes Live Demo URL line" "$?" 0
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
check "bare kickoff.sh re-run succeeds idempotently on multiday + deck-video-repo" "$?" 0
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh --format 24h >/dev/null 2>&1
check "explicit --format 24h re-run still refused on multiday profile" "$?" 1

setup
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh --format 48h --deliverable web-live-url >/dev/null 2>&1
grep -q '^format=48h$' docs/.kickoff-profile && grep -q 'H46' docs/GOALS.md
check "48h + web-live-url writes format=48h and keeps H46 buffer" "$?" 0

setup
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh --format 24h --deliverable web-live-url >/dev/null 2>&1
grep -q 'H22' docs/GOALS.md && grep -q 'Live Demo:' README.md
check "24h + web-live-url keeps H22 buffer and Live Demo line" "$?" 0

setup; mkdir -p kit-meta/plans
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
check "kickoff.sh refuses to run when kit-meta/ exists" "$?" 1

setup; [ ! -e .claude/worktrees ]; check "test-gate setup() never copies .claude/worktrees/ into the sandbox" "$?" 0
mkdir -p .claude/worktrees/copied-from-kit
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
check "kickoff.sh first run refuses a copied non-empty .claude/worktrees/" "$?" 1
rm -rf .claude/worktrees; KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
mkdir -p .claude/worktrees/event-branch
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
check "kickoff.sh re-run allows the event repo's own .claude/worktrees/" "$?" 0

setup; git init -q .
git -c user.email=gate@test -c user.name=gate commit -q --allow-empty -m "kit" -m "Kit-Source: hackathon-agent-kit" >/dev/null 2>&1
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1; check "kickoff.sh refuses a folder carrying the kit's git history" "$?" 1

# ------------------------------------------------------------------ cleanup-for-submit.sh
setup; git init -q .
KICKOFF_SKIP_SELFTEST=1 bash scripts/kickoff.sh >/dev/null 2>&1
printf '# Project\n\nClean README.\n' > README.md
sed -i 's/\[Event Name\]/PulseGuard/' docs/SPEC.md
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "ready" >/dev/null 2>&1
bash scripts/cleanup-for-submit.sh 2>"$W/cwarn" >/dev/null
check "cleanup-for-submit.sh exits 0 on clean ready repo" "$?" 0
grep -q "templates/ is still present" "$W/cwarn" && [ -d templates ]
check "cleanup-for-submit.sh warns and keeps templates/ without --apply" "$?" 0
! grep -q "stale kit/template" "$W/cwarn"
check "cleanup-for-submit.sh does not flag shipped CLAUDE.md templates/ source lines as stale" "$?" 0
cp CLAUDE.md "$W/claude.bak"; printf -- '- Spec: `docs/SPEC-TEMPLATE.md`\n' >> CLAUDE.md
bash scripts/cleanup-for-submit.sh --skip-verify 2>"$W/cwarn2" >/dev/null
grep -q "stale kit/template" "$W/cwarn2"; check "cleanup-for-submit.sh flags stale docs/*-TEMPLATE.md path in CLAUDE.md" "$?" 0
cp "$W/claude.bak" CLAUDE.md
bash scripts/cleanup-for-submit.sh --apply >/dev/null 2>&1
check "cleanup-for-submit.sh --apply exits 0" "$?" 0
[ ! -d templates ]; check "cleanup-for-submit.sh --apply removes templates/ when SPEC/GOALS/README exist" "$?" 0
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "remove templates" >/dev/null 2>&1
else
echo "SKIP  kickoff.sh and templates/ cleanup assertions (templates/ already removed by cleanup-for-submit.sh)"
fi

setup; git init -q .; mkdir -p templates; touch templates/SPEC-TEMPLATE.md
git add -A && git -c user.email=gate@test -c user.name=gate commit -qm "init" >/dev/null 2>&1
bash scripts/cleanup-for-submit.sh --apply --skip-verify >/dev/null 2>&1
check "cleanup-for-submit.sh --apply refuses if SPEC/GOALS/README missing" "$?" 1

mkdir -p kit-meta/plans
bash scripts/cleanup-for-submit.sh --skip-verify >/dev/null 2>&1
check "cleanup-for-submit.sh fails when kit-meta/ exists" "$?" 1
rm -rf kit-meta

mkdir -p .claude/worktrees/leftover
bash scripts/cleanup-for-submit.sh --skip-verify >/dev/null 2>&1
check "cleanup-for-submit.sh fails when .claude/worktrees/ is non-empty" "$?" 1
rm -rf .claude/worktrees

echo "dirty" > README.md
bash scripts/cleanup-for-submit.sh --skip-verify >/dev/null 2>&1
check "cleanup-for-submit.sh fails on uncommitted working tree" "$?" 1

cd "$KIT"
echo "== $pass passed, $fail failed"
[ "$fail" -eq 0 ]
