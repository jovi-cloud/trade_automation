"""Process-wide log redaction.

:func:`install` wraps the logging record factory so every record created by any logger in the process is
scrubbed before a handler sees it: the formatted message and any exception text. It covers credentials in
query/form/JSON form, ``Authorization: token`` headers, passwords inside database DSNs, and the literal values of
sensitive environment variables present at install time. It is idempotent and never logs what it removes.
"""

from __future__ import annotations

import logging
import os
import re
import threading
import traceback
from typing import Iterable

from src.integrations.kite.redact import REDACTED, redact_text

SENSITIVE_ENV_NAMES = ("KITE_API_SECRET", "KITE_ACCESS_TOKEN", "NIFTY_OPS_DSN", "DATABASE_URL",
                       "QORVEX_ATTESTATION_KEY", "QORVEX_ENGINE_TOKEN")
_MIN_SECRET_LEN = 8

_PATTERNS = (
    (re.compile(r"(?i)(\"?(?:access_token|api_secret|request_token|enctoken|public_token|refresh_token|password|"
                r"passwd|secret|checksum)\"?\s*[:=]\s*\"?)([^\"&\s,;}]+)"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)(authorization\s*[:=]\s*\"?token\s+)[^\s\"]+"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)\b(token\s+[A-Za-z0-9]{6,}:)[A-Za-z0-9]{6,}"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)(\b[a-z][a-z0-9+.\-]*://[^:/\s@]+:)[^@\s/]+@"), rf"\1{REDACTED}@"),
)

_lock = threading.Lock()
_installed = False
_secrets: tuple[str, ...] = ()


def redact(text: object, secrets: Iterable[str] = ()) -> str:
    cleaned = redact_text(text, secrets=tuple(_secrets) + tuple(secrets))
    for pattern, repl in _PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


def _env_secrets(environ) -> tuple[str, ...]:
    values = []
    for name in SENSITIVE_ENV_NAMES:
        value = (environ.get(name) or "").strip()
        if len(value) >= _MIN_SECRET_LEN:
            values.append(value)
    return tuple(values)


def install(*, environ=None, extra_secrets: Iterable[str] = ()) -> None:
    """Install the redacting record factory once per process."""
    global _installed, _secrets
    with _lock:
        _secrets = tuple(dict.fromkeys(_secrets + _env_secrets(os.environ if environ is None else environ)
                                       + tuple(s for s in extra_secrets if s and len(s) >= _MIN_SECRET_LEN)))
        if _installed:
            return
        previous = logging.getLogRecordFactory()

        def factory(*args, **kwargs):
            record = previous(*args, **kwargs)
            try:
                record.msg = redact(record.getMessage())
                record.args = None
                if record.exc_info:
                    record.exc_text = redact("".join(traceback.format_exception(*record.exc_info)).rstrip())
                    record.exc_info = None
                if record.stack_info:
                    record.stack_info = redact(record.stack_info)
            except Exception:  # noqa: BLE001 - a log call must never fail because of redaction
                record.msg, record.args = "[log message withheld: redaction error]", None
            return record

        logging.setLogRecordFactory(factory)
        _installed = True


def installed() -> bool:
    return _installed
