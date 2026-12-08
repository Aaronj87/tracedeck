"""Deterministic analysis for recorded sessions.

Everything in this module is a pure function of the recorded events. No LLM
is involved in any finding or score. The Investigator labels each finding:

- VERIFIED: directly evidenced by specific recorded events.
- SUSPECTED: a pattern-based inference. It may be wrong; the evidence is
  shown so a human can judge.
- RECOMMENDATION: a suggested corrective action, not a fact.

The Efficiency Score measures execution efficiency only (wasted calls,
errors, stalls, resource burn). It says nothing about whether the agent's
answer was good. Efficiency is not task success.
"""

import json
from collections import Counter, defaultdict

SLOW_EVENT_MS = 10_000
TIMEOUT_EVENT_MS = 60_000
TOKEN_HOG_EVENT = 8_000
TOKEN_HEAVY_SESSION = 20_000


def _canonical(payload, keep_numbers=True):
    def norm(value):
        if isinstance(value, dict):
            return {k: norm(v) for k, v in sorted(value.items())}
        if isinstance(value, list):
            return [norm(v) for v in value]
        if isinstance(value, (int, float)) and not keep_numbers:
            return "#"
        return value
    return json.dumps(norm(payload), sort_keys=True, default=str)


def session_metrics(session, events):
    errors = [e for e in events if e["type"] == "error" or e["status"] in ("error", "failed", "timeout")]
    tool_calls = [e for e in events if e["type"] == "tool_call"]
    duration_ms = 0
    if events:
        duration_ms = int((events[-1]["ts"] - events[0]["ts"]) * 1000) if len(events) > 1 else events[0]["duration_ms"]
    return {
        "event_count": len(events),
        "tool_calls": len(tool_calls),
        "errors": len(errors),
        "duration_ms": duration_ms,
        "recorded_duration_ms": sum(e["duration_ms"] for e in events),
        "tokens_in": sum(e["tokens_in"] for e in events),
        "tokens_out": sum(e["tokens_out"] for e in events),
        "total_tokens": sum(e["tokens_in"] + e["tokens_out"] for e in events),
        "cost": round(sum(e["cost"] for e in events), 6),
        "status": session["status"],
        "agents": sorted({e["agent"] for e in events if e["agent"]} | {session["agent"]}),
    }


def detect_loops(events):
    """Find repeated calls, error cycles, and no-progress stretches."""
    findings = []
    calls = [e for e in events if e["type"] == "tool_call"]

    exact = defaultdict(list)
    loose = defaultdict(list)
    for event in calls:
        exact[(event["name"], _canonical(event["input"], True))].append(event["seq"])
        loose[(event["name"], _canonical(event["input"], False))].append(event["seq"])

    exact_groups = {k: v for k, v in exact.items() if len(v) >= 3}
    for (name, _sig), seqs in sorted(exact_groups.items(), key=lambda kv: -len(kv[1])):
        run = 1
        best_run = 1
        for a, b in zip(seqs, seqs[1:]):
            run = run + 1 if b == a + 1 else 1
            best_run = max(best_run, run)
        findings.append({
            "kind": "infinite_loop" if best_run >= 3 else "repeated_calls",
            "severity": "high" if best_run >= 3 else "medium",
            "tool": name,
            "count": len(seqs),
            "events": seqs,
            "detail": (
                f"Tool '{name}' was called {len(seqs)} times with identical input "
                f"(events {', '.join(map(str, seqs))})"
                + (f", including {best_run} times back to back." if best_run >= 3
                   else ".")
            ),
        })

    exact_loose_keys = {k for k in loose if any(k[0] == ek[0] and len(loose[k]) == len(exact.get(ek, []))
                                                for ek in exact_groups)}
    for (name, _sig), seqs in sorted(loose.items(), key=lambda kv: -len(kv[1])):
        if len(seqs) >= 3 and (name, _sig) not in exact_loose_keys:
            already = any(set(seqs) <= set(f["events"]) for f in findings)
            if not already:
                findings.append({
                    "kind": "near_identical_calls",
                    "severity": "medium",
                    "tool": name,
                    "count": len(seqs),
                    "events": seqs,
                    "detail": (
                        f"Tool '{name}' was called {len(seqs)} times with near-identical "
                        f"input (only numeric values differ) at events "
                        f"{', '.join(map(str, seqs))}."
                    ),
                })

    error_groups = defaultdict(list)
    for event in events:
        if event["type"] == "error" or event["status"] in ("error", "failed", "timeout"):
            key = (event["name"], (event["error"] or event["status"])[:80])
            error_groups[key].append(event["seq"])
    for (name, message), seqs in sorted(error_groups.items(), key=lambda kv: -len(kv[1])):
        if len(seqs) >= 2:
            findings.append({
                "kind": "error_cycle",
                "severity": "high",
                "tool": name,
                "count": len(seqs),
                "events": seqs,
                "detail": (
                    f"The same failure recurred {len(seqs)} times"
                    + (f" on '{name}'" if name else "")
                    + f" (events {', '.join(map(str, seqs))}): {message}"
                ),
            })

    window = []
    for event in events:
        progressed = event["status"] == "ok" and event["type"] in ("tool_call", "step", "human_approval")
        if progressed:
            window = []
        else:
            window.append(event["seq"])
            if len(window) == 5:
                findings.append({
                    "kind": "no_progress",
                    "severity": "medium",
                    "tool": "",
                    "count": 5,
                    "events": list(window),
                    "detail": (
                        f"Five consecutive events (events {window[0]} to {window[-1]}) "
                        "contain no successful step or tool call. The agent appears stalled."
                    ),
                })
                window = []
    return findings


def efficiency_score(session, events, loops=None):
    """Transparent 0-100 execution efficiency score. NOT a success score.

    Formula (also shown in the UI and README):
      start at 100
      session failed: -25; stalled: -20; still running / unknown: -10
      error penalty: -30 x (error events / total events), rounded
      repeated actions: -5 per extra repeat beyond the first in each
        loop-detector group, capped at -25
      no-progress stretches: -5 each, capped at -10
      token burn: average tokens per event over 3000: -10; over 1500: -5
      slow execution: average event duration over 20s: -10; over 8s: -5
    """
    if loops is None:
        loops = detect_loops(events)
    metrics = session_metrics(session, events)
    breakdown = []
    score = 100

    def apply(label, points):
        nonlocal score
        if points:
            breakdown.append({"label": label, "points": points})
            score += points

    status = session["status"]
    if status == "failed":
        apply("Session ended in failure", -25)
    elif status == "stalled":
        apply("Session stalled", -20)
    elif status != "completed":
        apply("Session did not complete (running or unknown outcome)", -10)

    total = max(1, metrics["event_count"])
    apply(f"Error rate {metrics['errors']}/{total} events",
          -round(30 * metrics["errors"] / total))

    extra_repeats = sum(f["count"] - 1 for f in loops
                        if f["kind"] in ("infinite_loop", "repeated_calls", "near_identical_calls"))
    if extra_repeats:
        apply(f"{extra_repeats} repeated actions beyond the first occurrence",
              -min(25, 5 * extra_repeats))

    stalls = sum(1 for f in loops if f["kind"] == "no_progress")
    if stalls:
        apply(f"{stalls} no-progress stretch(es)", -min(10, 5 * stalls))

    if metrics["event_count"]:
        avg_tokens = metrics["total_tokens"] / metrics["event_count"]
        if avg_tokens > 3000:
            apply(f"Heavy token use (avg {int(avg_tokens)} tokens per event)", -10)
        elif avg_tokens > 1500:
            apply(f"Elevated token use (avg {int(avg_tokens)} tokens per event)", -5)
        avg_duration = metrics["recorded_duration_ms"] / metrics["event_count"]
        if avg_duration > 20_000:
            apply(f"Slow execution (avg {int(avg_duration)} ms per event)", -10)
        elif avg_duration > 8_000:
            apply(f"Slow execution (avg {int(avg_duration)} ms per event)", -5)

    return {"score": max(0, min(100, score)), "breakdown": breakdown}


def investigate(session, events, loops=None):
    """The Black Box Investigator. Deterministic, evidence-labeled findings."""
    if loops is None:
        loops = detect_loops(events)
    metrics = session_metrics(session, events)
    findings = []

    def add(level, kind, title, detail, seqs):
        findings.append({"level": level, "kind": kind, "title": title,
                         "detail": detail, "events": seqs})

    errors = [e for e in events if e["type"] == "error" or e["status"] in ("error", "failed", "timeout")]
    if errors:
        first = errors[0]
        add("VERIFIED", "failure_point", "Failure point identified",
            f"The run first failed at event {first['seq']}"
            + (f" ({first['type']} '{first['name']}')" if first["name"] else f" ({first['type']})")
            + f": {first['error'] or first['status']}",
            [first["seq"]])
        if len(errors) >= 2:
            tools = Counter(e["name"] for e in errors if e["name"])
            worst = tools.most_common(1)[0] if tools else ("", 0)
            add("VERIFIED", "error_cluster", f"{len(errors)} error events recorded",
                f"Errors cluster on '{worst[0]}' ({worst[1]} of {len(errors)})"
                if worst[0] else f"{len(errors)} error events recorded across the run.",
                [e["seq"] for e in errors])

    timeouts = [e for e in events if e["status"] == "timeout" or e["duration_ms"] >= TIMEOUT_EVENT_MS]
    for event in timeouts:
        add("VERIFIED", "timeout", "Timeout or extreme latency",
            f"Event {event['seq']} ('{event['name']}') ran {event['duration_ms']} ms"
            + (" and ended in a timeout." if event["status"] == "timeout" else "."),
            [event["seq"]])

    for loop in loops:
        if loop["kind"] in ("infinite_loop", "repeated_calls", "near_identical_calls"):
            add("VERIFIED", "repeated_actions",
                "Agent stuck in a loop" if loop["kind"] == "infinite_loop" else "Repeated actions",
                loop["detail"], loop["events"])
        elif loop["kind"] == "error_cycle":
            add("VERIFIED", "error_cycle", "Recurring error cycle", loop["detail"], loop["events"])
        elif loop["kind"] == "no_progress":
            add("VERIFIED", "no_progress", "No-progress stretch", loop["detail"], loop["events"])

    if events:
        slowest = max(events, key=lambda e: e["duration_ms"])
        if slowest["duration_ms"] >= SLOW_EVENT_MS and slowest not in timeouts:
            add("VERIFIED", "slow_step", "Slowest step",
                f"Event {slowest['seq']} ('{slowest['name']}') took {slowest['duration_ms']} ms, "
                "the slowest recorded step.", [slowest["seq"]])
        hog = max(events, key=lambda e: e["tokens_in"] + e["tokens_out"])
        hog_tokens = hog["tokens_in"] + hog["tokens_out"]
        if hog_tokens >= TOKEN_HOG_EVENT:
            add("VERIFIED", "token_waste", "Token-heavy step",
                f"Event {hog['seq']} ('{hog['name']}') consumed {hog_tokens} tokens, "
                "the most of any step.", [hog["seq"]])
        if metrics["total_tokens"] >= TOKEN_HEAVY_SESSION:
            add("VERIFIED", "token_total", "High total token consumption",
                f"The session consumed {metrics['total_tokens']} tokens in total, "
                f"at an estimated cost of ${metrics['cost']:.4f}.", [])

    if errors:
        first = errors[0]
        loop_before = [f for f in loops if f["events"] and f["events"][0] < first["seq"]
                       and f["kind"] in ("infinite_loop", "repeated_calls", "near_identical_calls")]
        if loop_before:
            add("SUSPECTED", "root_cause", "Looping may have contributed to the failure",
                f"Repeated calls to '{loop_before[0]['tool']}' began at event "
                f"{loop_before[0]['events'][0]}, before the first failure at event "
                f"{first['seq']}. The repeated calls may have exhausted a quota, "
                "rate limit, or the agent's context.", loop_before[0]["events"])
        elif first["type"] == "tool_call" or first["name"]:
            add("SUSPECTED", "root_cause", "Leading root cause candidate",
                f"The failure first appears at '{first['name'] or first['type']}' "
                f"(event {first['seq']}). That tool, its input, or its upstream "
                "service is the leading candidate. This is an inference from event "
                "order, not a proven cause.", [first["seq"]])
    if any(f["kind"] == "no_progress" for f in loops):
        add("SUSPECTED", "stall_cause", "Agent appears to have been stuck",
            "A stretch of events made no recorded progress. The agent may have "
            "been waiting on a tool, retrying silently, or unable to decide on a "
            "next step.", [])

    if not findings:
        add("VERIFIED", "clean_run", "No anomalies detected",
            "No errors, loops, timeouts, or unusual resource use were found in "
            "the recorded events.", [])

    recs = []
    kinds = {f["kind"] for f in findings}
    if "repeated_actions" in kinds:
        recs.append("Add a maximum-repeat guard: stop or change strategy after the same tool call with the same input occurs twice.")
        recs.append("Cache or memoize identical tool calls within a session.")
    if "error_cycle" in kinds or "failure_point" in kinds:
        recs.append("Add bounded retries with backoff for the failing tool, and fail the session fast once the retry budget is spent.")
    if "timeout" in kinds or "slow_step" in kinds:
        recs.append("Set an explicit per-call timeout below the observed failure point and record partial results before long calls.")
    if "token_waste" in kinds or "token_total" in kinds:
        recs.append("Trim context passed to the token-heavy step: summarize or truncate earlier outputs instead of resending them.")
    if "no_progress" in kinds or "stall_cause" in kinds:
        recs.append("Add a progress checkpoint: if no step succeeds within a fixed number of attempts, stop and ask for human input.")
    if session["status"] in ("failed", "stalled"):
        recs.append("Add a human approval checkpoint before the step where this run failed, until the failure is understood.")
    for rec in recs:
        add("RECOMMENDATION", "recommendation", "Recommended corrective action", rec, [])

    return findings


def playback_state(events, step):
    """State of a recorded session after `step` events. Read-only: this only
    reads recorded data, it never re-executes anything."""
    step = max(0, min(step, len(events)))
    seen = events[:step]
    return {
        "step": step,
        "total_steps": len(events),
        "current_event": seen[-1] if seen else None,
        "events_so_far": seen,
        "totals": {
            "tokens": sum(e["tokens_in"] + e["tokens_out"] for e in seen),
            "cost": round(sum(e["cost"] for e in seen), 6),
            "errors": sum(1 for e in seen if e["type"] == "error" or e["status"] in ("error", "failed", "timeout")),
            "recorded_duration_ms": sum(e["duration_ms"] for e in seen),
        },
    }


def compare_sessions(session_a, events_a, session_b, events_b):
    def side(session, events):
        loops = detect_loops(events)
        return {
            "id": session["id"], "agent": session["agent"], "task": session["task"],
            "status": session["status"], "simulated": session["simulated"],
            "metrics": session_metrics(session, events),
            "loop_findings": len(loops),
            "efficiency": efficiency_score(session, events, loops)["score"],
        }
    a, b = side(session_a, events_a), side(session_b, events_b)
    delta = {}
    for key in ("event_count", "tool_calls", "errors", "duration_ms", "total_tokens", "cost"):
        delta[key] = round(b["metrics"][key] - a["metrics"][key], 6)
    delta["efficiency"] = b["efficiency"] - a["efficiency"]
    delta["loop_findings"] = b["loop_findings"] - a["loop_findings"]
    return {"a": a, "b": b, "delta_b_minus_a": delta}


def failure_heatmap(sessions_with_events):
    """Failure counts per tool and per agent across all stored sessions."""
    tools = {}
    agents = {}
    for session, events in sessions_with_events:
        for event in events:
            failed = event["type"] == "error" or event["status"] in ("error", "failed", "timeout")
            if event["type"] == "tool_call" or failed:
                name = event["name"] or event["type"]
                bucket = tools.setdefault(name, {"calls": 0, "failures": 0})
                bucket["calls"] += 1
                bucket["failures"] += 1 if failed else 0
            agent_name = event["agent"] or session["agent"]
            bucket = agents.setdefault(agent_name, {"calls": 0, "failures": 0})
            bucket["calls"] += 1
            bucket["failures"] += 1 if failed else 0
    for bucket in list(tools.values()) + list(agents.values()):
        bucket["failure_rate"] = round(bucket["failures"] / bucket["calls"], 3) if bucket["calls"] else 0.0
    return {"tools": tools, "agents": agents}
