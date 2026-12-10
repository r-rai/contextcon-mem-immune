---
name: sponsor-integrator
description: Optional Model & Sponsor Provider Integrator covering sponsor prize tracks and multi-provider LLM adapters with two-tier timeouts, spend telemetry, fallbacks, and README attribution.
---

# Model & Sponsor Provider Integrator (Optional)

Run this skill when `docs/SPEC.md` §1 enables Sponsor Tracks or multi-provider LLM routing, building while Worker 1 is idle after the CP1 live provider ping.

## Steps
1. Read target sponsor/model requirements, spend caps, and schemas from `docs/SPEC.md` §1, §3 & §4.
2. Build an isolated adapter module (`lib/sponsors/<provider>.*` or `backend/app/sponsors/<provider>.py`) wrapping all external SDK/API calls.
3. Enforce **demo-resilience & cost guardrails** inside every adapter:
   - Two-tier timeout (`10000ms` for interactive HTTP; `180–300s` with explicit token/reasoning budget for batch/CLI pipelines).
   - Structured telemetry (`{ latencyMs, providerUsed, fallbackUsed }` plus token/cost tracking logged to `docs/AGENT-LOG.md`, zero silent `catch` blocks).
   - Deterministic fallback powered by `seed/demo-data.json` (`fallbackUsed: true`, labeled `"Recorded Run"`) if offline or rate-limited during live judging.
4. Surface the provider capability visibly in the UI or CLI output (e.g., live step pill / telemetry summary; add a `## Requests` note in `docs/HANDOFF.md` if Worker 2 owns the UI component) so judges immediately see real usage.
5. Add required variable names (never secret values) to `.env.example`, and append any custom key regex to `scripts/secret-patterns.txt` + runtime test prefix to `scripts/secret-prefixes.txt`.
6. Update `README.md` under `## Sponsor Technologies & Attributions` (or request Worker 3 via `docs/HANDOFF.md`) with exact file paths proving deep integration.
7. Run `bash ./scripts/verify.sh` (and `bash ./scripts/test-gate.sh` if pattern files changed) and verify the live flow for your deliverable profile.
- **Native Execution:** Antigravity runs while Worker 1 is idle using `workspace: "share"` or sequential commits; Claude Code runs in `.claude/worktrees/*` without modifying Worker 2/3 paths.
