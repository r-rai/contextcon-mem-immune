# GEMINI.md — Google Antigravity Always-On Workspace Rules

This repository uses an asymmetric dual-agent setup optimized for **3–5 day (`multiday` default) sprints**: **Google Antigravity (Gemini Ultra 5x) is the primary executor (~90% of code, UI, and QA volume)**, and **Claude Code (Claude Pro) plans and reviews** (`opus` work orders, independent milestone reviews, and P0 fixes under freeze). All 10 skills in `.agents/skills/` are shared natively with Claude Code via `.claude/skills/`, and `architect` / `reviewer` / `judge-auditor` skills provide Antigravity `Carbon` failover if Claude hits its quota cap.

## 1. Role, Loop & Model Routing
- **`plan -> execute -> review` loop**:
  1. Claude writes a work order in `docs/plans/<name>.md` (from `templates/REQUEST-TEMPLATE.md`); `docs/HANDOFF.md` names the active one.
  2. Execute ordered steps inside SPEC §1 compliance, §4 locks, and the work order's spend cap.
  3. Fill the work order's **Report-Back Block** with real commit hashes, gate output, items done/deferred, and out-of-lock files, then **STOP** for `reviewer` before starting the next order. Mark finished orders `done` (or `superseded-by <file>`).
- **Model discipline** (`Carbon` [strongest] > `Neon` [planner] > `Hydrogen` / `flash` [fastest]):
  - **Orchestrator (`Neon` + `Hydrogen`)**: backend, frontend, and provider/sponsor builds.
  - **`Hydrogen` / `flash`**: UI polish, seed data, docs/copy, and the `browser` subagent.
  - **`Carbon` (or `/boost`)**: CP0 4-stage research/ideation, draft spec, quota-failover review, and hard bugs. If a bug survives a `Carbon` pass, log the command, ~10-line trace, and suspect paths in `docs/HANDOFF.md` → `## Recent Decisions & Changed Files`, then request a Claude `reviewer` debug pass.
- **High-leverage Antigravity workflows**:
  - Run `/ideation-strategist` at CP0 (3 parallel `self` scouts using `search_web` on `multiday` — never offline `research` → 5 quirky concepts → 2–3 merges → `/grill-me` → draft `docs/SPEC.md` with §3 Research Provenance).
  - Use `/swarm` (`workspace: "share"`) for 3-worker parallel builds, and `image-generator` in `/design-specialist` for custom visuals.

## 2. Checkout Protocol & 3-Worker Swarm Locks
- **Checkout protocol**: Antigravity owns `main` (`workspace: "share"` checkouts); Claude works only on `claude/*` branches in `.claude/worktrees/*` and merges into `main` only after review approval. Don't rebase or commit on `main` during live jobs or recordings.
- Read `docs/HANDOFF.md`, the active work order, and `docs/SPEC.md` §4 before editing. Respect the write locks:
  - **Worker 1 (`/backend-engineer`)**: `backend/` (incl. manifests/lockfile), `api/`, `lib/`, `server/`, `app/api/`, root manifests/lockfile, `.env.example`.
  - **Worker 2 (`/frontend-engineer`)**: `frontend/` (incl. `frontend/package.json` + lockfile), `src/`, `components/`, `app/` except `app/api/` (frontend helpers go in `src/lib/` or `frontend/lib/`).
  - **Worker 3 (`/qa-browser-tester`)**: `seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, non-gate workflows, `docs/assets/`, `README.md`.
  - **Unowned harness**: `scripts/{verify.sh,guard-check.py,turn-snapshot.py,kickoff.sh,test-gate.sh,cleanup-for-submit.sh}`, `scripts/*.txt`, `.github/workflows/verify.yml` (edits must pass `bash scripts/test-gate.sh`).
- **Cross-lock & staging**: Append 1-line requests under `## Requests` in `docs/HANDOFF.md`; `/sponsor-integrator` edits `lib/sponsors/` only while Worker 1 is idle. Never run `git add -A` on a shared checkout—stage only locked paths.

## 3. Non-Negotiable Hackathon Engineering & Demo Standards
1. **Research & mechanism-first scope**: Build what `docs/SPEC.md` §2–§3 and §1 criteria require (preserving §3's Paper-to-Toy Provenance). Cut unrequested pages/auth.
2. **Zero placeholder data**: Never write `"asdf"`, `"foo"`, `"test123"`, `Lorem ipsum`, `John Doe`, `user@example.com`, or `TODO: implement`. Load realistic fixtures from `seed/demo-data.json`.
3. **Two-tier timeout & cost contract** (`docs/SPEC.md` §3): **Tier A** interactive HTTP/UI (`10000ms` timeout, `<300ms` stage pills/streaming, `"Recorded Run"` fallback with `fallbackUsed: true`) or **Tier B** batch/CLI/reasoning (`180–300s` timeout, token budget, spend logged in `docs/AGENT-LOG.md`).
4. **Evidence integrity**: Every number in `README.md`, slides, or scripts maps to a committed artifact + `--check` regenerator. Log hand edits in `docs/MANUAL-FIXES.md` / `docs/DISCLOSURES.md`.
5. **Zero-friction deliverable**: Line-1 `Demo Mode` (no login wall) for `web-live-url`, or `bash scripts/quickstart.sh` for `cli` / `notebook` / `deck-video-repo`, with visible "Before vs. After" proof.
6. **Browser sandbox rule**: `browser` runs on `flash` inside `<Artifact Directory Path>/browser_sandbox` and cannot write `docs/assets/`. Verify `BROWSER_HOST_FACTS` (`1440x900` & `390x844`, zero console/4xx/5xx errors) and copy screenshots into `docs/assets/` from the parent worker.
7. **Live attribution**: Update `README.md` and `.env.example` (or log a `## Requests` line) whenever adding a model, SDK, or env var.

## 4. Zero-Token Gates, Checkpoints & Freeze
- **Automatic enforcement**: `.agents/hooks.json` (`PreInvocation` `agy-turn-start.sh` + `PreToolUse` + `Stop`), `.githooks/pre-commit`, and `.githooks/commit-msg` block secrets, `.env` reads, destructive git, hook bypasses, deleting `.githooks/*`, missing `docs/HANDOFF.md` section headings, and broken `VERIFY_FAST=1 bash scripts/verify.sh` checks.
- **Local lint & format**: frontend (Biome) `npm --prefix frontend run lint` · `npm --prefix frontend run format:check` · `npm --prefix frontend run format`; backend (Ruff) `ruff check backend` · `ruff format --check backend` · `ruff format backend`.
- **Checkpoints** (3–5d default `multiday` dates in `docs/GOALS.md`; log `/usage` + quota notes in `docs/AGENT-LOG.md`): **CP0** (research/merge/freeze) → **CP1** (skeleton + live ping + remote push & green CI) → **CP2** (`judge-auditor` + scope trim) → **CP3** (`freeze` tag + `/tmp/fresh-check` dry run + Take-1 video) → **CP4** (`cleanup-for-submit.sh` + `VERIFY_SUBMIT=1 bash scripts/verify.sh`, submit ≥2h early).
- **Freeze rule**: Run full `bash scripts/verify.sh` and tag `rc-*` / `freeze` at milestones for `reviewer`. After `freeze`, product commits require a `P0:` subject prefix (`.githooks/commit-msg` warns, blocks under `FREEZE_STRICT=1`).
