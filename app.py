"""TraceDeck server.

A flight recorder for AI agents: ingests observable execution events,
stores them in SQLite, and serves the mission-control UI plus a JSON API.

Run:  python app.py            (or ./run.sh)
Env:  TRACEDECK_DB   path to the SQLite file
      TRACEDECK_PORT port (default 5757)
      TRACEDECK_SEED_DEMO=0 to start with an empty database
"""

import html
import io
import json
import os
import queue
import threading
import time

from flask import Flask, Response, jsonify, render_template, request, send_file

from tracedeck import ai_provider, analysis, demo, pricing, store

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"),
            static_folder=os.path.join(BASE_DIR, "static"))

_subscribers = []


def broadcast(message):
    for subscriber in list(_subscribers):
        try:
            subscriber.put_nowait(message)
        except queue.Full:
            pass


def _db():
    return store.default_db_path()


def _session_payload(session):
    events = store.get_events(session["id"], db_path=_db())
    loops = analysis.detect_loops(events)
    return {
        "session": session,
        "events": events,
        "metrics": analysis.session_metrics(session, events),
        "loops": loops,
        "efficiency": analysis.efficiency_score(session, events, loops),
        "findings": analysis.investigate(session, events, loops),
    }


@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------- sessions

@app.post("/api/sessions")
def create_session():
    body = request.get_json(force=True, silent=True) or {}
    if not body.get("agent"):
        return jsonify({"error": "agent is required"}), 400
    session = store.create_session(
        str(body["agent"]), task=str(body.get("task", "")),
        simulated=bool(body.get("simulated", False)),
        metadata=body.get("metadata") or {}, db_path=_db(),
    )
    broadcast({"kind": "session", "session": session})
    return jsonify(session), 201


@app.post("/api/sessions/<session_id>/events")
def add_event(session_id):
    if not store.get_session(session_id, db_path=_db()):
        return jsonify({"error": "session not found"}), 404
    body = request.get_json(force=True, silent=True) or {}
    event = store.add_event(session_id, body, db_path=_db())
    broadcast({"kind": "event", "session_id": session_id, "event": event})
    return jsonify(event), 201


@app.post("/api/sessions/<session_id>/end")
def end_session(session_id):
    if not store.get_session(session_id, db_path=_db()):
        return jsonify({"error": "session not found"}), 404
    body = request.get_json(force=True, silent=True) or {}
    session = store.end_session(session_id, status=str(body.get("status", "completed")),
                                db_path=_db())
    broadcast({"kind": "session", "session": session})
    return jsonify(session)


@app.get("/api/sessions")
def list_sessions():
    sessions = store.list_sessions(
        q=request.args.get("q", ""), status=request.args.get("status", ""),
        agent=request.args.get("agent", ""), sort=request.args.get("sort", "newest"),
        db_path=_db(),
    )
    out = []
    for session in sessions:
        events = store.get_events(session["id"], db_path=_db())
        loops = analysis.detect_loops(events)
        item = dict(session)
        item["metrics"] = analysis.session_metrics(session, events)
        item["efficiency"] = analysis.efficiency_score(session, events, loops)["score"]
        item["loop_findings"] = len(loops)
        out.append(item)
    return jsonify(out)


@app.get("/api/sessions/<session_id>")
def get_session(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    return jsonify(_session_payload(session))


@app.get("/api/sessions/<session_id>/playback")
def playback(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    events = store.get_events(session_id, db_path=_db())
    step = request.args.get("step", len(events))
    try:
        step = int(step)
    except ValueError:
        step = len(events)
    return jsonify(analysis.playback_state(events, step))


@app.get("/api/sessions/<session_id>/narrative")
def narrative(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    payload = _session_payload(session)
    text = ai_provider.narrative(payload["findings"])
    return jsonify({"available": text is not None, "narrative": text})


# ---------------------------------------------------------------- compare

@app.get("/api/compare")
def compare():
    a_id, b_id = request.args.get("a", ""), request.args.get("b", "")
    session_a = store.get_session(a_id, db_path=_db())
    session_b = store.get_session(b_id, db_path=_db())
    if not session_a or not session_b:
        return jsonify({"error": "both sessions must exist"}), 404
    return jsonify(analysis.compare_sessions(
        session_a, store.get_events(a_id, db_path=_db()),
        session_b, store.get_events(b_id, db_path=_db()),
    ))


@app.get("/api/heatmap")
def heatmap():
    pairs = [(s, store.get_events(s["id"], db_path=_db()))
             for s in store.list_sessions(db_path=_db())]
    return jsonify(analysis.failure_heatmap(pairs))


@app.get("/api/stats")
def stats():
    sessions = store.list_sessions(db_path=_db())
    total_events = 0
    total_errors = 0
    total_cost = 0.0
    for session in sessions:
        metrics = analysis.session_metrics(session, store.get_events(session["id"], db_path=_db()))
        total_events += metrics["event_count"]
        total_errors += metrics["errors"]
        total_cost += metrics["cost"]
    return jsonify({
        "sessions": len(sessions),
        "simulated_sessions": sum(1 for s in sessions if s["simulated"]),
        "events": total_events,
        "errors": total_errors,
        "estimated_cost": round(total_cost, 4),
    })


# ---------------------------------------------------------------- pricing

@app.get("/api/pricing")
def get_pricing():
    return jsonify({"rates": pricing.load_rates(),
                    "note": "USD per 1,000,000 tokens. Costs in TraceDeck are estimates."})


@app.post("/api/pricing")
def update_pricing():
    body = request.get_json(force=True, silent=True) or {}
    rates = body.get("rates", body)
    try:
        saved = pricing.save_rates(rates)
    except (ValueError, TypeError, KeyError):
        return jsonify({"error": "rates must map model -> {input, output} numbers"}), 400
    return jsonify({"rates": saved})


# ---------------------------------------------------------------- import/export

def _import_events(session_spec, raw_events, db_path):
    session = store.create_session(
        str(session_spec.get("agent", "imported-agent")),
        task=str(session_spec.get("task", "")),
        simulated=bool(session_spec.get("simulated", False)),
        metadata={"source": "import"}, db_path=db_path,
    )
    for raw in raw_events:
        if isinstance(raw, dict):
            store.add_event(session["id"], raw, db_path=db_path)
    status = str(session_spec.get("status", "completed"))
    if status != "running":
        store.end_session(session["id"], status=status, db_path=db_path)
    return session["id"]


@app.post("/api/import")
def import_trace():
    body = request.get_json(force=True, silent=True)
    if body is None:
        return jsonify({"error": "expected a JSON body"}), 400
    created = []
    if isinstance(body, list):
        created.append(_import_events({}, body, _db()))
    elif isinstance(body, dict) and "events" in body:
        created.append(_import_events(body.get("session", body), body["events"], _db()))
    elif isinstance(body, dict) and "sessions" in body:
        for entry in body["sessions"]:
            created.append(_import_events(entry.get("session", entry),
                                          entry.get("events", []), _db()))
    else:
        return jsonify({"error": "expected {events: [...]} or [{...events}]"}), 400
    return jsonify({"imported_sessions": created}), 201


@app.post("/api/import/text")
def import_text():
    """Import a raw JSON or JSONL document posted as text/plain or a file."""
    raw = request.get_data(as_text=True) or ""
    fmt = request.args.get("format", "jsonl")
    events = []
    try:
        if fmt == "json":
            parsed = json.loads(raw)
            events = parsed.get("events", parsed) if isinstance(parsed, dict) else parsed
            session_spec = parsed.get("session", {}) if isinstance(parsed, dict) else {}
        else:
            session_spec = {}
            for line in raw.splitlines():
                line = line.strip()
                if line:
                    events.append(json.loads(line))
    except ValueError:
        return jsonify({"error": "could not parse the document"}), 400
    if not isinstance(events, list):
        return jsonify({"error": "document does not contain an event list"}), 400
    session_id = _import_events(session_spec, events, _db())
    return jsonify({"imported_sessions": [session_id]}), 201


@app.get("/api/sessions/<session_id>/export.json")
def export_json(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    payload = _session_payload(session)
    return jsonify(payload)


@app.get("/api/sessions/<session_id>/export.jsonl")
def export_jsonl(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    lines = [json.dumps({"session": session})]
    for event in store.get_events(session_id, db_path=_db()):
        lines.append(json.dumps(event))
    return Response("\n".join(lines) + "\n", mimetype="application/x-ndjson",
                    headers={"Content-Disposition": f"attachment; filename=tracedeck-{session_id}.jsonl"})


# ---------------------------------------------------------------- reports

def _report_markdown(session, payload):
    m = payload["metrics"]
    lines = [
        f"# TraceDeck Incident Report: {session['agent']}",
        "",
        f"- Session: `{session['id']}`",
        f"- Task: {session['task']}",
        f"- Status: {session['status']}" + (" (SIMULATED DATA)" if session["simulated"] else ""),
        f"- Events: {m['event_count']} | Tool calls: {m['tool_calls']} | Errors: {m['errors']}",
        f"- Tokens: {m['total_tokens']} | Estimated cost: ${m['cost']:.4f} (estimate)",
        f"- Efficiency score: {payload['efficiency']['score']}/100 "
        "(execution efficiency, not task success)",
        "",
        "## Findings",
        "",
    ]
    for finding in payload["findings"]:
        lines.append(f"### [{finding['level']}] {finding['title']}")
        lines.append(finding["detail"])
        if finding["events"]:
            lines.append(f"Evidence: events {', '.join(map(str, finding['events']))}")
        lines.append("")
    lines += ["## Event log", ""]
    for event in payload["events"]:
        lines.append(
            f"{event['seq']}. [{event['type']}] {event['name']} "
            f"({event['status']}, {event['duration_ms']} ms)"
            + (f" ERROR: {event['error']}" if event["error"] else ""))
    return "\n".join(lines) + "\n"


@app.get("/api/sessions/<session_id>/report.md")
def report_md(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    text = _report_markdown(session, _session_payload(session))
    return send_file(io.BytesIO(text.encode("utf-8")), mimetype="text/markdown",
                     as_attachment=True, download_name=f"tracedeck-report-{session_id}.md")


@app.get("/api/sessions/<session_id>/report")
def report_html(session_id):
    session = store.get_session(session_id, db_path=_db())
    if not session:
        return jsonify({"error": "session not found"}), 404
    payload = _session_payload(session)
    m = payload["metrics"]
    esc = html.escape
    findings_html = "".join(
        f"<div class='finding {f['level'].lower()}'><strong>[{esc(f['level'])}] "
        f"{esc(f['title'])}</strong><p>{esc(f['detail'])}</p>"
        + (f"<p class='ev'>Evidence: events {', '.join(map(str, f['events']))}</p>" if f["events"] else "")
        + "</div>"
        for f in payload["findings"])
    events_html = "".join(
        f"<tr><td>{e['seq']}</td><td>{esc(e['type'])}</td><td>{esc(e['name'])}</td>"
        f"<td>{esc(e['status'])}</td><td>{e['duration_ms']} ms</td>"
        f"<td>{e['tokens_in'] + e['tokens_out']}</td><td>{esc(e['error'])}</td></tr>"
        for e in payload["events"])
    simulated = " <span class='sim'>SIMULATED DATA</span>" if session["simulated"] else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>TraceDeck Incident Report {esc(session_id)}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;color:#16181d}}
.finding{{border:1px solid #ccc;border-left:6px solid #888;padding:.6rem 1rem;margin:.6rem 0}}
.finding.verified{{border-left-color:#1a9e54}}.finding.suspected{{border-left-color:#e8a33d}}
.finding.recommendation{{border-left-color:#3d7de8}}.sim{{background:#e8a33d;color:#16181d;padding:.1rem .5rem;border-radius:4px}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ddd;padding:.3rem .5rem;text-align:left}}
@media print{{button{{display:none}}}}</style></head>
<body>
<button onclick="window.print()">Print</button>
<h1>TraceDeck Incident Report{simulated}</h1>
<p><strong>Agent:</strong> {esc(session['agent'])}<br>
<strong>Task:</strong> {esc(session['task'])}<br>
<strong>Status:</strong> {esc(session['status'])}<br>
<strong>Events:</strong> {m['event_count']} | <strong>Tool calls:</strong> {m['tool_calls']} |
<strong>Errors:</strong> {m['errors']} | <strong>Tokens:</strong> {m['total_tokens']} |
<strong>Estimated cost:</strong> ${m['cost']:.4f} (estimate) |
<strong>Efficiency:</strong> {payload['efficiency']['score']}/100 (execution efficiency, not task success)</p>
<h2>Findings</h2>
{findings_html}
<h2>Event log</h2>
<table><tr><th>#</th><th>Type</th><th>Name</th><th>Status</th><th>Duration</th><th>Tokens</th><th>Error</th></tr>
{events_html}</table>
<p>Generated by TraceDeck. Costs are estimates from the configured pricing table.</p>
</body></html>"""


# ---------------------------------------------------------------- demo + live

@app.post("/api/demo/seed")
def seed_demo():
    inserted = demo.seed_demo(db_path=_db())
    return jsonify({"inserted": inserted})


@app.post("/api/demo/stream")
def stream_demo():
    """Start a scripted SIMULATED session that streams into the live feed."""
    def run():
        session = store.create_session("live-demo-agent",
                                       task="Live simulated invoice check (streamed)",
                                       simulated=True, db_path=_db())
        broadcast({"kind": "session", "session": session})
        for event in demo.live_demo_events():
            payload = dict(event)
            payload.pop("_gap", None)
            stored = store.add_event(session["id"], payload, db_path=_db())
            broadcast({"kind": "event", "session_id": session["id"], "event": stored})
            time.sleep(0.7)
        store.end_session(session["id"], status="completed", db_path=_db())
        broadcast({"kind": "session", "session": store.get_session(session["id"], db_path=_db())})

    threading.Thread(target=run, daemon=True).start()
    return jsonify({"started": True, "simulated": True})


@app.get("/api/stream")
def stream():
    subscriber = queue.Queue(maxsize=200)
    _subscribers.append(subscriber)

    def generate():
        yield "data: {\"kind\": \"connected\"}\n\n"
        try:
            while True:
                try:
                    message = subscriber.get(timeout=20)
                    yield "data: " + json.dumps(message) + "\n\n"
                except queue.Empty:
                    yield ": heartbeat\n\n"
        except GeneratorExit:
            pass
        finally:
            if subscriber in _subscribers:
                _subscribers.remove(subscriber)

    return Response(generate(), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def main():
    store.init_db()
    if os.environ.get("TRACEDECK_SEED_DEMO", "1") != "0":
        demo.seed_demo()
    port = int(os.environ.get("TRACEDECK_PORT", "5757"))
    app.run(host="127.0.0.1", port=port, threaded=True)


if __name__ == "__main__":
    main()
