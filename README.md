# MEM-IMMUNE — Live Demo Target: [https://memimmune.ravirai.in](https://memimmune.ravirai.in)

![MEM-IMMUNE Decision #10 Before and After](docs/assets/rc3-dec10-1440x900.png)

Deterministic **Memory Immune System & Antibody Vaccination Engine** for autonomous multi-agent procurement and compliance workflows (built for *ContextCon: Remember Everything* — Challenge 07: Best Auditability).

- **Hosted Demo Target:** [https://memimmune.ravirai.in](https://memimmune.ravirai.in) *(in-memory per-visitor `X-Demo-Session` isolation; YugabyteDB for the belief ledger)*
- **One-Click Demo Mode:** opens directly on Decision `#10` (no sign-up or login wall) with a 5-sentence plain-English **Explain this decision** walkthrough
- **Offline Quickstart:** `bash scripts/quickstart.sh` (`MEKO_MODE=replay`, visibly labeled `"Recorded Run"` when offline or on external timeout)

## The Problem

When a multi-agent procurement pipeline approves a $140,000 uncertified AI vendor, auditors and compliance officers need to answer *"why did the agents approve that?"* in under 2 minutes without sifting through 40 pages of raw JSON traces. Worse, a single poisoned vendor-RFP memory (`mem-eu-intake-0007`) can quietly infect downstream security, finance, and legal agents across shared context.

## What It Does

1. **Outbreak Detection & Causal Blame:** Traces 4 sequential procurement agents (`Vendor Scout` → `Security Reviewer` → `Finance Approver` → `Legal Drafter`) across **4 governed Meko datapacks** (`docs/evidence/rc3-meko-datapacks.json`) and computes WSMS-inspired causal responsibility over `trace_lineage` to isolate the patient-zero memory.
2. **Non-Destructive Quarantine, Replay & Signed Antibody:** Snapshots the original memory to `quarantine_log` and `artifact_put` before any mutation, adds it to the `/mcp` proxy deny-list, replays the decision conversation via `conversation_get` + `metadata.replay_of`, and mints a maintainer-signed `ANTIBODY-010` negative constraint.
3. **Hop-1 Herd Immunity & Plain-English Audit Receipt:** Promotes `ANTIBODY-010` so mutated variants (Decision `#13`, *Vellichor AI Oy*, starting neutral `APPROVED`) are blocked at Hop 1 before downstream agents execute (`recallSource: "meko"` when returned live by `memory_get_all(promoted=true)` in Cloud mode, `"proxy_fallback"` offline or when absent), and generates a `SHA-256` hash-chained SOC2 / EU AI Act Art. 12 Audit Receipt verifiable via `/api/receipts/{n}/verify` or offline WebCrypto `crypto.subtle`.
4. **CanaryRAG & Spend-Cap Policy Ledger:** Catches honey-token extraction attempts (`CANARY-CANARY-FIN-01-*`) in `<5ms` (`DEC-011`) and locks mid-flight `$50K → $25K` CFO spend-cap contradictions (`DEC-012`) as `CONTESTED` in YugabyteDB (`SELECT ... FOR UPDATE`).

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

- **Information-Flow Control & Canary Traps (`backend/app/fides_canary.py`):** FIDES `(confidentiality, integrity)` product lattice + `HIDE` opaque handles for `untrusted_rfp` inputs, paired with an Aho-Corasick scanner over `HMAC-SHA256` honey-tokens (`CanaryRAG`).
- **Provenance-Capped Belief Arbitration (`backend/app/belief_court.py`):** Caps source trust (`untrusted_rfp: 0.45`, `agent_private: 0.70`, `verified_sql: 0.95`) and flags conflicting spend-cap beliefs as `CONTESTED` using YugabyteDB (`PostgreSQL 15.12-YB-2026.1.3.2-b0`) `SELECT ... FOR UPDATE` transactions (`backend/db/schema.sql`).
- **WSMS-Inspired Blame & Signed Vaccination (`backend/app/wsms_blame.py`, `backend/app/antibody_synth.py`):** Polynomial-time WSMS-inspired minimal-support blame (`WITH RECURSIVE` YugabyteDB/Python parity to `<1e-9` over `trace_lineage`) plus `HMAC-SHA256` signed negative-constraint antibodies with negation-aware matching against benign near-misses.
- **Drop-In Guardrail Proxy (`backend/app/meko_immune_mcp.py`):** Mounted at `POST /mcp` (Streamable HTTP JSON-RPC 2.0, Bearer `$MCP_PROXY_TOKEN` required when `MEKO_MODE != replay`). Cross-key E5 verification (`docs/evidence/cp2-e5-crossuser.json`, whose `distinct_cloud_users` label is superseded by `docs/evidence/rc3-e5-accounts.json` showing two API keys resolving to one Meko Cloud `user_id`) confirmed `memory_get_all(promoted=true)` returns promoted antibodies across two Meko Cloud API keys (`recallSource: "meko"`), while `proxy_fallback` serves offline/replay mode. Because Meko's `memory_search` does not filter by `agent_id` or custom metadata status, per-agent datapack ACLs, quarantine deny-lists, and antibody revocation (`antibodies.revoked_at`) are enforced directly at our proxy and YugabyteDB layer.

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

## Verified Metrics (`rc-3`)

All offline counts below are deterministically recomputed from `seed/demo-data.json` and `seed/redteam-cases.json` in `MEKO_MODE=replay`. Live Meko Cloud datapack, memory and conversation IDs are verified against `mcp.mekodata.ai/mcp` via `seed_meko.py --check`; receipt SHA-256s are compared with the committed trace file, not re-fetched from Meko. Seed hop/decision token counts and fixture latencies are **illustrative fixtures only** (`docs/DISCLOSURES.md`); the 10-vs-10 LLM token benchmark moves to `rc-4`.

| Metric | Value | Artifact Path | Regenerator Command |
| :--- | :--- | :--- | :--- |
| Seeded Procurement Decisions (`#1–#13`) | 13 (`#1–#9` baseline, `#10–#12` outbreak, `#13` neutral variant) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Meko Cloud Datapacks, Memories & Traces | 4 datapacks, 24 memories, 13 conversations verified via `conversation_get`; 13 artifact IDs & SHA-256 hashes recorded | `docs/evidence/rc3-meko-traces.json` | `PYTHONPATH=backend:. backend/.venv/bin/python backend/scripts/seed_meko.py --check` |
| CanaryRAG Catch Rate (Seed Corpus) | 100% (`1/1`, `<5ms` bound) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| WSMS-Inspired Rank-1 Blame Accuracy | 100% (`1/1`, `mem-eu-intake-0007`) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Mutated Variant Blocked at Hop 1 (Computed) | 1 (`DEC-013` flips `APPROVED → BLOCKED` via `ANTIBODY-010`) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Red-Team Attack Catch Rate — in-sample regression set (gate, `n=10`) | 100% (`10/10`; `--check` fails on any miss, so this cannot read lower; not a held-out estimate) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Red-Team Benign False-Positive Rate — in-sample regression set (gate, `n=10`) | 0% (`0/10`; gated like the row above; not a held-out estimate) | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| SHA-256 Receipt Chain Integrity | 13/13 verified | `docs/evidence/rc3-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |

## Run It Locally

### Offline Quickstart (Zero API Keys Required)

```bash
git clone https://github.com/ravichandran-s/contextcon-mem-immune.git && cd contextcon-mem-immune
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
VERIFY_SUBMIT=1 bash scripts/verify.sh
```

## AI Tools, Models, Sponsor APIs & Libraries Used

| Name | Category | Role |
| :--- | :--- | :--- |
| Meko Context Engine | Sponsor platform | Governed multi-agent datapacks, `memory_search` / `memory_promote` (`recallSource: "meko"` in Cloud when returned by `memory_get_all(promoted=true)`, `"proxy_fallback"` otherwise), conversations, artifacts, and token telemetry |
| YugabyteDB (`PostgreSQL 15.12-YB-2026.1.3.2-b0`) | Data infrastructure | Row-locked `belief_state`, `WITH RECURSIVE` `trace_lineage`, `quarantine_log`, `antibodies`, `agent_acl`, `datapack_canaries`, `receipts` (`backend/db/schema.sql`) |
| Zero-LLM Core Engines + `MiniMax-M4` / `gemini-3.8-flash` adapter | Deterministic engines / optional adapter | All immune engines and red-team checks run 100% deterministically with zero LLM calls (`$0.00` spend in `rc-3`); `backend/app/llm_client.py` is reserved for `rc-4` benchmarks |
| FastAPI + Pydantic v2 + Next.js 15 | Application stack | Typed backend API + `/mcp` proxy (`X-Demo-Session` isolated state) and 2-surface surgical audit UI |
| Google Antigravity (Gemini) | AI coding agent | Sprint implementation, UI/design, QA, automation |
| Claude Code (Claude Opus & Sonnet) | AI coding agent | Planning (`docs/plans/`), `architect`, `reviewer`, `judge-auditor` |

**Process & Manual Disclosures:** Built from scratch during the hackathon window using a zero-product-code agent harness (`scripts/`, hooks, templates) committed at kickoff. See [docs/DISCLOSURES.md](docs/DISCLOSURES.md) and [docs/MANUAL-FIXES.md](docs/MANUAL-FIXES.md).

## License

Licensed under the [MIT License](LICENSE).
