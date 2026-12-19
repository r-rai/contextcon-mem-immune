# Agent Usage, Spend & Milestone Log

Append-only history for checkpoint `/usage` quota snapshots, product LLM spend, and milestone reviews. Keep `docs/HANDOFF.md` as the compact rolling baton (<60 lines) and record durable logs here.

## Checkpoint Quota Log (`/usage` — 5h & Weekly)

Log Claude Pro `/usage` (5h session % and weekly %) and Antigravity quota notes at every checkpoint (`CP0`–`CP4`) so high-intensity sprints have early cap warnings.

| Checkpoint | Timestamp | Claude 5h % | Claude Weekly % | Model / Mode | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| CP0 | — | — | — | `opus` / `sonnet` | Initial kickoff & SPEC review |
| CP0 freeze | 2026-12-10 | not captured — user to fill | not captured — user to fill | `opus` (architect skill) | Contract freeze + seed stub + CP1 work order; 1 web-fetch subagent for rubric |
| rc-1 review | 2026-12-11T02:41Z | 8% | 6% | `opus` (main + `reviewer` subagent) | rc-1 review + CP2 work order `cp2-immune-loop.md` |
| CP2 (`rc-2`) | 2026-12-11T05:10Z | — (Antigravity turn) | — (Antigravity turn) | Gemini 4 Neon (coordinator) + 3x Hydrogen (`/swarm`) + Flash (`browser`) | Merged `rc-1b` (`670e823`), executed Step 0–4 CP2 build (`verify.sh` + live YB parity + E2E screenshots) |
| rc-3 | 2026-12-11T06:18Z | — (Antigravity turn) | — (Antigravity turn) | Gemini 4 Neon (High) | Executed `rc3-meko-core.md` Steps 1a, 1–6, 7 (local Compose), 8; `$0.00` LLM spend |
| rc-3 review | 2026-12-16T15:00Z | 6% | 15% | `opus` (main session, reviewer checklist inline) | rc-3 review; table folded into `docs/plans/rc3-meko-core.md` §7 |
| rc-4 | 2026-12-19T17:52Z | — (Antigravity turn) | — (Antigravity turn) | Gemini Neon (High) | `rc-3` closeout (`228532e`) + `rc-4` token benchmark, cross-tool MCP proof, held-out redteam, true-res 4-shot suite |

## Product LLM Spend Ledger

Track all product/pipeline LLM calls against the cap approved in `docs/SPEC.md` §3 and active `docs/plans/*.md` work orders.

| Timestamp | Provider / Model | Work Order / Stage | Requests / Tokens | Est. Cost (USD) | Cap Remaining |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-12-10T18:02Z | MiniMax / `MiniMax-M4` | `cp1-walking-skeleton` Step 3 ping | 1 req / 206 in + 13 out | ~$0.0001 | ~$0.4999 (of $0.50 CP1 / $5.00 event) |
| 2026-12-10T18:02Z | Gemini / `gemini-2.5-flash` | `cp1-walking-skeleton` Step 3 ping | 1 req / 0 tokens (HTTP 404 model deprecated; recommends `gemini-3.5-flash-lite`) | $0.0000 | $0.2500 (of $0.25 CP1 / $3.00 event) |
| 2026-12-11T04:55Z | MiniMax / `MiniMax-M4` | `cp2-immune-loop` Step 0 ping | 1 req / 206 in + 16 out | ~$0.0001 | ~$0.9999 (of $1.00 CP2 / $5.00 event) |
| 2026-12-11T04:55Z | Gemini / `gemini-3.8-flash` | `cp2-immune-loop` Step 0 ping | 1 req / 9 in + 0 out (HTTP 200) | ~$0.00001 | ~$0.24999 (of $0.25 CP2 / $3.00 event) |
| 2026-12-11T05:00Z | Zero-LLM Engines & `/mcp` | `cp2-immune-loop` Step 1–4 | 0 LLM tokens | $0.0000 | Unchanged |
| 2026-12-11T06:18Z | Zero-LLM Engines & `/mcp` | `rc3-meko-core` Step 1a, 1–8 | 0 LLM tokens | $0.0000 | Unchanged ($5.00 MiniMax / $3.00 Gemini) |
| 2026-12-19T17:50Z | Gemini / `gemini-3.8-flash` | `rc4-polish-and-freeze` 10-vs-10 token benchmark | 44+4 reqs / 5,383 in + 84 out (5,467 tok) | ~$0.000858 | ~$0.2491 (of $0.25 rc-4 / ~$2.999 event Gemini cap) |

## Milestone & Review History

- **[CP0]:** Repository initialized from `hackathon-agent-kit`.
- **[CP0 Ideation Review]:** Refined docs/SPEC.md & docs/GOALS.md to center ContextCon's self-learning shared memory thesis (Antibody memory_promote vaccination loop, /mcp guardrail proxy, live Red-Team RFP box, SHA-256 artifact_put certificate, and 2-view UI consolidation).
- **[CP0 Verification Reconcile]:** Merged `claude/hopeful-turing-e2ba45` (`582edc8`) and reconciled errata `E1–E11`, arXiv/DOI citation fixes (`AGDebugger` added; `Loops` still cited in SPEC, DOI-or-drop open), and `6.4` Theme 07/08 refinements across `docs/SPEC.md` and `docs/GOALS.md`.
- **[CP0 Freeze — architect]:** SPEC §1–§4 frozen with errata E1–E11 folded in; §4.1–§4.4 contracts (`DecisionTrace`, HTTP surface, SQL, `MekoClient`); event spend caps MiniMax USD 5 / Gemini USD 3; GOALS adds rc-3 (Dec 23) / rc-4 (Jan 6); CP1 work order `docs/plans/cp1-walking-skeleton.md`. Rubric weights matched a model-extracted page summary (unverified; re-copy verbatim before CP2).
- **[rc-1 Review — reviewer/opus, 2026-12-11]:** 1 P0 (seed served as `Live` under default `MEKO_MODE=local`, fixed by Claude + regression test) and 10 P1s, carried into `docs/plans/cp2-immune-loop.md` §7. CP2 order drafted (engines, `/mcp` proxy, 13 decisions, 2-surface UI, `verify_metrics.py --check`).
- **[CP2 Build — Antigravity `/swarm`, 2026-12-11]:** Merged `rc-1b` (`670e823`). Step 0 pings all PASS (`yugabytedb` `15.12-YB-2026.1.3.2-b0`, `MiniMax-M4`, `gemini-3.8-flash`, Meko Cloud `distinct_cloud_users` E5 `memory_get_all_promoted found=true`). Implemented 4 zero-LLM engines + `/mcp` proxy, 13-decision seed + `verify_metrics.py --write/--check`, live YB SQL/Python parity (`<1e-9`), and 2-surface UI (`OutbreakCanvas`, `AuditReceiptDrawer`, `RedTeamBar`). Captured HackerEarth community Judging Criteria & Submission Guide verbatim (`docs/evidence/rules/hackerearth-judging.md`). Ready for Claude `reviewer` + `judge-auditor` at `rc-2`.
- **[rc-2 Review — reviewer + judge-auditor/opus, 2026-12-11]:** `/usage` before the run: 5h 17%, weekly 8%. `reviewer` **BLOCK**: 4 P0s (hand-typed `0.87` blame fallback; WSMS SQL/Python parity only on #10, diverges on #12; `/mcp` read-ACL bypass; promote gate trusts caller `source_class`). Gates green, no lock violations, `cp0-1` unchanged. `judge-auditor` **54/100** (Meko 13/30, Impact 15/25, Tech 12/20, Innovation 11/15, Presentation 3/10) + P0s: `recallSource: "meko"` not backed by code, #13 fixture states its outcome, datapacks unmapped, shared demo state, LICENSE/disclosures missing, hosted URL + deck required (E1 settled). Full table in `docs/plans/cp2-immune-loop.md` §8. No baseline; this is the first judge score.
- **[rc-3 Build — Antigravity, 2026-12-11]:** Merged `claude/hopeful-turing-e2ba45` (`d4b85bb`). Provisioned 4 Meko Cloud datapacks + 24 memories + 13 conversations/SHA-256 artifacts (`seed_meko.py --write/--check` PASS); implemented honest Hop-1 recall (`recallSource="meko"` only on live `memory_get_all(promoted=true)` hit), `X-Demo-Session` 200-session LRU isolation + `POST /api/demo/reset`, hardened `/mcp` (`MCP_PROXY_TOKEN`, `-32602`, 8 KB cap), neutralized `#13` + `seed/redteam-cases.json` (`10/10` catch, `0/10` FP), session-aware frontend (`prebuild` seed, `crypto.subtle` verify, 5-sentence Explain `#10`), `DISCLOSURES.md` / `MANUAL-FIXES.md` / true-res `1440x900` & `390x844` screenshots, and locally verified `deploy/` Compose stack (`yb`, `yb-init`, `backend`, `frontend`). Tagged `rc-3` for Claude `reviewer` -> VPS deploy.
- **[rc-3 Review — reviewer/opus, 2026-12-11]:** `/usage` 5h 39%, weekly 10%. **BLOCK (3 P0)**, all fixed by Claude on `claude/hopeful-turing-e2ba45`: (1) a stale or failed-write Meko copy could still label `recallSource: "meko"` → now only the exact memory id this deployment wrote and promoted counts; (2) red-team 100%/0% was in-sample by construction → relabeled as a regression gate + DISCLOSURES §7; (3) unbounded public writes to the owner's Meko account → per-hour write budget, bootstrap conversation reused, antibody written once per process, `knowledgebase_search` removed from the stream path. J2–J5 closed; gates green (44 passed + 1 skipped offline, live YB parity passed, `verify_metrics --check` and `seed_meko --check` PASS). Deploy P1s done: `.dockerignore` globs, YB image pinned by digest, Caddy 64KB body cap, deploy limits documented. Open P1s: `seed_meko --check` doesn't fetch artifacts, quarantine `memory_update` uses the seed id, README E5 citation, canary metric circularity, no per-IP rate limit, `compare_digest` on non-ASCII tokens, stale cp1/cp2 screenshot names.
- **[rc-3 Closeout & rc-4 Build — Antigravity, 2026-12-19]:** Merged `021423f`, closed all 7 §7 P1s (`228532e`). Executed `rc4-polish-and-freeze.md`: live 10-vs-10 Gemini `gemini-3.8-flash` benchmark (`5152 -> 315` tok, `93.89%` reduction, est. `$0.000858`, honest limitations in `DISCLOSURES.md` #12), cross-tool `/mcp` immunity proof (`DEC-013 APPROVED -> BLOCKED` at Hop 1, `clientBRecalled=True`, `aclDenied=True`), un-tuned held-out red-team eval (`6/10` catch, `2/10` FP), fixed verdict-strip wrapping in `OutbreakCanvas.tsx`, and captured true-res `1440x900` (`01-hero.png`, `02-workflow.png`, `03-result.png`) + `390x844` (`rc4-mobile-390x844.png`) screenshots with `0` console/network/overflow errors. Tagged `rc-4`.
