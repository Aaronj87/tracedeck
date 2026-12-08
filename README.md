# TraceDeck

**A flight recorder for AI agents.**

When an AI agent finishes a task, fails, burns a budget, or quietly loops
for twenty minutes, TraceDeck lets you open the black box and see exactly
what happened: every observable step, tool call, input, output, error,
token, and second, in order, with the evidence to explain why.

> **A note on the name.** This project was renamed to **TraceDeck** on
> 2026-12-08. Its original working name, "AgentLens," was rated AVOID in
> a pre-publication name check: multiple live projects already use it in
> this niche, including one with the same "flight recorder for AI agents"
> framing. TraceDeck was the fully clear top pick from that screen.

![Architecture](docs/architecture.svg)

## What you see when it runs

Open http://127.0.0.1:5757 after starting the app and you get the mission
control UI, preloaded with the simulated demo sessions described below:

- A sessions dashboard with a KPI strip and searchable, filterable session
  list.
- A session detail view with the workflow graph, execution timeline,
  expandable per-event inspection, and the Black Box Investigator findings.
- The Execution Time Machine, for scrubbing through a recorded session
  step by step with running totals.
- A failure heatmap showing which tools and agents fail most across all
  stored sessions.

## Why not just use Langfuse or LangSmith?

Those are production telemetry platforms: hosted or heavy to self-host,
built to stream millions of spans. TraceDeck is the opposite trade: a
single local process and a single SQLite file, built for the developer
debugging one agent on one machine, with the investigation done for you.
Full comparison notes are in RESEARCH.md.

## Features

- **Event ingestion** over a documented HTTP API, a dependency-free Python
  SDK, or JSON/JSONL trace import.
- **SQLite storage.** One file. Sessions and events, nothing else to run.
- **Mission control UI:** session search and filters, an interactive
  execution timeline, a workflow graph, and expandable per-event inspection
  (inputs, outputs, duration, tokens, estimated cost).
- **Black Box Investigator.** Deterministic, rule-based analysis of every
  session. Every finding is labeled **VERIFIED** (directly evidenced by
  events), **SUSPECTED** (pattern inference, evidence shown), or
  **RECOMMENDATION**. No LLM required.
- **Loop detector.** Identical repeated tool calls, near-identical calls,
  recurring error cycles, and no-progress stretches, each with the event
  numbers as evidence.
- **Execution Time Machine.** Scrub forward and backward through a recorded
  session with running totals at each step. Strictly read-only: playback
  never re-executes a tool call or any external action.
- **Efficiency Score.** A transparent 0 to 100 score with the formula
  published below and in the UI. It measures execution efficiency (waste,
  errors, stalls, burn). **It is not a measure of task success** and never
  claims to be.
- **Session comparison.** Two sessions side by side: status, duration,
  steps, errors, loops, tokens, cost, efficiency, with deltas.
- **Failure heatmap.** Which tools and which agents fail most, across all
  stored sessions.
- **Incident reports.** Per-session diagnostic reports as printable HTML or
  Markdown, plus JSON and JSONL trace export.
- **Live feed.** Events appear in near real time (SSE) as agents record
  them.
- **Redaction before storage.** API keys, tokens, passwords, and other
  credentials are scrubbed at ingestion. They never reach the database in
  raw form.
- **Cost estimates.** Per-event and per-session estimated API cost from a
  configurable pricing table (`pricing.json`), always labeled an estimate.

## Demonstration mode

No API keys, no setup. The demo dataset is seeded automatically on first
run (set `TRACEDECK_SEED_DEMO=0` to start empty), or load it any time with
the **Load demo data** button. It contains nine **SIMULATED** sessions,
labeled SIMULATED everywhere they appear:

1. A clean, successful research task.
2. A support agent defeated by a failing CRM API (HTTP 503, three times).
3. A data agent that runs the same query four times.
4. An agent stuck in an infinite loop (the same search 12 times), stopped
   by a watchdog.
5. A writer agent that burns 220k tokens by resending everything.
6. An ETL job killed by a 120-second tool timeout.
7. A four-agent coordinated brief (planner, researcher, writer, reviewer).
8. A destructive delete gated by a human approval checkpoint.
9. An agent that errors, diagnoses itself, and recovers.

Every demo session exercises the Investigator, the loop detector, the
Efficiency Score, the heatmap, and the Time Machine. The Live Feed view can
also stream a short simulated session in real time.

## Quickstart

```bash
bash run.sh
# TraceDeck flight recorder on http://127.0.0.1:5757
```

On Windows, use the PowerShell equivalent instead:

```powershell
.\run.ps1
```

Both scripts create a `.venv` on first run, install the requirements, and
start the app. On Windows you can also run TraceDeck inside WSL and use
`bash run.sh` there exactly as on Linux or macOS.

Or manually:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

That is the whole install. One dependency (Flask), one process, one SQLite
file (`tracedeck.db`, override with `TRACEDECK_DB`).

## Recording your own agent

### Python SDK

```python
from tracedeck.sdk import Recorder, timed_tool

rec = Recorder("http://127.0.0.1:5757")
session = rec.start_session(agent="my-agent", task="Answer the ticket")
rec.step(session, "plan", output={"plan": ["search", "answer"]},
         tokens_in=210, tokens_out=60, model="gpt-4o-mini")
with timed_tool(rec, session, "web_search", input={"query": "..."}) as call:
    call.output = my_search("...")
rec.end_session(session, status="completed")
```

See `examples/sdk_example.py` for a runnable version.

### HTTP API

| Endpoint | Description |
|---|---|
| `POST /api/sessions` | Create a session `{agent, task, simulated?, metadata?}` |
| `POST /api/sessions/<id>/events` | Append one event (redacted, costed, stored) |
| `POST /api/sessions/<id>/end` | End a session `{status}` |
| `GET /api/sessions?q=&status=&agent=&sort=` | List sessions with metrics and scores |
| `GET /api/sessions/<id>` | Session detail: events, metrics, loops, findings, score |
| `GET /api/sessions/<id>/playback?step=N` | Read-only state after N events |
| `GET /api/compare?a=<id>&b=<id>` | Side-by-side comparison with deltas |
| `GET /api/heatmap` | Failure counts per tool and per agent |
| `GET /api/stats` | Totals for the dashboard |
| `GET /api/pricing` / `POST /api/pricing` | Read or replace the pricing table |
| `POST /api/import` | Import `{session, events}` or `{sessions: [...]}` JSON |
| `POST /api/import/text?format=jsonl` | Import a raw JSONL (or `format=json`) document |
| `GET /api/sessions/<id>/export.json` | Full session payload as JSON |
| `GET /api/sessions/<id>/export.jsonl` | Session + events as JSONL |
| `GET /api/sessions/<id>/report` | Printable HTML incident report |
| `GET /api/sessions/<id>/report.md` | Markdown incident report |
| `GET /api/sessions/<id>/narrative` | Optional LLM narrative (only if configured) |
| `POST /api/demo/seed` | Seed the simulated demo dataset |
| `POST /api/demo/stream` | Stream a short simulated session into the live feed |
| `GET /api/stream` | SSE stream of new sessions and events |

### Event schema

```json
{
  "type": "tool_call",
  "name": "web_search",
  "agent": "researcher",
  "status": "ok",
  "duration_ms": 820,
  "input": {"query": "vector databases"},
  "output": {"results": 8},
  "error": "",
  "model": "gpt-4o",
  "tokens_in": 0,
  "tokens_out": 0,
  "ts": 1765000100.0
}
```

Event types: `session_start`, `session_end`, `step`, `tool_call`, `error`,
`token_usage`, `human_approval`, `note`. Unknown types are stored as
`note`. Only `type` is required; everything else defaults sensibly. `ts` is
optional (server time is used). Costs are computed at ingestion from
`tokens_in`, `tokens_out`, and `model`.

### Importing traces

Import a JSON document shaped like `{ "session": {...}, "events": [...] }`
via `POST /api/import` or the **Import trace** button, or a JSONL file with
one event per line (see `examples/sample_trace.jsonl`). Imported events go
through the same redaction and costing as live events.

## The Efficiency Score formula

Start at 100, then deduct:

| Condition | Points |
|---|---|
| Session failed | −25 |
| Session stalled | −20 |
| Session unfinished or unknown outcome | −10 |
| Error rate | −30 × (error events / total events) |
| Repeated actions beyond the first occurrence | −5 each, cap −25 |
| No-progress stretches | −5 each, cap −10 |
| Average tokens per event over 1,500 / over 3,000 | −5 / −10 |
| Average event duration over 8s / over 20s | −5 / −10 |

The score is clamped to 0–100 and shown with its full breakdown. It scores
how the run executed, never whether the answer was right.

## Optional AI narrative

Set `TRACEDECK_AI_BASE_URL`, `TRACEDECK_AI_API_KEY`, and
`TRACEDECK_AI_MODEL` to any OpenAI-compatible endpoint and the session view
can add a short narrative summary of the Investigator's findings. The
narrative is presentation only: it cannot create, remove, or relabel a
finding. TraceDeck is fully functional without it, and no test or demo
path ever calls it.

## Architecture

```
Your agent ──SDK / HTTP / import──▶ Ingestion (redact → cost → store)
                                        │
                                     SQLite (sessions, events)
                                        │
                        Analysis (loops · investigator · score)
                                        │
              Mission control UI (timeline · graph · time machine ·
              heatmap · compare · live feed · reports)
```

Single Flask process, server-sent events for the live feed, vanilla
HTML/CSS/JS frontend with no build step. See `docs/architecture.svg`.

## Integrations: what exists and what does not

**Implemented:** the Python SDK, the HTTP ingestion API, and JSON/JSONL
import/export. Any framework that can make an HTTP call or write a JSONL
file can record to TraceDeck today.

**Roadmap, not implemented:** MCP-based ingestion, OpenTelemetry (OTLP)
span ingestion, and framework auto-instrumentation (LangChain, CrewAI,
AutoGen). These are designed-for extension points, not features. Nothing
in this README claims otherwise.

## Privacy and safety

- TraceDeck records **observable events only**. It never attempts to
  access hidden model reasoning or private chain-of-thought.
- Recorded content is treated as **untrusted data** and is escaped in the
  UI.
- Credentials are **redacted before storage** (see SECURITY.md).
- Playback is **read-only**. Nothing is ever re-executed.
- The server binds to 127.0.0.1 and has no authentication. It is a local
  developer tool; do not expose it to an untrusted network as-is.

## Limitations

- Single-user, single-process, local-first by design. Not a production
  telemetry platform and not a Langfuse replacement at scale.
- Cost figures are estimates from the configured pricing table, never
  bills. Unknown models are costed at $0.
- The Investigator is deterministic rules over recorded events. SUSPECTED
  findings are inferences and can be wrong; the evidence is always shown.
- Redaction is pattern-based and best-effort. Review traces before
  sharing them.

## Tests

```bash
.venv/bin/pip install pytest
.venv/bin/python -m pytest tests/ -q
```

The suite covers ingestion and storage, redaction (a fake key must never
reach the database), hand-checked cost math, loop detection, the
Efficiency Score on known inputs, Investigator labels, JSON and JSONL
import, export, playback state reconstruction, demo data coverage and
labeling, report generation, the SDK, and UI escaping of untrusted
content.

## License

MIT. See LICENSE.
