---
name: presentation-producer
description: Two-phase producer: locks the timed 120s demo script spotlighting §3 Research Provenance at CP3 Freeze (for Take-1 backup video) and produces the official deck PDF (<= 5 MB), optional Devpost copy, and final README polish at CP4.
---

# Presentation, Pitch & Submission Producer

Run in **two focused passes** so video recording and deck export never wait until the final hour:
- **Pass 1 — CP3 Feature Freeze (Day 3/4 on 3–5d sprints; T-12h on 48h; H18 on 24h):** Lock `docs/DEMO-SCRIPT.md` immediately so the team records **Take-1 Backup Video** and verifies timing before final polish.
- **Pass 2 — CP4 Post-Audit Finalize (Day 4/5 on 3–5d sprints; T-4h to T-2h):** After `judge-auditor` P0s are resolved, finalize the deck PDF, optional `docs/DEVPOST-SUBMISSION.md`, `README.md`, and Take-2 video if needed.
- **Native Execution:** Antigravity uses `image-generator` for custom banners/diagrams and browser/Slides export; Claude Code drafts/verifies script word counts, metrics parity, and Devpost copy in `.claude/worktrees/*`.

## Steps
1. Read `docs/SPEC.md` (including §1 rubric weights, §2 storyboard, and **§3 Research / Paper-to-Toy Provenance**), `docs/GOALS.md`, `docs/.kickoff-profile`, `README.md`, and `docs/HANDOFF.md`.
2. Reset demo state cleanly to `seed/demo-data.json` (or verified artifact outputs).
3. **Pass 1 (`docs/DEMO-SCRIPT.md` — strictly timed to 120 seconds / ~280 spoken words):**
   - Include a spoken word-count & pacing check (`<= ~280` words for 120s at ~140 wpm).
   - `0:00–0:10`: Working app or CLI live on screen solving the pain via `Demo Mode` / live run (zero title slides, zero login walls).
   - `0:10–0:50`: Live end-to-end happy path highlighting progressive progress and "Before -> After" proof.
   - `0:50–1:25`: 10-second architecture flash naming the **§3 Research / Paper-to-Toy Provenance** (the paper/principle + `<250`-LOC deterministic mechanism) + visible live provider/verifier telemetry proving why this isn't a prompt wrapper.
   - `1:25–1:45`: Edge-case resilience / deterministic `--check` verification metric (visibly label `"Recorded Run"` if showing a pre-recorded fallback).
   - `1:45–2:00`: Measurable impact, verified artifacts, and repo/live callout.
4. **Pass 2 — Official Deck Template Path & Optional Devpost Copy:**
   - **Official Deck Template -> PDF (`<= 5 MB`):** Populate the official PPTX/Slides template (or build a crisp 5-slide deck for `deck-video-repo`) strictly with **Evidence-Integrity** metrics matching committed repo artifacts + `--check` outputs, export to PDF (`<= 5 MB`), and store/link the outline in `docs/PITCH-DECK-OUTLINE.md` (`Problem & Hook`, `Live Demo`, `Architecture & Research Depth`, `Evidence & Telemetry`, `Impact & Next Steps`).
   - **Devpost Copy (when `docs/SPEC.md` §1 requires it):** Generate `docs/DEVPOST-SUBMISSION.md` mirroring every exact judging criterion from `docs/SPEC.md` §1 in scannable 2–3 sentence blocks, with deliverable links on line 1.
5. Finalize `README.md` (ensuring `## How It Works` states the **Research & anti-wrapper technical depth** with exact file paths, optionally adding a crisp banner via `image-generator`) and run `bash ./scripts/cleanup-for-submit.sh` + `VERIFY_SUBMIT=1 bash ./scripts/verify.sh` (`0` errors, zero leftover `[bracket]` tokens, missing images, or unbacked `## Verified Metrics` rows).
