"""SQLite storage for TraceDeck sessions and events.

One database file, two tables. Every event payload passes through
redact.redact() inside add_event(), so there is no code path that stores a
raw credential by accident.
"""

import json
import os
import sqlite3
import threading
import time
import uuid

from . import pricing
from .redact import redact

_lock = threading.Lock()

EVENT_TYPES = (
    "session_start", "session_end", "step", "tool_call", "error",
    "token_usage", "human_approval", "note",
)


def default_db_path():
    return os.environ.get(
        "TRACEDECK_DB",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tracedeck.db"),
    )


def connect(db_path=None):
    conn = sqlite3.connect(db_path or default_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path=None):
    with _lock:
        conn = connect(db_path)
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    agent TEXT NOT NULL,
                    task TEXT DEFAULT '',
                    status TEXT DEFAULT 'running',
                    simulated INTEGER DEFAULT 0,
                    started_at REAL NOT NULL,
                    ended_at REAL,
                    metadata TEXT DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES sessions(id),
                    seq INTEGER NOT NULL,
                    ts REAL NOT NULL,
                    type TEXT NOT NULL,
                    name TEXT DEFAULT '',
                    agent TEXT DEFAULT '',
                    status TEXT DEFAULT 'ok',
                    duration_ms INTEGER DEFAULT 0,
                    input TEXT DEFAULT 'null',
                    output TEXT DEFAULT 'null',
                    error TEXT DEFAULT '',
                    model TEXT DEFAULT '',
                    tokens_in INTEGER DEFAULT 0,
                    tokens_out INTEGER DEFAULT 0,
                    cost REAL DEFAULT 0.0
                );
                CREATE INDEX IF NOT EXISTS idx_events_session ON events(session_id, seq);
                """
            )
            conn.commit()
        finally:
            conn.close()


def _now():
    return time.time()


def create_session(agent, task="", simulated=False, metadata=None, db_path=None, started_at=None):
    session_id = uuid.uuid4().hex[:12]
    with _lock:
        conn = connect(db_path)
        try:
            conn.execute(
                "INSERT INTO sessions (id, agent, task, status, simulated, started_at, metadata)"
                " VALUES (?, ?, ?, 'running', ?, ?, ?)",
                (session_id, agent, task, 1 if simulated else 0,
                 started_at if started_at is not None else _now(),
                 json.dumps(metadata or {})),
            )
            conn.commit()
        finally:
            conn.close()
    return get_session(session_id, db_path=db_path)


def add_event(session_id, event, db_path=None):
    """Store one event. Redaction and cost estimation happen here, always."""
    event = dict(event or {})
    etype = event.get("type", "note")
    if etype not in EVENT_TYPES:
        etype = "note"
    payload_in = redact(event.get("input"))
    payload_out = redact(event.get("output"))
    error_text = redact(str(event.get("error", "") or ""))
    tokens_in = int(event.get("tokens_in", 0) or 0)
    tokens_out = int(event.get("tokens_out", 0) or 0)
    model = str(event.get("model", "") or "")
    cost = pricing.estimate_cost(model, tokens_in, tokens_out)
    with _lock:
        conn = connect(db_path)
        try:
            row = conn.execute(
                "SELECT COALESCE(MAX(seq), 0) AS m FROM events WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            seq = row["m"] + 1
            ts = event.get("ts")
            cursor = conn.execute(
                "INSERT INTO events (session_id, seq, ts, type, name, agent, status,"
                " duration_ms, input, output, error, model, tokens_in, tokens_out, cost)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id, seq,
                    float(ts) if ts is not None else _now(),
                    etype,
                    str(event.get("name", "") or ""),
                    str(event.get("agent", "") or ""),
                    str(event.get("status", "ok") or "ok"),
                    int(event.get("duration_ms", 0) or 0),
                    json.dumps(payload_in), json.dumps(payload_out),
                    error_text, model, tokens_in, tokens_out, cost,
                ),
            )
            conn.commit()
            event_id = cursor.lastrowid
        finally:
            conn.close()
    return get_event(event_id, db_path=db_path)


def end_session(session_id, status="completed", db_path=None):
    with _lock:
        conn = connect(db_path)
        try:
            conn.execute(
                "UPDATE sessions SET status = ?, ended_at = ? WHERE id = ?",
                (status, _now(), session_id),
            )
            conn.commit()
        finally:
            conn.close()
    return get_session(session_id, db_path=db_path)


def _session_dict(row):
    data = dict(row)
    data["simulated"] = bool(data["simulated"])
    try:
        data["metadata"] = json.loads(data.get("metadata") or "{}")
    except ValueError:
        data["metadata"] = {}
    return data


def _event_dict(row):
    data = dict(row)
    for field in ("input", "output"):
        try:
            data[field] = json.loads(data[field])
        except (ValueError, TypeError):
            data[field] = None
    return data


def get_session(session_id, db_path=None):
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
        return _session_dict(row) if row else None
    finally:
        conn.close()


def get_event(event_id, db_path=None):
    conn = connect(db_path)
    try:
        row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return _event_dict(row) if row else None
    finally:
        conn.close()


def get_events(session_id, db_path=None):
    conn = connect(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM events WHERE session_id = ? ORDER BY seq", (session_id,)
        ).fetchall()
        return [_event_dict(row) for row in rows]
    finally:
        conn.close()


def list_sessions(q="", status="", agent="", sort="newest", db_path=None):
    clauses, params = [], []
    if q:
        clauses.append("(task LIKE ? OR agent LIKE ? OR id LIKE ?)")
        params.extend(["%" + q + "%"] * 3)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if agent:
        clauses.append("agent = ?")
        params.append(agent)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    order = {
        "newest": "started_at DESC",
        "oldest": "started_at ASC",
        "agent": "agent ASC, started_at DESC",
    }.get(sort, "started_at DESC")
    conn = connect(db_path)
    try:
        rows = conn.execute("SELECT * FROM sessions" + where + " ORDER BY " + order, params).fetchall()
        return [_session_dict(row) for row in rows]
    finally:
        conn.close()


def count_sessions(db_path=None):
    conn = connect(db_path)
    try:
        return conn.execute("SELECT COUNT(*) AS c FROM sessions").fetchone()["c"]
    finally:
        conn.close()
