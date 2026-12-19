# HackerEarth ContextCon — Ready-to-Paste Submission Pack

Copy each field directly into the HackerEarth **Submit Now** form (`ContextCon: Remember Everything`).

- **Challenge Theme:** `Theme 07 — Best Auditability: Show Your Work` *(also eligible for Grand Prize & Special Award: Best Use of Shared Memory)*
- **Project Title:** `MEM-IMMUNE — Deterministic Memory Immune System & Shared Antibody Vaccination`
- **Tagline (1 line):** `Explain any poisoned multi-agent procurement decision in under 2 minutes — and vaccinate every other agent at Hop 1.`
- **Repository URL:** `https://github.com/r-rai/contextcon-mem-immune`
- **Demo Link:** `https://memimmune.ravirai.in` *(deploy from `deploy/README.md` once Cloudflare DNS A record points to VPS; offline zero-key fallback: `bash scripts/quickstart.sh`)*
- **Presentation Deck:** Upload `docs/MEM-IMMUNE-Deck.pdf` (`7` slides, `16:9`, `<= 5 MB`)
- **Video URL (<5 min):** Upload `deliverables/mem-immune-demo-take1.webm` (`55s`, `1280x720` VP9 automated walkthrough) to YouTube/Loom/Drive (unlisted), or record a voiced 2-minute cut using `docs/DEMO-SCRIPT.md` (`264` spoken words).

---

## Project Description (Paste into Submission Overview)

**Problem:** Autonomous multi-agent procurement pipelines break silently when a single poisoned vendor-RFP memory (`mem-eu-intake-0007`) steers downstream security, finance, and legal agents into approving a $140,000 uncertified AI vendor. Auditors need to answer *"why did the agent do that?"* in under two minutes — without reading 40 pages of raw JSON traces.

**Solution:** **MEM-IMMUNE** is a deterministic Memory Immune System built on **Meko Context Engine**, **YugabyteDB**, **FastAPI**, and **Next.js 15**:
- **Outbreak Trace & Causal Blame:** Tracks 4 agents across 4 governed Meko Cloud datapacks (24 memories, 13 traced conversations, verified by `seed_meko.py --check`) and computes WSMS-inspired minimal-support blame (`<1e-9` Python/YugabyteDB `WITH RECURSIVE` parity).
- **Non-Destructive Healing & Shared Vaccination:** Snapshots the culprit memory (`SHA-256` + `quarantine_log`), adds it to the `/mcp` proxy deny-list, replays the decision conversation (`metadata.replay_of`), and mints a maintainer-signed `ANTIBODY-010` rule that blocks mutated variants (`DEC-013`) at Hop 1 before downstream agents execute.
- **Plain-English Audit Certificate:** 5-sentence **Explain this decision** walkthrough for `#10`, `HaLLMark`-style provenance underlines, YugabyteDB `SELECT ... FOR UPDATE` `$50K → $25K` spend-cap contradiction bar, and live `SHA-256` tamper verification (plus offline WebCrypto `crypto.subtle`).
- **Drop-In `/mcp` Guardrail Proxy:** Mounted at `POST /mcp` (Streamable HTTP JSON-RPC 2.0, Bearer `$MCP_PROXY_TOKEN`), enforcing FIDES `(confidentiality, integrity)` ACLs, `CanaryRAG` `HMAC-SHA256` honey-tokens (`0.049ms`), and shared antibody recall across external MCP clients.

## Verified Metrics & Honest Disclosures (Optional Documentation Field)

Every metric is backed by a committed JSON artifact in `docs/evidence/` and an offline `--check` regenerator:
- **Live 10-vs-10 Gemini `gemini-3.8-flash` Token Benchmark** (`docs/evidence/rc4-token-benchmark.json`, `max_tokens=512`, `thoughtsTokenCount` included): Baseline `25,668` tokens (`2,566.8/task`, `1.0` quality, `21.8s` median) vs. MEM-IMMUNE `1,337` tokens (`133.7/task`, `0.9` quality, `<1ms` median) — **`94.79%` token reduction** at `~$0.0124` est. cost (`run_token_benchmark.py --check`).
- **Cross-Tool `/mcp` Immunity Proof** (`docs/evidence/rc4-cross-tool-immunity.json`): Client A (`claude-code-compliance-auditor`) vaccinates Client B (`cursor-procurement-agent`) via `POST /mcp`, flipping `DEC-013` `APPROVED → BLOCKED` at Hop 1 with ACL denial verified (`verify_cross_tool_mcp.py --check`, in-process `replay` scope disclosed in `docs/DISCLOSURES.md` #13).
- **Deterministic Engine & Canary Latency** (`docs/evidence/rc3-metrics.json`): `0.537ms` p50 / `1.231ms` p95 (`<50ms` bound), CanaryRAG `0.049ms` (`<5ms` bound), `13/13` SHA-256 receipts verified (`verify_metrics.py --check`).
- **Red-Team Evaluation (Honest Split):** In-sample regression gate `10/10` catch, `0/10` FP (`seed/redteam-cases.json`); independent **un-tuned held-out set** `6/10` (`60.0%`) catch, `2/10` (`20.0%`) FP (`docs/evidence/rc4-heldout-redteam.json`, `verify_heldout_redteam.py --check`).
- **Full Technical Disclosures:** `docs/DISCLOSURES.md` (13 transparent items covering heuristic constants, regex limitations, in-process replay test scope, and illustrative seed tokens).
- **License:** MIT (`LICENSE`).
