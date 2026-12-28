"""JSON-lines protocol between the authentication helper process and the desktop controller.

Only whitelisted keys with scalar values cross the process boundary. Both sides scan every string for secret-like
content; the desktop side discards any line that fails validation instead of displaying it.
"""

from __future__ import annotations

import json
import re
from typing import Any

PROTOCOL_VERSION = 1

EVENT_STATE = "STATE"
EVENT_STATUS = "STATUS"
EVENT_RESULT = "RESULT"
EVENTS = (EVENT_STATE, EVENT_STATUS, EVENT_RESULT)

_TOP_KEYS = {"v", "event", "state", "code", "ok", "message", "guidance", "configured", "session", "warning",
             "file_protection", "remote_revoked"}
_SESSION_KEYS = {"validity", "masked_account", "broker", "created_at", "expected_expiry", "seconds_to_expiry",
                 "verified", "verified_at", "api_key_hint"}

# Kite access/request tokens and API secrets are long alphanumeric strings; real UI text never contains one.
_SECRET_LIKE = re.compile(r"[A-Za-z0-9]{24,}")
_SECRET_MARKERS = re.compile(r"(?i)(access_token|request_token|api_secret|checksum|enctoken|sess_id)\s*[=:]")
MAX_LINE_BYTES = 8192


class ProtocolViolation(ValueError):
    pass


def contains_secret_like(text: str, extra_secrets: tuple[str, ...] = ()) -> bool:
    if _SECRET_LIKE.search(text) or _SECRET_MARKERS.search(text):
        return True
    return any(s and s in text for s in extra_secrets)


def _check_scalar(key: str, value: Any, extra: tuple[str, ...]) -> None:
    if value is None or isinstance(value, (bool, int)):
        return
    if not isinstance(value, str):
        raise ProtocolViolation(f"non-scalar value for {key}")
    if contains_secret_like(value, extra):
        raise ProtocolViolation(f"secret-like content in {key}")


def validate_event(event: Any, extra_secrets: tuple[str, ...] = ()) -> dict[str, Any]:
    if not isinstance(event, dict):
        raise ProtocolViolation("event is not an object")
    unknown = set(event) - _TOP_KEYS
    if unknown:
        raise ProtocolViolation(f"unexpected keys: {sorted(unknown)}")
    if event.get("v") != PROTOCOL_VERSION:
        raise ProtocolViolation("protocol version mismatch")
    if event.get("event") not in EVENTS:
        raise ProtocolViolation("unknown event type")
    for k, v in event.items():
        if k == "session":
            if v is None:
                continue
            if not isinstance(v, dict) or set(v) - _SESSION_KEYS:
                raise ProtocolViolation("invalid session payload")
            for sk, sv in v.items():
                _check_scalar(f"session.{sk}", sv, extra_secrets)
        else:
            _check_scalar(k, v, extra_secrets)
    return event


def encode_event(event: dict[str, Any], extra_secrets: tuple[str, ...] = ()) -> str:
    payload = {"v": PROTOCOL_VERSION, **event}
    validate_event(payload, extra_secrets)
    line = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    if len(line.encode("utf-8")) > MAX_LINE_BYTES:
        raise ProtocolViolation("event too large")
    return line


def decode_line(line: str | bytes) -> dict[str, Any]:
    if isinstance(line, bytes):
        if len(line) > MAX_LINE_BYTES:
            raise ProtocolViolation("line too large")
        line = line.decode("utf-8", errors="strict")
    elif len(line.encode("utf-8")) > MAX_LINE_BYTES:
        raise ProtocolViolation("line too large")
    try:
        event = json.loads(line)
    except json.JSONDecodeError as exc:
        raise ProtocolViolation("malformed JSON") from exc
    return validate_event(event)
