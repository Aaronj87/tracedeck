"""Optional LLM narrative for the Investigator.

If (and only if) the environment variables TRACEDECK_AI_BASE_URL,
TRACEDECK_AI_API_KEY, and TRACEDECK_AI_MODEL are set, TraceDeck can ask an
OpenAI-compatible endpoint for a short narrative summary of the deterministic
findings. The narrative is presentation only: it can never create, remove,
or relabel findings. VERIFIED stays VERIFIED because the events say so, not
because a model said so.

TraceDeck is fully functional with this unconfigured.
"""

import json
import os
import urllib.request


def configured():
    return all(os.environ.get(name) for name in
               ("TRACEDECK_AI_BASE_URL", "TRACEDECK_AI_MODEL"))


def narrative(findings):
    """Return a narrative string, or None when unconfigured or on error."""
    if not configured():
        return None
    base = os.environ["TRACEDECK_AI_BASE_URL"].rstrip("/")
    payload = {
        "model": os.environ["TRACEDECK_AI_MODEL"],
        "messages": [
            {"role": "system", "content":
             "You summarize deterministic agent-execution findings in plain "
             "language. Never invent facts, never change a finding's "
             "confidence label."},
            {"role": "user", "content":
             "Summarize these findings in at most 120 words:\n"
             + json.dumps(findings, indent=2)},
        ],
    }
    headers = {"Content-Type": "application/json"}
    if os.environ.get("TRACEDECK_AI_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["TRACEDECK_AI_API_KEY"]
    request = urllib.request.Request(base + "/chat/completions",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except Exception:
        return None
