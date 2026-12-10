# Machine-Checkable Hackathon Goals (copied from `templates/GOALS-TEMPLATE.md` to `docs/GOALS.md` at kickoff)

Write verifiable end states backed by an executable command, committed artifact, or host-verified browser screenshot — never vague process prompts. Log `/usage` (5h and weekly %) in `docs/AGENT-LOG.md` at every checkpoint (`CP0`–`CP4`).

## Checkpoint Schedule
<!-- format:24h -->
- **CP0 (H0–H1):** Rules & explainer digest + conflict table locked in `docs/SPEC.md`
- **CP1 (H4):** Walking skeleton + live provider ping + first remote push & green CI (`verify.yml`)
- **CP2 (H12):** Mid-event `judge-auditor` check + scope trim
- **CP3 (H18):** `freeze` tag + fresh-clone dry run (`README.md` Quickstart in `/tmp/fresh-check`)
- **CP4 (H22 — submit >=2h early):** `cleanup-for-submit.sh` + `VERIFY_SUBMIT=1 bash scripts/verify.sh` pass + final submit
<!-- /format:24h -->
<!-- format:48h -->
- **CP0 (H0–H2):** Rules & explainer digest + conflict table locked in `docs/SPEC.md`
- **CP1 (H8):** Walking skeleton + live provider ping + first remote push & green CI (`verify.yml`)
- **CP2 (H24):** Mid-event `judge-auditor` check + scope trim
- **CP3 (H36):** `freeze` tag + fresh-clone dry run (`README.md` Quickstart in `/tmp/fresh-check`)
- **CP4 (H46 — submit >=2h early):** `cleanup-for-submit.sh` + `VERIFY_SUBMIT=1 bash scripts/verify.sh` pass + final submit
<!-- /format:48h -->
<!-- format:multiday -->
- **CP0 (Day 1 AM — [date]):** 4-stage research funnel (3-scout parallel fan-out -> 5 quirky ideas -> 2–3 merges) + conflict table & contracts locked in `docs/SPEC.md`
- **CP1 (Day 1 PM — [date]):** Walking skeleton + live provider/mechanism ping + first remote push & green CI (`verify.yml`), tagged `rc-1`
- **CP2 (Days 2–3 Mid-Sprint — [date]):** Parallel 3-worker native build + independent `judge-auditor` review + `/usage` weekly quota check + scope trim, tagged `rc-2`
- **CP3 (Day 3/4 Freeze, T-24h to T-12h — [date]):** `freeze` tag + fresh-clone dry run (`bash scripts/quickstart.sh` / `README.md` Quickstart in `/tmp/fresh-check`) + `docs/DEMO-SCRIPT.md` + Take-1 backup video
- **CP4 (Day 4/5 Submit, T-4h to T-2h — [date], submit >=2h early):** Final `judge-auditor` pass + deck PDF (`<= 5 MB`) + `cleanup-for-submit.sh --apply` + `VERIFY_SUBMIT=1 bash scripts/verify.sh` pass + final submit
<!-- /format:multiday -->

## Tier 1 — Code, Compliance & Evidence-Integrity Gate (0 Tokens)
- [ ] `bash scripts/verify.sh` exits `0` (zero secrets, zero placeholders, intact `docs/HANDOFF.md` sections, clean typecheck & build).
- [ ] By **CP1**: Remote branch pushed and `.github/workflows/verify.yml` passes green.
- [ ] By **CP3**: Fresh-clone dry run executes `bash scripts/quickstart.sh` (or `README.md` Quickstart) verbatim in `/tmp/fresh-check` with exit `0`.
- [ ] **Evidence-Integrity:** Every metric in `README.md` or slides is backed by a committed artifact and a `--check` regenerator script; any pre-recorded fallback is visibly labeled `"Recorded Run"`.
- [ ] At **CP4**: `VERIFY_SUBMIT=1 bash scripts/verify.sh` exits `0` (zero `[bracket]` tokens, images present, `## Verified Metrics` artifacts committed, `.env.example` parity checked, `LICENSE` present if OSS).

## Tier 2 — Contract, Provider Ping & Backend Gate (Worker 1)
- [ ] By **CP1**: Live provider / sponsor API ping succeeds (or pivot recorded in `docs/HANDOFF.md`).
- [ ] Core pipeline satisfies `docs/SPEC.md` §3 timeout & cost contract (`<10s` interactive HTTP with `<300ms` progressive feedback, or `180–300s` batch/CLI with spend cap).
- [ ] Missing external API key triggers deterministic seeded fallback without crashing (`fallbackUsed: true`).
- [ ] Offline smoke tests (`npm run test:smoke` / `pnpm test:smoke` / `pytest -q`) pass with `0` failures in-process with no running server or live keys.

## Tier 3 — Deliverable & Demo Gate (Workers 2 & 3)
<!-- profile:web-live-url -->
- [ ] By **CP1**: Hosted staging/live URL returns HTTP `200`.
- [ ] Desktop (`1440x900`) and mobile (`390x844`) views render above the fold in `<3s` with `0` horizontal overflow, `0` console errors, and `0` failed `4xx/5xx` requests.
- [ ] Clicking `Demo Mode` completes the happy path with `<300ms` initial UI feedback and visible "Before -> After" proof.
- [ ] 3 host-verified screenshots copied into `docs/assets/01-hero.png`, `02-workflow.png`, `03-result.png`.
<!-- /profile:web-live-url -->
<!-- profile:deck-video-repo -->
- [ ] Official deck template exported to PDF `<= 5 MB` with verified metrics matching committed artifacts.
- [ ] Timed `docs/DEMO-SCRIPT.md` (120s pacing checked) + recorded demo video match actual repo outputs (`"Recorded Run"` labeled if fallback).
<!-- /profile:deck-video-repo -->
<!-- profile:cli -->
- [ ] Deterministic CLI/Docker smoke run completes cleanly from a clean environment; `--check` regenerates claimed evaluation artifacts.
- [ ] Recorded terminal walkthrough / output capture committed and referenced in `README.md`.
<!-- /profile:cli -->
<!-- profile:notebook -->
- [ ] Notebook executes top-to-bottom on a clean kernel with deterministic outputs and exported artifacts matching `README.md` metrics.
<!-- /profile:notebook -->

## Bounded `/goal` Recipes
- **Antigravity (`/goal`)**: Use for multi-step build + verification slices on Gemini Ultra 5x (`bash scripts/verify.sh` + deliverable QA).
- **Claude Code (`/goal` — use sparingly on Claude Pro; never `/loop`)**:
  ```text
  /goal VERIFY_FAST=1 bash scripts/verify.sh and smoke tests both exit 0 with 0 failures.
  ```
