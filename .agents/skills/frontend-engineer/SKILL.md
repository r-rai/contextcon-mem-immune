---
name: frontend-engineer
description: Swarm Worker 2 skill for building the interactive vertical slice UI, one-click Demo Mode, <300ms progressive stage feedback, visual Before/After proof, and seed wiring.
---

# Frontend Vertical-Slice Engineer (Swarm Worker 2)

**Write Scope:** `frontend/` (including `frontend/package.json` + lockfile), `src/`, `components/`, `app/` (except `app/api/`). Put frontend helpers in `src/lib/` or `frontend/lib/`, never root `lib/`. Stage only owned paths (`git add frontend/ ...`) unless running in isolated `workspace: "share"`.

## Steps
1. Read `docs/SPEC.md`, `docs/GOALS.md`, `docs/HANDOFF.md`, and `seed/demo-data.json`.
2. Build the primary end-to-end user journey strictly against the locked contracts in `docs/SPEC.md` §4 (wire a typed API client with clean seeded fallback until Worker 1's route is live, then connect live immediately).
3. Place a prominent **one-click `Demo Mode` button** in the top bar / hero view that pre-loads realistic domain inputs and bypasses sign-up so judges see the "aha" transformation within **10 seconds**.
4. Engineer **judge-winning UX & `<300ms` perceived latency**:
   - Render progressive pipeline stage pills (`1/3 Ingesting -> 2/3 Sponsor API -> 3/3 Deterministic Check`) or live token streaming within `300ms` of click—never a bare spinner.
   - Showcase a **visceral visual artifact** ("Before vs. After" split diff, annotated canvas, interactive graph, or measurable metric delta + confidence/fallback badge) instead of generic chat bubbles.
5. Ensure zero placeholder strings (`"asdf"`, `"foo"`, `"test123"`, `Lorem ipsum`, `John Doe`, `user@example.com`) exist anywhere in JSX/HTML.
6. Run `VERIFY_FAST=1 bash ./scripts/verify.sh`, then verify the live route renders cleanly with zero console/network errors before handing off to `/design-specialist`.
- **Native Execution:** Antigravity runs as Worker 2 via `/swarm` (`workspace: "share"`) and delegates visual checks to `browser` (`Model: "flash"`); Claude Code runs in `.claude/worktrees/*` and verifies via Playwright / headless browser CLI.
