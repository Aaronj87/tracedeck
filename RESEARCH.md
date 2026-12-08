# Research: AI Agent Observability Landscape

Researched 2026-12-08, before building. This file records what the established
tools do and where AgentLens can honestly differentiate. Only differentiation
that the shipped app actually delivers is claimed.

## The established tools

### Langfuse
- Open source (MIT core), framework-neutral LLM tracing, prompt management,
  evaluations, and cost tracking. Self-hostable, but a real deployment means
  Postgres, ClickHouse, Redis, S3, and app servers.
- Acquired by ClickHouse in January 2026. Hosted cloud is the primary product.
- Strength: breadth and adoption. Weakness for a solo developer: heavy
  infrastructure, and the mental model is production telemetry at scale.

### LangSmith (LangChain)
- Proprietary SaaS. Deepest auto-instrumentation for LangChain and LangGraph.
  Self-hosting is gated behind an Enterprise contract.
- Strength: if you live in LangChain, traces appear almost for free.
- Weakness: vendor and framework lock-in, per-seat pricing, your trace data
  lives on someone else's cloud by default.

### Phoenix (Arize)
- Source-available (Elastic License 2.0, not OSI open source). OpenTelemetry /
  OpenInference based tracing and evaluation workbench. Self-hosts with one
  pip install, SQLite by default for development.
- Arize was acquired by Dynatrace in October 2026; the managed product (Arize
  AX) is where online evaluation and alerting live.
- Strength: evaluation depth. Weakness: eval-first framing, and the free tool
  deliberately stops short of production monitoring.

### Others worth knowing
- Opik (Comet, Apache-2.0): tracing plus built-in evaluation metrics.
- Braintrust: experiment and dataset driven releases, SaaS.
- Helicone, Laminar, Lunary: lighter-weight logging and monitoring, mostly
  hosted.
- A crowded tail of small "flight recorder for agents" projects on PyPI and
  GitHub (flightrecorder-ai, ai-flight-recorder, agentblackbox, AgentRewind,
  tapedeck-llm, and several projects literally named AgentLens; see
  NAME-CHECK-2026-12-08.md). Most are recorders or replay tools only: they
  capture a trace but do not investigate it.

## Where AgentLens differentiates (and actually ships it)

1. **Flight recorder framing, investigation first.** The competitors are
   telemetry platforms: they show you the trace and leave the diagnosis to
   you. AgentLens is built around the post-incident question "what happened
   and why," with a deterministic Black Box Investigator that labels every
   finding VERIFIED (directly evidenced), SUSPECTED (pattern inference), or
   RECOMMENDATION. No LLM is required for any of it.
2. **Zero-infrastructure local-first.** One Python process, one SQLite file,
   no Docker, no Postgres, no ClickHouse, no account, no API key. Langfuse
   self-hosting cannot say this; LangSmith cannot say this at all.
3. **Loop and waste detection as a headline feature.** Repeated tool calls,
   recurring error cycles, and no-progress stretches are detected
   deterministically and shown with event-level evidence, not buried in a
   trace tree.
4. **Execution Time Machine.** Step forward and backward through a recorded
   session with running totals at each step. Strictly read-only playback:
   nothing is ever re-executed. Several recorder projects replay by
   re-running the agent; AgentLens never does.
5. **Transparent Efficiency Score.** A 0 to 100 execution efficiency score
   with the exact formula published in the UI and README, and an explicit
   disclaimer that efficiency is not task success. No black-box scoring.
6. **One-click simulated demo.** Nine labeled SIMULATED sessions covering
   success, API failure, loops, token waste, timeouts, multi-agent
   coordination, human approval, and error recovery. A visitor understands
   the product in a minute with no setup. Simulated data is labeled
   everywhere it appears.
7. **Redaction before storage.** Credentials are scrubbed at ingestion time,
   so secrets never reach the database in raw form.

## What AgentLens deliberately does not do
- No evaluations or LLM-as-a-judge scoring (Phoenix, Braintrust, Opik own
  that space; AgentLens scores execution mechanics, not answer quality).
- No prompt management, no gateway, no production alerting.
- No re-execution replay. Playback is inspection only.
- No access to hidden model reasoning. AgentLens records observable events
  only: tool calls, inputs, outputs, errors, tokens, timing, approvals.
