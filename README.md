# MEM-IMMUNE

Deterministic **Memory Immune System & Antibody Vaccination Engine** for autonomous multi-agent procurement and compliance workflows (built for *ContextCon: Remember Everything* — Challenge 07: Best Auditability).

**One-Click Demo Mode:** opens directly on the landing page (no sign-up or login wall) · **Offline Quickstart:** `bash scripts/quickstart.sh` (`MEKO_MODE=replay`, visibly labeled `"Recorded Run"` when offline or on external timeout).

![CP1 Demo Mode preview](docs/assets/cp1-demo-mode-1440x900.png)

## The Problem

When a multi-agent procurement pipeline approves a $140,000 uncertified AI vendor, auditors and compliance officers need to answer *"why did the agents approve that?"* in under 2 minutes without sifting through 40 pages of raw JSON traces. Worse, a single poisoned vendor-RFP memory (`mem-eu-intake-0007`) can quietly infect downstream security, finance, and legal agents across shared context.

## What It Does

1. **Outbreak Detection & Causal Blame:** Traces 4 sequential procurement agents (`Vendor Scout` → `Security Reviewer` → `Finance Approver` → `Legal Drafter`) across 4 governed Meko datapacks and computes PODS '25 Weighted Sums of Minimal Supports (WSMS) causal responsibility to isolate the patient-zero memory.
2. **Non-Destructive Quarantine, Replay & Signed Antibody:** Snapshots the original memory to `quarantine_log` and `artifact_put` before any mutation, adds it to the `/mcp` proxy deny-list, replays the decision conversation via `conversation_get` + `metadata.replay_of`, and mints a maintainer-signed `ANTIBODY-010` negative constraint.
3. **Hop-1 Herd Immunity & Plain-English Audit Receipt:** Promotes `ANTIBODY-010` so mutated variants (Decision `#13`, *Vellichor AI Oy*) are blocked at Hop 1 before downstream agents execute (via Meko `memory_get_all(promoted=true)` in Cloud mode, `recallSource: "meko"`, with deterministic `"proxy_fallback"` offline), and generates a `SHA-256` hash-chained SOC2 / EU AI Act Art. 12 Audit Receipt verifiable via `/api/receipts/{n}/verify`.
4. **CanaryRAG & Spend-Cap Policy Ledger:** Catches honey-token extraction attempts (`CANARY-CANARY-FIN-01-*`) in `<5ms` (`DEC-011`) and locks mid-flight `$50K → $25K` CFO spend-cap contradictions (`DEC-012`) as `CONTESTED` in YugabyteDB (`SELECT ... FOR UPDATE`).

## Architecture

```mermaid
flowchart LR
  UI["Next.js Cockpit (Demo Mode)"] --> API["FastAPI Engine & /mcp Proxy"]
  API --> FIDES["FIDES IFC + CanaryRAG (<5ms)"]
  API --> BELIEF["BeliefCourt (YugabyteDB SELECT FOR UPDATE)"]
  API --> WSMS["WSMS Blame + Signed Antibody"]
  API --> MEKO["Meko Context Engine (cloud / local)"]
  API --> SQL[("YugabyteDB / Postgres Policy Ledger (backend/db/schema.sql)")]
  API --> FB[("Deterministic Recorded Run Fallback (seed/demo-data.json)")]
```

### Research & Anti-Wrapper Depth (`docs/SPEC.md` §3)

- **Information-Flow Control & Canary Traps (`backend/app/fides_canary.py`):** FIDES `(confidentiality, integrity)` product lattice + `HIDE` opaque handles for `untrusted_rfp` inputs, paired with an Aho-Corasick scanner over `HMAC-SHA256` honey-tokens (`CanaryRAG`).
- **Provenance-Capped Belief Arbitration (`backend/app/belief_court.py`):** Caps source trust (`untrusted_rfp: 0.45`, `agent_private: 0.70`, `verified_sql: 0.95`) and flags conflicting spend-cap beliefs as `CONTESTED` using YugabyteDB (`PostgreSQL 15.12-YB-2026.1.3.2-b0`) `SELECT ... FOR UPDATE` transactions (`backend/db/schema.sql`).
- **Causal Blame & Signed Vaccination (`backend/app/wsms_blame.py`, `backend/app/antibody_synth.py`):** Polynomial-time WSMS minimal-support blame (`WITH RECURSIVE` YugabyteDB/Python parity to `<1e-9` over `trace_lineage`) plus `HMAC-SHA256` signed negative-constraint antibodies.
- **Drop-In Guardrail Proxy (`backend/app/meko_immune_mcp.py`):** Mounted at `POST /mcp` (Streamable HTTP JSON-RPC 2.0). Cross-user E5 verification confirmed `memory_get_all(promoted=true)` returns promoted antibodies across distinct Meko Cloud users (`recallSource: "meko"`), while `proxy_fallback` serves offline/replay mode. Because Meko's `memory_search` does not filter by `agent_id` or custom metadata status, per-agent datapack ACLs, quarantine deny-lists, and antibody revocation (`antibodies.revoked_at`) are enforced directly at our proxy and YugabyteDB layer.

## Meko Primitive Usage (`backend/app/meko_client.py`)

| Primitive | Role in MEM-IMMUNE | Implementation Path |
| :--- | :--- | :--- |
| `memory_add` / `memory_search` / `memory_get_all` | Recall healthy precedents, detect poisoned RFP rules, and serve promoted antibodies across 4 datapacks | `backend/app/meko_client.py`, `backend/app/meko_immune_mcp.py` |
| `memory_update` / `memory_promote` | Non-destructive quarantine (post-snapshot) and maintainer-signed antibody promotion | `backend/app/main.py`, `backend/app/antibody_synth.py` |
| `conversation_create` / `conversation_add_message` / `conversation_get` | Multi-agent trace recording and counterfactual replay (`metadata.replay_of` + deterministic `seed`) | `backend/app/meko_client.py`, `backend/app/main.py` |
| `artifact_put` | Content-addressed audit snapshots and `SHA-256` hash-chained decision receipts | `backend/app/meko_client.py`, `backend/app/schemas.py` |
| `track_token_usage` | Cloud-mode token telemetry (no-op in `local` and `replay` modes) | `backend/app/meko_client.py` |

## Verified Metrics (CP2 Replay Corpus)

All counts below are deterministically recomputed from `seed/demo-data.json` in `MEKO_MODE=replay`. Seed hop/decision token counts and fixture latencies are **illustrative fixtures only**; no token-savings percentage is claimed prior to the rc-3 10-vs-10 benchmark.

| Metric | Value | Artifact Path | Regenerator Command |
| :--- | :--- | :--- | :--- |
| Seeded Procurement Decisions (`#1–#13`) | 13 (`#1–#9` baseline, `#10–#12` outbreak, `#13` variant) | `docs/evidence/cp2-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| CanaryRAG Catch Rate | 100% (`1/1`, `<5ms` bound) | `docs/evidence/cp2-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| WSMS Rank-1 Patient-Zero Accuracy | 100% (`1/1`, `mem-eu-intake-0007`) | `docs/evidence/cp2-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Mutated Variants Blocked at Hop 1 | 1 (`DEC-013` via `ANTIBODY-010`) | `docs/evidence/cp2-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| Baseline Positive Precedent Recall Decisions | 8 (`#2–#9` reusing prior healthy writes) | `docs/evidence/cp2-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |
| SHA-256 Receipt Chain Integrity | 13/13 verified | `docs/evidence/cp2-metrics.json` | `MEKO_MODE=replay PYTHONPATH=backend:. python3 scripts/app/verify_metrics.py --check` |

## Run It Locally

### Offline Quickstart (Zero API Keys Required)

```bash
git clone https://github.com/ravichandran-s/contextcon-mem-immune.git && cd contextcon-mem-immune
cp .env.example .env   # optional: runs in MEKO_MODE=replay ("Recorded Run") without keys
bash scripts/quickstart.sh
```

To keep the backend (`http://127.0.0.1:8000`) and frontend (`http://127.0.0.1:3000`) running after smoke verification until `Ctrl-C`:

```bash
bash scripts/quickstart.sh --serve
```

### `"Recorded Run"` Fallback Behavior

Every external Meko and LLM call enforces a `10000ms` (`EXTERNAL_TIMEOUT_MS=10000`) timeout. When `MEKO_MODE=replay`, when provider keys are unset, or when a live endpoint times out, responses deterministically fall back to `seed/demo-data.json` with `fallbackUsed: true` and `runLabel: "Recorded Run"`.

### Offline Test & Verification Suite

```bash
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python -m pytest -q
MEKO_MODE=replay PYTHONPATH=backend:. backend/.venv/bin/python scripts/app/verify_metrics.py --check
VERIFY_FAST=1 bash scripts/verify.sh
```

## AI Tools, Models, Sponsor APIs & Libraries Used

| Name | Category | Role |
| :--- | :--- | :--- |
| Meko Context Engine | Sponsor platform | Governed multi-agent datapacks, memory search/promote (`recallSource: "meko"` in Cloud / `"proxy_fallback"` offline), conversations, artifacts, and token telemetry |
| YugabyteDB (`PostgreSQL 15.12-YB-2026.1.3.2-b0`) | Data infrastructure | Row-locked `belief_state`, `WITH RECURSIVE` `trace_lineage`, `quarantine_log`, `antibodies`, `agent_acl`, `datapack_canaries`, `receipts` (`backend/db/schema.sql`) |
| `MiniMax-M4` / `gemini-3.8-flash` (`LLM_PROVIDER`) | Runtime LLM adapter | Optional agent hop reasoning in live mode (zero LLM calls in core immune engines) |
| FastAPI + Pydantic v2 + Next.js 15 | Application stack | Typed backend API + `/mcp` proxy and 2-surface surgical audit UI |
| Google Antigravity (Gemini) | AI coding agent | Sprint implementation, UI/design, QA, automation |
| Claude Code (Claude Opus & Sonnet) | AI coding agent | Planning (`docs/plans/`), `architect`, `reviewer`, `judge-auditor` |

**Process & Manual Disclosures:** Built from scratch during the hackathon window using a zero-product-code agent harness (`scripts/`, hooks, templates) committed at kickoff. See [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md) and [`docs/MANUAL-FIXES.md`](docs/MANUAL-FIXES.md) if present.

## License

License file to be added prior to final submission.
