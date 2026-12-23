"""Fail-closed connection to the dedicated NIFTY operational database (M16.5).

Only ``NIFTY_OPS_DSN`` is read. There is no ``.env`` loading, no fallback to ``DB_*``,
``trading_desk``, ``paper_test``, or ``get_connection``. The DSN must name:

- dbname ``nifty_market_ops``
- host ``127.0.0.1`` (explicit; a socket or ``localhost`` is refused)
- port ``5432``
- user ``nifty_collector``

Errors name the failing check, never the DSN, password, or any credential value.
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

NIFTY_OPS_DSN_ENV = "NIFTY_OPS_DSN"
REQUIRED_DBNAME = "nifty_market_ops"
REQUIRED_HOST = "127.0.0.1"
REQUIRED_PORT = 5432
REQUIRED_USER = "nifty_collector"

NIFTY_OPS_TARGET = ApprovedTarget(
    label="nifty_market_ops on 127.0.0.1:5432 as nifty_collector",
    dbname=REQUIRED_DBNAME,
    host=REQUIRED_HOST,
    port=REQUIRED_PORT,
    user=REQUIRED_USER,
)

NO_OPS_CONNECTOR_MESSAGE = (
    "no verified NIFTY operational connector configured; "
    "refusing DB_* / get_connection fallback"
)


class NiftyOpsTargetError(DbTargetError):
    """Raised when the requested target is not the approved nifty_market_ops ops path."""


def require_nifty_ops_dsn(environ: Mapping[str, str] | None = None) -> str:
    """Return ``NIFTY_OPS_DSN`` or refuse. Does not log or echo the value."""
    source = os.environ if environ is None else environ
    try:
        return require_dsn(source, NIFTY_OPS_DSN_ENV)
    except DbTargetError as exc:
        raise NiftyOpsTargetError(str(exc)) from None


def check_nifty_ops_dsn_target(dsn: str) -> None:
    """Refuse any DSN that does not explicitly name the approved ops target. Opens no connection."""
    try:
        validate_dsn_target(dsn, NIFTY_OPS_TARGET, source=NIFTY_OPS_DSN_ENV)
    except DbTargetError as exc:
        raise NiftyOpsTargetError(str(exc)) from None


def connect_nifty_ops(
    environ: Mapping[str, str] | None = None,
    *,
    connect_timeout_seconds: int = DEFAULT_CONNECT_TIMEOUT_SECONDS,
    autocommit: bool = False,
) -> psycopg.Connection:
    """Return a verified connection to nifty_market_ops as nifty_collector, or raise.

    Defaults to ``autocommit=False`` for transactional collector persistence and reconciliation.
    Readiness probes may pass ``autocommit=True``. ``environ`` defaults to ``os.environ``.
    No other configuration source is consulted.
    """
    source = os.environ if environ is None else environ
    try:
        dsn = require_dsn(source, NIFTY_OPS_DSN_ENV)
        return connect_verified(
            dsn,
            NIFTY_OPS_TARGET,
            connect_timeout_seconds=connect_timeout_seconds,
            source=NIFTY_OPS_DSN_ENV,
            autocommit=autocommit,
        )
    except DbTargetError as exc:
        raise NiftyOpsTargetError(str(exc)) from None


def nifty_ops_connect_factory(*, autocommit: bool = False):
    """Return a zero-arg connector bound to process ``NIFTY_OPS_DSN`` (no credential capture)."""

    def _connect() -> psycopg.Connection:
        return connect_nifty_ops(autocommit=autocommit)

    return _connect
