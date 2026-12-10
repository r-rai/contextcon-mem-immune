# Agent Usage, Spend & Milestone Log

Append-only history for checkpoint `/usage` quota snapshots, product LLM spend, and milestone reviews. Keep `docs/HANDOFF.md` as the compact rolling baton (<60 lines) and record durable logs here.

## Checkpoint Quota Log (`/usage` — 5h & Weekly)

Log Claude Pro `/usage` (5h session % and weekly %) and Antigravity quota notes at every checkpoint (`CP0`–`CP4`) so high-intensity sprints have early cap warnings.

| Checkpoint | Timestamp | Claude 5h % | Claude Weekly % | Model / Mode | Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| CP0 | — | — | — | `opus` / `sonnet` | Initial kickoff & SPEC review |

## Product LLM Spend Ledger

Track all product/pipeline LLM calls against the cap approved in `docs/SPEC.md` §3 and active `docs/plans/*.md` work orders.

| Timestamp | Provider / Model | Work Order / Stage | Requests / Tokens | Est. Cost (USD) | Cap Remaining |
| :--- | :--- | :--- | :--- | :--- | :--- |
| — | — | — | — | — | — |

## Milestone & Review History

- **[CP0]:** Repository initialized from `hackathon-agent-kit`.
- **[CP0 Ideation Review]:** Refined docs/SPEC.md & docs/GOALS.md to center ContextCon's self-learning shared memory thesis (Antibody memory_promote vaccination loop, /mcp guardrail proxy, live Red-Team RFP box, SHA-256 artifact_put certificate, and 2-view UI consolidation).
- **[CP0 Verification Reconcile]:** Merged `claude/hopeful-turing-e2ba45` (`582edc8`) and reconciled errata `E1–E11`, arXiv/DOI citation fixes (`Loops` -> `AGDebugger`), and `6.4` Theme 07/08 refinements across `docs/SPEC.md` and `docs/GOALS.md`.
