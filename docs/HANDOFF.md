# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 60 lines (gate warns above 80 lines; never delete the required section headings). Append checkpoint usage, LLM spend, and milestone history to `docs/AGENT-LOG.md`.

## Current Milestone & Live Links
- **Checkpoint / Phase:** rc-2 reviewed (2026-12-11): `reviewer` BLOCK (4 code P0s, **fixed by Claude** `b9dde75`), `judge-auditor` **54/100**. rc-3 order drafted; **Antigravity: merge `claude/hopeful-turing-e2ba45` into `main`, then start `docs/plans/rc3-meko-core.md`**
- **Last Gate (`bash scripts/verify.sh`):** Full `bash scripts/verify.sh` PASS + `pytest -q` (`34 passed, 1 skipped` offline; live YB parity `1 passed` on `:5434`) + `verify_metrics.py --check` (`13/13` receipts) + `scripts/quickstart.sh` PASS · **Tag:** `rc-2`
- **Active Work Order (`docs/plans/`):** `docs/plans/rc3-meko-core.md` (supersedes `cp2-immune-loop.md`; hosting = user's VPS at `memimmune.ravirai.in`, Claude deploys last after local gates; pending: D2 LICENSE type)
- **Live / Demo Target:** hosted Demo Link + deck **required** (E1 settled from the verbatim Submission Guide; SPEC §1 + GOALS updated 2026-12-11) + offline `scripts/quickstart.sh` + <5 min video. Hosted URL: `memimmune.ravirai.in` reserved, not deployed (Claude deploys at rc-3 Step 7, last)
- **Sponsor / Model API Ping:** YugabyteDB PASS (`PostgreSQL 15.12-YB-2026.1.3.2-b0`, `forUpdateOk` + `withRecursiveOk`, 7 tables) · MiniMax PASS (`MiniMax-M4`, 1310ms) · Gemini PASS (`gemini-3.8-flash`, 2596ms) · Meko Cloud E5 PASS (`distinct_cloud_users`, `memory_get_all_promoted found=true` -> `recallSource: "meko"` in Cloud, `"proxy_fallback"` offline)

## Active 3-Worker Swarm Locks (Prefer Antigravity `/swarm` with `workspace: "share"`)
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests, `.env.example`):** [Idle]
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** [Idle]
- **Worker 3 (`seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, non-gate workflows, `docs/assets/`, `docs/evidence/`, `README.md`):** [Idle]

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)

## Recent Decisions & Changed Files
- [rc-2 P0 fixes, Claude] `/mcp` contract change: `memory_promote` drops the `source_class` arg (class is read from stored metadata), and `memory_get_all` now requires `agent_id`. `compute_wsms_blame_sql(conn, n, memories)` takes the memories list.
- [rc-2 review] Contract note: `frontend/src/lib/contracts.ts` changed in `5c3ad3d` (new types, `mekoMode` narrowed); wire shape and `schemaVersion: cp0-1` unchanged.
- [CP0–CP1] Archived to `docs/AGENT-LOG.md`; contracts frozen at `schemaVersion: cp0-1`; `rc-1b` tagged at `670e823`.
- [CP2 Step 1a — contract note] `backend/app/schemas.py` (`schemaVersion: cp0-1` unchanged, wire shape unchanged): removed `default=None` on nullable fields (`CanaryStatus.token_id`, `AntibodyInfo.{signature,signed_by,promoted_at}`, `ReceiptInfo.artifact_id`, `DecisionTrace.{verdict_after_heal,blame,quarantine,antibody}`) per P1-1 so missing keys fail validation; added §4.2 POST request/response models (`PromoteRequest`, `RevokeRequest`, `RevokeResponse`, `SpendCapRequest`, `SpendCapResponse`, `RedTeamRequest`, `RedTeamResponse`).
- [CP2 Step 0 — lock exception] W1 wrote `docs/evidence/cp2-pings.json` (`yugabytedb` `15.12-YB-2026.1.3.2-b0`, `MiniMax-M4`, `gemini-3.8-flash` all `ok: true`) and `docs/evidence/cp2-e5-crossuser.json` (`identityMode: "distinct_cloud_users"`, `distinctTokensVerified: true`, shared `datapackId: 35b67921-7e5e-4630-b1b8-7741a9166547`, `memory_get_all_promoted found: true` -> `recallSource: "meko"` in Cloud, `"proxy_fallback"` offline/fallback).
- [CP2 Step 1–3] Built 4 zero-LLM engines (`fides_canary.py` 144 LOC, `belief_court.py` 173 LOC, `wsms_blame.py` 132 LOC, `antibody_synth.py` 109 LOC), `/mcp` proxy (`meko_immune_mcp.py`), §4.2 POST routes + real SSE, 13-decision `seed/demo-data.json`, `scripts/app/verify_metrics.py --write/--check` (`docs/evidence/cp2-metrics.json`), `tests/test_contracts.py` + `tests/test_engines_e2e.py`, `scripts/quickstart.sh` (`setsid` + `--serve`), and 2-surface UI (`OutbreakCanvas.tsx` 201 LOC, `AuditReceiptDrawer.tsx` 239 LOC, `RedTeamBar.tsx` 117 LOC, `api.ts` 10s `AbortController` + SSE + fallback).
- [CP2 Step 4] Fixed WSMS SQL/Python `mem-sec-` vs `mem-fin-` weighting parity in `backend/app/wsms_blame.py` (`<1e-9` live on `:5434`); captured verbatim HackerEarth community `Submission Guide` & `Judging Criteria` in `docs/evidence/rules/hackerearth-judging.md`; verified full UI click path + `cp2-1440x900.png` (1024x640 sandbox-scaled 16:10) & `cp2-390x844.png` (474x1024, 0 console/4xx/5xx errors, 0 horizontal overflow); claimed all §7 P1s resolved — **not true**: rc-2 review found P1-5 (screenshot size) and P1-3 (frontend fallback) still open.
