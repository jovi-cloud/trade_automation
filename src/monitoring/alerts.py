"""Reusable alert interface, structured local logging, and external adapter."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Any, Protocol

from src.integrations.kite.redact import redact_text
from src.market_data.session import IST

# Canonical L10.3 alert event types
ALERT_FEED_DISCONNECTED = "FEED_DISCONNECTED"
ALERT_FEED_STALE = "FEED_STALE"
ALERT_SESSION_EXPIRED = "SESSION_EXPIRED"
ALERT_COLLECTOR_RESTART_INITIATED = "COLLECTOR_RESTART_INITIATED"
ALERT_COLLECTOR_RECOVERY_SUCCEEDED = "COLLECTOR_RECOVERY_SUCCEEDED"
ALERT_RECOVERY_FAILED = "RECOVERY_FAILED"
ALERT_DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
ALERT_DATABASE_RECOVERED = "DATABASE_RECOVERED"
ALERT_DATA_RECONCILIATION_INCOMPLETE = "DATA_RECONCILIATION_INCOMPLETE"
ALERT_DATA_RECONCILIATION_RECOVERED = "DATA_RECONCILIATION_RECOVERED"
ALERT_MARKET_SESSION_OPENED = "MARKET_SESSION_OPENED"
ALERT_MARKET_SESSION_CLOSED = "MARKET_SESSION_CLOSED"

SEVERITY_INFO = "INFO"
SEVERITY_WARNING = "WARNING"
SEVERITY_CRITICAL = "CRITICAL"


@dataclass(frozen=True)
class AlertEvent:
    """Immutable operational alert event."""

    event_type: str
    severity: str
    message: str
    occurred_at: datetime
    source: str = "nifty_monitoring"
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AlertDeliveryResult:
    """Explicit result from an alert sink (never fabricates external delivery)."""

    sink_name: str
    delivered: bool
    reason: str


class AlertSink(Protocol):
    """Protocol for alert delivery backends."""

    def send(self, event: AlertEvent) -> AlertDeliveryResult:
        """Deliver one alert event and report explicit delivery status."""


class StructuredLogAlertSink:
    """Delivers structured alert records to standard Python logging."""

    def __init__(
        self,
        logger_name: str = "ai_trading_desk.alerts",
        *,
        secrets: tuple[str, ...] = (),
    ) -> None:
        self._logger = logging.getLogger(logger_name)
        self._secrets = tuple(s for s in secrets if s)

    def send(self, event: AlertEvent) -> AlertDeliveryResult:
        payload = json.dumps(
            {
                "event_type": event.event_type,
                "severity": event.severity,
                "occurred_at": event.occurred_at.astimezone(IST).isoformat(),
                "source": event.source,
                "message": event.message,
                "details": event.details,
            },
            sort_keys=True,
            default=str,
        )
        safe_payload = redact_text(payload, secrets=self._secrets)
        level = (
            logging.CRITICAL
            if event.severity == SEVERITY_CRITICAL
            else logging.WARNING
            if event.severity == SEVERITY_WARNING
            else logging.INFO
        )
        self._logger.log(level, safe_payload)
        return AlertDeliveryResult(
            sink_name="structured_log",
            delivered=True,
            reason="LOGGED",
        )


class JsonlAlertSink:
    """Appends redacted JSONL alert events to a local file."""

    def __init__(self, path: str | Path, *, secrets: tuple[str, ...] = ()) -> None:
        self._path = Path(path)
        self._secrets = tuple(s for s in secrets if s)

    def send(self, event: AlertEvent) -> AlertDeliveryResult:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {
                "event_type": event.event_type,
                "severity": event.severity,
                "occurred_at": event.occurred_at.astimezone(IST).isoformat(),
                "source": event.source,
                "message": event.message,
                "details": event.details,
            },
            sort_keys=True,
            default=str,
        )
        safe_line = redact_text(payload, secrets=self._secrets)
        with self._path.open("a", encoding="utf-8") as handle:
            handle.write(safe_line + "\n")
        return AlertDeliveryResult(
            sink_name="jsonl_file",
            delivered=True,
            reason="WRITTEN",
        )


class NullExternalAlertAdapter:
    """Explicit unconfigured external notification adapter.

    Never invents successful delivery when no external provider is configured.
    """

    def send(self, event: AlertEvent) -> AlertDeliveryResult:
        return AlertDeliveryResult(
            sink_name="external_adapter",
            delivered=False,
            reason="NO_EXTERNAL_PROVIDER_CONFIGURED",
        )


class AlertManager:
    """Dispatches operational alerts to configured sinks and retains recent history."""

    def __init__(
        self,
        sinks: tuple[AlertSink, ...] | list[AlertSink] | None = None,
        *,
        max_history: int = 200,
    ) -> None:
        self._sinks: tuple[AlertSink, ...] = (
            tuple(sinks) if sinks is not None else (StructuredLogAlertSink(),)
        )
        self._max_history = max_history
        self._history: list[AlertEvent] = []
        self._delivery_history: list[AlertDeliveryResult] = []

    def emit(
        self,
        *,
        event_type: str,
        severity: str,
        message: str,
        occurred_at: datetime,
        source: str = "nifty_monitoring",
        details: dict[str, Any] | None = None,
    ) -> tuple[AlertEvent, tuple[AlertDeliveryResult, ...]]:
        event = AlertEvent(
            event_type=event_type,
            severity=severity,
            message=message,
            occurred_at=occurred_at,
            source=source,
            details=dict(details or {}),
        )
        results = tuple(sink.send(event) for sink in self._sinks)
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history :]
        self._delivery_history.extend(results)
        if len(self._delivery_history) > self._max_history * max(1, len(self._sinks)):
            self._delivery_history = self._delivery_history[-(self._max_history * 2) :]
        return event, results

    @property
    def history(self) -> tuple[AlertEvent, ...]:
        return tuple(self._history)
