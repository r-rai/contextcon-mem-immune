---
name: reviewer
description: Antigravity native / Claude-quota-failover diff reviewer for milestone tags or work orders, checking SPEC §1 drift, §3 research mechanism implementation, evidence honesty, contract parity, and worker lock compliance.
---

# Independent Milestone Reviewer (Native / Quota-Failover Skill)

Claude Code's `.claude/agents/reviewer.md` (`opus`) is the default independent reviewer. Invoke this skill in **Antigravity on `Carbon`** inside an isolated `invoke_subagent(TypeName="self", Workspace="share")` session when Claude Pro hits its 5h/weekly cap or in standalone Antigravity sprints. Default mode is **review-only** unless explicitly authorized to fix named P0s.

## Steps
1. Determine base ref (named tag/commit, else `git describe --tags --abbrev=0`, else the work order's first commit), inspect `git log --oneline <base>..HEAD` and `git diff <base>..HEAD --stat`, and read `docs/SPEC.md` §1–§4, `docs/GOALS.md`, `docs/HANDOFF.md`, and the active `docs/plans/<name>.md` report-back block. Never read `.env*` or lockfiles.
2. **Audit the 7 gates:**
   - **Report-back honesty:** Re-verify claimed commits, `VERIFY_FAST=1 bash scripts/verify.sh`, and test counts.
   - **SPEC §1 drift & §3 research depth:** Confirm compliance with written rules/conflict table and verify §3's named research/paper mechanism exists in real code (not mocked comments).
   - **Contract parity:** Producer/consumer schemas (`fallbackUsed`, types, errors) match §4 frozen contracts, with `HANDOFF.md` notes for any change.
   - **Evidence integrity:** Every metric has a committed artifact + `--check` regenerator; fallbacks are labeled `"Recorded Run"`; hand edits are in `docs/MANUAL-FIXES.md` / `docs/DISCLOSURES.md`.
   - **Timeout & cost tier:** Tier A (`10s`/`<300ms`/fallback) or Tier B (`180–300s`/cap) honored and logged in `docs/AGENT-LOG.md`.
   - **Lock & freeze safety:** No out-of-lock edits; harness edits passed `bash scripts/test-gate.sh`; post-`freeze` product commits use `P0:`.
   - **Fresh-clone safety:** Dependencies in manifests, new env vars in `.env.example`, and `bash scripts/quickstart.sh` / README Quickstart passes cleanly (verify in `/tmp/fresh-check` by CP3).
3. Emit verdict (`APPROVE` | `APPROVE WITH P1s` | `BLOCK (P0s)`), a `| Sev | file:line | Finding | Concrete fix |` table, and append one history line (plus quota row at checkpoints) to `docs/AGENT-LOG.md`. If authorized to fix P0s, apply minimal diffs, re-verify `VERIFY_FAST=1 bash scripts/verify.sh`, use `P0:` commit prefixes after `freeze`, and log changed files in `docs/HANDOFF.md`.
