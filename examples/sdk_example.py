"""Example: record a small agent run with the TraceDeck SDK.

Start the server first (./run.sh), then run:
    python examples/sdk_example.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tracedeck.sdk import Recorder, timed_tool  # noqa: E402


def fake_search(query):
    return {"hits": 3, "top": "TraceDeck documentation"}


def main():
    rec = Recorder(os.environ.get("TRACEDECK_URL", "http://127.0.0.1:5757"))
    session = rec.start_session(agent="example-agent",
                                task="Answer a question with one web search")
    rec.step(session, "plan", output={"plan": ["search", "answer"]},
             tokens_in=210, tokens_out=60, model="gpt-4o-mini")
    with timed_tool(rec, session, "web_search", input={"query": "tracedeck docs"}) as call:
        call.output = fake_search("tracedeck docs")
    rec.token_usage(session, model="gpt-4o-mini", tokens_in=900, tokens_out=220)
    rec.step(session, "answer", output={"answer": "Found and summarized."})
    rec.end_session(session, status="completed")
    print("Recorded session", session)


if __name__ == "__main__":
    main()
