"""Simulated demonstration data.

Every session built here is SIMULATED. It is generated locally by this
module, stored with simulated=1, and labeled "SIMULATED" everywhere the UI
shows it. It is never real execution evidence.

The nine sessions cover: successful completion, a failed API request,
repeated tool calls, an infinite loop, excessive token consumption, a slow
tool call that times out, multi-agent coordination, a human approval
checkpoint, and error recovery.
"""

import time

from . import store

MODEL = "simulated-model"
BASE = 1765000000.0  # fixed base so demo timelines are stable


def _e(type_, name="", status="ok", duration_ms=0, input=None, output=None,
       error="", tokens_in=0, tokens_out=0, model="", agent="", gap=2.0):
    return {
        "type": type_, "name": name, "status": status, "duration_ms": duration_ms,
        "input": input, "output": output, "error": error,
        "tokens_in": tokens_in, "tokens_out": tokens_out, "model": model,
        "agent": agent, "_gap": gap,
    }


def _sessions():
    return [
        {
            "agent": "research-agent", "task": "Compare the top 3 vector databases for a RAG project",
            "status": "completed",
            "events": [
                _e("session_start", "session_start", input={"task": "Compare the top 3 vector databases"}),
                _e("step", "plan", output={"plan": ["search", "fetch docs", "compare", "summarize"]},
                   tokens_in=420, tokens_out=180, model=MODEL, duration_ms=900),
                _e("tool_call", "web_search", input={"query": "best vector databases 2026 comparison"},
                   output={"results": 8}, duration_ms=1200),
                _e("tool_call", "fetch_page", input={"url": "https://example.dev/pgvector"},
                   output={"chars": 8200}, duration_ms=2100),
                _e("tool_call", "fetch_page", input={"url": "https://example.dev/qdrant"},
                   output={"chars": 7600}, duration_ms=1900),
                _e("tool_call", "fetch_page", input={"url": "https://example.dev/weaviate"},
                   output={"chars": 9100}, duration_ms=2300),
                _e("step", "compare", output={"compared": ["pgvector", "qdrant", "weaviate"]},
                   tokens_in=3900, tokens_out=850, model=MODEL, duration_ms=1600),
                _e("step", "summarize", output={"recommendation": "pgvector for this stack"},
                   tokens_in=2100, tokens_out=640, model=MODEL, duration_ms=1400),
                _e("session_end", "session_end", output={"outcome": "report delivered"}),
            ],
        },
        {
            "agent": "support-agent", "task": "Fetch order status for customer ticket 4815 from the CRM API",
            "status": "failed",
            "events": [
                _e("session_start", "session_start", input={"task": "Fetch order status, ticket 4815"}),
                _e("step", "plan", output={"plan": ["authenticate", "query CRM", "reply"]},
                   tokens_in=300, tokens_out=120, model=MODEL, duration_ms=700),
                _e("tool_call", "http_request",
                   input={"method": "GET", "url": "https://crm.example.internal/orders/4815",
                          "api_key": "sk-DEMO-FAKE-KEY-0000000000"},
                   status="error", error="HTTP 503 Service Unavailable", duration_ms=4200),
                _e("error", "http_request", status="error", error="HTTP 503 Service Unavailable"),
                _e("tool_call", "http_request",
                   input={"method": "GET", "url": "https://crm.example.internal/orders/4815"},
                   status="error", error="HTTP 503 Service Unavailable", duration_ms=4300),
                _e("error", "http_request", status="error", error="HTTP 503 Service Unavailable"),
                _e("tool_call", "http_request",
                   input={"method": "GET", "url": "https://crm.example.internal/orders/4815"},
                   status="error", error="HTTP 503 Service Unavailable", duration_ms=4100),
                _e("error", "http_request", status="error", error="HTTP 503 Service Unavailable"),
                _e("session_end", "session_end", status="error",
                   output={"outcome": "gave up after 3 attempts"}),
            ],
        },
        {
            "agent": "data-agent", "task": "Clean the supplier spreadsheet and count active suppliers",
            "status": "completed",
            "events": [
                _e("session_start", "session_start", input={"task": "Count active suppliers"}),
                _e("tool_call", "read_csv", input={"path": "suppliers.csv"},
                   output={"rows": 412}, duration_ms=300),
                _e("tool_call", "sql_query", input={"query": "SELECT COUNT(*) FROM suppliers WHERE active = 1"},
                   output={"count": 187}, duration_ms=450),
                _e("tool_call", "sql_query", input={"query": "SELECT COUNT(*) FROM suppliers WHERE active = 1"},
                   output={"count": 187}, duration_ms=430),
                _e("tool_call", "sql_query", input={"query": "SELECT COUNT(*) FROM suppliers WHERE active = 1"},
                   output={"count": 187}, duration_ms=460),
                _e("tool_call", "sql_query", input={"query": "SELECT COUNT(*) FROM suppliers WHERE active = 1"},
                   output={"count": 187}, duration_ms=440),
                _e("step", "summarize", output={"active_suppliers": 187},
                   tokens_in=900, tokens_out=150, model=MODEL, duration_ms=800),
                _e("session_end", "session_end", output={"outcome": "count reported four times, once was enough"}),
            ],
        },
        {
            "agent": "loop-bot", "task": "Find the cheapest flight to Denver next Friday",
            "status": "stalled",
            "events": [
                _e("session_start", "session_start", input={"task": "Find cheapest flight to Denver"}),
                _e("step", "plan", output={"plan": ["search flights", "compare", "book"]},
                   tokens_in=350, tokens_out=140, model=MODEL, duration_ms=800),
            ] + [
                _e("tool_call", "flight_search",
                   input={"from": "CLE", "to": "DEN", "date": "next Friday"},
                   output={"results": 0, "note": "date not understood, no results"},
                   duration_ms=1100, gap=1.5)
                for _ in range(12)
            ] + [
                _e("note", "watchdog", status="error",
                   error="No progress detected: identical search repeated 12 times"),
                _e("session_end", "session_end", status="error",
                   output={"outcome": "stopped by watchdog, no flight found"}),
            ],
        },
        {
            "agent": "writer-agent", "task": "Draft a market summary from 40 source documents",
            "status": "completed",
            "events": [
                _e("session_start", "session_start", input={"task": "Draft market summary"}),
                _e("tool_call", "load_documents", input={"folder": "sources/"},
                   output={"documents": 40}, duration_ms=900),
                _e("token_usage", "llm_call", input={"step": "read all sources at once"},
                   tokens_in=68500, tokens_out=1200, model=MODEL, duration_ms=15000),
                _e("token_usage", "llm_call", input={"step": "resend everything plus draft"},
                   tokens_in=72400, tokens_out=2600, model=MODEL, duration_ms=17500),
                _e("token_usage", "llm_call", input={"step": "resend everything again for edits"},
                   tokens_in=74900, tokens_out=3100, model=MODEL, duration_ms=18200),
                _e("step", "finalize", output={"words": 1450},
                   tokens_in=1800, tokens_out=1450, model=MODEL, duration_ms=2000),
                _e("session_end", "session_end",
                   output={"outcome": "summary delivered, at a very high token cost"}),
            ],
        },
        {
            "agent": "etl-agent", "task": "Import the nightly inventory file into the warehouse",
            "status": "failed",
            "events": [
                _e("session_start", "session_start", input={"task": "Nightly inventory import"}),
                _e("tool_call", "download_file", input={"file": "inventory-2026-12-07.csv"},
                   output={"mb": 84}, duration_ms=3400),
                _e("tool_call", "db_import", input={"table": "inventory", "rows": 182000},
                   status="timeout", error="Query timed out after 120s", duration_ms=120000),
                _e("error", "db_import", status="error", error="Query timed out after 120s"),
                _e("note", "operator_note", output={"note": "warehouse was locked by a backup job"}),
                _e("session_end", "session_end", status="error",
                   output={"outcome": "import never completed"}),
            ],
        },
        {
            "agent": "orchestrator", "task": "Produce a competitor brief using a planner, researcher, writer, and reviewer",
            "status": "completed",
            "events": [
                _e("session_start", "session_start", agent="planner",
                   input={"task": "Competitor brief"}),
                _e("step", "delegate", agent="planner",
                   output={"assignments": ["researcher: gather pricing", "writer: draft", "reviewer: check"]},
                   tokens_in=500, tokens_out=210, model=MODEL, duration_ms=900),
                _e("tool_call", "web_search", agent="researcher",
                   input={"query": "competitor pricing 2026"}, output={"results": 6}, duration_ms=1300),
                _e("tool_call", "fetch_page", agent="researcher",
                   input={"url": "https://example.dev/competitor-pricing"},
                   output={"chars": 5400}, duration_ms=1700),
                _e("step", "draft", agent="writer", output={"sections": 4},
                   tokens_in=3200, tokens_out=1100, model=MODEL, duration_ms=2100),
                _e("step", "review", agent="reviewer",
                   output={"issues": ["one pricing figure unsourced"]},
                   tokens_in=2600, tokens_out=420, model=MODEL, duration_ms=1500),
                _e("tool_call", "fetch_page", agent="researcher",
                   input={"url": "https://example.dev/competitor-pricing-press"},
                   output={"chars": 2800}, duration_ms=1200),
                _e("step", "revise", agent="writer", output={"sections": 4, "fixed": True},
                   tokens_in=2900, tokens_out=800, model=MODEL, duration_ms=1700),
                _e("session_end", "session_end", agent="planner",
                   output={"outcome": "brief delivered"}),
            ],
        },
        {
            "agent": "ops-agent", "task": "Delete stale records older than 7 years from the CRM",
            "status": "completed",
            "events": [
                _e("session_start", "session_start", input={"task": "Delete stale CRM records"}),
                _e("tool_call", "sql_query", input={"query": "SELECT COUNT(*) FROM crm WHERE updated_at < '2019-01-01'"},
                   output={"count": 2314}, duration_ms=600),
                _e("human_approval", "approval_checkpoint",
                   input={"action": "delete 2314 records", "requested_from": "human operator"},
                   output={"decision": "pending"}, duration_ms=0, gap=30.0),
                _e("human_approval", "approval_granted",
                   output={"decision": "approved", "by": "human operator"}, duration_ms=0),
                _e("tool_call", "delete_records", input={"table": "crm", "count": 2314},
                   output={"deleted": 2314}, duration_ms=2800),
                _e("session_end", "session_end", output={"outcome": "records deleted after approval"}),
            ],
        },
        {
            "agent": "fixer-agent", "task": "Update the delivery address on order 90210",
            "status": "completed",
            "events": [
                _e("session_start", "session_start", input={"task": "Update address on order 90210"}),
                _e("tool_call", "update_order",
                   input={"order": 90210, "address": "12 Main St"},
                   status="error", error="Validation failed: postal code required", duration_ms=500),
                _e("error", "update_order", status="error",
                   error="Validation failed: postal code required"),
                _e("step", "diagnose", output={"fix": "add postal code and retry"},
                   tokens_in=600, tokens_out=160, model=MODEL, duration_ms=900),
                _e("tool_call", "update_order",
                   input={"order": 90210, "address": "12 Main St", "postal_code": "44403"},
                   output={"updated": True}, duration_ms=520),
                _e("session_end", "session_end",
                   output={"outcome": "recovered from the error and completed"}),
            ],
        },
    ]


def seed_demo(db_path=None):
    """Insert the demo sessions if they are not already present.
    Returns the number of sessions inserted."""
    existing = {s["task"] for s in store.list_sessions(db_path=db_path) if s["simulated"]}
    inserted = 0
    for spec in _sessions():
        if spec["task"] in existing:
            continue
        session = store.create_session(
            spec["agent"], task=spec["task"], simulated=True,
            metadata={"source": "tracedeck demo dataset"}, db_path=db_path,
            started_at=BASE + inserted * 3600,
        )
        ts = BASE + inserted * 3600
        for event in spec["events"]:
            ts += event.pop("_gap", 2.0)
            payload = dict(event)
            payload["ts"] = ts
            store.add_event(session["id"], payload, db_path=db_path)
        store.end_session(session["id"], status=spec["status"], db_path=db_path)
        inserted += 1
    return inserted


def live_demo_events():
    """A short scripted session used by the live feed demo stream."""
    return [
        _e("session_start", "session_start", input={"task": "Live simulated check of a supplier invoice"}),
        _e("step", "plan", output={"plan": ["load invoice", "load PO", "compare"]},
           tokens_in=280, tokens_out=110, model=MODEL, duration_ms=600),
        _e("tool_call", "read_invoice", input={"file": "invoice-1042.pdf"},
           output={"lines": 14}, duration_ms=800),
        _e("tool_call", "read_po", input={"file": "po-1042.pdf"},
           output={"lines": 14}, duration_ms=750),
        _e("tool_call", "compare", input={"invoice": 1042, "po": 1042},
           output={"mismatches": 1, "detail": "freight charge not on PO"}, duration_ms=400),
        _e("step", "summarize", output={"result": "1 mismatch found: freight $86.00"},
           tokens_in=700, tokens_out=180, model=MODEL, duration_ms=900),
        _e("session_end", "session_end", output={"outcome": "check complete"}),
    ]
