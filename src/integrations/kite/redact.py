"""Redaction helpers so secrets and tokens never appear in logs, errors, or HTML."""

import re

REDACTED = "[REDACTED]"

_SENSITIVE_PARAM_PATTERN = re.compile(
    r"(?i)(request_token|access_token|api_secret|checksum|sess_id)=([^&\s\"']+)"
)


def redact_text(text, secrets=()):
    """Scrub explicit secret values and sensitive query/form parameters from text."""
    if text is None:
        return ""
    cleaned = str(text)
    for secret in secrets:
        if isinstance(secret, str) and secret:
            cleaned = cleaned.replace(secret, REDACTED)
    cleaned = _SENSITIVE_PARAM_PATTERN.sub(rf"\1={REDACTED}", cleaned)
    return cleaned


def safe_error_text(error, secrets=()):
    """Format an exception as '<Type>: <redacted message>'."""
    message = redact_text(str(error), secrets=secrets)
    return f"{type(error).__name__}: {message}"
