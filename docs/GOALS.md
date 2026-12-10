# Machine-Checkable Hackathon Goals — MEM-IMMUNE (`contextcon-mem-immune`)

Write verifiable end states backed by an executable command, committed artifact, or host-verified browser screenshot — never vague process prompts. Log `/usage` (5h and weekly %) and LLM/Meko token spend in `docs/AGENT-LOG.md` at every checkpoint (`CP0`–`CP4`).

## Checkpoint Schedule
- **CP0 (Day 1 PM — Dec 10, 2026):** 4-stage research funnel + conflict table, 4-mechanism Paper-to-Toy provenance, and frozen-contract plan drafted in `docs/SPEC.md` and reviewed by `architect`.
- **CP1 (Day 2 — Dec 12, 2026):** Walking skeleton (`FastAPI` + `Next.js` + `YugabyteDB/Postgres` + `MekoClient`), **First CP1 Ping** confirming cross-agent `memory_promote` -> Agent B recall across `context_search`/`knowledgebase_search`/`memory_search`/`memory_get_all` (Cloud + Local), MiniMax/Gemini pings PASS, HackerEarth Submit-form deliverables confirmed, first remote push & green CI (`verify.yml`), tagged `rc-1`.
- **CP2 (Days 3–4 Mid-Sprint — Dec 14–16, 2026):** Parallel 3-worker native build (all 4 deterministic engines + `/mcp` guardrail proxy + plain-English `OutbreakCanvas`/`AuditReceiptDrawer` with `"Show Math"` toggle & belief rewind + `RedTeamBar` + 13 seeded procurement decisions proving maintainer-approved Antibody `memory_promote` herd immunity) + independent `judge-auditor` review + `/usage` check + scope trim, tagged `rc-2`.
- **CP3 (Freeze — Jan 15, 2027, T-48h):** `freeze` tag + Gemini high-quality verification pass + fresh-clone dry run (`bash scripts/quickstart.sh` in `/tmp/fresh-check`) + `artifact_put` 30-day TTL refresh + `docs/DEMO-SCRIPT.md` + 3-min finalist live demo rehearsal + Take-1 backup video (<5 min, incl. Meko Portal trace view & 2-person stranger test).
- **CP4 (Submit — Jan 17, 2027 by 09:00 PM IST, >=2h before 11:00 PM IST cutoff):** Final `judge-auditor` pass + presentation deck PDF (`<= 5 MB`) + `cleanup-for-submit.sh --apply` + `VERIFY_SUBMIT=1 bash scripts/verify.sh` pass + final HackerEarth publish.

## Tier 1 — Code, Compliance & Evidence-Integrity Gate (0 Tokens)
- [ ] `bash scripts/verify.sh` exits `0` (zero secrets, zero placeholders, intact `docs/HANDOFF.md` sections, clean typecheck & build).
- [ ] By **CP1**: Remote branch pushed and `.github/workflows/verify.yml` passes green.
- [ ] By **CP3**: Fresh-clone dry run executes `bash scripts/quickstart.sh` verbatim in `/tmp/fresh-check` with exit `0`.
- [ ] **Evidence-Integrity:** Every metric in `README.md` or slides — including the `>=10` baseline vs. `>=10` immunized Meko token/latency/cost benchmark table — is backed by a committed artifact in `docs/evidence/` and passes `python3 scripts/app/verify_metrics.py --check`; any pre-recorded fallback is visibly labeled `"Recorded Run"`.
- [ ] At **CP4**: `VERIFY_SUBMIT=1 bash scripts/verify.sh` exits `0` (zero placeholder brackets, images present, `## Verified Metrics` artifacts committed, `.env.example` parity checked, `LICENSE` present if OSS).

## Tier 2 — Contract, Provider Ping & Backend Gate (Worker 1)
- [ ] By **CP1**: Live Meko (`mcp.mekodata.ai/mcp` + local `meko serve`, incl. cross-agent `memory_promote` -> Agent B recall across `context_search`/`knowledgebase_search`/`memory_search`/`memory_get_all`), YugabyteDB/Postgres (`SELECT 1`), and LLM (`minimax` dev / `gemini` submit) pings succeed and are recorded in `docs/HANDOFF.md`.
- [ ] Deterministic core engines (`fides_canary.py`, `belief_court.py`, `wsms_blame.py` `WITH RECURSIVE` CTE, `antibody_synth.py`) and `/mcp` guardrail proxy (`meko_immune_mcp.py`) execute in `<50ms` with zero LLM calls.
- [ ] Core pipeline satisfies `docs/SPEC.md` §3 timeout & cost contract (`<300ms` progressive stage pills, `10s` hard external timeout, `fallbackUsed: true` seeded fallback on missing keys or timeout).
- [ ] Offline smoke tests (`pytest -q`) pass with `0` failures in-process with no running server, DB, or live API keys (covering all 13 decisions, `/mcp` proxy parity, non-destructive `quarantine_log` + `quarantine_registry`, forked `conversation_add_message` replay, and `SHA-256` Audit Certificate verification).

## Tier 3 — Deliverable & Demo Gate (Workers 2 & 3)
- [ ] By **CP1**: Hosted staging/live URL returns HTTP `200`.
- [ ] Desktop (`1440x900`) and mobile (`390x844`) views render above the fold in `<3s` with `0` horizontal overflow, `0` console errors, and `0` failed `4xx/5xx` requests.
- [ ] Clicking `Demo Mode` loads Decision `#10` in `OutbreakCanvas`; 1-click **Snapshot & Proxy Quarantine (`quarantine_log` + `quarantine_registry`) -> Counterfactual Replay (`conversation_get` / `conversation_add_message` fork) -> Maintainer-Confirmed `memory_promote`** flips the `AGDebugger` verdict strip red -> green, blocks Decision `#13` (and live `"Poison the CFO"` `RedTeamBar` input) at Hop 1 in `<300ms`, enables `<2-min` plain-English audit walkthrough (`"Show Math"` toggle + belief rewind), and verifies the `SHA-256` hash-chained Audit Certificate (`artifact_put`).
- [ ] 3 host-verified screenshots copied into `docs/assets/01-hero.png`, `02-workflow.png`, `03-result.png`.

## Bounded `/goal` Recipes
- **Antigravity (`/goal`)**: Use for multi-step build + verification slices on Gemini Ultra 5x (`bash scripts/verify.sh` + deliverable QA).
- **Claude Code (`/goal` — use sparingly on Claude Pro; never `/loop`)**:
  ```text
  /goal VERIFY_FAST=1 bash scripts/verify.sh and pytest -q both exit 0 with 0 failures.
  ```
