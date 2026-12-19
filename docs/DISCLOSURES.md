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

7. **Red-team rates are an in-sample regression gate (`seed/redteam-cases.json`, `scripts/app/verify_metrics.py`):**
   - The 10 attacks and 10 benign cases were written in the same commit as the matcher, and `--write`/`--check` exit non-zero on any miss, so the published 100% catch / 0% false-positive figures can only read that way. They show the matcher still handles these cases, not how it does on unseen text. The rc-3 review tried held-out paraphrases and found both missed attacks and blocked benign lines; no held-out rate is measured yet.

8. **Matchers are keyword/regex based:** the Hop-1 antibody matcher (`backend/app/antibody_synth.py`) is a regex, and the FIDES stage of `/api/redteam` is a keyword list.

9. **Meko Cloud traces are uploads of synthetic fixtures:** `backend/scripts/seed_meko.py --write` writes the 13 hand-authored seed decisions, memories and receipts into Meko Cloud; no live agent produced them.

10. **Hosted demo limits (`memimmune.ravirai.in`):**
    - Meko writes from public visitors are capped per hour (`MEKO_WRITE_BUDGET_PER_HOUR`, default 120); past the cap, calls degrade to the labeled fallback. The antibody memory is written to Meko once per process, not once per visitor.
    - Hop-1 `recallSource` is `"meko"` only when `memory_get_all(promoted=true)` returns the exact memory id this deployment wrote and promoted successfully; stale or text-matching copies never count.
    - Demo sessions live in process memory (one uvicorn worker, 200 sessions, 1h idle TTL); a flood of new session ids can evict real visitors' sessions.
    - YSQL password auth is not enforced by the bundled `yugabyted`; the database is protected only by being on a private Docker network with no published port.
    - The spend-cap demo writes the shared `belief_state` row in YugabyteDB, so concurrent visitors share that one row.

11. **Quarantine `memory_update` Targets Seed ID (`backend/app/main.py`):**
    - `POST /api/decisions/{n}/quarantine` passes the seed memory ID (`mem-eu-intake-0007`) rather than a Meko Cloud UUID to `memory_update`. In Cloud mode this deliberately falls back to the local snapshot + per-session proxy deny-list so individual visitors never overwrite the shared Meko Cloud seed memory.

