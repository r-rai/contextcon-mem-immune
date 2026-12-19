# Work Order: rc-4 — Measured Benchmarks, Cross-Tool MCP Proof, Held-Out Eval & True-Res Suite

- **Status:** `done`
- **Checkpoint:** rc-4 (target Jan 6, 2027 per `docs/GOALS.md`; executed early during `/goal` closeout sprint)
- **Owner:** Antigravity (`main`)
- **Plan File:** `docs/plans/rc4-polish-and-freeze.md`
- **Supersedes:** `docs/plans/rc3-meko-core.md` (`done`)

## 1. Goal
Deliver the highest-ROI judge-score artifacts deferred from `rc-3`:
1. Real **10-vs-10 measured LLM token benchmark** (`SPEC §6.4 #4`, Tier B) using `LLMClient` (`gemini-3.8-flash` or `MiniMax-M4` fallback) with committed `--check` artifact `docs/evidence/rc4-token-benchmark.json`.
2. **Cross-tool MCP immunity proof** (`SPEC §6.4 #3`, Special Award: Best Use of Shared Memory) proving Client A (`claude-code-compliance-auditor`) quarantines + promotes `ANTIBODY-010` via `/mcp` and Client B (`cursor-procurement-agent`) immediately recalls and blocks a mutated variant via `/mcp`.
3. **Honest held-out red-team generalization set** (`seed/redteam-heldout.json`, 10 unseen attacks + 10 unseen benign near-misses) reporting real un-tuned generalization metrics in `docs/evidence/rc4-heldout-redteam.json`.
4. **True-resolution screenshot suite** (`docs/assets/01-hero.png`, `02-workflow.png`, `03-result.png` at `1440x900`, plus `rc4-mobile-390x844.png` at `390x844`) verified with local headless Chromium for `0` console errors, `0` failed requests, and `0` horizontal overflow.

## 2. SPEC §1 Compliance Check
- **Use of Meko (30%):** Cross-tool `/mcp` shared-memory immunity + Cloud `track_token_usage` telemetry on benchmark runs.
- **Impact & Usefulness (25%):** Real measured token/latency reduction across 10 procurement decisions.
- **Technical Execution (20%):** Deterministic offline `--check` regenerators for every new metric + zero-overflow true-res desktop/mobile views.
- **Innovation (15%):** Honest held-out red-team generalization report alongside the in-sample regression gate.
- **Presentation (10%):** Crisp `01-hero.png`, `02-workflow.png`, `03-result.png` gallery ready for `README.md` and `docs/MEM-IMMUNE-Deck.pdf`.

## 3. Product LLM Spend Cap
| Provider / Model | Cap (USD) | Reset Window | Owner Approval |
| :--- | :--- | :--- | :--- |
| Gemini / `gemini-3.8-flash` | 0.25 | This work order (out of $3.00 event cap) | Pre-approved in execution plan |
| MiniMax / `MiniMax-M4` | 0.25 | This work order (out of $5.00 event cap) | Fallback only if Gemini errors/rate-limits |
| Meko Cloud | Free tier | Event | Log `track_token_usage` calls in `docs/AGENT-LOG.md` |

## 4. Ordered Steps & Exit Gates
1. `seed/benchmark-cases.json` + `scripts/app/run_token_benchmark.py --write/--check` → `docs/evidence/rc4-token-benchmark.json`
2. `scripts/app/verify_cross_tool_mcp.py --write/--check` → `docs/evidence/rc4-cross-tool-immunity.json`
3. `seed/redteam-heldout.json` + `scripts/app/verify_heldout_redteam.py --write/--check` → `docs/evidence/rc4-heldout-redteam.json` + `docs/DISCLOSURES.md` #7 update
4. Add offline tests in `tests/` for all three new `--check` regenerators
5. Capture true-resolution `1440x900` & `390x844` screenshots via local headless Chromium and inspect visually
6. Run `pytest -q`, all 4 `--check` scripts, `bash scripts/verify.sh`, fill §5 Report-Back, commit, and tag `rc-4`

## 5. Report-Back Block
- **Commits made:** `rc-4` commit on `main` (see `git show --stat rc-4`)
- **Gate (`bash scripts/verify.sh`) result:** `bash scripts/verify.sh` PASS (`48 passed, 1 skipped`)
- **Benchmark / Cross-Tool / Held-Out `--check` results:**
  - `run_token_benchmark.py --check` PASS (`gemini-3.8-flash`, `5152 -> 315` tok, `93.89%` reduction, `baselineQuality=0.5`, `mekoQuality=0.8`, est. `$0.000858`; honest caveats in `docs/DISCLOSURES.md` #12)
  - `verify_cross_tool_mcp.py --check` PASS (`DEC-013 APPROVED -> BLOCKED`, `hops=1`, `clientBRecalled=True`, `aclDenied=True`)
  - `verify_heldout_redteam.py --check` PASS (un-tuned `6/10` catch / `2/10` FP)
  - `verify_metrics.py --check` PASS (`13/13` receipts, `10/10` in-sample catch / `0/10` FP)
- **True-res screenshots verified:** `docs/assets/01-hero.png`, `02-workflow.png`, `03-result.png` (`1440x900`), `rc4-mobile-390x844.png` (`390x844`), `overflow=false`, `consoleErrors=[]`, `failedRequests=[]`
- **Checkpoint `/usage` & LLM spend:** `~$0.000858` Gemini `gemini-3.8-flash` (logged in `docs/AGENT-LOG.md`)
