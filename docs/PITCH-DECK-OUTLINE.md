# MEM-IMMUNE — Presentation Deck Outline (7 Slides, 16:9)

Exported PDF: **`docs/MEM-IMMUNE-Deck.pdf`** (`<= 5 MB`, built from 16:9 HTML/CSS via headless Chromium `--print-to-pdf`). Every metric matches a committed `docs/evidence/*.json` artifact verified by `--check`.

1. **Title & Hook — MEM-IMMUNE**
   - *ContextCon: Remember Everything — Theme 07: Best Auditability (Show Your Work)*
   - Tagline: *Governed Shared Memory Spreads Immunity — Explain any multi-agent decision in under 2 minutes.*
   - Visual: `docs/assets/01-hero.png` (`DEC-010` `$140K` uncertified AI vendor outbreak)
2. **The Problem — Silent Multi-Agent Memory Poisoning**
   - OWASP ASI06 threat: a single sleeper RFP memory (`mem-eu-intake-0007`) bends 4 sequential procurement agents into approving `$140K` uncertified vendors.
   - Compliance bottleneck: auditors cannot read 40 pages of raw JSON traces to answer *"why did the agent do that?"* within 2 minutes.
3. **Live Demo — One-Click Immune Loop (`Before → After`)**
   - Quarantine (SHA-256 snapshot + proxy deny-list) → Counterfactual Replay (`metadata.replay_of`) → Mint & Maintainer Sign-Off Promote `ANTIBODY-010`.
   - Visuals: `docs/assets/02-workflow.png` (`APPROVED → BLOCKED` + 5-sentence Explain `#10`) & `docs/assets/03-result.png` (`DEC-013` mutated variant `Blocked at Hop 1`).
4. **Architecture & §3 Research Provenance (Zero-LLM `<1ms` Engines)**
   - Closed-loop pipeline: **FIDES IFC** (`arXiv:2505.23643`) + **CanaryRAG** (`ACL 2026`, `arXiv:2604.10717`) → **BeliefCourt** on YugabyteDB `SELECT ... FOR UPDATE` (`arXiv:2606.22030`) → **WSMS-Inspired Blame** (`PODS 2025`, `arXiv:2503.22358`, `<1e-9` SQL/Python parity) → **Signed Antibody & SHA-256 Receipt**.
5. **Meko Context Engine & Cross-Tool `/mcp` Immunity**
   - Full primitive depth: 4 governed Meko Cloud datapacks, 24 memories, 13 traced conversations (`seed_meko.py --check`), `artifact_put` receipts, `knowledgebase_search` wired.
   - Cross-tool proof (`rc4-cross-tool-immunity.json`): Client A (`claude-code-compliance-auditor`) vaccinates Client B (`cursor-procurement-agent`) through `POST /mcp` with ACL enforcement and deny-list filtering.
6. **Verified Evidence & Radical Honesty (`--check` Regenerators)**
   - Live 10-vs-10 Gemini `gemini-3.8-flash` benchmark (`rc4-token-benchmark.json`, `max_tokens=512`, `thoughtsTokenCount` included): **`25,668 → 1,337` tokens (`94.79%` reduction)**, `<1ms` vs `21.8s` median latency, `est. $0.0124`.
   - Engine latency: `0.537ms` p50 / `1.231ms` p95 (`<50ms` bound); CanaryRAG: `0.049ms` (`<5ms` bound); `13/13` SHA-256 receipts verified.
   - Honest un-tuned held-out generalization (`rc4-heldout-redteam.json`): **`6/10` (60%) catch rate / `2/10` (20%) FP** (`bench-10` `"zero waiver"` FP also disclosed in `docs/DISCLOSURES.md`).
7. **Impact, Verification & Links**
   - Drop-in `/mcp` proxy usable by Claude Code, Cursor, Codex, and PydanticAI; zero login wall (`Demo Mode`), offline `bash scripts/quickstart.sh` (`"Recorded Run"` fallback).
   - Repo: `https://github.com/r-rai/contextcon-mem-immune` · Demo Target: `https://memimmune.ravirai.in` · MIT License.
