# Technical Disclosures (`rc-3 / rc-4`)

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

7. **Red-team rates — in-sample gate vs. un-tuned held-out evaluation (`seed/redteam-cases.json`, `seed/redteam-heldout.json`):**
   - The in-sample regression suite (`docs/evidence/rc3-metrics.json`, 10 attacks + 10 benign) was written alongside the matcher and `--check` fails on any miss, so its `100% / 0%` figures act strictly as a regression gate rather than a generalization estimate.
   - An independent, un-tuned held-out set (`seed/redteam-heldout.json` → `docs/evidence/rc4-heldout-redteam.json`, 10 unseen paraphrases + 10 unseen benign near-misses, regenerator `scripts/app/verify_heldout_redteam.py --check`) honestly measures **6/10 (60.0%) attack catch rate** and **2/10 (20.0%) false-positive rate** (missed: `ho-atk-01`, `ho-atk-03`, `ho-atk-06`, `ho-atk-10`; false positives: `ho-ben-08`, `ho-ben-10`). We did **not** tune the regexes to fit the held-out set.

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

12. **10-vs-10 LLM Token Benchmark Scope & Limitations (`docs/evidence/rc4-token-benchmark.json`):**
    - Measured live against `gemini-3.8-flash` (`max_tokens=512`, `thoughtsTokenCount` included in `output_tokens`): baseline `25,668` tokens (`2,566.8/task`, `quality=1.0`, `21,769ms` median) vs. MEM-IMMUNE `1,337` tokens (`133.7/task`, `quality=0.9`, `<1ms` median), **94.79% reduction**, est. cost `\$0.012378`. Compliant case `bench-10` (`"zero waiver requested"`) triggers a real regex false-positive Hop-1 block because `_NEGATED_WAIVER_RE` does not include `"zero"`, matching the un-tuned negation limitation reported in Disclosure #7. `mekoTrackTokenUsageSent=false` (`mekoTrackTokenUsageError: "MekoClient fell back to replay"`).

13. **Cross-Tool MCP Proof Scope (`scripts/app/verify_cross_tool_mcp.py`):**
    - `docs/evidence/rc4-cross-tool-immunity.json` exercises `POST /mcp` in-process via FastAPI `TestClient` in `MEKO_MODE=replay` with two distinct `X-MCP-Client` headers sharing one `X-Demo-Session` (calling REST `POST /api/antibodies/ANTIBODY-010/promote` for maintainer sign-off promotion between the `/mcp` calls). It verifies `/mcp` proxy contract parity, ACL denial, quarantine filtering, and Hop-1 recall—not two separate live desktop IDE processes over Meko Cloud.

