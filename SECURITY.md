# Security and Privacy

TraceDeck records what AI agents did. Those records can contain sensitive
material, so the design treats every recorded payload as untrusted and
potentially secret-bearing.

## Redaction before storage
Every event passes through `tracedeck/redact.py` inside `store.add_event()`
before it is written to SQLite. There is no code path that stores an event
without redaction. Redaction is two-layered:

1. **Key-name based:** values under keys that suggest a secret (`api_key`,
   `password`, `token`, `authorization`, `secret`, `credential`, and
   similar) are replaced with `[REDACTED]`.
2. **Pattern based:** string values are scanned for provider API key shapes
   (`sk-...`, `ghp_...`, AWS access key ids, Slack tokens), `Bearer ...`
   headers, JWTs, private key blocks, credentials embedded in URLs, and
   `key=value` pairs with secret-like keys.

Redaction is best-effort, not a proof. Review traces before sharing them,
especially exports and incident reports, which contain whatever was stored.

## Untrusted content
Recorded agent content is data, never markup. The web UI escapes every
stored value before rendering (`esc()` in `static/app.js`), and the
server-rendered incident report uses `html.escape`. A test suite check
verifies the escaping helper is used pervasively.

## What TraceDeck never records
- Hidden model reasoning or private chain-of-thought. TraceDeck records
  observable events only: tool calls, inputs, outputs, errors, token counts,
  timing, and approval decisions that the recording code explicitly sends.
- Anything the agent did not explicitly report through the SDK, the HTTP
  API, or an import.

## Playback safety
Time Machine playback is strictly read-only. It reconstructs state from
stored events and never re-executes a tool call, transaction, email, or any
external action.

## Network exposure
The server binds to 127.0.0.1 by default and has no authentication. It is a
local developer tool. Do not expose it to a network you do not trust without
putting your own authenticated reverse proxy in front of it.

## Demo data
The bundled demo dataset is fully simulated and generated locally
(`tracedeck/demo.py`). It contains one obviously fake API key
(`sk-DEMO-...`) purely to demonstrate redaction; it is redacted before
storage like everything else.
