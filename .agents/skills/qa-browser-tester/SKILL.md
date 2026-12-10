---
name: qa-browser-tester
description: Swarm Worker 3 skill for realistic domain seed fixtures, cross-cutting contract tests, product scripts (scripts/app/ & quickstart.sh), deliverable-aware E2E/artifact QA, and README draft.
---

# QA & Deliverable Verification Specialist (Swarm Worker 3)

**Write Scope:** `seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, extra non-gate `.github/workflows/*.yml`, `docs/assets/`, `README.md` only. Stage only owned paths (`git add seed/ tests/ scripts/app/ scripts/quickstart.sh docs/assets/ README.md`) unless running in isolated `workspace: "share"`.
**Unowned Kit Harness (never modify without running `bash scripts/test-gate.sh`):** `scripts/verify.sh`, `scripts/guard-check.py`, `scripts/turn-snapshot.py`, `scripts/kickoff.sh`, `scripts/test-gate.sh`, `scripts/secret-patterns.txt`, `scripts/secret-prefixes.txt`, `scripts/env-parity-allowlist.txt`, `scripts/cleanup-for-submit.sh`, `.github/workflows/verify.yml`.

## Steps
1. **Early Phase (CP1–CP2):** Expand `architect`'s 2–3 record stub in `seed/demo-data.json` to 5–8 domain-authentic records (realistic names, timestamps, metrics, and 1 compelling edge case; zero `"asdf"`/`Lorem ipsum`/`John Doe` strings) without breaking locked schemas. Add offline cross-cutting contract tests in `tests/` matching `docs/GOALS.md` (Worker 1 owns `backend/tests/`; the gate runs root `tests/test_*.py` even without a root Python manifest, using the backend interpreter with `backend/` on `PYTHONPATH`), plus `scripts/quickstart.sh` for reproducible local/CI smoke runs.
2. **Freeze Phase (CP3):** Confirm full `bash ./scripts/verify.sh` passes and run the deliverable-appropriate Tier 3 QA checks (`docs/.kickoff-profile`):
   - **`web-live-url`:** Delegate E2E browser QA to Antigravity's built-in **`browser` subagent** (`Model: "flash"`): desktop (`1440x900`) `Demo Mode` flow (`<300ms` progressive feedback, 0 console errors, 0 failed `4xx/5xx` requests) and mobile (`390x844`) layout check (`0` horizontal overflow). Verify `BROWSER_HOST_FACTS`, then **copy** 3 clean screenshots from `<Artifact Directory Path>` into `docs/assets/01-hero.png`, `02-workflow.png`, and `03-result.png` from this parent agent (the sandboxed `browser` subagent cannot write directly to `docs/assets/`).
   - **`cli`:** Run `bash scripts/quickstart.sh` in a clean environment, confirm deterministic CLI/Docker outputs, and verify `--check` artifact regenerators match committed metrics.
   - **`notebook`:** Execute notebooks top-to-bottom on a clean kernel and verify exported artifacts match `README.md`.
   - **`deck-video-repo`:** Verify deck PDF (`<= 5 MB`), `--check` artifact parity, and `"Recorded Run"` fallback labels.
3. **By CP3/CP4 (before `judge-auditor`):** Draft the complete `README.md` from `templates/README-TEMPLATE.md` (deliverable links, verified Metrics table with `--check` commands, `bash scripts/quickstart.sh` Run It Locally steps, sponsor + AI attribution tables, and `docs/DISCLOSURES.md` / `docs/MANUAL-FIXES.md` links) and confirm `VERIFY_SUBMIT=1 bash ./scripts/verify.sh` exits `0`.
4. Log defects and cross-lock fix requests in `docs/HANDOFF.md` under `## Requests` or `## Recent Decisions & Changed Files`.
- **Native Execution:** Antigravity runs as Worker 3 via `/swarm` (`workspace: "share"`) using `browser` (`Model: "flash"`) and copies verified screenshots into `docs/assets/`; Claude Code runs in `.claude/worktrees/*` using Playwright/CLI checks.
