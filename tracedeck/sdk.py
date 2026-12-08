"""TraceDeck Python SDK.

A tiny, dependency-free client (standard library only) that agent code uses
to record observable execution events to a running TraceDeck server.

    from tracedeck.sdk import Recorder

    rec = Recorder("http://localhost:5757")
    session = rec.start_session(agent="my-agent", task="Answer the ticket")
    rec.tool_call(session, "web_search", input={"q": "..."}, output={"hits": 3},
                  duration_ms=820)
    rec.token_usage(session, model="gpt-4o", tokens_in=1200, tokens_out=300)
    rec.end_session(session, status="completed")

Only observable events are recorded. TraceDeck never attempts to capture
hidden model reasoning or private chain-of-thought.
"""

import json
import time
import urllib.request


class Recorder:
    def __init__(self, base_url="http://localhost:5757"):
        self.base_url = base_url.rstrip("/")

    def _post(self, path, payload):
        request = urllib.request.Request(
            self.base_url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def start_session(self, agent, task="", metadata=None):
        result = self._post("/api/sessions", {
            "agent": agent, "task": task, "metadata": metadata or {},
        })
        return result["id"]

    def event(self, session_id, type, name="", status="ok", input=None, output=None,
              error="", duration_ms=0, model="", tokens_in=0, tokens_out=0, agent=""):
        return self._post(f"/api/sessions/{session_id}/events", {
            "type": type, "name": name, "status": status, "input": input,
            "output": output, "error": error, "duration_ms": duration_ms,
            "model": model, "tokens_in": tokens_in, "tokens_out": tokens_out,
            "agent": agent,
        })

    def step(self, session_id, name, **kwargs):
        return self.event(session_id, "step", name=name, **kwargs)

    def tool_call(self, session_id, name, **kwargs):
        return self.event(session_id, "tool_call", name=name, **kwargs)

    def error(self, session_id, name, error, **kwargs):
        return self.event(session_id, "error", name=name, status="error",
                          error=error, **kwargs)

    def token_usage(self, session_id, model, tokens_in, tokens_out, **kwargs):
        return self.event(session_id, "token_usage", name="llm_call", model=model,
                          tokens_in=tokens_in, tokens_out=tokens_out, **kwargs)

    def human_approval(self, session_id, name, **kwargs):
        return self.event(session_id, "human_approval", name=name, **kwargs)

    def end_session(self, session_id, status="completed"):
        return self._post(f"/api/sessions/{session_id}/end", {"status": status})


class timed_tool:
    """Context manager that times a block and records it as a tool call.

        with timed_tool(rec, session, "web_search", input={"q": "..."}) as call:
            call.output = do_search(...)
    """

    def __init__(self, recorder, session_id, name, input=None):
        self.recorder = recorder
        self.session_id = session_id
        self.name = name
        self.input = input
        self.output = None

    def __enter__(self):
        self._start = time.time()
        return self

    def __exit__(self, exc_type, exc, _tb):
        duration_ms = int((time.time() - self._start) * 1000)
        if exc is not None:
            self.recorder.tool_call(self.session_id, self.name, input=self.input,
                                    status="error", error=str(exc),
                                    duration_ms=duration_ms)
            return False
        self.recorder.tool_call(self.session_id, self.name, input=self.input,
                                output=self.output, duration_ms=duration_ms)
        return False
