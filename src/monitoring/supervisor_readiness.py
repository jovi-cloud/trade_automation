"""Bounded database readiness for the collector supervisor (P0.3, hardened).

Readiness means: an owner-approved operational target exists, a connection to it opens within a bounded
wait, its server identity matches the target exactly, and ``SELECT 1`` answers. Missing configuration,
a refused identity, a timeout and an outage are reported with different reason codes.

Concurrency (single-flight): at most one connector call is outstanding per ``DatabaseReadiness``. A probe
that does not answer within its timeout is *abandoned*, not cancelled: its thread keeps running until the
connector returns, and its late result is discarded. While that thread is alive, further checks report
REASON_PROBE_IN_FLIGHT without starting another thread. A late success therefore never marks a later
attempt ready, and repeated timeouts never create more than one connector thread.

The owner-approved operational target is ``nifty_market_ops`` (M16.5). A verified connector that
reads only ``NIFTY_OPS_DSN`` must still be supplied; missing DSN or wrong identity fails closed.
Test targets such as ``paper_test`` are not operational targets. Nothing in this module reads ``.env``.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Callable

import psycopg

from src.monitoring.db_target import ApprovedTarget, DbTargetError, verify_connection_identity
from src.monitoring.nifty_ops_connection import NIFTY_OPS_TARGET

REASON_READY = "DB_READY"
REASON_NO_APPROVED_TARGET = "NO_APPROVED_TARGET"
REASON_NOT_CONNECTABLE = "TARGET_NOT_CONNECTABLE"
REASON_IDENTITY_REFUSED = "TARGET_IDENTITY_REFUSED"
REASON_DB_UNAVAILABLE = "DB_UNAVAILABLE"
REASON_PROBE_TIMEOUT = "DB_PROBE_TIMEOUT"
REASON_PROBE_IN_FLIGHT = "DB_PROBE_IN_FLIGHT"
REASON_MISSING_OPS_DSN = "MISSING_NIFTY_OPS_DSN"

MIN_PROBE_TIMEOUT_SECONDS = 0.5
MAX_PROBE_TIMEOUT_SECONDS = 60.0
DEFAULT_PROBE_TIMEOUT_SECONDS = 5.0
PROBE_THREAD_NAME = "supervisor-db-readiness"


@dataclass(frozen=True)
class Readiness:
    ready: bool
    reason_code: str
    detail: str = ""


def operational_target() -> ApprovedTarget | None:
    """The owner-approved operational NIFTY database target (nifty_market_ops / nifty_collector)."""
    return NIFTY_OPS_TARGET


def validate_probe_timeout(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("probe timeout must be a number of seconds")
    if not MIN_PROBE_TIMEOUT_SECONDS <= value <= MAX_PROBE_TIMEOUT_SECONDS:
        raise ValueError(
            f"probe timeout must be between {MIN_PROBE_TIMEOUT_SECONDS} and {MAX_PROBE_TIMEOUT_SECONDS} seconds"
        )
    return float(value)


class _Attempt:
    """One probe attempt. Only the thread that runs it writes ``outcome``; an abandoned attempt's write is never read."""

    def __init__(self) -> None:
        self.outcome: str | None = None


def _readiness_from(outcome: str | None) -> Readiness:
    if outcome == "ready":
        return Readiness(True, REASON_READY, "identity verified and SELECT 1 answered")
    kind, _, detail = (outcome or "unavailable:NoResult").partition(":")
    if kind == "refused":
        return Readiness(False, REASON_IDENTITY_REFUSED, detail)
    return Readiness(False, REASON_DB_UNAVAILABLE, f"connection failed ({detail})")


class DatabaseReadiness:
    """One bounded, single-flight readiness probe."""

    def __init__(
        self,
        *,
        target: ApprovedTarget | None,
        connect: Callable[[], psycopg.Connection] | None,
        timeout_seconds: float = DEFAULT_PROBE_TIMEOUT_SECONDS,
    ) -> None:
        self._target = target
        self._connect = connect
        self._timeout = validate_probe_timeout(timeout_seconds)
        self._state_lock = threading.Lock()
        self._inflight: threading.Thread | None = None

    def check(self) -> Readiness:
        if self._target is None:
            return Readiness(False, REASON_NO_APPROVED_TARGET,
                             "no owner-approved operational database target is configured")
        if self._connect is None:
            return Readiness(False, REASON_NOT_CONNECTABLE, "the approved target has no verified connector")

        with self._state_lock:
            if self._inflight is not None and self._inflight.is_alive():
                return Readiness(False, REASON_PROBE_IN_FLIGHT,
                                 "an earlier probe has not returned; no new connector thread was started")
            attempt = _Attempt()
            worker = threading.Thread(target=self._run_attempt, args=(attempt,),
                                      name=PROBE_THREAD_NAME, daemon=True)
            self._inflight = worker
            worker.start()

        worker.join(self._timeout)
        if worker.is_alive():
            # Abandoned, not cancelled: the connector call keeps running until it returns; its result is dropped.
            return Readiness(False, REASON_PROBE_TIMEOUT,
                             f"no answer within {self._timeout:g}s; the probe was abandoned, not cancelled")
        return _readiness_from(attempt.outcome)

    def outstanding_probe_threads(self) -> int:
        """Connector threads from this instance that are still running: never more than one."""
        with self._state_lock:
            return 1 if (self._inflight is not None and self._inflight.is_alive()) else 0

    def _run_attempt(self, attempt: _Attempt) -> None:
        try:
            self._probe_once()
            attempt.outcome = "ready"
        except DbTargetError as error:
            attempt.outcome = "refused:" + str(error)
        except Exception as error:  # noqa: BLE001 - class name only; no DSN or driver text
            attempt.outcome = "unavailable:" + type(error).__name__

    def _probe_once(self) -> None:
        conn = self._connect()
        try:
            verify_connection_identity(conn, self._target)
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                if cur.fetchone() is None:
                    raise psycopg.OperationalError("SELECT 1 returned no row")
        finally:
            conn.close()
