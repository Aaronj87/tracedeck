"""Estimated API cost calculation.

Rates live in pricing.json next to the project root (configurable: edit the
file, or POST /api/pricing). Rates are USD per 1,000,000 tokens. Every cost
TraceDeck shows is an ESTIMATE computed from these rates and the token counts
recorded in events. It is never a bill.
"""

import json
import os

_PRICING_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pricing.json")

_cache = {"mtime": None, "rates": {}}

DEFAULT_RATES = {
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4.1": {"input": 2.00, "output": 8.00},
    "claude-sonnet": {"input": 3.00, "output": 15.00},
    "claude-haiku": {"input": 0.80, "output": 4.00},
    "simulated-model": {"input": 2.00, "output": 8.00},
    "local-model": {"input": 0.0, "output": 0.0},
}


def load_rates():
    try:
        mtime = os.path.getmtime(_PRICING_PATH)
    except OSError:
        return dict(DEFAULT_RATES)
    if _cache["mtime"] != mtime:
        try:
            with open(_PRICING_PATH, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            rates = data.get("rates", data)
            _cache["rates"] = {str(k): {"input": float(v["input"]), "output": float(v["output"])}
                               for k, v in rates.items()}
            _cache["mtime"] = mtime
        except (OSError, ValueError, KeyError, TypeError):
            return dict(DEFAULT_RATES)
    return _cache["rates"]


def save_rates(rates):
    cleaned = {}
    for name, pair in rates.items():
        cleaned[str(name)] = {"input": float(pair["input"]), "output": float(pair["output"])}
    with open(_PRICING_PATH, "w", encoding="utf-8") as handle:
        json.dump({"rates": cleaned}, handle, indent=2)
    _cache["mtime"] = None
    return cleaned


def estimate_cost(model, tokens_in, tokens_out):
    """Estimated USD cost for one event. Unknown models cost 0.0 and are
    flagged by the caller through the returned rate lookup."""
    if not model:
        return 0.0
    rates = load_rates()
    pair = rates.get(model)
    if pair is None:
        return 0.0
    return (tokens_in or 0) / 1_000_000 * pair["input"] + (tokens_out or 0) / 1_000_000 * pair["output"]
