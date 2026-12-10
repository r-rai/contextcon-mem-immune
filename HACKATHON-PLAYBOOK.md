# Dual-Agent Hackathon Template Playbook (Gemini Ultra 5x + Claude Pro)

A rule-compliant, battle-tested dual-agent harness for an asymmetric quota setup, built around a **`plan -> execute -> review` loop**:
- **Google Antigravity on Gemini Ultra 5x** is the executor. It owns ~90% of implementation, UI, QA, visuals, and pitch volume, using sequential sprints plus a 3-worker `/swarm` for parallel slices.
- **Claude Code on Claude Pro** is the planner and reviewer. It runs Opus for the CP0 freeze, work orders, independent milestone reviews, and P0 fixes under freeze.
- Both agents share **0-token lifecycle hooks** and **profile-aware templates** (`--format 24h|48h|multiday`, `--deliverable web-live-url|deck-video-repo|cli|notebook`).

> **Compliance note:** Per [MLH](https://guide.mlh.com/general-information/judging-and-submissions/rules-for-your-hackathon) and [Devpost](https://info.devpost.com/blog/understanding-hackathon-submission-and-judging-criteria) rules, never carry pre-written product code into a hackathon. This kit contains **zero application code**, only reusable agent rules, skills, lifecycle hooks, verification gates, and operational templates.

## 0. Pre-Event Checklist (T-7 to T-1 Days, Zero Code)

You can prepare accounts, API keys, CLI logins, toolchain checks, and kit dry-runs before kickoff. You cannot write application code.

1. **Collect every rules source for the CP0 digest** (`docs/SPEC.md` §1): the official rules/rubric, participant guide, organizer explainer videos, and FAQ. Note:
   - The AI-tool policy and required disclosure format.
   - The pre-existing code / starter-template policy.
   - Team size, track eligibility, and whether an open-source `LICENSE` is required.
   - Submission fields, any mandatory deck template, the demo video limit, and the live Q&A format.
   - Where sources disagree, the **written rules win**. Record every conflict in the §1 conflict table.
2. **Copy the exact judging criteria, weights, and scoring scale.** `judge-auditor` scores against the verbatim wording and scale.
3. **Pick the kickoff profile**: format (`24h` / `48h` / `multiday`) and deliverable (`web-live-url` / `deck-video-repo` / `cli` / `notebook`).
4. **Shortlist 3–4 provider/sponsor APIs.** Request keys, credits, or sandbox access early, since some approvals take hours. Note custom key formats for `scripts/secret-patterns.txt` and `scripts/secret-prefixes.txt`, and set a **product LLM spend cap** per provider.
5. **Verify repo & hosting CLIs:** `gh auth status`, plus one throwaway deploy if the deliverable is `web-live-url`.
6. **Verify the local toolchain as hooks see it:** `node -v` (hooks run non-interactively, so make sure `nvm` or `NODE_BIN` is visible), `python3 --version` / `uv --version`, `docker --version` (for `cli` profiles), and `git --version`.
7. **Dry-run the kit:** copy it into `/tmp/kit-check` **without `.git` or `kit-meta/`** (`rsync -a --exclude .git --exclude kit-meta --exclude .claude/worktrees ./ /tmp/kit-check/`), run `bash scripts/kickoff.sh --format <f> --deliverable <d>` (all self-tests PASS), then delete `/tmp/kit-check`.
8. **Check both quota meters:** Antigravity quota, and Claude Code `/usage` (**both** the 5-hour window **and** the 7-day weekly cap).
9. **Assign human roles:** Antigravity driver, reviewer/merger, demo narrator/video editor, and a sleep rota for 48h+ events.

## 1. Operating Model: `plan -> execute -> review`

| Step | Owner | Artifact | Exit |
| :--- | :--- | :--- | :--- |
| **Plan** | Claude Code (`opus`; `sonnet` for small orders) | `docs/plans/<name>.md` from `templates/REQUEST-TEMPLATE.md`: goal, SPEC §1 compliance check, product LLM spend cap, ordered steps with exit gates, cut lines, report-back block | `docs/HANDOFF.md` names the active order |
| **Execute** | Antigravity (sequential sprints or `/swarm` slices) | Commits inside worker locks, with the report-back block filled using real hashes and gate output | Antigravity **stops** after filling the report-back block |
| **Review** | Claude Code `reviewer` (`opus`) | P0/P1 table with `file:line`, plus a verdict line in `docs/AGENT-LOG.md` | `APPROVE` → next order; `BLOCK` → fix order (or an authorized `reviewer` fix pass) |

**Why this split:** Antigravity's Ultra 5x headroom absorbs high-volume code generation. Claude's scarcer weekly cap goes to the decisions that are costly to get wrong: scope and contract freeze, independent verification of what was actually built, and honest-evidence checks. A reviewer that did not write the code catches report-back claims that don't match the repo.

### 1.1 Cross-Agent Checkout Protocol
- **Antigravity owns `main`** (and its `/swarm` `workspace: "share"` checkouts).
- **Claude works only in `.claude/worktrees/*` on `claude/*` branches.** It never commits directly to `main`. Antigravity (or the human reviewer) merges a Claude branch after review.
- **Lock `main` during live jobs.** Don't rebase, merge, or switch branches on `main` while a benchmark run, long pipeline job, or demo recording uses that checkout.
- `cleanup-for-submit.sh` fails if `.claude/worktrees/` still holds checkouts at CP4. Merge or remove them first.

### 1.2 Quota, Spend & Plan Hygiene
- **Claude Pro has both 5-hour rolling windows and a 7-day weekly cap.** Check `/usage` before every `opus` run, and log 5h % + weekly % (plus Antigravity quota notes) at **every checkpoint** in `docs/AGENT-LOG.md` → `## Checkpoint Quota Log`.
- **`opus`** is for `architect` (CP0), work-order planning, `reviewer` passes, and `judge-auditor` (CP2/CP4). **`sonnet`** is for small work orders, doc edits, and quick diffs. If weekly usage passes ~75% before CP3, keep `opus` for the CP3 review and the CP4 audit only.
- **Product LLM spend ledger:** every product/pipeline LLM call is logged in `docs/AGENT-LOG.md` → `## Product LLM Spend Ledger` against the cap in `docs/SPEC.md` §3 and the active work order. Raising a cap needs owner approval in the work order.
- **Plan hygiene:** one file per work order in `docs/plans/`, each with `status: active | done | superseded-by <file>`. Never silently rewrite a finished plan; supersede it.
- **Baton vs. log:** `docs/HANDOFF.md` is the rolling baton (target <60 lines, gate warns above 80, and the fast gate fails if a required section heading is deleted). Durable history goes in `docs/AGENT-LOG.md`.

### 1.3 Model Routing by Checkpoint

**Antigravity model tiers:** `Carbon` (strongest reasoning) > `Neon` (planner) > `Hydrogen` / `flash` (fastest). Default to **Orchestrator (`Neon` + `Hydrogen`)** for builds, use `Hydrogen` / `flash` for UI, seed, docs, and browser tasks, and reserve `Carbon` (or `/boost`) for CP0 ideation and hard bugs.

| Checkpoint / Workload | Platform | Model / Workflow | Quota Impact |
| :--- | :--- | :--- | :--- |
| CP0 Rules digest, 4-stage live Paper-to-Toy recon (3 scouts on 3–5d), 5 quirky concepts + 2–3 merges, `/grill-me`, **draft `SPEC.md` + 120s storyboard** | **Antigravity** *(or Claude)* | `Carbon` + `/ideation-strategist` | Medium (Ultra 5x) |
| CP0 **Digest verification, conflict rulings, research-preserving cuts, contract & lock freeze, seed stub, CP1 work order** | **Claude Code** *(failover: Antigravity `/architect`)* | `architect` (**`opus`**, 1 focused session, then `/clear`) | Controlled Opus |
| CP0→CP1 Walking skeleton + live provider ping + **remote push & green CI** | **Antigravity** | Orchestrator (`/backend-engineer`) | Low |
| CP1→CP2 3-worker parallel slices | **Antigravity** | `/swarm` (`workspace: "share"`) | High volume (Ultra 5x) |
| After each work order / `rc-*` tag | **Claude Code** | `reviewer` (**`opus`**) | Moderate (diff-scoped) |
| CP2 Mid-point rubric check + scope trim | **Claude Code** | `judge-auditor` CP2 mode (**`opus`**, <40 lines) | Low–moderate Opus |
| Provider/sponsor adapters + spend telemetry | **Antigravity** | `/sponsor-integrator` | Medium |
| Visual hierarchy, custom assets & UX polish | **Antigravity** | `Hydrogen` + `image-generator` (`/design-specialist`) | Low |
| Hard bug surviving a `Carbon` pass | **Claude Code** | `reviewer` fix/debug pass (authorized) | Low (1–3 files) |
| Secrets, `.env`, bypass, freeze, typecheck & build gates | **Hooks + Git** | `scripts/guard-check.py`, `scripts/verify.sh`, `.githooks/*` | **0 tokens** |
| CP3 `freeze` + fresh-clone dry run + demo script Pass 1 | **Antigravity** → **Claude** | `/presentation-producer` Pass 1, then `reviewer` (**`opus`**) on the `freeze` tag | Medium |
| CP4 Final rubric & compliance audit | **Claude Code** | `judge-auditor` CP4 mode (**`opus`**, read-only) | Controlled Opus |
| CP4 P0 fixes, deck/Devpost copy, Take-2 video, submit | **Antigravity** | `/presentation-producer` Pass 2 (P0 code fixes only, `P0:` commits) | Medium |

**Milestone review prompt** (fresh Claude session, after Antigravity tags `rc-*` / `freeze` or fills a report-back block):
```text
Use the reviewer subagent on <tag-or-base>..HEAD against the active docs/plans/<name>.md. Review-only: verify the report-back claims, SPEC §1 drift, contract parity, evidence integrity, locks, and fresh-clone regressions. Output the verdict + P0/P1 table with file:line.
```

## 2. Specialized Agents & Skills Roster (Cross-Platform Native Parity)

Every role runs natively on **either** platform: all 10 skills live in `.agents/skills/` and are exposed natively to Claude Code via `.claude/skills/` symlinks, while `architect`, `reviewer`, and `judge-auditor` run on Claude Code `opus` by default with Antigravity `Carbon` failover skills if Claude Pro hits a 5h/weekly quota cap:

| Discipline | Skill / Subagent | Default Platform (Failover) | Primary Deliverable |
| :--- | :--- | :--- | :--- |
| **Research, Ideation & Merge** | `/ideation-strategist` + `/grill-me` | Antigravity (Claude) | 3-scout live recon → **5 quirky ideas** + **2–3 merges** + draft `SPEC.md` (with §3 Research Provenance) |
| **Contract Freeze** | `architect` (**`opus`**) | Claude Code (Antigravity `Carbon`) | Verified CP0 digest, frozen `docs/SPEC.md` + `docs/GOALS.md`, seed stub, CP1 work order |
| **Backend & Provider Ping** | `/backend-engineer` | Antigravity (Claude) | CP1 walking skeleton + live ping, typed API, two-tier timeouts, offline smoke tests |
| **Frontend Slice** | `/frontend-engineer` | Antigravity (Claude) | Hero view, one-click `Demo Mode`, `<300ms` stage pills, "Before -> After" proof |
| **Visual & Brand Polish** | `/design-specialist` + `image-generator` | Antigravity (Claude) | Bespoke visuals, typography, WCAG contrast, `1440x900` & `390x844` polish |
| **Model & Sponsor Providers** | `/sponsor-integrator` | Antigravity (Claude) | Isolated provider/sponsor adapters, timeout + fallback, spend telemetry, credits |
| **QA, Evidence & Docs** | `/qa-browser-tester` + `browser` (`flash`) | Antigravity (Claude) | Domain seed records, profile-specific QA, `scripts/quickstart.sh`, `docs/assets/`, `README.md` |
| **Milestone Review & Debug** | `reviewer` (**`opus`**) | Claude Code (Antigravity `Carbon`) | Diff-scoped P0/P1 table; minimal P0 fixes or root-cause debugging when authorized |
| **Rubric & Compliance Audit** | `judge-auditor` (**`opus`**) | Claude Code (Antigravity `Carbon`) | Read-only scorecard on the event's scale (CP2 + CP4) + prioritized P0 list |
| **Demo Script & Pitch Pack** | `/presentation-producer` | Antigravity (Claude) | Pass 1 (CP3): timed `DEMO-SCRIPT.md` pitching §3 Research Depth; Pass 2 (CP4): deck → PDF, Devpost, README |

## 3. 3-Worker Swarm Isolation (`workspace: "share"` + Disjoint Locks)

Don't run parallel subagent swarms in Claude Code on a Pro plan. Run parallel execution in **Google Antigravity** with **`/swarm` and `workspace: "share"`** (or `invoke_subagent` with `Workspace: "share"`), capped at **3 concurrent workers**:

| Swarm Worker | Skill | Owned Paths (Write Lock) | Read-Only Inputs |
| :--- | :--- | :--- | :--- |
| **Worker 1 (Backend)** | `/backend-engineer` | `backend/` (incl. backend manifest/lockfile), `api/`, `lib/`, `server/`, Next.js `app/api/`, root manifests + lockfile, `.env.example` | `docs/SPEC.md`, `docs/GOALS.md`, `seed/demo-data.json` |
| **Worker 2 (Frontend)** | `/frontend-engineer` | `frontend/` (incl. **`frontend/package.json` + lockfile**), `src/`, `components/`, `app/` (except `app/api/`) | `docs/SPEC.md`, `seed/demo-data.json` |
| **Worker 3 (QA & Docs)** | `/qa-browser-tester` | `seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, extra non-gate workflows, `docs/assets/`, `README.md` | `docs/SPEC.md`, live `localhost` / staging |
| **Unowned harness** | — | `scripts/{verify.sh,guard-check.py,turn-snapshot.py,kickoff.sh,test-gate.sh,cleanup-for-submit.sh}`, `scripts/*.txt`, `.github/workflows/verify.yml` | Any edit must pass `bash scripts/test-gate.sh` |

Domain artifact directories (e.g. `exports/`) must get an explicit owner in `docs/SPEC.md` §4.

**Why this never collides:**
1. **`workspace: "share"`** gives each active worker an isolated worktree-style checkout that shares the repository object store, so there are no `.git/index.lock` races or cross-worker staging accidents.
2. **Independent UI dependency installs:** with `frontend/` and `backend/` separated, Worker 2 owns `frontend/package.json` directly, so its dependency installs never block on Worker 1.
3. **Single-worktree fallback rule:** if several sessions share one checkout, **never** run `git add -A`. Stage only owned directories (`git add backend/`, `git add frontend/`, `git add seed/ tests/`). Cross-lock changes go through `## Requests` in `docs/HANDOFF.md`.

## 4. Lifecycle Hooks, Freeze & Circuit Breakers (Zero Runaway Burn)

1. **Shared deterministic hooks (`0 tokens`):**
   - **`PreToolUse` guard (`scripts/guard-check.py`)**: active in **both** Antigravity (`.agents/hooks.json`) and Claude Code (`.claude/settings.json`). It blocks:
     - Secrets in tool arguments (`scripts/secret-patterns.txt`, including generic `sk-` keys, cloud DB URLs, and sponsor keys).
     - Direct or shell `.env` reads.
     - Destructive git/rm commands and deleting `.githooks/*`.
     - Hook bypasses (`--no-verify` / `-n` / `core.hooksPath`), including inside heredocs fed to shells.
   - **Diff-aware `Stop` gate**:
     - `.claude/hooks/turn-start.sh` (`UserPromptSubmit`) and Antigravity's `agy-turn-start.sh` (`PreInvocation`, first model call of the turn only) snapshot dirty-file hashes. `agy-stop.sh` also re-captures at Stop as a fallback.
     - At Stop, a turn that only changed docs gets a secret scan. Any other turn runs `VERIFY_FAST=1 bash scripts/verify.sh`.
     - Both Stop hooks honor their continuation flag, so a failure costs **at most 1 extra turn**.
   - **Git hooks**:
     - `.githooks/pre-commit` scrubs inherited git env vars and runs the fast gate.
     - `.githooks/commit-msg` enforces the freeze rule below.
2. **Freeze rule (CP3):** tag `rc-*` at earlier milestones, and `freeze` at CP3 (T-12h for 48h and multiday events, H18 for 24h). After `freeze`, only P0 fixes land, and any product-path commit needs a `P0:` subject prefix. `commit-msg` warns by default and blocks under `FREEZE_STRICT=1`.
3. **Hard-bug path (no strike ceremony):** Antigravity debugs with Orchestrator, then one fresh `Carbon` / `/boost` pass. If the bug survives, log the command, a ~10-line trace, and suspect paths under `## Recent Decisions & Changed Files` in `docs/HANDOFF.md`, and ask Claude for an authorized `reviewer` fix pass on a `claude/*` branch.
4. **Bounded `/goal` loops:** use Antigravity `/goal` for multi-step build/QA slices. On Claude Code, always pair `/goal` with a 5-attempt give-up clause (never `/loop`), and cap headless runs with `--max-turns 10`.

## 5. Winning Public Hackathons: 3-Tier Gates, Evidence & Judge Psychology

Define every checkpoint in `docs/GOALS.md` across three executable tiers, designing for exhausted judges skimming 50+ submissions:

- **Tier 1 — Code, compliance & evidence gate (`0 tokens`):**
  - `./scripts/verify.sh` exits `0` across `npm`/`pnpm`/`yarn`/`bun` and `python3`/`uv`.
  - **CP1:** remote push + green `verify.yml`.
  - **CP3:** a fresh-clone dry run runs `bash scripts/quickstart.sh` (or the README Quickstart) verbatim in `/tmp/fresh-check`.
  - **CP4:** `VERIFY_SUBMIT=1 ./scripts/verify.sh` also checks `[bracket]` tokens, README image assets, `## Verified Metrics` artifact paths (present, non-empty, not gitignored), `.env.example` parity, and `LICENSE`, and warns when `scripts/quickstart.sh` is missing.
- **Evidence-Integrity rule:**
  - Never fabricate or hand-type demo metrics.
  - Every number in `README.md`, slides, the demo script, or Devpost copy maps to a committed artifact plus a `--check` regenerator.
  - Seeded or pre-recorded fallbacks are visibly labeled `"Recorded Run"`.
  - Any hand edit to generated output is logged in `docs/MANUAL-FIXES.md`, and process disclosures go in `docs/DISCLOSURES.md`.
  - Judges and auditors discount claims they can't reproduce, and fabricated numbers can disqualify an entry.
- **Tier 2 — Contract, timeout & resilience gate:** offline in-process smoke tests pass with zero keys and zero network. Pipelines follow the `docs/SPEC.md` §3 tier:
  - **Tier A interactive:** `10s` timeout, `<300ms` progressive stage feedback (never a 9s dead spinner in a 120s video), and a seeded fallback.
  - **Tier B batch/CLI/reasoning:** `180–300s` timeout, a token budget, and a spend cap.
- **Tier 3 — Deliverable proof, chosen by `--deliverable`:**
  - `web-live-url`: one-click `Demo Mode` on screen 1, a "Before vs. After" diff or telemetry canvas, and host-verified `1440x900` + `390x844` screenshots in `docs/assets/`.
  - `cli`: deterministic CLI/Docker smoke run + `--check` artifact regeneration.
  - `notebook`: clean-kernel top-to-bottom run.
  - `deck-video-repo`: official deck template → PDF `<= 5 MB` + a timed demo video that matches the repo outputs.
- **Mechanism-first scope:** cut anything not in the 120s storyboard *unless* it is a core mechanism a §1 criterion directly scores. Reusable mechanisms (pipelines, verifiers, generators) beat hard-coded demo paths.

## 6. Folder Structure Included in This Kit

```text
hackathon-agent-kit/
├── HACKATHON-PLAYBOOK.md                     # Complete operating manual & checkpoint timeline
├── GEMINI.md                                 # Always-on Google Antigravity workspace rules
├── CLAUDE.md                                 # Concise Claude Code rules & quota guardrails
├── .gitignore                                # Ignores .env*, build output (keeps .env.example)
├── .gitattributes                            # Enforces LF line endings on shell & git hooks
├── .env.example                              # Variable names only; app must boot without keys
├── .github/workflows/verify.yml              # CI: gate self-test + full verify + optional quickstart job
├── .githooks/
│   ├── pre-commit                            # Git env scrub + fast gate on every commit
│   └── commit-msg                            # Freeze rule: product commits after `freeze` need `P0:`
├── .agents/
│   ├── hooks.json                            # Automatic Antigravity PreInvocation + PreToolUse + Stop hooks
│   ├── permissions-recommended.json          # Optional UI allowlist cheat-sheet
│   ├── hooks/
│   │   ├── agy-turn-start.sh                 # Antigravity turn-start dirty-file snapshot
│   │   ├── agy-pre-tool.sh                   # Antigravity JSON adapter -> scripts/guard-check.py
│   │   └── agy-stop.sh                       # Antigravity diff-aware Stop hook -> verify.sh
│   └── skills/
│       ├── ideation-strategist/SKILL.md      # 4-stage live recon, 5 quirky concepts, 2-3 merges & draft SPEC
│       ├── backend-engineer/SKILL.md         # Worker 1: CP1 skeleton+ping, API, two-tier timeouts, smoke
│       ├── frontend-engineer/SKILL.md        # Worker 2: Demo Mode, stage pills & Before/After UI
│       ├── design-specialist/SKILL.md        # Visual polish, WCAG contrast & image-generator assets
│       ├── sponsor-integrator/SKILL.md       # Model & sponsor provider adapters, fallback & spend telemetry
│       ├── qa-browser-tester/SKILL.md        # Worker 3: seed data, profile QA, quickstart, assets & README
│       ├── presentation-producer/SKILL.md    # Pass 1 (CP3): timed script; Pass 2 (CP4): deck/Devpost
│       ├── architect/SKILL.md                # Antigravity native / quota-failover CP0 architect
│       ├── reviewer/SKILL.md                 # Antigravity native / quota-failover milestone reviewer
│       └── judge-auditor/SKILL.md            # Antigravity native / quota-failover rubric auditor
├── .claude/
│   ├── settings.json                         # Lockfile/.env deny rules + UserPromptSubmit/PreToolUse/Stop hooks
│   ├── hooks/
│   │   ├── guard-secrets.sh                  # Claude exit-2 adapter -> scripts/guard-check.py
│   │   ├── turn-start.sh                     # Turn-start dirty-file snapshot for the diff-aware Stop hook
│   │   └── verify-stop.sh                    # Claude diff-aware Stop hook -> verify.sh
│   ├── skills/                               # Symlinks -> ../../.agents/skills/*/SKILL.md (all 10 shared skills)
│   └── agents/
│       ├── architect.md                      # CP0 Opus digest check, scope cuts, contract freeze & seed stub
│       ├── reviewer.md                       # Opus milestone diff review; authorized P0 fixes & debugging
│       └── judge-auditor.md                  # Read-only Opus rubric & compliance judge (CP2 + CP4)
├── docs/
│   ├── HANDOFF.md                            # Rolling <60-line baton: checkpoint, locks, requests, decisions
│   └── AGENT-LOG.md                          # Append-only /usage, LLM spend & review history
├── templates/                                # Removed by cleanup-for-submit.sh --apply before submit
│   ├── SPEC-TEMPLATE.md                      # Materialized to docs/SPEC.md by kickoff.sh (profile-pruned)
│   ├── GOALS-TEMPLATE.md                     # Materialized to docs/GOALS.md by kickoff.sh (profile-pruned)
│   ├── README-TEMPLATE.md                    # Materialized to README.md by kickoff.sh (profile-pruned)
│   └── REQUEST-TEMPLATE.md                   # Work-order template copied to docs/plans/<name>.md
└── scripts/
    ├── kickoff.sh                            # Idempotent Hour-0 bootstrapper (--format / --deliverable)
    ├── verify.sh                             # Universal 0-token gate (normal, VERIFY_FAST, VERIFY_SUBMIT)
    ├── guard-check.py                        # Shared PreToolUse secret/.env/command/bypass guard
    ├── turn-snapshot.py                      # Shared turn-start snapshot & Stop diff classifier
    ├── secret-patterns.txt                   # Shared POSIX ERE patterns (LLM, sponsor & cloud DB URLs)
    ├── secret-prefixes.txt                   # Key prefixes used to build synthetic test keys
    ├── env-parity-allowlist.txt              # Test-internal env vars exempt from .env.example parity
    ├── cleanup-for-submit.sh                 # CP4 sanity: worktrees, dirty tree, templates/, LICENSE
    └── test-gate.sh                          # Automated self-test suite for all scripts & hooks
```

The kit source repo also holds `kit-meta/` (kit-only plans and audits). It is excluded from the kickoff `rsync` along with any attached Claude worktrees (`.claude/worktrees/`). `kickoff.sh` refuses to run if `kit-meta/` is present, or on first run if `.claude/worktrees/` is non-empty.

## 7. Quick Start at Hackathon Kickoff (First 5 Minutes)

1. **Create a fresh folder after the official kickoff**, so every commit timestamp sits inside the hackathon window. Copy the kit in **without `.git` or `kit-meta/`** (`kickoff.sh` refuses the kit's own history), then run the bootstrapper with your profile:
   ```bash
   rsync -a --exclude .git --exclude kit-meta --exclude .claude/worktrees <kit>/ .
   bash scripts/kickoff.sh --deliverable web-live-url   # defaults to --format multiday (3-5 day sprint)
   git add -A && git commit -m "Import agent harness (no product code)"
   gh repo create --source . --private --push
   ```
   *(`kickoff.sh` defaults to `--format multiday` for 3–5 day hackathons; pass `--format 48h` or `24h` for shorter sprints. It records the profile in `docs/.kickoff-profile` and refuses a re-run with different flags.)*
2. **Launch Antigravity (`Carbon`):** confirm `GEMINI.md`, `.agents/hooks.json`, and all 10 skills in `.agents/skills/` are active. Run `/ideation-strategist` (3 parallel `self` scouts on `multiday` → 5 quirky concepts → 2–3 merges → `/grill-me`) to fill the §1 rules digest + conflict table and draft `docs/SPEC.md` (with §3 Research Provenance + §2 120s storyboard) + `docs/GOALS.md`.
3. **Launch Claude Code (`sonnet` default; subagents use `opus` where configured):** run `/hooks`, `/context`, and `/usage`, log the CP0 row in `docs/AGENT-LOG.md`, then invoke `architect` (`opus`) once. It verifies the digest, cuts bloat without neutering §3's research mechanism, freezes `docs/SPEC.md` + `docs/GOALS.md`, writes the `seed/demo-data.json` stub, and writes the CP1 work order in `docs/plans/`.

## 8. Reusable Checkpoint Timeline (3–5 Day Multiday Default · 48h · 24h)

Exact dates or hours live in `docs/GOALS.md` (pruned by `--format`). Log `/usage` at every checkpoint.

| Checkpoint | 3–5 Day (`multiday`, default) | 48h | 24h | Milestone | Owner → Reviewer |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **CP0** | Day 1 AM | H0–H2 | H0–H1 | Rules & explainer digest + 4-stage research/merge → **frozen** `SPEC.md` / `GOALS.md`; seed stub; CP1 order | Antigravity (`/ideation-strategist`) → Claude `architect` (**`opus`**) |
| **CP0→CP1** | Day 1 PM | H2–H8 | H1–H4 | Walking skeleton + **live provider/mechanism ping** + **first remote push & green CI** | Antigravity (`/backend-engineer`) → `reviewer` |
| **CP1** | Day 1 End | H8 | H4 | Gate: full `verify.sh`, tag `rc-1`, CI green on the remote | Hooks + `reviewer` (**`opus`**) |
| **CP1→CP2** | Days 2–3 | H8–H24 | H4–H12 | 3-worker parallel slices via work orders; provider adapters + spend telemetry | Antigravity (`/swarm`) → `reviewer` per work order |
| **CP2** | Days 2–3 Mid | H24 | H12 | Mid-sprint rubric check, scope trim, weekly `/usage` check | Claude `judge-auditor` CP2 (**`opus`**) |
| **CP2→CP3** | Day 3 | H24–H36 | H12–H18 | Visual/UX polish, evidence artifacts + `--check` regenerators, `scripts/quickstart.sh`, README draft | Antigravity (`/design-specialist`, `/qa-browser-tester`) → `reviewer` |
| **CP3** | Day 3/4 Freeze (`T-24h`–`T-12h`) | H36 | H18 | **`freeze` tag** + **fresh-clone dry run** in `/tmp/fresh-check` + timed `DEMO-SCRIPT.md` + Take-1 backup video | Antigravity (`/presentation-producer` Pass 1) → `reviewer` on `freeze` |
| **CP3→CP4** | Day 4 (`T-12h`–`T-4h`) | H36–H44 | H18–H21 | Profile QA (browser E2E / CLI smoke / notebook run), P0-only commits (`P0:`) | Antigravity (`/qa-browser-tester`) |
| **CP4 audit** | Day 4/5 (`T-4h`) | H44 | H21 | Final rubric & compliance audit → P0 fixes | Claude `judge-auditor` CP4 (**`opus`**) → Antigravity |
| **CP4 submit** | Day 4/5 (`T-2h`) | H46 | H22 | Deck PDF / Devpost copy, Take-2 video, `cleanup-for-submit.sh`, `VERIFY_SUBMIT=1`, submit ≥2h early | Antigravity (`/presentation-producer` Pass 2) |

## 9. Pre-Submit Gate (CP4)

1. Run **`bash scripts/cleanup-for-submit.sh`**. It flags:
   - Dangling `.claude/worktrees/` checkouts.
   - Uncommitted files.
   - Stale `CLAUDE.md` repository-state lines.
   - Leftover `templates/` or `kit-meta/`.
   - A missing `LICENSE`.

   It then runs **`VERIFY_SUBMIT=1 bash scripts/verify.sh`**. Use `--apply` to remove `templates/`, then commit. Confirm GitHub Actions CI on the submitted branch is green.
2. **Fresh clone check:** clone the public repo into `/tmp/fresh-check` and run `bash scripts/quickstart.sh` (or the README Quickstart) verbatim, logged out.
3. **Evidence integrity:** every metric in `README.md`, the deck, the demo script, and Devpost copy traces to a committed artifact with a `--check` regenerator. Fallbacks are labeled `"Recorded Run"`, and `docs/MANUAL-FIXES.md` / `docs/DISCLOSURES.md` are current.
4. **Deliverable on line 1** of `README.md` (and Devpost if used), per profile:
   - `web-live-url`: live URL + one-click `Demo Mode`, with the product on screen within `0:00–0:10` of the video and `<300ms` feedback in live and fallback runs.
   - `cli` / `notebook`: one-command Quickstart.
   - `deck-video-repo`: deck PDF + video links.
5. Open every public link (repo, live URL, video, deck) in a **logged-out incognito window**.
6. `README.md` attributes all runtime AI models, both coding agents (Antigravity + Claude Code), provider/sponsor SDKs, open-source libraries, and the kickoff harness disclosure.
7. Every written rule and conflict-table ruling in `docs/SPEC.md` §1 is met:
   - `LICENSE` committed if open source is required.
   - Official deck template used if mandated.
   - Video within the duration limit.
   - All teammates added.
   - Prize tracks selected.
8. Submit **at least 2 hours before the official deadline**. You can keep polishing text and video links until T-30m without risking a submission lockout.
