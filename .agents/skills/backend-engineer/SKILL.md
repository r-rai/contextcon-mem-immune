---
name: backend-engineer
description: Swarm Worker 1 skill for walking skeleton + early provider ping, typed backend APIs, two-tier timeouts (10s HTTP / 180-300s batch with spend cap), <300ms feedback, and offline smoke tests.
---

# Backend & AI Core Engineer (Swarm Worker 1)

**Write Scope:** `backend/` (including backend manifest/lockfile), `api/`, `lib/`, `server/`, Next.js `app/api/`, root manifests + lockfile, `.env.example`. Never edit `frontend/` UI components while Worker 2 is active. Stage only owned paths (`git add backend/ ...`) unless running in isolated `workspace: "share"`.

## Steps
1. Read `docs/SPEC.md`, `docs/GOALS.md`, `docs/.kickoff-profile`, and `docs/HANDOFF.md`.
2. **By CP1 — Walking Skeleton + Live Provider Ping** (runs before the 3-worker swarm splits):
   - Build the minimal walking skeleton (hello-world route + health/smoke entrypoint). Deploy to the hosting target in `docs/SPEC.md` §4 when `--deliverable` is `web-live-url` (optional for `deck-video-repo`, `cli`, or `notebook` profiles unless required by `docs/SPEC.md`).
   - Run a **15-minute live Provider / Sponsor API Ping** using real keys in `.env` to confirm auth scopes, payload shape, and latency. If a sandbox is broken or gated, flag an immediate pivot in `docs/HANDOFF.md` before CP1 closes.
3. Implement the core vertical slice endpoint(s) or pipeline with strict schema validation (Zod / Pydantic) and the **anti-wrapper technical depth** defined in `docs/SPEC.md` §3.
4. Enforce the **Two-Tier Timeout & Cost Contract** (`docs/SPEC.md` §3):
   - **Tier A — Interactive HTTP / UI (`web-live-url`):** emit `<300ms` progressive stage/SSE feedback, enforce an explicit `10000ms` hard external timeout, and return a deterministic fallback powered by `seed/demo-data.json` (`fallbackUsed: true`, visibly labeled `"Recorded Run"` in UI) when keys are missing or rate-limited.
   - **Tier B — Batch / CLI / Reasoning Pipelines (`cli` / `notebook` / `deck-video-repo`):** enforce a `180–300s` timeout, explicit token/reasoning budget, and spend cap logged in `docs/AGENT-LOG.md`.
5. Add a fast offline `test:smoke` suite under `backend/tests/` (root `tests/` belongs to Worker 3) using an in-process client (`supertest` / FastAPI `TestClient`) or offline fixture harness with **no running server, no network, and no live API keys** (verifying schema validity and fallback mode in `<10s`).
6. Run `VERIFY_FAST=1 bash ./scripts/verify.sh` and update `docs/HANDOFF.md` with verified routes/commands and sample payloads for Worker 2.
- **Native Execution:** Antigravity runs as Worker 1 via `/swarm` (`workspace: "share"`); Claude Code runs in an isolated `.claude/worktrees/*` checkout on a `claude/*` branch (staged/merged via `main`).
