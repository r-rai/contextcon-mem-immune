# Hackathon Specification (copied from `templates/SPEC-TEMPLATE.md` to `docs/SPEC.md` at kickoff)

## 1. CP0 Rules, Track Archetype & Judging Digest
- **Hackathon Name & Deadline:** [Event Name] — [Date/Time + Timezone] (internal submit target: deadline − 2h)
- **Format & Deliverable Profile:** `[24h | 48h | multiday]` · `[web-live-url | deck-video-repo | cli | notebook]`
- **CP0 Sources Digested:** [Official Rubric URL/Doc] · [Participant Guide] · [Organizer Explainer Video(s)] · [FAQ]
- **Rules Conflict Table (*written rules win over verbal/video answers*):**
  | Topic | Written Rule | Verbal / Video / FAQ Note | Controlling Rule |
  | :--- | :--- | :--- | :--- |
  | [e.g., Pre-existing code / AI disclosure] | [Exact rule] | [Clarification] | [Written rule] |
- **Optional Track Toggles:**
  - **Sponsor Tracks (Max 2):** `[Enabled / None]`
  - **Devpost Copy:** `[Required / Optional]`
  - **Hosted Live URL:** `[Required / Optional]`
- **Primary Track:** [Main Prize Track]
- **Stacked Sponsor / Model Tracks (Max 2 — ping live by CP1):**
  1. [Provider / Sponsor #1 — core integration point — key obtained? Y/N — CP1 live ping PASS?]
  2. [Provider / Sponsor #2 — core integration point — key obtained? Y/N — CP1 live ping PASS?]
- **Judging Criteria (copy exact event wording & weights; `judge-auditor` scores against these):**
  - [Criterion 1 (weight)]: [How we score full marks]
  - [Criterion 2 (weight)]: [How we score full marks]
  - [Criterion 3 (weight)]: [How we score full marks]

## 2. Core Problem & 120-Second Demo Storyboard (Mechanism-First Scope)
*Rule: Cut anything not shown in these 4 beats UNLESS it is a core mechanism directly scored by a §1 judging criterion — and name that criterion next to it.*
- **Target User & Pain Point:** [Specific persona — 1-sentence hair-on-fire pain]
- **`0:00–0:10` Visual / Opening Hook:** [Exact "Before -> After" proof shown immediately]
- **`0:10–0:50` Happy Path:** [Primary action -> live progress/output -> verified result]
- **`0:50–1:25` Depth & Evidence Proof:** [10s architecture flash + visible telemetry / artifact verification]
- **`1:25–2:00` Resilience & Impact:** [Deterministic check / `"Recorded Run"` fallback proof + measurable metric delta]

## 3. Anti-Wrapper Technical Depth, Two-Tier Timeout & Cost Contract
- **Research / Paper-to-Toy Provenance:** [Named paper or physical/math/systems principle (e.g., ACM UIST/CHI, SIGGRAPH, USENIX, PLDI) + merged mechanism thesis explaining why this isn't a thin prompt wrapper]
- **Mechanism 1:** [e.g., Multi-step tool loop / deterministic verifier / AST or schema check]
- **Mechanism 2:** [e.g., Domain retrieval / structured scoring / containerized execution]
- **Tier A — Interactive HTTP / UI (`web-live-url`):** `<300ms` progressive stage feedback (SSE/pills), `10s` hard external timeout, and deterministic `seed/demo-data.json` fallback (`fallbackUsed: true`, visibly labeled `"Recorded Run"`).
- **Tier B — Batch / CLI / Reasoning Pipelines (`cli` / `notebook` / `deck-video-repo`):** `180–300s` hard timeout, explicit token/reasoning budget per run, and spend cap tracked in `docs/AGENT-LOG.md`.

## 4. Architecture, Contracts & Swarm Boundaries (Complete Lock Table)
- **Tech Stack:** [Frontend / CLI / Notebook] + [Backend / Engine] + [DB/Storage] (`npm`/`pnpm`/`bun` · `python3`/`uv`)
- **Deployment / Artifact Target:** [Hosted URL or Repo/Deck/Artifact output] — walking skeleton + provider ping by **CP1**.
- **Contract files (frozen; changes require a `docs/HANDOFF.md` note):** [e.g., `backend/app/schemas.py`, `frontend/src/lib/contracts.ts`]
- **Worker 1 (`backend/`, `api/`, `lib/`, `server/`, `app/api/`, backend + root manifests, `.env.example`):** Core API / engine -> `{ ..., latencyMs, fallbackUsed }`
- **Worker 2 (`frontend/` incl. `frontend/package.json` + lockfile, `src/`, `components/`, `app/` except `app/api/`):** UI / `Demo Mode` / Visual Proof View
- **Worker 3 (`seed/`, `tests/`, `scripts/app/`, `scripts/quickstart.sh`, extra non-gate `.github/workflows/*.yml`, `docs/assets/`, `README.md`):** Realistic domain fixtures, cross-cutting tests, product scripts, Quickstart/CI smoke, E2E / evidence checks, README draft
- **Domain Artifact Dirs (assign owner explicitly if used):** [e.g., `exports/` -> Worker 1]
- **Unowned Kit Harness (any edit must pass `bash scripts/test-gate.sh`):** `scripts/verify.sh`, `scripts/guard-check.py`, `scripts/turn-snapshot.py`, `scripts/kickoff.sh`, `scripts/test-gate.sh`, `scripts/secret-patterns.txt`, `scripts/secret-prefixes.txt`, `scripts/env-parity-allowlist.txt`, `scripts/cleanup-for-submit.sh`, `.github/workflows/verify.yml`
- **Seed stub:** `architect` writes 2–3 realistic records to `seed/demo-data.json` at CP0/CP1 so Worker 2 starts immediately.
- **Secret patterns:** append any custom sponsor/model key regexes (POSIX ERE) to `scripts/secret-patterns.txt` and runtime prefixes to `scripts/secret-prefixes.txt`.

## 5. Explicit Non-Goals (Cut Before Building)
- [ ] No custom auth/OAuth wall unless explicitly required by judging rules
- [ ] No admin dashboards, billing pages, or extra workflows outside §2 Storyboard
