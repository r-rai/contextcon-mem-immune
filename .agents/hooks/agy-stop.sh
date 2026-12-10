#!/usr/bin/env bash
# Deterministic Antigravity Stop hook (0 tokens).
# The baseline normally comes from agy-turn-start.sh (PreInvocation, turn start). Runs VERIFY_FAST=1 when no
# baseline exists or code changed since it; runs VERIFY_SECRETS_ONLY=1 on docs-only / no-change turns.
# Always re-captures at Stop as a fallback for clients that do not fire PreInvocation.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
export PROJECT_ROOT="$ROOT"

exec python3 -c '
import json, os, pathlib, re, subprocess, sys

root = pathlib.Path(os.environ["PROJECT_ROOT"])
snap_script = root / "scripts" / "turn-snapshot.py"


# Deliberate: capture baseline even when the gate fails so a failing state is accepted
# after one retry (continuationActive=true); .githooks/pre-commit still blocks committing broken code.
def capture_baseline():
    if snap_script.is_file():
        subprocess.run(
            ["python3", str(snap_script), "capture", "agy", str(root)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )


raw = sys.stdin.read()
try:
    payload = json.loads(raw) if raw.strip() else {}
except json.JSONDecodeError:
    payload = {}

if payload.get("continuationActive") is True:
    capture_baseline()
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

term_reason = payload.get("terminationReason", "NO_TOOL_CALL")
if term_reason and term_reason != "NO_TOOL_CALL":
    capture_baseline()
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

verify_script = root / "scripts" / "verify.sh"
if not verify_script.is_file():
    capture_baseline()
    print(json.dumps({
        "decision": "continue",
        "reason": "scripts/verify.sh is missing; restore it from the kit."
    }))
    sys.exit(0)

has_manifest = any(
    (root / d / m).is_file()
    for d in (".", "frontend", "backend")
    for m in ("package.json", "pyproject.toml", "requirements.txt")
)

turn_mode = "no-git"
if snap_script.is_file():
    cproc = subprocess.run(
        ["python3", str(snap_script), "classify", "agy", str(root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    if cproc.returncode == 0 and cproc.stdout.strip():
        turn_mode = cproc.stdout.strip()

env = os.environ.copy()
if turn_mode in ("none", "docs") or not has_manifest:
    env["VERIFY_SECRETS_ONLY"] = "1"
    gate_label = "VERIFY_SECRETS_ONLY=1 bash scripts/verify.sh"
else:
    env["VERIFY_FAST"] = "1"
    gate_label = "VERIFY_FAST=1 bash scripts/verify.sh"

proc = subprocess.run(
    ["bash", str(verify_script)],
    cwd=str(root),
    env=env,
    stdout=subprocess.PIPE,
    stderr=subprocess.STDOUT,
    text=True,
)
capture_baseline()

if proc.returncode == 0:
    print(json.dumps({"decision": "stop"}))
    sys.exit(0)

clean = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", proc.stdout or "")
tail = "\n".join(clean.strip().splitlines()[-25:])
reason = (
    f"Verification gate failed ({gate_label}).\n"
    "Fix issues inside your write lock. If caused by another worker, log it in docs/HANDOFF.md and stop:\n"
    f"{tail}"
)
print(json.dumps({"decision": "continue", "reason": reason}))
'
