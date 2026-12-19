# Machine-Checkable Hackathon Goals — MEM-IMMUNE (`contextcon-mem-immune`)

Write verifiable end states backed by an executable command, committed artifact, or host-verified browser screenshot — never vague process prompts. Log `/usage` (5h and weekly %) and LLM/Meko token spend in `docs/AGENT-LOG.md` at every checkpoint (`CP0`–`CP4`).

## Checkpoint Schedule
- **CP0 (Day 1 PM — Dec 10, 2026):** 4-stage research funnel + conflict table, 4-mechanism Paper-to-Toy provenance, and frozen-contract plan drafted in `docs/SPEC.md` and reviewed by `architect`.
- **CP1 (Day 2 — Dec 12, 2026):** Work order `docs/plans/cp1-walking-skeleton.md`. Requires: E5 cross-agent promote/recall ping (cloud + local) recorded; contract files materialized from SPEC §4.1–§4.4; walking skeleton (`FastAPI` + `Next.js` + `MekoClient` 3 modes) serving the seed; live Meko + YugabyteDB `SELECT 1` + MiniMax/Gemini pings PASS; `bash scripts/quickstart.sh` runs offline in `replay`; first remote push & green CI (`verify.yml`); tagged `rc-1`.
- **CP2 (Days 3–4 Mid-Sprint — Dec 14–16, 2026):** Parallel 3-worker native build (all 4 deterministic engines + `/mcp` guardrail proxy + 2-surface `OutbreakCanvas`/`AuditReceiptDrawer` + `RedTeamBar` + 13 seeded procurement decisions proving Antibody `memory_promote` herd immunity) + independent `judge-auditor` review + `/usage` check + scope trim, tagged `rc-2`.
- **rc-3 (Dec 23, 2026) and rc-4 (Jan 6, 2027):** `reviewer` pass on the diff since the previous tag, `/usage` logged, and the HackerEarth Submit form re-checked for E1 (live URL/deck) and verbatim rubric text.
- **CP3 (Freeze — Jan 15, 2027, T-48h):** `freeze` tag + Gemini high-quality verification pass + fresh-clone dry run (`bash scripts/quickstart.sh` in `/tmp/fresh-check`) + `docs/DEMO-SCRIPT.md` + Take-1 backup video (<5 min).
- **CP4 (Submit — Jan 17, 2027 by 09:00 PM IST, >=2h before 11:00 PM IST cutoff):** Final `judge-auditor` pass + <5 min demo video + public repo (deck PDF `<= 5 MB` nice-to-have unless the Submit form requires it, E1) + `cleanup-for-submit.sh --apply` + `VERIFY_SUBMIT=1 bash scripts/verify.sh` pass + final HackerEarth publish.

## Tier 1 — Code, Compliance & Evidence-Integrity Gate (0 Tokens)
- [x] `bash scripts/verify.sh` exits `0` (zero secrets, zero placeholders, intact `docs/HANDOFF.md` sections, clean typecheck & build).
- [x] By **CP1**: Remote branch pushed and `.github/workflows/verify.yml` passes green.
- [x] By **CP3**: Fresh-clone dry run executes `bash scripts/quickstart.sh` verbatim in `/tmp/fresh-check` with exit `0`.
- [x] **Evidence-Integrity:** Every metric in `README.md` or slides is backed by a committed artifact in `docs/evidence/` and passes `--check` (`verify_metrics.py`, `run_token_benchmark.py`, `verify_cross_tool_mcp.py`, `verify_heldout_redteam.py`); any pre-recorded fallback is visibly labeled `"Recorded Run"`.
- [x] At **CP4**: `VERIFY_SUBMIT=1 bash scripts/verify.sh` exits `0` (zero placeholder brackets, images present, `## Verified Metrics` artifacts committed, `.env.example` parity checked, `LICENSE` present).

## Tier 2 — Contract, Provider Ping & Backend Gate (Worker 1)
- [x] By **CP1**: Live Meko (`mcp.mekodata.ai/mcp`), YugabyteDB/Postgres (`SELECT 1`), and LLM (`minimax` dev / `gemini` submit) pings succeed and are recorded in `docs/HANDOFF.md` + `docs/evidence/cp1-pings.json` & `cp2-pings.json`.
- [x] By **CP1**: E5 ping recorded — agent A `memory_promote`s, agent B recalls via `memory_get_all(promoted=true)` (`cp2-e5-crossuser.json`; two API keys resolving to one Cloud `user_id` documented in `rc3-e5-accounts.json`).
- [x] Deterministic core engines (`fides_canary.py`, `belief_court.py`, `wsms_blame.py` `WITH RECURSIVE` CTE, `antibody_synth.py`) and `/mcp` guardrail proxy (`meko_immune_mcp.py`) execute in `<50ms` (`0.537ms` p50 / `1.231ms` p95) with zero LLM calls.
- [x] Core pipeline satisfies `docs/SPEC.md` §3 timeout & cost contract (`<300ms` progressive stage pills, `10s` hard external timeout, `fallbackUsed: true` seeded fallback on missing keys or timeout).
- [x] Offline smoke tests (`pytest -q`) pass with `0` failures (`48 passed, 1 skipped`) in-process with no running server, DB, or live API keys (covering all 13 decisions, `/mcp` proxy parity, non-ASCII Bearer auth, and `SHA-256` Audit Certificate verification).

## Tier 3 — Deliverable & Demo Gate (Workers 2 & 3)
- [x] By **CP1**: `bash scripts/quickstart.sh` starts backend + frontend offline (`MEKO_MODE=replay`, no keys) and `GET /api/decisions` returns 13 seed decisions with `fallbackUsed: true`.
- [ ] By **rc-3** (required since E1 settled 2026-12-11): hosted live URL `https://memimmune.ravirai.in` returns HTTP `200` and Demo Mode resets per visitor *(pending user Cloudflare DNS A record + VPS SSH deploy via `deploy/README.md`; local Docker Compose verified PASS)*.
- [x] Desktop (`1440x900`) and mobile (`390x844`) views render above the fold in `<3s` with `0` horizontal overflow, `0` console errors, and `0` failed `4xx/5xx` requests.
- [x] Clicking `Demo Mode` loads Decision `#10` in `OutbreakCanvas`; 1-click **Quarantine (`memory_update`) -> Replay (`conversation_get`) -> Mint Antibody (`memory_promote`)** flips the verdict strip red -> green, blocks Decision `#13` (and live `RedTeamBar` adversarial input) at Hop 1 in `<300ms`, and verifies the `SHA-256` hash-chained Audit Certificate (`artifact_put`).
- [x] 3 host-verified screenshots copied into `docs/assets/01-hero.png`, `02-workflow.png`, `03-result.png` (+ `rc4-mobile-390x844.png`).

## Bounded `/goal` Recipes
- **Antigravity (`/goal`)**: Use for multi-step build + verification slices on Gemini Ultra 5x (`bash scripts/verify.sh` + deliverable QA).
- **Claude Code (`/goal` — use sparingly on Claude Pro; never `/loop`)**:
  ```text
  /goal VERIFY_FAST=1 bash scripts/verify.sh and pytest -q both exit 0 with 0 failures.
  ```
