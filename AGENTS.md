# AGENTS.md

Shared local verification, lint, and formatting commands for coding agents and contributors working in `contextcon-mem-immune` (MEM-IMMUNE). See `CLAUDE.md` and `GEMINI.md` for full dual-agent workflow and swarm lock rules.

## Local Lint & Format Commands
- Frontend lint check (Biome): `npm --prefix frontend run lint`
- Frontend format check (Biome): `npm --prefix frontend run format:check`
- Frontend auto-format (Biome): `npm --prefix frontend run format`
- Backend lint check (Ruff): `ruff check backend`
- Backend format check (Ruff): `ruff format --check backend`
- Backend auto-format (Ruff): `ruff format backend`

## Verification Gate & Tests
- Fast gate (pre-commit / Stop hooks — runs secrets, placeholders, Biome & Ruff lint/format, typecheck, compileall, pytest): `VERIFY_FAST=1 bash scripts/verify.sh`
- Full gate (CI parity — adds production builds): `bash scripts/verify.sh`
- Harness self-test (required after editing `scripts/` or `.github/workflows/verify.yml`): `bash scripts/test-gate.sh`
- Backend tests & metrics: `MEKO_MODE=replay PYTHONPATH=backend:. pytest -q` · `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check`
- Frontend typecheck & build: `npm --prefix frontend run typecheck` · `npm --prefix frontend run build`
