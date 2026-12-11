# Agent Usage, Spend & Milestone Log

Append-only history for checkpoint `/usage` quota snapshots, product LLM spend, and milestone reviews. Keep `docs/HANDOFF.md` as the compact rolling baton (<60 lines) and record durable logs here.

## Checkpoint Quota Log (`/usage` — 5h & Weekly)

Log Claude Pro `/usage` (5h session % and weekly %) and Antigravity quota notes at every checkpoint (`CP0`–`CP4`) so high-intensity sprints have early cap warnings.

| Checkpoint | Timestamp | Claude 5h % | Claude Weekly % | Model / Mode | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| CP0 | — | — | — | `opus` / `sonnet` | Initial kickoff & SPEC review |
| CP0 freeze | 2026-12-10 | not captured — user to fill | not captured — user to fill | `opus` (architect skill) | Contract freeze + seed stub + CP1 work order; 1 web-fetch subagent for rubric |
| rc-1 review | 2026-12-11T02:41Z | 8% | 6% | `opus` (main + `reviewer` subagent) | rc-1 review + CP2 work order `cp2-immune-loop.md` |

## Product LLM Spend Ledger

Track all product/pipeline LLM calls against the cap approved in `docs/SPEC.md` §3 and active `docs/plans/*.md` work orders.

| Timestamp | Provider / Model | Work Order / Stage | Requests / Tokens | Est. Cost (USD) | Cap Remaining |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 2026-12-10T18:02Z | MiniMax / `MiniMax-M4` | `cp1-walking-skeleton` Step 3 ping | 1 req / 206 in + 13 out | ~$0.0001 | ~$0.4999 (of $0.50 CP1 / $5.00 event) |
| 2026-12-10T18:02Z | Gemini / `gemini-2.5-flash` | `cp1-walking-skeleton` Step 3 ping | 1 req / 0 tokens (HTTP 404 model deprecated; recommends `gemini-3.5-flash-lite`) | $0.0000 | $0.2500 (of $0.25 CP1 / $3.00 event) |

## Milestone & Review History

- **[CP0]:** Repository initialized from `hackathon-agent-kit`.
- **[CP0 Ideation Review]:** Refined docs/SPEC.md & docs/GOALS.md to center ContextCon's self-learning shared memory thesis (Antibody memory_promote vaccination loop, /mcp guardrail proxy, live Red-Team RFP box, SHA-256 artifact_put certificate, and 2-view UI consolidation).
- **[CP0 Verification Reconcile]:** Merged `claude/hopeful-turing-e2ba45` (`582edc8`) and reconciled errata `E1–E11`, arXiv/DOI citation fixes (`AGDebugger` added; `Loops` still cited in SPEC, DOI-or-drop open), and `6.4` Theme 07/08 refinements across `docs/SPEC.md` and `docs/GOALS.md`.
- **[CP0 Freeze — architect]:** SPEC §1–§4 frozen with errata E1–E11 folded in; §4.1–§4.4 contracts (`DecisionTrace`, HTTP surface, SQL, `MekoClient`); event spend caps MiniMax USD 5 / Gemini USD 3; GOALS adds rc-3 (Dec 23) / rc-4 (Jan 6); CP1 work order `docs/plans/cp1-walking-skeleton.md`. Rubric weights matched a model-extracted page summary (unverified; re-copy verbatim before CP2).
- **[rc-1 Review — reviewer/opus, 2026-12-11]:** 1 P0 (seed served as `Live` under default `MEKO_MODE=local`, fixed by Claude + regression test) and 10 P1s, carried into `docs/plans/cp2-immune-loop.md` §7. CP2 order drafted (engines, `/mcp` proxy, 13 decisions, 2-surface UI, `verify_metrics.py --check`).
