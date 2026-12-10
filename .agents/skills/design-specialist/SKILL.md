---
name: design-specialist
description: Elevates UI visual hierarchy, bespoke hero assets via image-generator, typography, WCAG contrast, responsive layout, and judge-ready polish.
---

# Hackathon UI/UX Design Specialist

Run this skill during **CP2 -> CP3 (Day 3 Visual Polish on 3–5d sprints; 48h: H26–30; 24h: H14–16)** after the vertical slice works end-to-end and before Feature Freeze.
- **Native Execution:** Antigravity uses `browser` (`Model: "flash"`) + `image-generator` on `Hydrogen`; Claude Code runs Playwright/headless screenshot checks and SVG/CSS polish in `.claude/worktrees/*`.

## Steps
1. Delegate a visual inspection pass to the `browser` subagent (`Model: "flash"`) at both `1440x900` (desktop) and `390x844` (mobile), verify `BROWSER_HOST_FACTS`, and read the returned screenshot from `<Artifact Directory Path>`.
2. Eliminate generic AI-boilerplate aesthetics:
   - Establish crisp typographic hierarchy (expressive display heading, readable 15–16px body, `tabular-nums` for live metrics/latency badges).
   - Enforce WCAG AA+ contrast across all text, status pills, and interactive controls.
   - Replace cluttered walls of uniform cards with intentional whitespace, a clear visual focal point ("Before -> After" proof), and 1 domain-authentic accent palette.
   - Keep the **First-10-Second Hero View** + `Demo Mode` CTA cleanly above the fold at `1440x900`.
   - When custom hero visuals, domain illustrations, or empty-state graphics will elevate the screen, invoke Antigravity's built-in **`image-generator` subagent** and copy the generated asset into `frontend/public/` (or `public/`).
3. Polish micro-states: `<300ms` active step transitions, skeleton states, error retry banners, and zero horizontal scroll at `390x844`.
4. Re-verify via the `browser` subagent at `1440x900` and `390x844` (if saving screenshots to `docs/assets/`, copy them from `<Artifact Directory Path>` in the parent agent—never ask `browser` to write workspace files directly) and confirm `./scripts/verify.sh` exits `0`.
