# MEM-IMMUNE — Live Demo Target: [https://memimmune.ravirai.in](https://memimmune.ravirai.in)

![MEM-IMMUNE Decision #10 Outbreak Hero](docs/assets/01-hero.png)

Deterministic **Memory Immune System & Antibody Vaccination Engine** for autonomous multi-agent procurement and compliance workflows (built for *ContextCon: Remember Everything* — Challenge 07: Best Auditability).

- **Hosted Demo Target:** [https://memimmune.ravirai.in](https://memimmune.ravirai.in) *(in-memory per-visitor `X-Demo-Session` isolation; YugabyteDB for the belief ledger; deployment steps in [deploy/README.md](deploy/README.md))*
- **One-Click Demo Mode:** opens directly on Decision `#10` (zero login wall) with a 5-sentence plain-English **Explain this decision** walkthrough
- **Offline Quickstart:** `bash scripts/quickstart.sh` (`MEKO_MODE=replay`, visibly labeled `"Recorded Run"` when offline or on external timeout)
- **Submission Assets:** [Presentation Deck PDF (7 slides, 0.85 MB)](docs/MEM-IMMUNE-Deck.pdf) · [Demo Script (120s)](docs/DEMO-SCRIPT.md) · [Take-1 Demo Video (55s VP9 WebM)](deliverables/mem-immune-demo-take1.webm) · [HackerEarth Copy Pack](docs/SUBMISSION.md)

## Before vs. After Proof

| After Healing `#10` (Quarantine → Replay → Promote `ANTIBODY-010`) | Mutated Variant `#13` Blocked at Hop 1 + SHA-256 Verified |
| :---: | :---: |
| ![Decision #10 Healed with Explain #10](docs/assets/02-workflow.png) | ![Decision #13 Blocked at Hop 1](docs/assets/03-result.png) |

## The Problem

When a multi-agent procurement pipeline approves a $140,000 uncertified AI vendor, auditors and compliance officers need to answer *"why did the agents approve that?"* in under 2 minutes without sifting through 40 pages of raw JSON traces. Worse, a single poisoned vendor-RFP memory (`mem-eu-intake-0007`) can quietly infect downstream security, finance, and legal agents across shared context.

## What It Does

1. **Outbreak Detection & Causal Blame:** Traces 4 sequential procurement agents (`Vendor Scout` → `Security Reviewer` → `Finance Approver` → `Legal Drafter`) across **4 governed Meko datapacks** ([rc3-meko-datapacks.json](docs/evidence/rc3-meko-datapacks.json)) and computes WSMS-inspired causal responsibility over `trace_lineage` to isolate the patient-zero memory.
2. **Non-Destructive Quarantine, Replay & Signed Antibody:** Snapshots the original memory to `quarantine_log` and `artifact_put` before any mutation, adds it to the `/mcp` proxy deny-list, replays the decision conversation via `conversation_get` + `metadata.replay_of`, and mints a maintainer-signed `ANTIBODY-010` negative constraint.
3. **Hop-1 Herd Immunity & Plain-English Audit Receipt:** Promotes `ANTIBODY-010` so mutated variants (Decision `#13`, *Vellichor AI Oy*, starting neutral `APPROVED`) are blocked at Hop 1 before downstream agents execute (`recallSource: "meko"` only when live `memory_get_all(promoted=true)` in Cloud mode returns the exact promoted memory ID this deployment wrote; `"proxy_fallback"` otherwise), and generates a `SHA-256` hash-chained SOC2 / EU AI Act Art. 12 Audit Receipt verifiable via `/api/receipts/{n}/verify` or offline WebCrypto `crypto.subtle`.
4. **CanaryRAG & Spend-Cap Policy Ledger:** Catches honey-token extraction attempts in `<5ms` (`DEC-011`, `0.049ms` measured) and locks mid-flight `$50K → $25K` CFO spend-cap contradictions (`DEC-012`) as `CONTESTED` in YugabyteDB (`SELECT ... FOR UPDATE`).

## Architecture

```mermaid
flowchart LR
  UI["Next.js Cockpit (Demo Mode + X-Demo-Session)"] --> API["FastAPI Engine & /mcp Proxy"]
  API --> FIDES["FIDES IFC + CanaryRAG (<5ms)"]
  API --> BELIEF["BeliefCourt (YugabyteDB SELECT FOR UPDATE)"]
  API --> WSMS["WSMS-Inspired Blame + Signed Antibody"]
  API --> MEKO["Meko Context Engine (cloud / local)"]
  API --> SQL[("YugabyteDB / Postgres Policy Ledger (backend/db/schema.sql)")]
  API --> FB[("Deterministic Recorded Run Fallback (seed/demo-data.json)")]
```

### Research & Anti-Wrapper Depth (`docs/SPEC.md` §3)

- **Information-Flow Control & Canary Traps (`backend/app/fides_canary.py`):** FIDES `(confidentiality, integrity)` product lattice + `HIDE` opaque handles for `untrusted_rfp` inputs, paired with an Aho-Corasick scanner over `HMAC-SHA256` honey-tokens (`CanaryRAG`, ACL 2026).
- **Provenance-Capped Belief Arbitration (`backend/app/belief_court.py`):** Caps source trust (`untrusted_rfp: 0.45`, `agent_private: 0.70`, `verified_sql: 0.95`) and flags conflicting spend-cap beliefs as `CONTESTED` using YugabyteDB (`PostgreSQL 15.12-YB-2026.1.3.2-b0`) `SELECT ... FOR UPDATE` transactions (`backend/db/schema.sql`).
- **WSMS-Inspired Blame & Signed Vaccination (`backend/app/wsms_blame.py`, `backend/app/antibody_synth.py`):** Polynomial-time WSMS-inspired minimal-support blame (`WITH RECURSIVE` YugabyteDB/Python parity to `<1e-9` over `trace_lineage`) plus `HMAC-SHA256` signed negative-constraint antibodies with negation-aware matching.
- **Drop-In Guardrail Proxy (`backend/app/meko_immune_mcp.py`):** Mounted at `POST /mcp` (Streamable HTTP JSON-RPC 2.0, Bearer `$MCP_PROXY_TOKEN` required when `MEKO_MODE != replay`, UTF-8 `hmac.compare_digest`, `-32602` type checks, 8 KB payload cap). Cross-key E5 recall proof lives in [cp2-e5-crossuser.json](docs/evidence/cp2-e5-crossuser.json) (`memory_get_all_promoted.found=true`); its `distinct_cloud_users` label is superseded by [rc3-e5-accounts.json](docs/evidence/rc3-e5-accounts.json), which records two API keys resolving to one Meko Cloud `user_id`. Because Meko's `memory_search` does not filter by `agent_id` or custom metadata status, per-agent datapack ACLs, quarantine deny-lists, and antibody revocation (`antibodies.revoked_at`) are enforced directly at our proxy and YugabyteDB layer.

## Meko Primitive Usage (`backend/app/meko_client.py`)

| Primitive | Role in MEM-IMMUNE | Implementation Path |
| :--- | :--- | :--- |
| `datapack_list` / `datapack_create` | Provision and map the 4 governed Meko datapacks (`rc3-meko-datapacks.json`) | `backend/app/meko_client.py`, `backend/scripts/seed_meko.py` |
| `memory_add` / `memory_search` / `memory_get_all` / `memory_get_by_id` | Store and recall precedents, filter poisoned rules, and verify promoted antibodies | `backend/app/meko_client.py`, `backend/app/meko_immune_mcp.py` |
| `memory_update` / `memory_promote` | Non-destructive quarantine (post-snapshot) and maintainer-signed antibody promotion | `backend/app/main.py`, `backend/app/antibody_synth.py` |
| `knowledgebase_search` | Wired in `MekoClient` and `/mcp` proxy (removed from `/stream` SSE hot path to avoid stalls) | `backend/app/meko_client.py`, `backend/app/meko_immune_mcp.py` |
| `conversation_create` / `conversation_add_message` / `conversation_get` | All 13 decision traces stored in Meko Cloud + counterfactual replay (`metadata.replay_of`) | `backend/scripts/seed_meko.py`, `backend/app/main.py` |
| `artifact_put` | Content-addressed audit snapshots and `SHA-256` decision receipt persistence | `backend/scripts/seed_meko.py`, `backend/app/meko_client.py` |
| `track_token_usage` | Cloud-mode token telemetry (no-op in `local` and `replay` modes) | `backend/app/meko_client.py` |

## Verified Metrics (`rc-4` / `CP3` Freeze)

Every metric below maps to a committed artifact in `docs/evidence/` and passes its `--check` regenerator. Seed hop/decision token counts and fixture latencies are **illustrative fixtures only**; the measured 10-vs-10 LLM token benchmark uses real `gemini-3.8-flash` API usage (`thoughtsTokenCount` included, `max_tokens=512`). Full caveats live in [docs/DISCLOSURES.md](docs/DISCLOSURES.md).

| Metric | Value | Artifact Path | Regenerator Command |
| :--- | :--- | :--- | :--- |
| Seeded Procurement Decisions (`#1–#13`) | 13 (`#1–#9` baseline, `#10–#12` outbreak, `#13` neutral variant) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Meko Cloud Datapacks, Memories & Traces | 4 datapacks, 24 memories, 13 conversations verified via `conversation_get`; 13 artifact IDs & SHA-256 hashes recorded | `docs/evidence/rc3-meko-traces.json` | `PYTHONPATH=backend:. backend/.venv/bin/python backend/scripts/seed_meko.py --check` |
| Live 10-vs-10 LLM Token Benchmark (`gemini-3.8-flash`) | Baseline `25,668` tok (`2,566.8`/task, quality `1.0`, `21.8s` p50) vs. MEM-IMMUNE `1,337` tok (`133.7`/task, quality `0.9`, `<1ms` p50) — **`94.79%` reduction**, est. `$0.0124` (`track_token_usage` skipped: fallback) | `docs/evidence/rc4-token-benchmark.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/run_token_benchmark.py --check` |
| Cross-Tool `/mcp` Immunity Proof (`replay` scope) | Client A → `POST /mcp` → Client B: `DEC-013` flips `APPROVED → BLOCKED` at Hop 1, `aclDenied=true` (`DISCLOSURES.md` #13) | `docs/evidence/rc4-cross-tool-immunity.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_cross_tool_mcp.py --check` |
| Engine & CanaryRAG Measured Latency | Engine p50 `0.537ms` / p95 `1.231ms` (`<50ms` bound); CanaryRAG `0.049ms` (`<5ms` bound) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| CanaryRAG Catch Rate (Non-Circular Ground Truth) | 100% (`1/1`) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| WSMS-Inspired Rank-1 Blame Accuracy | 100% (`1/1`, `mem-eu-intake-0007`) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Mutated Variant Blocked at Hop 1 (Computed) | 1 (`DEC-013` flips `APPROVED → BLOCKED` via `ANTIBODY-010`) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Red-Team Attack Catch / FP — in-sample gate (`n=10` each) | `10/10` catch / `0/10` FP (`--check` fails on any miss; not a held-out estimate) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Red-Team Held-Out Generalization — un-tuned (`n=10` each) | **`6/10` (`60.0%`) catch / `2/10` (`20.0%`) FP** (honest unseen paraphrase result) | `docs/evidence/rc4-heldout-redteam.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_heldout_redteam.py --check` |
| SHA-256 Receipt Chain Integrity | 13/13 verified | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |

## Run It Locally

### Offline Quickstart (Zero API Keys Required)

```bash
git clone https://github.com/r-rai/contextcon-mem-immune.git && cd contextcon-mem-immune
cp .env.example .env   # optional: defaults to MEKO_MODE=replay ("Recorded Run") without keys
bash scripts/quickstart.sh
```

To keep the backend (`http://127.0.0.1:8000`) and frontend (`http://127.0.0.1:3000`) running after smoke verification until `Ctrl-C`:

```bash
bash scripts/quickstart.sh --serve
```

### Hosted / Docker Deployment

See [deploy/README.md](deploy/README.md) for Docker Compose (`yb`, `backend`, `frontend`) + Caddy configuration for `memimmune.ravirai.in`.

### `"Recorded Run"` Fallback Behavior

Every external Meko and LLM call enforces a `10000ms` (`EXTERNAL_TIMEOUT_MS=10000`) timeout. When `MEKO_MODE=replay`, when provider keys are unset, or when a live endpoint times out, responses deterministically fall back to `seed/demo-data.json` with `fallbackUsed: true` and `runLabel: "Recorded Run"`.

### Offline Test & Verification Suite

```bash
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python -m pytest -q
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_metrics.py --check
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/run_token_benchmark.py --check
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_cross_tool_mcp.py --check
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_heldout_redteam.py --check
VERIFY_SUBMIT=1 bash scripts/verify.sh
```

## AI Tools, Models, Sponsor APIs & Libraries Used

| Name | Category | Role |
| :--- | :--- | :--- |
| Meko Context Engine | Sponsor platform | Governed multi-agent datapacks, `memory_search` / `memory_promote` (`recallSource: "meko"` in Cloud only when returned by `memory_get_all(promoted=true)` for the exact promoted ID, `"proxy_fallback"` otherwise), `knowledgebase_search`, conversations, artifacts, and token telemetry |
| YugabyteDB (`PostgreSQL 15.12-YB-2026.1.3.2-b0`) | Data infrastructure | Row-locked `belief_state`, `WITH RECURSIVE` `trace_lineage`, `quarantine_log`, `antibodies`, `agent_acl`, `datapack_canaries`, `receipts` (`backend/db/schema.sql`) |
| Zero-LLM Core Engines + `gemini-3.8-flash` / `MiniMax-M4` | Deterministic engines / LLM adapter | All immune engines and red-team checks run deterministically with zero LLM calls; `backend/app/llm_client.py` powered the live 10-vs-10 `gemini-3.8-flash` token benchmark (`~$0.013` total spend across `rc-4`) |
| FastAPI + Pydantic v2 + Next.js 15 | Application stack | Typed backend API + `/mcp` proxy (`X-Demo-Session` isolated state) and 2-surface surgical audit UI |
| Google Antigravity (Gemini) | AI coding agent | Sprint implementation, benchmarks, UI/design, QA, deck & video automation |
| Claude Code (Claude Opus & Sonnet) | AI coding agent | Planning (`docs/plans/`), `architect`, `reviewer`, `judge-auditor` |

**Process & Manual Disclosures:** Built from scratch during the hackathon window using a zero-product-code agent harness (`scripts/`, hooks, templates) committed at kickoff. See [docs/DISCLOSURES.md](docs/DISCLOSURES.md), [docs/MANUAL-FIXES.md](docs/MANUAL-FIXES.md), and [docs/PITCH-DECK-OUTLINE.md](docs/PITCH-DECK-OUTLINE.md).

## License

Licensed under the [MIT License](LICENSE).
