"""TraceDeck test suite. All tests run against a throwaway SQLite file.
No live LLM endpoint is ever called."""

import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracedeck import analysis, demo, pricing, store  # noqa: E402
from tracedeck.redact import redact  # noqa: E402
from tracedeck.sdk import Recorder  # noqa: E402


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "test.db")
    monkeypatch.setenv("TRACEDECK_DB", path)
    store.init_db(path)
    return path


@pytest.fixture()
def client(db):
    import app as app_module
    app_module.app.config["TESTING"] = True
    return app_module.app.test_client()


def make_session(db, status="completed", events=(), agent="test-agent"):
    session = store.create_session(agent, task="test task", db_path=db)
    for event in events:
        store.add_event(session["id"], event, db_path=db)
    if status != "running":
        store.end_session(session["id"], status=status, db_path=db)
    return store.get_session(session["id"], db_path=db)


# ------------------------------------------------------------------ storage

def test_ingestion_storage_round_trip(client):
    created = client.post("/api/sessions", json={"agent": "a1", "task": "do a thing"})
    assert created.status_code == 201
    session_id = created.get_json()["id"]

    posted = client.post(f"/api/sessions/{session_id}/events", json={
        "type": "tool_call", "name": "web_search", "input": {"q": "x"},
        "output": {"hits": 2}, "duration_ms": 120,
    })
    assert posted.status_code == 201

    payload = client.get(f"/api/sessions/{session_id}").get_json()
    assert payload["session"]["agent"] == "a1"
    assert len(payload["events"]) == 1
    assert payload["events"][0]["name"] == "web_search"
    assert payload["events"][0]["input"] == {"q": "x"}
    assert payload["metrics"]["tool_calls"] == 1


def test_unknown_event_type_becomes_note(db):
    session = make_session(db, events=[{"type": "telepathy", "name": "mind_read"}])
    events = store.get_events(session["id"], db_path=db)
    assert events[0]["type"] == "note"


# ------------------------------------------------------------------ redaction

FAKE_KEY = "sk-FAKEKEY1234567890abcdef"


def test_redaction_key_name_and_patterns(db):
    session = make_session(db, events=[{
        "type": "tool_call", "name": "http_request",
        "input": {"api_key": FAKE_KEY, "url": "https://x.example", "nested": {"password": "hunter2"}},
        "output": {"note": f"used key {FAKE_KEY} and header Bearer abcdefghijklmnopqrstuvwxyz"},
    }])
    raw = json.dumps(store.get_events(session["id"], db_path=db))
    assert FAKE_KEY not in raw
    assert "hunter2" not in raw
    assert "abcdefghijklmnopqrstuvwxyz" not in raw
    assert "[REDACTED]" in raw


def test_redact_function_directly():
    out = redact({"Authorization": "Bearer abcdefghijklmnop", "safe": "hello"})
    assert out["Authorization"] == "[REDACTED]"
    assert out["safe"] == "hello"
    assert FAKE_KEY not in json.dumps(redact({"text": "key is " + FAKE_KEY}))


# ------------------------------------------------------------------ cost

def test_cost_math_hand_checked():
    # gpt-4o defaults: $2.50 per 1M input, $10.00 per 1M output.
    # 1,000,000 in + 500,000 out = 2.50 + 5.00 = 7.50 exactly.
    assert pricing.estimate_cost("gpt-4o", 1_000_000, 500_000) == pytest.approx(7.50)
    assert pricing.estimate_cost("gpt-4o-mini", 1_000_000, 0) == pytest.approx(0.15)
    assert pricing.estimate_cost("no-such-model", 10**9, 10**9) == 0.0


def test_cost_stored_on_event(db):
    session = make_session(db, events=[{
        "type": "token_usage", "name": "llm_call", "model": "gpt-4o",
        "tokens_in": 1_000_000, "tokens_out": 500_000,
    }])
    events = store.get_events(session["id"], db_path=db)
    assert events[0]["cost"] == pytest.approx(7.50)


# ------------------------------------------------------------------ loops

def test_loop_detection_identical_calls(db):
    events = [{"type": "tool_call", "name": "search",
               "input": {"q": "same"}, "duration_ms": 10} for _ in range(4)]
    session = make_session(db, events=events)
    loops = analysis.detect_loops(store.get_events(session["id"], db_path=db))
    kinds = {f["kind"] for f in loops}
    assert "infinite_loop" in kinds or "repeated_calls" in kinds
    finding = next(f for f in loops if f["tool"] == "search")
    assert finding["count"] == 4
    assert finding["events"] == [1, 2, 3, 4]


def test_loop_detection_error_cycle(db):
    events = []
    for _ in range(3):
        events.append({"type": "tool_call", "name": "api", "status": "error",
                       "error": "HTTP 503"})
    session = make_session(db, status="failed", events=events)
    loops = analysis.detect_loops(store.get_events(session["id"], db_path=db))
    assert any(f["kind"] == "error_cycle" for f in loops)


def test_no_loops_in_clean_run(db):
    session = make_session(db, events=[
        {"type": "tool_call", "name": "a", "input": {"x": 1}},
        {"type": "tool_call", "name": "b", "input": {"x": 2}},
        {"type": "step", "name": "done"},
    ])
    assert analysis.detect_loops(store.get_events(session["id"], db_path=db)) == []


# ------------------------------------------------------------------ score

def test_efficiency_score_clean_run_is_100(db):
    session = make_session(db, events=[
        {"type": "tool_call", "name": "a", "input": {"x": 1}, "duration_ms": 100},
        {"type": "step", "name": "finish", "duration_ms": 100},
    ])
    events = store.get_events(session["id"], db_path=db)
    result = analysis.efficiency_score(session, events)
    assert result["score"] == 100
    assert result["breakdown"] == []


def test_efficiency_score_failed_session_deducts(db):
    session = make_session(db, status="failed", events=[
        {"type": "error", "name": "boom", "status": "error", "error": "bad"},
        {"type": "step", "name": "try", "duration_ms": 50},
    ])
    events = store.get_events(session["id"], db_path=db)
    result = analysis.efficiency_score(session, events)
    # -25 for failure, -15 for 1/2 error rate = 60
    assert result["score"] == 60
    labels = " ".join(b["label"] for b in result["breakdown"])
    assert "failure" in labels


# ------------------------------------------------------------------ investigator

def test_investigator_labels_and_failure_point(db):
    session = make_session(db, status="failed", events=[
        {"type": "tool_call", "name": "api", "status": "error", "error": "HTTP 500"},
        {"type": "error", "name": "api", "status": "error", "error": "HTTP 500"},
    ])
    events = store.get_events(session["id"], db_path=db)
    findings = analysis.investigate(session, events)
    levels = {f["level"] for f in findings}
    assert levels <= {"VERIFIED", "SUSPECTED", "RECOMMENDATION"}
    verified = [f for f in findings if f["level"] == "VERIFIED"]
    assert any(f["kind"] == "failure_point" and f["events"] == [1] for f in verified)
    assert any(f["level"] == "RECOMMENDATION" for f in findings)


def test_investigator_clean_run(db):
    session = make_session(db, events=[{"type": "step", "name": "only"}])
    findings = analysis.investigate(session, store.get_events(session["id"], db_path=db))
    assert findings and findings[0]["kind"] == "clean_run"
    assert findings[0]["level"] == "VERIFIED"


# ------------------------------------------------------------------ import/export

def test_import_json(client):
    body = {"session": {"agent": "imp", "task": "imported", "status": "completed"},
            "events": [{"type": "step", "name": "one"}, {"type": "step", "name": "two"}]}
    res = client.post("/api/import", json=body)
    assert res.status_code == 201
    session_id = res.get_json()["imported_sessions"][0]
    payload = client.get(f"/api/sessions/{session_id}").get_json()
    assert payload["session"]["agent"] == "imp"
    assert len(payload["events"]) == 2


def test_import_jsonl_text(client):
    lines = "\n".join(json.dumps(e) for e in [
        {"type": "session_start", "name": "session_start"},
        {"type": "tool_call", "name": "lookup", "input": {"id": 7}},
    ])
    res = client.post("/api/import/text?format=jsonl", data=lines,
                      content_type="text/plain")
    assert res.status_code == 201
    session_id = res.get_json()["imported_sessions"][0]
    payload = client.get(f"/api/sessions/{session_id}").get_json()
    assert len(payload["events"]) == 2
    assert payload["events"][1]["input"] == {"id": 7}


def test_export_json_and_jsonl(client, db):
    session = make_session(db, events=[{"type": "step", "name": "x"}])
    res = client.get(f"/api/sessions/{session['id']}/export.json")
    assert res.status_code == 200
    assert res.get_json()["session"]["id"] == session["id"]
    res = client.get(f"/api/sessions/{session['id']}/export.jsonl")
    assert res.status_code == 200
    lines = res.get_data(as_text=True).strip().splitlines()
    assert len(lines) == 2  # session line + 1 event


# ------------------------------------------------------------------ playback

def test_playback_state_reconstruction(db):
    session = make_session(db, events=[
        {"type": "token_usage", "name": "llm_call", "model": "gpt-4o-mini",
         "tokens_in": 1000, "tokens_out": 500, "duration_ms": 100},
        {"type": "error", "name": "e", "status": "error", "error": "x"},
        {"type": "step", "name": "s", "duration_ms": 50},
    ])
    events = store.get_events(session["id"], db_path=db)
    state0 = analysis.playback_state(events, 0)
    assert state0["current_event"] is None and state0["totals"]["tokens"] == 0
    state1 = analysis.playback_state(events, 1)
    assert state1["totals"]["tokens"] == 1500
    assert state1["current_event"]["seq"] == 1
    state3 = analysis.playback_state(events, 3)
    assert state3["totals"]["errors"] == 1
    assert state3["totals"]["recorded_duration_ms"] == 150
    # Playback is pure: running it again gives the same result and mutates nothing.
    assert analysis.playback_state(events, 3) == state3


# ------------------------------------------------------------------ compare + heatmap

def test_compare_and_heatmap(db):
    good = make_session(db, events=[{"type": "tool_call", "name": "t", "input": {"a": 1}}])
    bad = make_session(db, status="failed", events=[
        {"type": "tool_call", "name": "t", "status": "error", "error": "nope"},
    ])
    result = analysis.compare_sessions(
        good, store.get_events(good["id"], db_path=db),
        bad, store.get_events(bad["id"], db_path=db))
    assert result["delta_b_minus_a"]["errors"] == 1
    heat = analysis.failure_heatmap([
        (good, store.get_events(good["id"], db_path=db)),
        (bad, store.get_events(bad["id"], db_path=db)),
    ])
    assert heat["tools"]["t"]["failures"] == 1
    assert heat["tools"]["t"]["calls"] == 2


# ------------------------------------------------------------------ demo

def test_demo_seed_labels_and_coverage(db):
    inserted = demo.seed_demo(db_path=db)
    assert inserted == 9
    sessions = store.list_sessions(db_path=db)
    assert all(s["simulated"] for s in sessions)
    tasks = " ".join(s["task"] for s in sessions)
    for keyword in ("vector databases", "order status", "active suppliers",
                    "cheapest flight", "market summary", "inventory",
                    "competitor brief", "stale records", "delivery address"):
        assert keyword in tasks
    # The loop session must trip the loop detector.
    loop_session = next(s for s in sessions if s["agent"] == "loop-bot")
    loops = analysis.detect_loops(store.get_events(loop_session["id"], db_path=db))
    assert any(f["kind"] == "infinite_loop" for f in loops)
    # The approval session must contain a human approval event.
    approval = next(s for s in sessions if s["agent"] == "ops-agent")
    types = {e["type"] for e in store.get_events(approval["id"], db_path=db)}
    assert "human_approval" in types
    # The demo fake API key must have been redacted before storage.
    support = next(s for s in sessions if s["agent"] == "support-agent")
    raw = json.dumps(store.get_events(support["id"], db_path=db))
    assert "sk-DEMO" not in raw
    # Seeding twice does not duplicate.
    assert demo.seed_demo(db_path=db) == 0


# ------------------------------------------------------------------ UI safety

def test_ui_escapes_untrusted_content():
    js_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "static", "app.js")
    with open(js_path, encoding="utf-8") as handle:
        js = handle.read()
    assert "function esc(" in js
    assert js.count("esc(") > 25  # esc() is used pervasively, not once


def test_malicious_payload_is_data_not_markup(client):
    created = client.post("/api/sessions", json={
        "agent": "<script>alert(1)</script>", "task": "<img src=x onerror=alert(1)>"})
    session_id = created.get_json()["id"]
    payload = client.get(f"/api/sessions/{session_id}").get_json()
    # The API returns the payload as inert JSON data; the UI escapes it via esc().
    assert payload["session"]["agent"] == "<script>alert(1)</script>"
    home = client.get("/")
    assert home.status_code == 200
    assert b"<script>alert(1)</script>" not in home.get_data()


# ------------------------------------------------------------------ SDK

def test_sdk_posts_to_expected_paths():
    calls = []

    class StubRecorder(Recorder):
        def _post(self, path, payload):
            calls.append((path, payload))
            return {"id": "sess1"}

    rec = StubRecorder("http://localhost:9")
    session_id = rec.start_session("agent-x", task="t")
    assert session_id == "sess1"
    rec.tool_call(session_id, "lookup", input={"id": 1})
    assert calls[0][0] == "/api/sessions"
    assert calls[1][0] == "/api/sessions/sess1/events"
    assert calls[1][1]["type"] == "tool_call"


# ------------------------------------------------------------------ report

def test_incident_report_endpoints(client, db):
    session = make_session(db, status="failed", events=[
        {"type": "error", "name": "api", "status": "error", "error": "HTTP 500"},
    ])
    html_res = client.get(f"/api/sessions/{session['id']}/report")
    assert html_res.status_code == 200
    assert b"Incident Report" in html_res.get_data()
    md_res = client.get(f"/api/sessions/{session['id']}/report.md")
    assert md_res.status_code == 200
    assert b"VERIFIED" in md_res.get_data()
