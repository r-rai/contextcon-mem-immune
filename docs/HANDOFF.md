# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 60 lines (gate warns above 80 lines; never delete the required section headings). Append checkpoint usage, LLM spend, and milestone history to `docs/AGENT-LOG.md`.

## Current Milestone & Live Links
- **Checkpoint / Phase:** `rc-3` reviewed (2026-12-11): `reviewer` BLOCK (3 P0) → **all fixed by Claude** (`31c39fd` on `claude/hopeful-turing-e2ba45`; Antigravity merges). Claude deploys that commit to `https://memimmune.ravirai.in` once DNS resolves
- **Last Gate (`bash scripts/verify.sh`):** `VERIFY_SUBMIT=1 bash scripts/verify.sh` PASS (`42 passed, 1 skipped` offline; live YB parity `1 passed` on `:5434`) · `verify_metrics.py --check` PASS (`10/10` catch, `0/10` FP, `blockedAtHop1=1`) · `seed_meko.py --check` PASS (`4` datapacks, `24` memories, `13` convs) · `scripts/quickstart.sh` PASS · local `deploy/` Compose PASS
- **Active Work Order (`docs/plans/`):** `docs/plans/rc3-meko-core.md` (Report-Back §6 filled; awaiting Claude `reviewer` -> VPS deploy)
- **Live / Demo Target:** `https://memimmune.ravirai.in` (staged in `deploy/`; Claude deploys post-review); offline `scripts/quickstart.sh` (`MEKO_MODE=replay`)
- **Sponsor / Model API Ping:** YugabyteDB PASS (`15.12-YB-2026.1.3.2-b0` local & Compose) · Meko Cloud `seed_meko.py --check` PASS (`4` datapacks, `24` memories, `13` traces/artifacts) · E5 two-key probe (`rc3-e5-accounts.json`: two API keys, same `user_id`) · Zero LLM spend (`$0.00`)

## Active 3-Worker Swarm Locks (Prefer Antigravity `/swarm` with `workspace: "share"`)
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests, `.env.example`):** [Idle]
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** [Idle]
- **Worker 3 (`seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, non-gate workflows, `docs/assets/`, `docs/evidence/`, `README.md`):** [Idle]

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)

## Recent Decisions & Changed Files
- [CP0–CP2] Archived to `docs/AGENT-LOG.md`; merged `claude/hopeful-turing-e2ba45` (`d4b85bb`, `LICENSE`, P0-R1..R4 fixes, `rc3-meko-core.md`).
- [rc-3 contract note — additive, `schemaVersion: cp0-1` unchanged] Added `POST /api/demo/reset` (`HealthResponse`) and optional `X-Demo-Session` UUID header (`backend/app/session_store.py`, 200-session LRU / 1h TTL, `frontend/src/lib/{contracts,api}.ts`, `docs/SPEC.md` §4.2).
- [rc-3 Step 1–4 — lock exceptions] Wrote `docs/evidence/rc3-{meko-datapacks,meko-traces,e5-accounts}.json`; `seed_meko.py --write/--check` provisioned 4 Meko Cloud datapacks + 24 memories + 13 conversations/artifacts; `MekoClient` loads `MEKO_DATAPACK_MAP_FILE`; `_refresh_variant_decisions` sets `recallSource="meko"` strictly when live `memory_get_all(promoted=true)` returns the antibody; hardened `/mcp` (Bearer `$MCP_PROXY_TOKEN`, `-32602` type checks, 8 KB cap, deny-listed `memory_update` block); neutralized `#13` + added `seed/redteam-cases.json` (10 attacks / 10 benign) + negation-aware `matches_antibody` -> `docs/evidence/rc3-metrics.json`.
- [rc-3 Step 5–7] `frontend/` uses `prebuild` copy-seed `fallback.ts`, `crypto.subtle` receipt verification, 4xx `ApiError` banners, not-found state, 5-sentence Explain `#10`; added `docs/DISCLOSURES.md`, `docs/MANUAL-FIXES.md`, true-res `1440x900` & `390x844` screenshots, updated `README.md`; built & verified `deploy/` (`yb`, `yb-init`, `backend`, `frontend`) locally.
- [rc-3 review fixes, Claude `31c39fd`] `main.py`: `recallSource: "meko"` only for this deployment's own successful Meko write; antibody written once per process; `knowledgebase_search` removed from `/stream`. `meko_client.py`: `MEKO_WRITE_BUDGET_PER_HOUR` (new env var, in both `.env.example`s), bootstrap conversation, UUID map in cloud mode only. `.dockerignore`, `deploy/*` hardening; README/DISCLOSURES relabels. No contract change. Open P1s listed in AGENT-LOG.
