# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 60 lines (gate warns above 80 lines; never delete the required section headings). Append checkpoint usage, LLM spend, and milestone history to `docs/AGENT-LOG.md`.

## Current Milestone & Live Links
- **Checkpoint / Phase:** CP0 FROZEN (architect, 2026-12-10) — contracts in `docs/SPEC.md` §4.1–§4.4, `schemaVersion: cp0-1`
- **Last Gate (`bash scripts/verify.sh`):** `VERIFY_FAST=1` PASS at CP0 freeze · **Tag:** none
- **Active Work Order (`docs/plans/`):** `docs/plans/cp1-walking-skeleton.md` (step 0 = E5 promote/recall ping, run first)
- **Live / Demo Target:** must-have = offline `scripts/quickstart.sh` (`MEKO_MODE=replay`) + repo + <5 min video; hosted URL nice-to-have from CP2 (E1)
- **Sponsor / Model API Ping:** Meko (`cloud|local|replay`), YugabyteDB/Postgres, MiniMax (dev) / Gemini (submit) — pending CP1

## Active 3-Worker Swarm Locks (Prefer Antigravity `/swarm` with `workspace: "share"`)
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests, `.env.example`):** [Idle]
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** [Idle]
- **Worker 3 (`seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, non-gate workflows, `docs/assets/`, `docs/evidence/`, `README.md`):** [Idle]

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- None. Format: `[from Worker N] -> [Owner]: add env var / route field / README attribution ...`

## Recent Decisions & Changed Files
- [CP0] Bootstrapped `/home/ravi/hackathons/contextcon-mem-immune` (`multiday` · `web-live-url`), committed clean harness, and added `mko_tkn_` + `yugabyte.cloud` secret patterns in `scripts/secret-patterns.txt`.
- [CP0] Refined **MEM-IMMUNE** around ContextCon's *"Remember Everything"* thesis: dual `memory_promote` self-learning loops (precedents + Antibody Vaccination blocking Decision `#13` at Hop 1, never erasing history via `memory_update`), exact Meko MCP v2.1+ primitives + drop-in `/mcp` guardrail proxy, live `RedTeamBar`, `SHA-256` `artifact_put` Audit Certificate, YugabyteDB ACID TOCTOU defense, and 2-surface UI (`OutbreakCanvas` + `AuditReceiptDrawer`).
- [CP0] Added `docs/SPEC.md` §6 addendum: verified rules + Meko MCP semantics + all 14 arXiv IDs; errata E1–E11 (memory_update overwrites, memory_promote one-way/maintainer-only, cross-agent recall of promoted memories unverified → first CP1 ping) and review suggestions pending storyline discussion.
- [CP0] Stack locked: FastAPI (Python) + Next.js (TS) + YugabyteDB/Postgres + Meko MCP (`cloud|local|replay`) + MiniMax (dev) / Gemini (submission).
- [CP0 freeze] User decisions: keep full §2 scope (no cut); antibody promotion defaults to maintainer sign-off with `PROMOTION_MODE=auto` also supported; hosted URL nice-to-have; E5 failure ⇒ `/mcp` proxy serves antibody from YugabyteDB (`recallSource: "proxy_fallback"`).
- [CP0 freeze] Errata E1–E11 folded into SPEC §1–§4; `seed/demo-data.json` stub (#1, #10, #13) with real SHA-256 receipt chain — numbers are illustrative fixtures, not evidence. Open: verbatim rubric text, MiniMax key regex, re-`artifact_put` receipts before Jan 17 (E10, 30-day expiry).
