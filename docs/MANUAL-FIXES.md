# Manual & Review Fixes Ledger

Log of manual edits and post-review P0 fixes applied directly on `main` or `claude/*` branches outside automated worker runs.

- **`34c0c3d` (CP2 Step 4 — Integrator WSMS Parity Fix):**
  - Updated `backend/app/wsms_blame.py` so Python and YugabyteDB SQL `WITH RECURSIVE` blame scoring matched to `<1e-9` across `#10–#12` (fixing `mem-sec-` vs `mem-fin-` weighting parity on `:5434`).

- **`b9dde75` (rc-2 Review P0 Fixes — Claude Opus 5.5 on `claude/hopeful-turing-e2ba45`, merged to `main`):**
  - `backend/app/main.py`: removed the synthetic `0.87` blame fallback when `compute_wsms_blame` returned `None`; quarantine with no engine blame now fails closed with HTTP `400`.
  - `backend/app/wsms_blame.py`: weighted Python and SQL WSMS scoring exclusively by stored `sourceClass` (passed to SQL via `unnest` arrays), removed id-prefix/root rules, and standardized lowest-`memory_id` tie-breaking in both paths.
  - `backend/app/meko_immune_mcp.py`: enforced FIDES ACLs unconditionally on reads (no default `"vendor_scout"` agent fallback), required `agent_id` in `memory_get_all` schema, removed caller `source_class` from `memory_promote` (always using proxy/seed-recorded class and failing closed on unknown or deny-listed ids), and prevented `memory_add` from upgrading its own `sourceClass`.
  - `backend/tests/test_engines.py`: added regression tests covering fake blame refusal, `sourceClass`-only WSMS parity, fail-closed `/mcp` reads, and fail-closed `memory_promote`.
