"""Legacy paper-runner connection helper, contained by P0.1 hardening.

``get_paper_connection`` used to read arbitrary ``DB_*`` values from a mapping. It can no longer
establish an arbitrary connection. The only database it can reach is the approved disposable
``paper_test`` database, through ``connect_paper_test``. The mapping it receives must carry
``PAPER_L11_TEST_DSN``. ``DB_*`` values in the mapping are ignored.

- There is no ``.env`` load and no implicit read of ``os.environ``. ``environ=None`` is refused.
- No operational paper CLI calls this function. The paper startup refuses before any connection
  when no explicit factory is supplied (see ``paper_runner_startup``).
- ``validate_connect_timeout`` is re-exported from ``db_target``.
"""

from __future__ import annotations

from pathlib import Path

import psycopg

from src.monitoring.db_target import (
    DEFAULT_CONNECT_TIMEOUT_SECONDS,
    MAX_CONNECT_TIMEOUT_SECONDS,
    MIN_CONNECT_TIMEOUT_SECONDS,
    validate_connect_timeout,
)
from src.monitoring.paper_test_connection import connect_paper_test

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Retained for compatibility. These names are no longer read by this module.
REQUIRED_DB_SETTINGS = ("DB_HOST", "DB_PORT", "DB_NAME", "DB_USER", "DB_PASSWORD")

__all__ = [
    "DEFAULT_CONNECT_TIMEOUT_SECONDS",
    "MAX_CONNECT_TIMEOUT_SECONDS",
    "MIN_CONNECT_TIMEOUT_SECONDS",
    "REQUIRED_DB_SETTINGS",
    "get_paper_connection",
    "validate_connect_timeout",
]


def get_paper_connection(
    *,
    connect_timeout_seconds: int = DEFAULT_CONNECT_TIMEOUT_SECONDS,
    environ: dict[str, str] | None = None,
) -> psycopg.Connection:
    """Return a verified connection to the approved paper_test database, or raise.

    ``environ`` is required and must carry ``PAPER_L11_TEST_DSN``. Any other target is refused by
    ``connect_paper_test`` before a connection is attempted. Error messages never include a DSN or
    a password.
    """
    timeout = validate_connect_timeout(connect_timeout_seconds)
    if environ is None:
        raise ValueError(
            "an explicit environment mapping carrying PAPER_L11_TEST_DSN is required; "
            "implicit .env or environment loading is not permitted"
        )
    return connect_paper_test(environ, connect_timeout_seconds=timeout)
