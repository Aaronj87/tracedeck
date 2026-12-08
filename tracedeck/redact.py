"""Credential redaction for recorded agent events.

TraceDeck records observable execution events. Anything that looks like a
credential is replaced with "[REDACTED]" BEFORE the event is stored, so
secrets never reach the database in raw form.

Two layers:
1. Key-name based: any dict key whose name suggests a secret (api_key,
   password, token, authorization, ...) has its value replaced.
2. Pattern based: string values are scanned for well-known credential
   shapes (provider API keys, bearer tokens, JWTs, private key blocks,
   credentials embedded in URLs, key=value pairs).
"""

import re

REDACTED = "[REDACTED]"

_SECRET_KEY_PARTS = (
    "api_key", "apikey", "api-key", "password", "passwd", "secret",
    "token", "authorization", "auth_token", "access_token", "refresh_token",
    "credential", "private_key", "client_secret", "session_key", "cookie",
)

_PATTERNS = [
    # Provider-style API keys
    re.compile(r"sk-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    # Bearer tokens
    re.compile(r"(?i)bearer\s+[A-Za-z0-9_\-\.]{10,}"),
    # JWTs
    re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"),
    # Private key blocks
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    # Credentials in URLs: scheme://user:pass@host
    re.compile(r"(://[^/\s:@]+:)[^/\s:@]+(@)"),
    # key=value / key: value pairs with secret-ish keys in free text
    re.compile(r"(?i)((?:api[_-]?key|password|passwd|secret|token|authorization)\s*[:=]\s*)[^\s,;\"']+"),
]


def _is_secret_key(key):
    if not isinstance(key, str):
        return False
    lowered = key.lower()
    return any(part in lowered for part in _SECRET_KEY_PARTS)


def redact_text(text):
    if not isinstance(text, str):
        return text
    out = text
    for pattern in _PATTERNS:
        if pattern.groups >= 2 and "://" in pattern.pattern:
            out = pattern.sub(r"\1" + REDACTED + r"\2", out)
        elif "[:=]" in pattern.pattern:
            out = pattern.sub(r"\1" + REDACTED, out)
        else:
            out = pattern.sub(REDACTED, out)
    return out


def redact(value):
    """Recursively redact a JSON-like value. Returns a new value."""
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if _is_secret_key(key):
                result[key] = REDACTED
            else:
                result[key] = redact(item)
        return result
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value
