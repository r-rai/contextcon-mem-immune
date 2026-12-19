<!-- Copied from templates/README-TEMPLATE.md at kickoff. Worker 3 drafts it before judge-auditor; /presentation-producer finalizes it. Replace every [bracket] and delete this comment line so VERIFY_SUBMIT=1 passes. -->
# [Project Name]

[One-sentence elevator pitch: who it helps and the measurable outcome.]

<!-- profile:web-live-url -->
**Live Demo:** [URL] · **One-Click Demo Mode:** on the landing page (no sign-up) · **Demo Video (2 min):** [YouTube URL]
<!-- If login is unavoidable for a sponsor track, place test credentials right here at the top. -->

![Hero screenshot](docs/assets/01-hero.png)
<!-- /profile:web-live-url -->
<!-- profile:deck-video-repo -->
**Pitch Deck:** [Deck PDF path or URL] · **Demo Video (2 min):** [YouTube URL] · **Reproducible Repo:** see Quickstart below
<!-- /profile:deck-video-repo -->
<!-- profile:cli -->
**Quick CLI Demo:** see Run It Locally below · **Demo Video / Walkthrough:** [YouTube URL]
<!-- /profile:cli -->
<!-- profile:notebook -->
**Notebook:** [Notebook path] · **Demo Video / Walkthrough:** [YouTube URL]
<!-- /profile:notebook -->

## The Problem
[1–2 sentences on the pain, the persona, and why existing workflows fail.]

## What It Does
1. **Instant Hook:** [What the judge sees in seconds 0–10]
2. **Core Pipeline:** [Live workflow / engine with verifiable progress]
3. **Verified Outcome:** ["Before vs. After" proof + measurable delta]

## How It Works
```mermaid
flowchart LR
  IN["Input / Demo Mode"] --> CORE["Core Verifier / Engine"]
  CORE --> PROV["External Provider / Tool"]
  CORE --> FB[("Deterministic Fallback")]
```
**Research & anti-wrapper technical depth:** [Research / paper-to-toy principle + Mechanism 1 and Mechanism 2 from `docs/SPEC.md` §3, citing exact file paths.]

## Verified Metrics
| Metric | Value | Artifact Path | Regenerator Command |
| :--- | :--- | :--- | :--- |
| [Primary metric] | [Verified value] | `[path/to/artifact]` | `[command --check]` |

## Run It Locally
```bash
git clone [repo URL] && cd [repo]
cp .env.example .env   # optional: add keys for live calls; runs in seeded fallback mode without them
bash scripts/quickstart.sh   # or [install + run command] (matches CI quickstart job)
```

## Sponsor Technologies & Attributions
| Sponsor / Provider | Capability in Core Flow | Implementation Path |
| :--- | :--- | :--- |
| [Sponsor / Provider] | [How it powers the primary journey] | [`lib/sponsors/...`] |

## AI Tools, Models, Sponsor APIs & Libraries Used
| Name | Category | Role |
| :--- | :--- | :--- |
| [Model used at runtime] | Runtime AI model | [Core inference / verification] |
| Google Antigravity (Gemini) | AI coding agent | Sprint implementation, UI/design, QA, automation |
| Claude Code (Claude Opus & Sonnet) | AI coding agent | Planning (`REQUEST` orders), `architect`, `reviewer`, `judge-auditor` |
| [Framework / library] | Open-source library | [Purpose] |

**Process & Manual Disclosures:** Built from scratch during the hackathon window using a zero-product-code agent harness (`scripts/`, hooks, templates) committed at kickoff. See [`docs/DISCLOSURES.md`](docs/DISCLOSURES.md) and [`docs/MANUAL-FIXES.md`](docs/MANUAL-FIXES.md) if present.

## Team
[Names and roles]

## License
[MIT / Apache-2.0 — include a root `LICENSE` file when open source is required]
