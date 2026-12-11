# ContextCon: Remember Everything — Verbatim Judging Criteria & Theme 07 Digest

- **Primary URL Captured:** `https://www.hackerearth.com/lp/challenges/contextcon`
- **Capture Date:** `2026-12-11` (`last-modified: Thu, 10 Dec 2026 18:32:57 GMT`, HTTP 200 via `curl`)
- **Note on Community Portal:** `https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/` is a client-side JS React shell (`curl` returns only section headings without body text). In Step 4, run a `browser` check on the logged-in HackerEarth community Judging Criteria / Submission Guide tab to confirm whether any additional text or tie-breaker rules appear there.

## Judging criteria (verbatim from `hackerearth.com/lp/challenges/contextcon`)

> **Judging criteria**
> How projects are scored.
>
> - **Use of Meko — 30%**
>   - Using all parts of the context - conversations, memory, learning, knowledge, artifacts, and decision tracing
>   - Blending the use of data infrastructure, Postgres inside the context
>   - Sharing context and collaboration to improve it
> - **Impact & usefulness — 25%**
>   - A real problem, solved for real users.
> - **Technical execution — 20%**
>   - Working demo, code quality and architecture.
> - **Innovation — 15%**
>   - A fresh take on multi-agent memory and shared context.
> - **Presentation — 10%**
>   - Clear demo video and documentation.

## Challenge 07 — Best auditability: Show Your Work (verbatim from `hackerearth.com/lp/challenges/contextcon`)

> **Anyone should be able to answer "why did the agent do that?" in 2 minutes.**
>
> **Problem context**
> As agents start approving, rejecting, routing and acting on their own, the hardest question becomes why. Logs show what happened but not the reasoning, the context retrieved or the memory that shaped the decision. Regulators, auditors, customers and engineers all need a clear account of each decision. In multi-agent systems, where decisions pass between agents, that account usually breaks down.
>
> **Objectives**
> - **Trace end to end:** Capture every agent turn, retrieval, memory update and tool call.
> - **Make it readable:** A non-engineer can follow a decision from input to outcome.
> - **Span several agents:** Keep the trace intact as work passes between agents.
> - **Replay and resume:** Use traces to debug, replay or resume a workflow.
>
> **Meko at the core**
> - **Decision traces:** Reasoning, data operations, latencies, token costs and tool calls for each turn
> - **Conversations:** The full history of each turn
> - **Memory and knowledge operations:** Every retrieval and memory update, recorded
> - **Trace and resume:** Picking up a workflow from its trace (see Meko's "Trace and resume" example)
> - **Portal trace view:** Visual inspection of decisions
>
> **Expected outcomes**
> - A multi-agent system in any domain that makes real decisions (for example loan pre-screening, content moderation or procurement approval).
> - Traces for 10 or more decisions.
> - An "explain this decision" walkthrough built from traces, for a non-technical reader.
> - An audit report generated from trace data.
> - **Encouraged:** replaying or resuming a failed workflow from its trace.
> - **Judging focus:** can a judge who has never seen the system explain one decision from its trace within 2 minutes?

## What to submit (verbatim from `hackerearth.com/lp/challenges/contextcon`)

> 1. **Recorded demo** — A link to a video walkthrough of your project, under 5 minutes.
> 2. **GitHub repository** — Public or open-source code with setup instructions.
> 3. **Documentation (optional)** — Architecture, how you use Meko, and any token or relevance metrics you measured.
