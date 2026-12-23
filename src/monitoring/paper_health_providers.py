"""Production health providers for the NIFTY paper runner's feed gate (L10.4.4).

This module connects the three health signals that ``PaperRunnerFeedGate`` needs, using the
existing components rather than new health logic:

- collector health: the collector's own JSONL status log, read through the existing
  ``SubprocessCollectorRunner.latest_status_summary`` reader (its ``start`` is never called here,
  so this module never launches or stops a collector);
- Kite authentication: a probe over an injected ``KiteAuthService`` (``verify_stored_session``);
  failures are reduced to a boolean and never carry exception text, which may contain tokens;
- database: ``SELECT 1`` on the runner's own connection, so there is one connection and one
  source of truth.

The production calendar is loaded from ``config/nse_calendar.json`` and is never substituted.

Known production facts recorded here (see the L10.4.4 report):
- The collector writes reconciliation fields FLAT at the top level of its status summary
  (``caught_up``, ``session_expired``, ``reconciliation_enabled``). The L10.3 monitor reads them
  from a nested ``reconciliation`` dict. ``normalise_collector_summary`` bridges that shape here,
  so the frozen L10.3 monitor is not modified. Without the bridge, production reconciliation would
  always look incomplete and the gate would fail closed for every observation.
- The status log carries no write timestamp. Collector liveness is therefore taken from the status
  file's modification time against the assessment time, bounded by
  ``COLLECTOR_STATUS_MAX_AGE_SECONDS``. A missing or stale file means the collector is not alive.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from src.market_data.calendar import DEFAULT_CALENDAR_PATH, NseMarketCalendar
from src.monitoring.alerts import AlertManager
from src.monitoring.health import OperationalFeedMonitor, OperationalHealthThresholds
from src.monitoring.paper_feed_gate import PaperRunnerFeedGate
from src.monitoring.recovery import SubprocessCollectorRunner

# The collector status interval defaults to 15 s (SubprocessCollectorRunner) and 30 s in the
# collector CLI. A status file older than this is treated as a stopped collector.
COLLECTOR_STATUS_MAX_AGE_SECONDS = 90

_RECONCILIATION_FLAT_KEYS = ("caught_up", "session_expired", "reconciliation_enabled")


def normalise_collector_summary(summary: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a copy whose reconciliation fields are also present in the nested shape the monitor reads.

    If the summary already has a ``reconciliation`` dict, it is left as written. If it has none of the
    flat reconciliation keys either, no reconciliation dict is added, and the monitor treats the
    reconciliation as incomplete (fail closed).
    """
    if summary is None:
        return None
    out = dict(summary)
    if isinstance(out.get("reconciliation"), dict):
        return out
    if any(key in out for key in _RECONCILIATION_FLAT_KEYS):
        out["reconciliation"] = {
            "enabled": bool(out.get("reconciliation_enabled", False)),
            "caught_up": bool(out.get("caught_up", False)),
            "session_expired": bool(out.get("session_expired", False)),
        }
    return out


class CollectorStatusProvider:
    """Collector summary and liveness for the given assessment time. Read-only."""

    def __init__(
        self,
        status_log_path: str | Path,
        *,
        calendar_path: str | Path = DEFAULT_CALENDAR_PATH,
        stale_seconds: int = 15,
        max_status_age_seconds: int = COLLECTOR_STATUS_MAX_AGE_SECONDS,
    ) -> None:
        self._path = Path(status_log_path)
        self._max_age = max_status_age_seconds
        # Reuse the existing reader. Its start()/stop() are never called from this provider.
        self._reader = SubprocessCollectorRunner(
            status_log_path=self._path, calendar_path=calendar_path, stale_seconds=stale_seconds,
        )

    def __call__(self, at: datetime) -> tuple[dict[str, Any] | None, bool]:
        summary = normalise_collector_summary(self._reader.latest_status_summary())
        return summary, self._alive(at)

    def _alive(self, at: datetime) -> bool:
        try:
            modified = self._path.stat().st_mtime
        except OSError:
            return False
        age = at.timestamp() - modified
        return 0 <= age <= self._max_age


KITE_AUTH_PROBE_TIMEOUT_SECONDS = 10.0
KITE_AUTH_VALID_TTL_SECONDS = 300.0
KITE_AUTH_INVALID_TTL_SECONDS = 30.0


class _ProbeAttempt:
    """One verification running in a daemon thread. Records only a boolean outcome."""

    def __init__(self, auth_service: Any) -> None:
        self.ok = False
        self.thread = threading.Thread(target=self._run, args=(auth_service,), daemon=True)

    def _run(self, auth_service: Any) -> None:
        try:
            auth_service.verify_stored_session()
            self.ok = True
        except Exception:
            self.ok = False  # exception text may contain tokens: it is discarded


class KiteAuthProbe:
    """Bounded, cached probe of the stored Kite session. Never raises; returns a boolean only.

    - Each verification runs in a daemon thread and is waited on for at most ``timeout_seconds``.
      A verification that does not finish in time reads as invalid (fail closed).
    - Results are cached: a valid session for ``valid_ttl_seconds``, an invalid one for
      ``invalid_ttl_seconds``. The gate calls the probe on every observation, so this bounds the
      number of Kite profile requests.
    - At most one verification is in flight. If the previous one has not returned, no new request
      is started; the probe reads as invalid until it returns.
    """

    def __init__(
        self,
        auth_service: Any,
        *,
        timeout_seconds: float = KITE_AUTH_PROBE_TIMEOUT_SECONDS,
        valid_ttl_seconds: float = KITE_AUTH_VALID_TTL_SECONDS,
        invalid_ttl_seconds: float = KITE_AUTH_INVALID_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if timeout_seconds <= 0 or valid_ttl_seconds < 0 or invalid_ttl_seconds < 0:
            raise ValueError("probe timeout must be positive and TTLs must be non-negative")
        self._auth = auth_service
        self._timeout = float(timeout_seconds)
        self._valid_ttl = float(valid_ttl_seconds)
        self._invalid_ttl = float(invalid_ttl_seconds)
        self._clock = clock
        self._lock = threading.Lock()
        self._cached: bool | None = None
        self._cached_at: float | None = None
        self._inflight: _ProbeAttempt | None = None
        self.verifications_started = 0

    def __call__(self) -> bool:
        with self._lock:
            now = self._clock()
            if self._cached is not None:
                ttl = self._valid_ttl if self._cached else self._invalid_ttl
                if now - self._cached_at < ttl:
                    return self._cached
            if self._inflight is not None and self._inflight.thread.is_alive():
                return self._store(False, now)  # previous request still hung: start no new one
            attempt = _ProbeAttempt(self._auth)
            self.verifications_started += 1
            attempt.thread.start()
            attempt.thread.join(self._timeout)
            if attempt.thread.is_alive():
                self._inflight = attempt
                return self._store(False, now)
            self._inflight = None
            return self._store(bool(attempt.ok), now)

    def _store(self, value: bool, now: float) -> bool:
        self._cached = value
        self._cached_at = now
        return value


def kite_auth_probe(
    auth_service: Any,
    *,
    timeout_seconds: float = KITE_AUTH_PROBE_TIMEOUT_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> KiteAuthProbe:
    """Bounded, cached boolean probe over the stored Kite session (see KiteAuthProbe)."""
    return KiteAuthProbe(auth_service, timeout_seconds=timeout_seconds, clock=clock)


def database_probe(connection: Any) -> Callable[[], bool]:
    """Boolean probe on the runner's own connection. Any failure reads as unavailable."""

    def probe() -> bool:
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
                return cur.fetchone() == (1,)
        except Exception:
            return False

    return probe


def build_paper_feed_gate(
    *,
    connection: Any,
    status_log_path: str | Path,
    auth_service: Any,
    calendar_path: str | Path = DEFAULT_CALENDAR_PATH,
    stale_seconds: int = 15,
    alert_manager: AlertManager | None = None,
    auth_probe_timeout_seconds: float = KITE_AUTH_PROBE_TIMEOUT_SECONDS,
) -> PaperRunnerFeedGate:
    """Assemble the production feed gate. Raises if the calendar cannot be loaded (fail closed)."""
    calendar = NseMarketCalendar.from_json_file(Path(calendar_path))
    monitor = OperationalFeedMonitor(
        calendar=calendar,
        thresholds=OperationalHealthThresholds(tick_stale_after_seconds=stale_seconds),
        alert_manager=alert_manager or AlertManager(),
        db_probe=database_probe(connection),
        auth_probe=kite_auth_probe(auth_service, timeout_seconds=auth_probe_timeout_seconds),
    )
    provider = CollectorStatusProvider(
        status_log_path, calendar_path=calendar_path, stale_seconds=stale_seconds,
    )
    return PaperRunnerFeedGate(calendar=calendar, monitor=monitor, collector_provider=provider)
