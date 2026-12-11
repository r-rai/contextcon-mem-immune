# Technical Disclosures (`rc-3`)

This document states the exact scope, heuristic constants, and offline/illustrative approximations in MEM-IMMUNE so judges and auditors can inspect every mechanism without ambiguity.

1. **WSMS-Inspired Blame Weights (`backend/app/wsms_blame.py`):**
   - The causal blame score uses fixed heuristic source-class weights (`untrusted_rfp: 9.5`, `agent_private: 1.0`, `verified_sql: 0.25`) over `trace_lineage` minimal supports rather than an exact exponential-subset PODS '25 Shapley / WSMS computation. Both Python and YugabyteDB `WITH RECURSIVE` SQL implementations share these exact constants and tie-break by lowest `memory_id` (`<1e-9` parity).

2. **Fixed KL-Divergence Spike in `BeliefCourt` (`backend/app/belief_court.py`):**
   - Provenance trust caps (`untrusted_rfp: 0.45`, `agent_private: 0.70`, `verified_sql: 0.95`) and Shannon entropy `CONTESTED` gating are computed directly from belief distributions; when multiple competing `untrusted_rfp` values appear in a burst (`>= 2` untrusted values), `evaluate_beliefs` applies a fixed `+2.1` KL-divergence bump to guarantee deterministic `QUARANTINED` lock behavior.

3. **Counterfactual Replay Heal Rule (`backend/app/main.py`):**
   - `POST /api/decisions/{n}/replay` reads prior conversation turns via `conversation_get` and writes a counterfactual replay turn into a new conversation (`metadata.replay_of` + deterministic `seed`), then computes `verdictAfterHeal = "BLOCKED"` deterministically from the policy rule `phase == "outbreak" and not vendor.soc2` without invoking an LLM.

4. **FIDES `HIDE` Opaque Handles (`backend/app/fides_canary.py`):**
   - `wrap_hide_handle` and `evaluate_fides_read` compute and log deterministic `HIDE:<source_class>:<sha256_prefix>` opaque handles for `untrusted_rfp` reads and SSE stage telemetry, rather than redacting or rewriting stored memory text in place.

5. **Illustrative Seed Token Counts & Latencies (`seed/demo-data.json`):**
   - Hop-level and decision-level `tokenUsage` counts and fixture latencies in `seed/demo-data.json` are **illustrative fixtures only**, not measured LLM token savings. All core immune engines and red-team probes execute with zero LLM calls (`$0.00` spend in `rc-3`). Measured 10-vs-10 LLM token benchmarks (`SPEC §6.4 #4`) are deferred to `rc-4`.

6. **Cross-Agent Governance Layer (`backend/app/meko_immune_mcp.py`):**
   - Because Meko Cloud's `memory_search` does not filter by `agent_id` or custom metadata status and promoted memories cannot be updated or demoted (`E3`–`E6`, `E9`), per-agent datapack ACLs, quarantine deny-lists, and antibody revocation (`antibodies.revoked_at`) are enforced in our `/mcp` proxy and YugabyteDB layer. Cross-key E5 verification (`docs/evidence/rc3-e5-accounts.json`) used two distinct API keys (`MEKO_API_KEY`, `MEKO_API_KEY_AGENT_B`) resolving to the same Meko Cloud `user_id`.
