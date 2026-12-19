# Work Order: [Short Title]

- **Status:** `active | done | superseded-by <file>`
- **Checkpoint:** [CP0 | CP1 | CP2 | CP3 | CP4]
- **Owner:** [Antigravity / Claude Code]
- **Plan File:** `docs/plans/<name>.md`

## 1. Goal
[1–3 sentences describing the concrete outcome and why it matters for judging.]

## 2. SPEC §1 Compliance Check
- **Rubric Criteria Targeted:** [Exact criteria from `docs/SPEC.md` §1]
- **Rules / Conflict Check:** [Confirm compliance with written rules & conflict table in `docs/SPEC.md` §1]

## 3. Product LLM Spend Cap
| Provider / Model | Cap (USD) | Reset Window | Owner Approval |
| :--- | :--- | :--- | :--- |
| [e.g., Anthropic / OpenAI / Sponsor] | [$X.XX] | [Per-run / Daily / Event] | [Approved by ...] |

## 4. Ordered Steps & Exit Gates
1. **[Step 1]** — Exit gate: `[command or verifiable artifact]`
2. **[Step 2]** — Exit gate: `[command or verifiable artifact]`
3. **[Step 3]** — Exit gate: `[command or verifiable artifact]`

## 5. Cut Lines (If Time Runs Low)
- Drop [optional polish/secondary view] before sacrificing [core §2 demo beat / Tier 1 gate].

## 6. Report-Back Block
- **Commits made:** [hash + subject]
- **Gate (`bash scripts/verify.sh`) result:** [PASS/FAIL + test counts]
- **Items done / deferred:** [...]
- **Out-of-lock files touched:** [None / list]
- **Checkpoint `/usage` snapshot:** [5h % / weekly % logged in `docs/AGENT-LOG.md`]
