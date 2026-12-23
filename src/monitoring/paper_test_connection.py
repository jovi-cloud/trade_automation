"""Explicit, fail-closed connection to the disposable ``paper_test`` database (L11.1).

This module is a thin wrapper over ``src.monitoring.db_target`` (P0.1). The validation logic lives
there. Only the variable ``PAPER_L11_TEST_DSN`` is read. There is no ``.env`` loading, no fallback
to ``DB_*`` settings, no default and no use of ``get_connection``. The DSN must name:

- dbname ``paper_test``,
- host ``127.0.0.1`` (explicit; a socket or ``localhost`` is refused),
- port ``55432``.

``paper_test`` is for disposable integration testing only. No operational paper CLI may use it.
"""

from __future__ import annotations

import os
from collections.abc import Mapping

import psycopg

from src.monitoring.db_target import (
    DEFAULT_CONNECT_TIMEOUT_SECONDS,
    ApprovedTarget,
    DbTargetError,
    connect_verified,
    require_dsn,
    validate_dsn_target,
)

PAPER_TEST_DSN_ENV = "PAPER_L11_TEST_DSN"
REQUIRED_DBNAME = "paper_test"
REQUIRED_HOST = "127.0.0.1"
REQUIRED_PORT = "55432"

PAPER_TEST_TARGET = ApprovedTarget(
    label="paper_test on 127.0.0.1:55432",
    dbname=REQUIRED_DBNAME,
    host=REQUIRED_HOST,
    port=int(REQUIRED_PORT),
)


class PaperTestTargetError(DbTargetError):
    """Raised, without connecting, when the requested target is not the approved paper_test."""


def check_dsn_target(dsn: str) -> None:
    """Refuse any DSN that does not explicitly name the approved target. Opens no connection."""
    try:
        validate_dsn_target(dsn, PAPER_TEST_TARGET, source=PAPER_TEST_DSN_ENV)
    except DbTargetError as exc:
        raise PaperTestTargetError(str(exc)) from None


def connect_paper_test(
    environ: Mapping[str, str] | None = None,
    *,
    connect_timeout_seconds: int = DEFAULT_CONNECT_TIMEOUT_SECONDS,
) -> psycopg.Connection:
    """Return an autocommit connection to the verified paper_test database, or raise.

    ``environ`` defaults to ``os.environ``. Passing a mapping lets tests supply a DSN without
    touching the real environment. No other configuration source is consulted.
    """
    source = os.environ if environ is None else environ
    try:
        dsn = require_dsn(source, PAPER_TEST_DSN_ENV)
        return connect_verified(
            dsn,
            PAPER_TEST_TARGET,
            connect_timeout_seconds=connect_timeout_seconds,
            source=PAPER_TEST_DSN_ENV,
        )
    except DbTargetError as exc:
        raise PaperTestTargetError(str(exc)) from None
