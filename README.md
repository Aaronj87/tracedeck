# TraceDeck

A flight recorder for AI agents: it records every step an agent takes, then replays the run and shows you where it looped, failed, or burned its budget.

![Python](https://img.shields.io/badge/python-3.12-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Language](https://img.shields.io/badge/language-Python-yellow)
[![CI](https://github.com/Aaronj87/tracedeck/actions/workflows/ci.yml/badge.svg)](https://github.com/Aaronj87/tracedeck/actions/workflows/ci.yml)

![TraceDeck session list with recorded agent runs](docs/screenshots/01-sessions.png)

## Overview

When an AI agent fails in production, the usual evidence is a final error message and a pile of logs. TraceDeck records the run itself: every plan step, tool call, token count, error, and human approval, stored as an ordered event stream. After the fact you can replay the session step by step, read a deterministic incident analysis that cites the exact events behind each finding, compare two runs side by side, and see failure patterns across all of your agents.

The analysis is deterministic. Loop detection, efficiency scoring, and the investigator findings are computed from the recorded events by plain code, so a finding labeled VERIFIED is backed by event numbers you can check yourself. An optional LLM narrative can reword the findings in plain language, but it can never create or change a finding.

## Key features

- **Session recording API and Python SDK** for capturing agent runs as structured events (steps, tool calls, errors, token usage, human approvals).
- **Execution Time Machine**: step through a recorded run event by event and watch totals accumulate, without re-executing anything.
- **Black Box Investigator**: deterministic findings for failure points, error clusters, loops, repeated actions, no-progress stretches, and slow steps, each with event-level evidence.
- **Efficiency score** with a published formula, so the number can be audited. It scores execution efficiency, not task success, and says so in the UI.
- **Failure heatmap** across agents and tools, plus a session comparison view.
- **Live feed**: watch sessions stream in over server-sent events, including a built-in simulated live run.
- **Import and export**: bring in traces as JSON or JSONL, export sessions and Markdown or HTML incident reports.
- **Redaction before storage**: credentials in recorded payloads are scrubbed before anything reaches the database (see Security).
- **Demo data built in**: nine simulated sessions covering success, failure, loops, stalls, timeouts, multi-agent coordination, human approval, and error recovery. Simulated data is always labeled SIMULATED.

## Installation and Quick Start

Requirements: Python 3.12 (CI uses 3.12) and Git. The only runtime dependency is Flask. No API key, account, or model download is required.

### Linux and macOS

```bash
git clone https://github.com/Aaronj87/tracedeck.git
cd tracedeck
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Or use the launcher, which creates the virtualenv on first run:

```bash
bash run.sh
```

### Windows PowerShell

```powershell
git clone https://github.com/Aaronj87/tracedeck.git
cd tracedeck
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Or simply:

```powershell
.\run.ps1
```

Then open **http://127.0.0.1:5757** in your browser. The demo sessions load automatically on first start.

### Environment variables

| Variable | Required | Purpose |
| --- | --- | --- |
| `TRACEDECK_PORT` | No | Port to bind (default 5757). |
| `TRACEDECK_DB` | No | Path to the SQLite database file. |
| `TRACEDECK_SEED_DEMO` | No | Set to `0` to start with an empty database instead of the demo sessions. |
| `TRACEDECK_AI_BASE_URL`, `TRACEDECK_AI_MODEL`, `TRACEDECK_AI_API_KEY` | No | Optional OpenAI-compatible endpoint for the plain-language narrative of findings. TraceDeck is fully functional without these. |

## Using TraceDeck

**Explore the demo.** The session list shows nine simulated runs. Open the loop-bot session ("Find the cheapest flight to Denver next Friday") to see loop detection, or the fixer-agent session to see error recovery. Use the Failure Heatmap tab to see error rates per agent and tool, Compare to diff two sessions, and Live Feed to watch a simulated session stream in.

**Record your own agent.** Post events to the API, or use the SDK in `tracedeck/sdk.py`:

```python
from tracedeck.sdk import Recorder

rec = Recorder()  # http://localhost:5757
session = rec.start_session("my-agent", task="Answer the support queue")
rec.tool_call(session, "search_tickets", input={"queue": "billing"})
rec.end_session(session, status="completed")
```

See `examples/sdk_example.py` for a fuller example and `examples/sample_trace.jsonl` for the import format.

**Load or reset demo data.** Click "Load demo data" in the header, or `POST /api/demo/seed`. To start over, stop the app and delete `tracedeck.db`.

## Screenshots

Session detail for the looping agent, with the workflow graph and investigator findings:

![Session detail showing loop detection findings](docs/screenshots/02-session-detail.png)

Failure heatmap across agents and tools:

![Failure heatmap](docs/screenshots/03-failure-heatmap.png)

Live feed streaming a simulated session:

![Live feed](docs/screenshots/04-live-feed.png)

## Technology stack

- Python 3.12, Flask 3 (only runtime dependency)
- SQLite for event storage (standard library)
- Vanilla HTML, CSS, and JavaScript frontend, server-sent events for the live feed
- pytest for tests, GitHub Actions for CI

## Architecture

- `app.py` is the Flask application: REST API, server-rendered incident reports, and the SSE stream.
- `tracedeck/store.py` owns SQLite persistence. Every event passes through redaction inside `add_event()` before it is written.
- `tracedeck/analysis.py` holds the deterministic analysis: metrics, loop detection, efficiency scoring, investigator findings, playback state, comparison, and the heatmap.
- `tracedeck/redact.py` is the two-layer credential redactor (key-name based and pattern based).
- `tracedeck/demo.py` generates the simulated demo sessions. They are stored with `simulated=1` and labeled everywhere.
- `tracedeck/ai_provider.py` is the optional LLM narrative client (OpenAI-compatible chat completions).
- `tracedeck/sdk.py` is the client SDK for recording runs from your own agent code.

## API summary

| Endpoint | Purpose |
| --- | --- |
| `POST /api/sessions` | Create a session |
| `POST /api/sessions/<id>/events` | Append an event |
| `POST /api/sessions/<id>/end` | End a session |
| `GET /api/sessions` | List sessions |
| `GET /api/sessions/<id>` | Session detail with analysis |
| `GET /api/sessions/<id>/playback` | Playback state |
| `GET /api/sessions/<id>/narrative` | Optional LLM narrative (requires the AI variables above) |
| `GET /api/compare?a=<id>&b=<id>` | Compare two sessions |
| `GET /api/heatmap` | Failure heatmap data |
| `GET /api/stats` | Totals across all sessions |
| `POST /api/import`, `POST /api/import/text` | Import JSON or JSONL traces |
| `GET /api/sessions/<id>/export.json` / `.jsonl` | Export a session |
| `GET /api/sessions/<id>/report.md` / `/report` | Incident report (Markdown or HTML) |
| `POST /api/demo/seed`, `POST /api/demo/stream` | Load demo data / start a simulated live run |
| `GET /api/stream` | Server-sent events for the live feed |

## Running the tests

```bash
pip install pytest
python -m pytest -q
```

The suite (23 tests) covers the store, redaction, analysis, and the HTTP API.

## Security and privacy

TraceDeck records what agents did, and those records can contain sensitive material. The design treats every recorded payload as untrusted:

- **Redaction before storage.** Key-name based and pattern based scrubbing (provider API keys, bearer tokens, JWTs, private key blocks, credentials in URLs) runs on every event before it is written. Redaction is best-effort, not a proof; review traces before sharing them. See [SECURITY.md](SECURITY.md) for the full policy.
- **Untrusted content stays data.** The UI escapes stored values before rendering, and the server-rendered report uses `html.escape`.
- **Local only by default.** The app binds to 127.0.0.1 and has no authentication. Do not expose it to a network without putting your own access control in front of it.
- **No hidden reasoning is recorded.** TraceDeck stores observable events only.

## Current limitations

- Single-user, local-first tool. No accounts, roles, or multi-tenant isolation.
- SQLite storage suits local and small-team use; it is not built for high-volume concurrent writers.
- Cost figures are estimates from the editable pricing table in `pricing.json`, not billing data.
- The efficiency score measures execution mechanics (errors, loops, token use, speed), not whether the agent's answer was good.
- The LLM narrative is optional and cosmetic; without it, findings are presented in the built-in deterministic format.

## License

MIT. See [LICENSE](LICENSE).
