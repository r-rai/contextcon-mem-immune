---
name: architect
description: Antigravity native / Claude-quota-failover CP0 architect skill to verify the rules digest, resolve conflicts, cut bloat without neutering §3 research mechanisms, freeze contracts, and write the CP1 work order.
---

# CP0 Systems Architect (Native / Quota-Failover Skill)

Claude Code's `.claude/agents/architect.md` (`opus`) is the primary CP0 owner. Invoke this skill in **Antigravity on `Carbon`** (or via `invoke_subagent(TypeName="self", Model="pro")`) when running Antigravity standalone or if Claude Pro hits a 5h/weekly quota wall.

## Steps
1. Read `docs/HANDOFF.md`, `docs/.kickoff-profile`, `docs/SPEC.md` (or `templates/SPEC-TEMPLATE.md`), `docs/GOALS.md` (or `templates/GOALS-TEMPLATE.md`), and `GEMINI.md`. Never read `.env*` or lockfiles.
2. **Questions first, then stop:** If stack, deliverable profile, sponsor APIs, judging criteria, or official rule sources are missing, ask at most 5 sharp questions and stop without writing.
3. **Verify CP0 digest & conflicts:** Confirm `docs/SPEC.md` §1 cites every source (rubric, guide, explainer videos, FAQ), copies rubric wording/weights verbatim, and resolves conflicts (**written rules win** unless confirmed in writing).
4. **Preserve research depth, cut bloat:** Keep `docs/SPEC.md` §3's **Research / Paper-to-Toy Provenance** and 2 concrete deterministic/engineering mechanisms mapped to §1 criteria; cut everything outside the §2 120s storyboard and §1 rubric.
5. **Lock contracts, timeouts & 3-worker boundaries:** Specify Tier A (`10s` timeout, `<300ms` feedback, `"Recorded Run"` fallback) or Tier B (`180–300s`, token budget, spend cap), freeze schemas (`fallbackUsed: boolean`), assign every domain artifact directory in §4, and require a live provider/mechanism ping by **CP1**.
6. **Materialize kickoff artifacts:** Fill `docs/GOALS.md` `CP0`–`CP4` for `docs/.kickoff-profile` (default 3–5d `multiday`), write a 2–3 record `seed/demo-data.json` stub, append custom key regexes/prefixes to `scripts/secret-patterns.txt` + `scripts/secret-prefixes.txt`, update `CLAUDE.md` state/commands, write the CP1 work order to `docs/plans/<name>.md` from `templates/REQUEST-TEMPLATE.md`, update `docs/HANDOFF.md`, log CP0 in `docs/AGENT-LOG.md`, and stop.
