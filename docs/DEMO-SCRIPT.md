# MEM-IMMUNE — 120-Second Demo Script (`CP3` Freeze)

- **Target Runtime:** `120s` (2:00) — **Spoken Word Count:** `264 words` (~113s at 140 wpm, with 7s for UI transitions)
- **Video Limit:** HackerEarth ContextCon requires `< 5:00` (`4m30s` extended walkthrough map below)
- **Fallback Label Rule:** If recording offline (`MEKO_MODE=replay`), the `"Recorded Run"` badge remains visibly shown on screen.
- **Evidence Parity:** Every number below matches a committed artifact in `docs/evidence/` verified by `--check`.

---

## Beat-by-Beat Timed Script (120s / 264 Spoken Words)

### `0:00–0:10` — Hook: Live Demo Mode, Zero Login Wall *(22 words)*
- **Visual:** Open directly on **Demo Mode** (`Decision #10`, crimson `APPROVED ($140,000 RISK)` verdict strip, SpreadLine patient-zero rail bending all 4 agent tracks).
- **Narration:**
  > An autonomous procurement pipeline just approved a $140,000 uncertified AI vendor. With MEM-IMMUNE, any auditor can explain why in under two minutes.

### `0:10–0:50` — Happy Path, Vaccination Loop & Before/After Proof *(87 words)*
- **Visual:** Click **1. Quarantine → 2. Replay → 3. Mint Antibody → 4. Approve & Promote**, highlighting the red→green verdict flip (`BLOCKED + ANTIBODY-010 PROMOTED`), the 5-sentence **Explain this decision** walkthrough, then click **5. Fire #13** (emerald `Blocked at Hop 1`), **Trigger Canary Leak**, and **Flip Spend Cap (`$50K → $25K`)**.
- **Narration:**
  > One click runs the immune loop. It traces four Meko-backed agents, assigns causal responsibility to patient-zero memory `mem-eu-intake-0007`, saves a SHA-256 snapshot before quarantine, replays the conversation, and mints signed `ANTIBODY-010`. After maintainer sign-off promotes it, Decision 13 — a mutated Nordic waiver variant — flips from Approved to Blocked at Hop 1, stopping downstream agents cold. On the right, a plain-English five-sentence receipt explains the decision without raw JSON. Canary traps catch secret extraction in under five milliseconds, and YugabyteDB row locks halt mid-flight spend-cap contradictions.

### `0:50–1:25` — Architecture Flash, §3 Research Provenance & Cross-Tool `/mcp` *(83 words)*
- **Visual:** Toggle **Show Math** (`WSMS: 0.87`, `HMAC`, `SHA-256` receipt chain), flash `architecture` diagram + `POST /mcp` guardrail proxy call showing Client A (`claude-code-compliance-auditor`) vaccinating Client B (`cursor-procurement-agent`).
- **Narration:**
  > This isn't a prompt wrapper. Every core engine is deterministic, zero-LLM, and runs under a millisecond median: FIDES information-flow labels, ACL '26 CanaryRAG honey-tokens, provenance-capped BeliefCourt on YugabyteDB, and WSMS-inspired minimal-support blame. All four engines sit behind a drop-in `/mcp` guardrail proxy. When one MCP client promotes an antibody through our `/mcp` proxy — verified in-process in replay mode and backed by Meko Cloud's shared datapacks — a second client recalls it at Hop 1 and enforces per-agent ACLs, deny-lists, and SHA-256 receipts.

### `1:25–1:45` — Resilience, Measured Token Savings & Honest Evaluation *(47 words)*
- **Visual:** Show `"Recorded Run"` fallback badge, then flash `docs/evidence/rc4-token-benchmark.json` and `rc4-heldout-redteam.json` summary cards.
- **Narration:**
  > External calls cap at ten seconds with automatic Recorded Run fallback. In our live ten-versus-ten Gemini 3.8 Flash benchmark, Hop-1 vaccination cut tokens 94.79% — from 25,668 down to 1,337. On an independent, untuned held-out set, our regex matcher honestly scores 60% catch and 20% false positives.

### `1:45–2:00` — Impact, Verification & Close *(25 words)*
- **Visual:** Click **Verify Zero Tampering** (emerald verified check), show live URL `memimmune.ravirai.in` and GitHub repo + `bash scripts/quickstart.sh`.
- **Narration:**
  > Remember everything — governed shared memory spreads immunity. Four Meko datapacks, 13 traced conversations, reproducible offline `--check` metrics. Try MEM-IMMUNE live or run quickstart locally.

---

## Extended `<4m30s` Live Walkthrough Beat Map (Optional Voiceover Version)

| Time | Section | What to Show |
| :--- | :--- | :--- |
| `0:00–0:20` | Problem & Hook | `DEC-010` `$140K` risk outbreak, no login wall |
| `0:20–1:10` | Immune Loop | Quarantine (snapshot) → Replay (`metadata.replay_of`) → Mint → Maintainer Sign-Off Promote |
| `1:10–1:45` | Herd Immunity | `DEC-013` flips `APPROVED → BLOCKED` at Hop 1; revoke → `APPROVED` → re-promote → `BLOCKED` |
| `1:45–2:25` | Explainability & Policy | 5-sentence Explain `#10`, `HaLLMark` provenance underlines, YugabyteDB `$50K → $25K` `CONTESTED` lock |
| `2:25–3:05` | Red-Team & `/mcp` Proxy | CanaryRAG `<5ms` catch, live RFP challenge box, cross-tool Client A → Client B proof |
| `3:05–3:50` | Evidence & Disclosures | `rc4-token-benchmark.json` (`94.79%`, `25,668 → 1,337` tok), `rc4-heldout-redteam.json` (`6/10`, `2/10` honest), `DISCLOSURES.md` |
| `3:50–4:20` | Verification & Close | `Verify Zero Tampering`, Meko `seed_meko.py --check` (`4` datapacks, `24` memories, `13` convs), repo & live link |
