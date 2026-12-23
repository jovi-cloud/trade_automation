"""Real reconciliation and collector health for the desk.

Reads existing status interfaces only; nothing here reimplements D4 reconciliation logic:
- reconciler.status() -> ReconciliationStatus  (src/integrations/kite/reconciler.py)
- collector status JSONL written by collector_cli  (src/integrations/kite/collector_cli.py)
- collector process liveness via an injected callable (SubprocessCollectorRunner.is_alive)

Rules:
- Missing, incomplete or unreadable evidence is UNKNOWN. UNKNOWN is never reported as HEALTHY.
- Collector status records carry no timestamp. Evidence is dated by observation: the time this
  source first saw a record appended to the file. A record that was already in the file when
  observation began is not dated and is not evidence. Observation lags the real write by at most
  one poll interval, so an age reported here is an upper bound on the true age.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

CRITICAL = "CRITICAL"
WARNING = "WARNING"

HEALTHY = "HEALTHY"
DEGRADED = "DEGRADED"
UNKNOWN = "UNKNOWN"

STATUS_EVENT = "status"
FINAL_EVENT = "final_status"

_TAIL_BYTES = 65536
_BASE_STATUS_KEYS = (
    "persistence_enabled",
    "backpressure_active",
    "dropped_ticks",
    "backpressure_dropped_ticks",
)
_PERSISTENCE_KEYS = ("persistence_healthy", "unpersisted_candles", "capacity_exhausted", "overflow_events")
_REQUIRED_RECON_FIELDS = (
    "reconcile_healthy",
    "session_expired",
    "capacity_exhausted",
    "pending_windows",
    "retry_pending_windows",
    "in_flight_windows",
    "failed_windows",
    "reconcile_errors",
    "historical_api_calls_failed",
    "caught_up",
    "startup_scan_pending",
    "unresolved_gap_windows",
    "unresolved_missing_bars",
    "exhausted_gap_windows",
    "calendar_coverage_unknown",
)


@dataclass(frozen=True)
class Alert:
    severity: str
    code: str
    detail: str


@dataclass(frozen=True)
class CollectorRecord:
    event: str | None
    status: dict[str, Any] | None
    observed_at: datetime | None
    process: str
    missing: bool = False


def _state_from(alerts: list[Alert] | tuple[Alert, ...], unknown: bool) -> str:
    if any(a.severity == CRITICAL for a in alerts):
        return CRITICAL
    if unknown:
        return UNKNOWN
    if any(a.severity == WARNING for a in alerts):
        return DEGRADED
    return HEALTHY


# --------------------------------------------------------------------------- reconciliation


@dataclass(frozen=True)
class ReconciliationView:
    state: str
    caught_up: bool | None
    pending_windows: int | None
    retry_pending_windows: int | None
    in_flight_windows: int | None
    failed_windows: int | None
    unresolved_gap_windows: int | None
    unresolved_missing_bars: int | None
    exhausted_gap_windows: int | None
    session_expired: bool | None
    capacity_exhausted: bool | None
    alerts: tuple[Alert, ...]


def _unknown_reconciliation(code: str, detail: str) -> ReconciliationView:
    return ReconciliationView(
        state=UNKNOWN, caught_up=None, pending_windows=None, retry_pending_windows=None,
        in_flight_windows=None, failed_windows=None, unresolved_gap_windows=None,
        unresolved_missing_bars=None, exhausted_gap_windows=None, session_expired=None,
        capacity_exhausted=None, alerts=(Alert(WARNING, code, detail),),
    )


def reconciliation_view(source: Any) -> ReconciliationView:
    """Classify the reconciler's own status() output. Any failure to read it is UNKNOWN."""
    if source is None:
        return _unknown_reconciliation("RECONCILIATION_SOURCE_MISSING", "no reconciliation status source is configured")
    try:
        status = source.status()
    except Exception as exc:  # noqa: BLE001 - an unreadable status is UNKNOWN, never healthy
        return _unknown_reconciliation("RECONCILIATION_STATUS_UNAVAILABLE", f"status() raised {type(exc).__name__}")
    if status is None:
        return _unknown_reconciliation("RECONCILIATION_STATUS_UNAVAILABLE", "status() returned no data")

    values = {name: getattr(status, name, None) for name in _REQUIRED_RECON_FIELDS}
    missing = [name for name, value in values.items() if value is None]
    if missing:
        return _unknown_reconciliation("RECONCILIATION_STATUS_INCOMPLETE", "missing: " + ", ".join(missing))

    v = values
    if v["calendar_coverage_unknown"]:
        return _unknown_reconciliation("RECON_CALENDAR_COVERAGE_UNKNOWN",
                                       "requested dates are outside verified NSE calendar coverage or no calendar is loaded")
    alerts: list[Alert] = []
    if v["session_expired"]:
        alerts.append(Alert(CRITICAL, "RECON_SESSION_EXPIRED",
                            "Kite session expired: historical gaps cannot be backfilled until re-authentication"))
    if v["capacity_exhausted"]:
        alerts.append(Alert(CRITICAL, "RECON_CAPACITY_EXHAUSTED", "reconciliation capacity exhausted"))

    gap_bars = int(v["unresolved_missing_bars"])
    gap_windows = int(v["unresolved_gap_windows"])
    exhausted = int(v["exhausted_gap_windows"])
    if gap_bars > 0:
        severity = CRITICAL if exhausted > 0 else WARNING
        alerts.append(Alert(severity, "RECON_UNRESOLVED_GAPS",
                            f"{gap_bars} missing bar(s) in {gap_windows} window(s) unresolved; "
                            f"{exhausted} window(s) exhausted retries"))

    failed = int(v["failed_windows"])
    if failed > 0 and not v["session_expired"]:
        alerts.append(Alert(WARNING, "RECON_PARKED_WINDOWS", f"{failed} parked window(s) need attention"))
    if not v["reconcile_healthy"]:
        last_error = getattr(status, "last_reconcile_error", None)
        suffix = f": {str(last_error)[:160]}" if last_error else ""
        alerts.append(Alert(WARNING, "RECON_UNHEALTHY", f"reconciliation reports unhealthy{suffix}"))
    if int(v["reconcile_errors"]) > 0:
        alerts.append(Alert(WARNING, "RECON_ERRORS", f"{int(v['reconcile_errors'])} reconciliation error(s)"))
    if int(v["historical_api_calls_failed"]) > 0:
        alerts.append(Alert(WARNING, "RECON_API_FAILURES",
                            f"{int(v['historical_api_calls_failed'])} failed historical API call(s)"))
    if int(v["retry_pending_windows"]) > 0:
        alerts.append(Alert(WARNING, "RECON_RETRY_PENDING", f"{int(v['retry_pending_windows'])} window(s) awaiting retry"))
    if int(v["pending_windows"]) > 0:
        alerts.append(Alert(WARNING, "RECON_PENDING_WINDOWS", f"{int(v['pending_windows'])} window(s) pending"))
    if v["startup_scan_pending"]:
        alerts.append(Alert(WARNING, "RECON_STARTUP_SCAN_PENDING", "startup reconciliation scan not yet complete"))
    if not v["caught_up"] and not alerts:
        alerts.append(Alert(WARNING, "RECON_NOT_CAUGHT_UP", "reconciliation has not confirmed catch-up"))

    return ReconciliationView(
        state=_state_from(alerts, unknown=False),
        caught_up=bool(v["caught_up"]),
        pending_windows=int(v["pending_windows"]),
        retry_pending_windows=int(v["retry_pending_windows"]),
        in_flight_windows=int(v["in_flight_windows"]),
        failed_windows=failed,
        unresolved_gap_windows=gap_windows,
        unresolved_missing_bars=gap_bars,
        exhausted_gap_windows=exhausted,
        session_expired=bool(v["session_expired"]),
        capacity_exhausted=bool(v["capacity_exhausted"]),
        alerts=tuple(alerts),
    )


# --------------------------------------------------------------------------- collector


@dataclass(frozen=True)
class CollectorView:
    state: str
    process: str            # ALIVE / DOWN / UNKNOWN
    evidence: str           # FRESH / STALE / UNDATED / NONE / UNBOUNDED / EXITED
    evidence_age_seconds: float | None
    exit_code: int | None
    exit_reasons: tuple[str, ...]
    persistence_healthy: bool | None
    unpersisted_candles: int | None
    backpressure_active: bool | None
    dropped_ticks: int | None
    shutdown_clean: bool | None
    alerts: tuple[Alert, ...]


def _unknown_collector(code: str, detail: str) -> CollectorView:
    return CollectorView(
        state=UNKNOWN, process="UNKNOWN", evidence="NONE", evidence_age_seconds=None,
        exit_code=None, exit_reasons=(), persistence_healthy=None, unpersisted_candles=None,
        backpressure_active=None, dropped_ticks=None, shutdown_clean=None,
        alerts=(Alert(WARNING, code, detail),),
    )


def _read_newest_record(path: Path, size: int) -> tuple[int, str, dict[str, Any]] | None:
    """The newest complete line, if it is a status record. Anything else is not evidence."""
    start = max(0, size - _TAIL_BYTES)
    try:
        with path.open("rb") as handle:
            handle.seek(start)
            data = handle.read(size - start)
    except OSError:
        return None
    last_newline = data.rfind(b"\n")
    if last_newline < 0:
        return None
    end_offset = start + last_newline + 1
    lines = [line for line in data[: last_newline + 1].split(b"\n")[:-1] if line.strip()]
    if not lines:
        return None
    try:
        payload = json.loads(lines[-1].decode("utf-8", errors="replace"))
    except ValueError:
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("status"), dict):
        return None
    return end_offset, str(payload.get("event")), payload["status"]


class CollectorStatusSource:
    """Reads collector status evidence and process liveness for the desk.

    Call observe(now) on each desk poll. The source dates a record by when it first sees new
    bytes that complete a status line; it never trusts timestamps inside the record.
    """

    def __init__(
        self,
        *,
        status_log_path: str | Path,
        process_alive=None,
    ) -> None:
        self._path = Path(status_log_path)
        self._process_alive = process_alive
        self._missing = False
        self._last_size: int | None = None
        self._record_end = 0
        self._record_event: str | None = None
        self._record_status: dict[str, Any] | None = None
        self._observed_at: datetime | None = None

    # -- evidence tracking ------------------------------------------------------

    def _forget(self) -> None:
        self._record_end = 0
        self._record_event = None
        self._record_status = None
        self._observed_at = None

    def _ingest(self, now: datetime) -> None:
        try:
            size: int | None = self._path.stat().st_size
        except OSError:
            size = None
        if size is None:
            # Not present: anything that appears later is new content.
            self._missing = True
            self._forget()
            self._last_size = 0
            self._record_end = 0
            return
        self._missing = False
        if self._last_size is None or size < self._last_size:
            # First sight, or truncation/rotation: existing content is present but not dated.
            self._forget()
            self._last_size = size
            self._record_end = size
            return
        if size > self._last_size:
            newest = _read_newest_record(self._path, size)
            self._last_size = size
            if newest is not None and newest[0] > self._record_end:
                self._record_end, self._record_event, self._record_status = newest
                self._observed_at = now

    def _process_state(self) -> str:
        if self._process_alive is None:
            return "UNKNOWN"
        try:
            return "ALIVE" if bool(self._process_alive()) else "DOWN"
        except Exception:  # noqa: BLE001 - liveness that cannot be read is UNKNOWN
            return "UNKNOWN"

    def latest_record(self, now: datetime) -> CollectorRecord:
        """Newest status record this source has dated, with process liveness, at `now`.

        ``status`` and ``observed_at`` are None until a record is written after this source first
        looked (content present at first sight, a missing log or a truncation is not evidence).
        """
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        self._ingest(now)
        return self.peek_record()

    def peek_record(self) -> CollectorRecord:
        """As latest_record, without reading the log again (the last observe() result)."""
        dated = not self._missing and self._observed_at is not None
        return CollectorRecord(
            event=self._record_event if dated else None,
            status=dict(self._record_status) if dated and self._record_status is not None else None,
            observed_at=self._observed_at if dated else None,
            process=self._process_state(),
            missing=self._missing,
        )

    # -- classification ---------------------------------------------------------

    def observe(self, now: datetime, *, max_age_seconds: int | None) -> CollectorView:
        """Classify collector health at `now`. max_age_seconds is the owner-controlled evidence bound.

        None (not configured) makes evidence UNBOUNDED, which is UNKNOWN. Nothing is defaulted.
        """
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        if max_age_seconds is not None and (isinstance(max_age_seconds, bool)
                                            or not isinstance(max_age_seconds, int) or max_age_seconds <= 0):
            raise ValueError("max_age_seconds must be a positive int when set")
        self._ingest(now)
        process = self._process_state()
        event = self._record_event

        age: float | None = None
        if self._observed_at is not None and not self._missing:
            age = round((now - self._observed_at).total_seconds(), 3)

        if self._missing:
            evidence = "NONE"
        elif self._observed_at is None or (age is not None and age < 0):
            evidence = "UNDATED"
        elif event == FINAL_EVENT:
            evidence = "EXITED"
        elif max_age_seconds is None:
            evidence = "UNBOUNDED"
        else:
            evidence = "FRESH" if age <= max_age_seconds else "STALE"

        alerts: list[Alert] = []
        unknown = False
        record_fields: dict[str, Any] = {}

        if process == "DOWN" and evidence != "EXITED":
            alerts.append(Alert(CRITICAL, "COLLECTOR_DOWN", "collector process is not running"))
        elif process == "UNKNOWN":
            alerts.append(Alert(WARNING, "COLLECTOR_PROCESS_UNKNOWN", "collector process liveness is unavailable"))
            unknown = True
        if process == "ALIVE" and evidence == "EXITED":
            alerts.append(Alert(WARNING, "COLLECTOR_STATUS_CONFLICT",
                                "process is alive but the newest record is a final exit record"))
            unknown = True

        if evidence in ("FRESH", "EXITED") and not (process == "DOWN" and evidence == "FRESH") \
                and not (process == "ALIVE" and evidence == "EXITED"):
            field_alerts, field_unknown = self._evaluate_record(self._record_status or {}, evidence, record_fields)
            alerts.extend(field_alerts)
            unknown = unknown or field_unknown
        elif evidence == "STALE":
            alerts.append(Alert(WARNING, "COLLECTOR_STATUS_STALE",
                                f"newest collector status is {age:.0f}s old (bound {max_age_seconds}s)"))
            unknown = True
        elif evidence == "UNDATED":
            alerts.append(Alert(WARNING, "COLLECTOR_STATUS_UNDATED",
                                "no collector status observed since the desk started; existing records are not evidence"))
            unknown = True
        elif evidence == "NONE":
            alerts.append(Alert(WARNING, "COLLECTOR_STATUS_MISSING", "collector status log not found"))
            unknown = True
        elif evidence == "UNBOUNDED":
            alerts.append(Alert(WARNING, "COLLECTOR_FRESHNESS_UNCONFIGURED",
                                "no maximum evidence age configured; collector status cannot be trusted"))
            unknown = True

        use_record = evidence in ("FRESH", "EXITED")
        return CollectorView(
            state=_state_from(alerts, unknown),
            process=process,
            evidence=evidence,
            evidence_age_seconds=age if evidence not in ("NONE", "UNDATED") else None,
            exit_code=record_fields.get("exit_code") if use_record else None,
            exit_reasons=tuple(record_fields.get("exit_reasons") or ()) if use_record else (),
            persistence_healthy=record_fields.get("persistence_healthy") if use_record else None,
            unpersisted_candles=record_fields.get("unpersisted_candles") if use_record else None,
            backpressure_active=record_fields.get("backpressure_active") if use_record else None,
            dropped_ticks=record_fields.get("dropped_ticks") if use_record else None,
            shutdown_clean=record_fields.get("shutdown_clean") if use_record else None,
            alerts=tuple(alerts),
        )

    @staticmethod
    def _evaluate_record(record: dict[str, Any], evidence: str, out: dict[str, Any]) -> tuple[list[Alert], bool]:
        alerts: list[Alert] = []
        required = list(_BASE_STATUS_KEYS)
        if evidence == "EXITED":
            required.append("exit_code")
        if record.get("persistence_enabled") is True:
            required.extend(_PERSISTENCE_KEYS)
        missing = [key for key in required if key not in record]
        if missing:
            alerts.append(Alert(WARNING, "COLLECTOR_STATUS_INCOMPLETE", "record lacks: " + ", ".join(missing)))
            return alerts, True

        out.update({
            "persistence_healthy": record.get("persistence_healthy"),
            "unpersisted_candles": record.get("unpersisted_candles"),
            "backpressure_active": bool(record["backpressure_active"]),
            "dropped_ticks": int(record["dropped_ticks"]),
            "shutdown_clean": record.get("shutdown_clean"),
            "exit_code": record.get("exit_code"),
            "exit_reasons": record.get("exit_reasons") or [],
        })
        unknown = False

        if record["persistence_enabled"] is True:
            persistence_healthy = record["persistence_healthy"]
            if persistence_healthy is None:
                unknown = True
                alerts.append(Alert(WARNING, "COLLECTOR_STATUS_INCOMPLETE", "persistence health is not reported"))
            unpersisted = int(record["unpersisted_candles"] or 0)
            capacity = bool(record["capacity_exhausted"])
            if persistence_healthy is False or capacity or unpersisted > 0:
                parts = [f"{unpersisted} candle(s) unpersisted"]
                if capacity:
                    parts.append("capacity exhausted")
                last_error = record.get("last_persistence_error")
                if last_error:
                    parts.append(str(last_error)[:160])
                alerts.append(Alert(CRITICAL, "PERSISTENCE_FAILURE", "; ".join(parts)))
            elif int(record["overflow_events"] or 0) > 0:
                alerts.append(Alert(WARNING, "PERSISTENCE_OVERFLOW",
                                    f"{int(record['overflow_events'])} persistence overflow event(s)"))
        else:
            alerts.append(Alert(WARNING, "PERSISTENCE_DISABLED", "collector is running without persistence"))

        if record["backpressure_active"]:
            alerts.append(Alert(WARNING, "BACKPRESSURE_ACTIVE", "collector backpressure is active"))
        dropped = int(record["dropped_ticks"]) + int(record["backpressure_dropped_ticks"] or 0)
        if dropped > 0:
            alerts.append(Alert(WARNING, "DROPPED_TICKS", f"{dropped} tick(s) dropped"))

        if evidence == "EXITED":
            code = record["exit_code"]
            reasons = record.get("exit_reasons") or []
            if code is None:
                unknown = True
                alerts.append(Alert(WARNING, "COLLECTOR_STATUS_INCOMPLETE", "exit code is not reported"))
            elif int(code) != 0:
                alerts.append(Alert(CRITICAL, "COLLECTOR_EXIT_ERROR",
                                    f"exit code {int(code)}: {', '.join(map(str, reasons)) or 'no reason recorded'}"))
            else:
                alerts.append(Alert(CRITICAL, "COLLECTOR_DOWN", "collector exited cleanly and is not running"))
            if record.get("shutdown_clean") is False:
                alerts.append(Alert(WARNING, "COLLECTOR_SHUTDOWN_UNCLEAN", "collector shutdown was not clean"))

        return alerts, unknown


def collector_view_for(source: Any, now: datetime, *, max_age_seconds: int | None) -> CollectorView:
    """Collector health at `now`. A missing or failing source is UNKNOWN, never healthy."""
    if source is None:
        return _unknown_collector("COLLECTOR_SOURCE_MISSING", "no collector status source is configured")
    try:
        return source.observe(now, max_age_seconds=max_age_seconds)
    except Exception as exc:  # noqa: BLE001 - an unreadable collector status is UNKNOWN
        return _unknown_collector("COLLECTOR_STATUS_UNAVAILABLE", f"observe() raised {type(exc).__name__}")
