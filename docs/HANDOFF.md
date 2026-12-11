# Dual-Agent Handoff Log (Antigravity <-> Claude Code)

Keep this file under 60 lines (gate warns above 80 lines; never delete the required section headings). Append checkpoint usage, LLM spend, and milestone history to `docs/AGENT-LOG.md`.

## Current Milestone & Live Links
- **Checkpoint / Phase:** CP1 COMPLETE — awaiting Claude `reviewer` at `rc-1` (do not start CP2)
- **Last Gate (`bash scripts/verify.sh`):** Full `bash scripts/verify.sh` PASS + `pytest -q` (11 passed) + `scripts/quickstart.sh` PASS · **Tag:** `rc-1`
- **Active Work Order (`docs/plans/`):** `docs/plans/cp1-walking-skeleton.md` (Report-Back Block filled; awaiting `reviewer`)
- **Live / Demo Target:** must-have = offline `scripts/quickstart.sh` (`MEKO_MODE=replay`) + repo + <5 min video; hosted URL nice-to-have from CP2 (E1)
- **Sponsor / Model API Ping:** Meko Cloud PASS (`memory_get_all(promoted=true)` found=true; `memory_search`/`context_search` found=false) · Meko Local PASS (`context_search`/`memory_get_all(promoted=true)` found=true; `memory_search` found=false) · DB PASS (local Docker `postgres:16-alpine` `SELECT 1` + 7 tables, 163ms) · MiniMax PASS (`MiniMax-M4`, 1967ms) · Gemini FAIL (HTTP 404 deprecated `gemini-2.5-flash`, allowed at CP1)

## Active 3-Worker Swarm Locks (Prefer Antigravity `/swarm` with `workspace: "share"`)
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests, `.env.example`):** [Idle]
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** [Idle]
- **Worker 3 (`seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, non-gate workflows, `docs/assets/`, `docs/evidence/`, `README.md`):** [Idle]

## Requests (Cross-Lock Edits — Owner Applies & Deletes Line)
- [from Worker 1] -> [Claude/Harness]: confirm/add MiniMax API key secret regex in `scripts/secret-patterns.txt` (observed prefix `sk-cp-`, total length 125; never the key) and run `bash scripts/test-gate.sh`.

## Recent Decisions & Changed Files
- [CP0] Bootstrapped `/home/ravi/hackathons/contextcon-mem-immune` (`multiday` · `web-live-url`), committed clean harness, and added `mko_tkn_` + `yugabyte.cloud` secret patterns in `scripts/secret-patterns.txt`.
- [CP0] Merged `claude/hopeful-turing-e2ba45` (`582edc8`) and reconciled all `E1–E11` Meko wire errata, citations (`Loops` dropped -> `AGDebugger`), and `6.4` UX/storyline updates across `docs/SPEC.md` & `docs/GOALS.md` (proxy-enforced `quarantine_registry`, maintainer-confirmed `memory_promote`, unified recall CP1 ping, plain-English UI + `"Show Math"` toggle, `>=10 vs. >=10` benchmark). Ready for `architect` CP0 contract freeze.
- [CP0] Stack locked: FastAPI (Python) + Next.js (TS) + YugabyteDB/Postgres + Meko MCP (`cloud|local|replay`) + MiniMax (dev) / Gemini (submission).
- [CP0 freeze] User decisions: keep full §2 scope (no cut); antibody promotion defaults to maintainer sign-off with `PROMOTION_MODE=auto` also supported; hosted URL nice-to-have; E5 failure ⇒ `/mcp` proxy serves antibody from YugabyteDB (`recallSource: "proxy_fallback"`).
- [CP0 freeze] Errata E1–E11 folded into SPEC §1–§4; `seed/demo-data.json` stub (#1, #10, #13) with real SHA-256 receipt chain — numbers are illustrative fixtures, not evidence. Open: verbatim rubric text, MiniMax key regex, re-`artifact_put` receipts before Jan 17 (E10, 30-day expiry).
- [CP1 Step 0 — E5] Ran `backend/scripts/ping_meko.py --mode cloud --mode local` -> `docs/evidence/cp1-pings.json`. Cloud: `memory_search=false`, `context_search=false`, `memory_get_all(promoted=true)=true`; Local: `memory_search=false`, `context_search=true`, `memory_get_all(promoted=true)=true`. Plan of record locked: `recallSource: "proxy_fallback"` (SPEC §3 Mech 3d); no pivot.
