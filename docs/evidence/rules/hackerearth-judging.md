# ContextCon: Remember Everything — Verbatim Judging Criteria & Theme 07 Digest

- **Primary URL Captured:** `https://www.hackerearth.com/lp/challenges/contextcon`
- **Community Portal URL Captured (`browser` subagent, `BROWSER_HOST_FACTS` verified):** `https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/`
- **Capture Date:** `2026-12-11` (`last-modified: Thu, 10 Dec 2026 18:32:57 GMT`, HTTP 200)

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

## Community Portal Submission Guide & F.A.Q.s (verbatim from `hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/`, captured 2026-12-11)

- **Judging Criteria (same 5 weights as above, plus top summary line):** `Depth of memory, knowledge, datapacks and the self-learning loop in your build.`
- **Submission Guide (`How to submit your project`):**
  > Click the **Submit Now** button on the HackerEarth hackathon page and select the theme under which you are making your submission.
  > 1. **Video URL – Recorded Demo:** Add the URL of your project demo video. The video should be under 5 minutes and provide a walkthrough of your project.
  > 2. **Presentation:** Upload your project presentation explaining your solution, approach, and implementation.
  > 3. **Demo Link:** Add a link to your working prototype or live demo.
  > 4. **Repository URL – Source Code:** Provide the URL of your GitHub repository containing the source code. The repository should be public or open-source and include clear instructions on how to set up and run your project.
  > 5. **Documentation (Optional):** Include details about your architecture, how you use Meko, and any token or relevance metrics you measured.
  > 6. **Publish Your Submission:** Once you have filled in all the required fields, click **Publish Now** to publish and submit your project.
- **Dates, Eligibility & Submission Checklist (F.A.Q.s & Discussion):**
  - `Hackathon · Nov 7, 2026 – Jan 17, 2027 · 7:00 PM – 11:00 PM Asia/Kolkata` · `Online · Team size: 1 - 4`
  - `Every project uses Meko as its context layer.` / `Yes. Your project should use Meko as its context layer. You can pair it with your preferred AI models and development tools.`
  - `There is no restrictions on programming language` (Discussion admin `anushree.hn`)
  - Submission checklist (F.A.Q. 11): recorded demo video (<5m), project presentation, working demo link, repository URL, setup/run instructions, optional architecture/Meko/metrics docs.
