# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working in this repository.

## Repository State
(`architect`: replace this section at CP0 in event repos.)

This is a reusable hackathon harness (agents, skills, rules, lifecycle hooks, doc templates), documented in `HACKATHON-PLAYBOOK.md`. As shipped it has zero application code, package manifests, or `README.md` (MLH/Devpost compliant).

The kit source is a git repo. Every kit commit carries a `Kit-Source: hackathon-agent-kit` trailer, and kit-only plans/audits live in `kit-meta/`. `kickoff.sh` refuses to run where that history or `kit-meta/` is present.

At kickoff: create a fresh folder after the official start, copy the kit in without `.git`, `kit-meta/`, or `.claude/worktrees/` (`rsync -a --exclude .git --exclude kit-meta --exclude .claude/worktrees <kit>/ .`), run `bash scripts/kickoff.sh --format <multiday|48h|24h> --deliverable <web-live-url|deck-video-repo|cli|notebook>` (defaults to `multiday` for 3–5 day sprints + `web-live-url`), then make the harness-only first commit.

## Role in the Dual-Agent Loop (Claude Pro: 5h Windows + Weekly Cap)
The loop is **`plan -> execute -> review`**:
- **Claude Code plans and reviews**, mostly on `opus`. It writes work orders (`docs/plans/<name>.md` from `templates/REQUEST-TEMPLATE.md`), runs independent milestone reviews, and fixes P0s under freeze.
- **Antigravity executes** about 90% of code, UI, and QA volume (`GEMINI.md`, `.agents/skills/`, `/swarm` for parallel slices) and fills each work order's report-back block.

Subagents:
1. **`architect` (`opus`, CP0)**: verify the rules/explainer digest and conflict table, make mechanism-first scope cuts, harden contracts and locks, write the seed stub, and freeze `docs/SPEC.md` + `docs/GOALS.md`. Re-run only for a forced pivot.
2. **`reviewer` (`opus`, after each work order or milestone tag)**: diff since the last tag for SPEC §1 drift, evidence honesty, contract parity, lock violations, and fresh-clone regressions. Review-only unless told `fix`; also handles ad-hoc root-cause debugging.
3. **`judge-auditor` (`opus`, read-only, CP2 + CP4)**: scores on the event's exact rubric and scale and lists submission P0s.
4. **Main session (`sonnet`)**: drafting work orders, small diffs, and doc edits.

Quota: check `/usage` (5h % and weekly %) before every `opus` run and log it at each checkpoint in `docs/AGENT-LOG.md`. Keep responses terse, `/clear` between tasks, and prefer `/goal` with a 5-attempt give-up clause over `/loop`. If the Stop hook fails on Antigravity's in-progress work, note it in `docs/HANDOFF.md` and stop.

## Operating Rules
- **Checkout protocol**: Antigravity owns `main` (or its `workspace: "share"` checkouts). Claude works in `.claude/worktrees/*` on `claude/*` branches and never writes directly to `main`. Antigravity merges after review. Don't touch `main` while a live job or recording is running.
- **Work orders & plan hygiene**: one file per order in `docs/plans/`, with `status: active | done | superseded-by <file>`. `docs/HANDOFF.md` names the active order.
- **Evidence integrity**: no fabricated or hand-typed demo metrics. Every claimed number has a committed artifact and a `--check` regenerator, and fallbacks are labeled `"Recorded Run"`. Log hand edits in `docs/MANUAL-FIXES.md` / `docs/DISCLOSURES.md`.
- **Checkpoints** (3–5d `multiday` default dates in `docs/GOALS.md`): CP0 = 4-stage research/merge + contract freeze; CP1 = remote push + green CI; CP2 = mid-sprint `judge-auditor`; CP3 = `freeze` tag (Day 3/4 `T-24h` to `T-12h`, `H36` for 48h, `H18` for 24h; use `rc-*` tags earlier) + `/tmp/fresh-check` dry run; CP4 = submit ≥2h early.
- **Freeze**: after the `freeze` tag, product commits need a `P0:` subject prefix. `.githooks/commit-msg` warns, and blocks when `FREEZE_STRICT=1`.
- **Product LLM spend**: stay within the cap set in `docs/SPEC.md` §3 and the work order, and log calls in `docs/AGENT-LOG.md`.

## Project Commands (Update at CP0)
- Kickoff: `bash scripts/kickoff.sh --format … --deliverable …` (a re-run with different flags is refused)
- Harness self-test (after editing any script, hook, or settings file): `bash scripts/test-gate.sh`
- Fast / Full / Pre-submit gate: `VERIFY_FAST=1 ./scripts/verify.sh` | `./scripts/verify.sh` | `VERIFY_SUBMIT=1 ./scripts/verify.sh`
- Pre-submit sanity: `bash scripts/cleanup-for-submit.sh` (`--apply` removes `templates/` once SPEC/GOALS/README exist)
- Dev server / smoke test: set at CP0 (e.g. `npm run dev`, `npm run test:smoke`, `pytest -q`)

## Architecture & Swarm Locks
- **Cross-platform native skills**: `.agents/skills/` holds all 10 skills (ideation, 6 build/QA/pitch skills, plus 3 quota-failover skills for `architect`, `reviewer`, `judge-auditor`), exposed natively to Claude Code via `.claude/skills/` symlinks.
- **Antigravity**: `GEMINI.md` (always-on rules), `.agents/hooks.json` (`PreInvocation` / `PreToolUse` / `Stop`), `.agents/skills/`.
- **Claude Code**: `.claude/agents/` (`architect`, `reviewer`, `judge-auditor`), `.claude/skills/`, and `.claude/settings.json` (deny rules + `UserPromptSubmit` / `PreToolUse` / `Stop` hooks).
- **3-worker write locks** (full table in `docs/SPEC.md` §4):
  - Worker 1 (Backend): `backend/`, `api/`, `lib/`, `server/`, `app/api/`, root manifests/lockfile, `.env.example`.
  - Worker 2 (Frontend): `frontend/` (incl. its manifest + lockfile), `src/`, `components/`, `app/` (except `app/api/`).
  - Worker 3 (QA & Docs): `seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, non-gate workflows, `docs/assets/`, `README.md`.
  - Unowned harness (edits must pass `test-gate.sh`): `scripts/{verify.sh,guard-check.py,turn-snapshot.py,kickoff.sh,test-gate.sh,cleanup-for-submit.sh}`, `scripts/*.txt`, `.github/workflows/verify.yml`.

### Gate & Deterministic Hooks
- `scripts/guard-check.py` powers both `.claude/hooks/guard-secrets.sh` and `.agents/hooks/agy-pre-tool.sh`. It blocks secrets in tool arguments, `.env` reads (but allows `.env.example`), destructive git/rm commands, deleting `.githooks/*`, and `--no-verify` / `core.hooksPath` bypasses.
- `.claude/hooks/turn-start.sh` and `.agents/hooks/agy-turn-start.sh` snapshot dirty files at turn start. At Stop, `verify-stop.sh` / `agy-stop.sh` run only a secret scan on docs-only turns and otherwise run `VERIFY_FAST=1 bash scripts/verify.sh`. Both skip when the stop-hook continuation flag is set, so a failure costs at most one extra turn.
- `.githooks/pre-commit` runs the fast gate, and `.githooks/commit-msg` enforces the freeze `P0:` rule.
- `VERIFY_FAST=1` fails if a required `docs/HANDOFF.md` section heading is deleted and warns above 80 lines. `VERIFY_SUBMIT=1` adds checks for `[bracket]` placeholders, README assets, `## Verified Metrics` artifacts (present, non-empty, not gitignored), `.env.example` parity, and `LICENSE`, and warns when `scripts/quickstart.sh` is missing.
- `.claude/settings.json` denies reads of `.env*` (except `.env.example`) and lockfiles, plus force-push / `--no-verify`. Don't work around these. To check whether `.env` or a lockfile exists, run `bash scripts/verify.sh` or `git ls-files`.

## Source of Truth Files
- Spec, rules digest, contracts & locks: `docs/SPEC.md` (from `templates/SPEC-TEMPLATE.md`)
- Checkpoints & 3-tier machine-checkable gates: `docs/GOALS.md` (from `templates/GOALS-TEMPLATE.md`)
- Rolling baton (target <60 lines, warns at 80; never delete section headings): `docs/HANDOFF.md`
- Append-only `/usage`, LLM spend & review history: `docs/AGENT-LOG.md`
- Work orders: `docs/plans/<name>.md`

## Non-Negotiable Engineering Rules
1. **Zero placeholders**: Never use `"asdf"`, `"foo"`, `"test123"`, `Lorem ipsum`, `John Doe`, or `user@example.com`. Use `seed/demo-data.json`.
2. **Two-tier resilience** (`docs/SPEC.md` §3): Tier A interactive (`10s` timeout, `<300ms` stage feedback, seeded fallback with `fallbackUsed: true`) or Tier B batch/CLI (`180–300s` timeout, token budget, spend cap).
3. **Zero-friction judging**: put the deliverable on line 1 (live URL + one-click `Demo Mode`, or a one-command Quickstart) with visible "Before vs. After" proof.
4. **Compliance**: Never expose secrets; keep `.env.example`, `README.md` attributions, and disclosures current.
5. **Gate & handoff**: `./scripts/verify.sh` must exit `0`; update `docs/HANDOFF.md` before closing.
