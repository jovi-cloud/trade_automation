"""M10D OPS measurement and reporting.

NSE/SEBI Threshold Order Per Second is represented as 10 order operations per
second per exchange/segment. Locally refused requests are recorded and are not
counted as exchange order operations. Live mutation remains disabled, so a
production snapshot currently reports zero broker-confirmed operations.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

KIND_REQUEST = "ORDER_REQUEST"
KIND_LOCAL_REFUSAL = "LOCAL_REFUSAL"
KIND_SUBMISSION = "ACTUAL_SUBMISSION"
KIND_MODIFICATION = "MODIFICATION"
KIND_CANCELLATION = "CANCELLATION"
KIND_REJECTION = "REJECTED_REQUEST"
KIND_RETRY = "RETRY"
KIND_DUPLICATE = "DUPLICATE_REQUEST"
KIND_BROKER_CONFIRMED = "BROKER_CONFIRMED_OPERATION"

EXCHANGE_OPS_KINDS = frozenset(
    {KIND_SUBMISSION, KIND_MODIFICATION, KIND_CANCELLATION, KIND_BROKER_CONFIRMED}
)
CLIENT_LIMIT_OPS = 5
EXCHANGE_THRESHOLD_OPS = 10
ROLLING_WINDOW_SECONDS = 1.0


@dataclass
class OpsEvent:
    kind: str
    occurred_at: datetime
    correlation_id: str
    exchange: str = "NFO"
    provenance: str = "SYNTHETIC"
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "occurred_at": self.occurred_at.astimezone(timezone.utc).isoformat(),
            "correlation_id": self.correlation_id,
            "exchange": self.exchange,
            "provenance": self.provenance,
            "detail": self.detail,
            "counts_as_exchange_ops": self.kind in EXCHANGE_OPS_KINDS,
        }


@dataclass
class OpsMonitor:
    events: list[OpsEvent] = field(default_factory=list)
    client_limit_ops: int = CLIENT_LIMIT_OPS
    exchange_threshold_ops: int = EXCHANGE_THRESHOLD_OPS
    rolling_window_seconds: float = ROLLING_WINDOW_SECONDS
    configuration_provenance: str = (
        "src/compliance/rate_control.py client 5 OPS; NSE TOPS 10; "
        "threshold is not an exemption from other requirements"
    )

    def record(
        self,
        kind: str,
        *,
        now: datetime,
        correlation_id: str,
        exchange: str = "NFO",
        provenance: str = "SYNTHETIC",
        detail: str = "",
    ) -> OpsEvent:
        if now.tzinfo is None:
            raise ValueError("ops_timestamp_must_be_aware")
        event = OpsEvent(
            kind=str(kind),
            occurred_at=now,
            correlation_id=str(correlation_id),
            exchange=str(exchange),
            provenance=str(provenance),
            detail=str(detail),
        )
        self.events.append(event)
        return event

    def _ops_events(self) -> list[OpsEvent]:
        return [item for item in self.events if item.kind in EXCHANGE_OPS_KINDS]

    def current_ops(self, now: datetime) -> int:
        window_start = now - timedelta(seconds=self.rolling_window_seconds)
        return sum(1 for item in self._ops_events() if window_start < item.occurred_at <= now)

    def daily_totals(self, now: datetime) -> dict[str, int]:
        day = now.astimezone(IST).date()
        totals = {
            "order_requests": 0,
            "local_refusals": 0,
            "actual_submissions": 0,
            "modifications": 0,
            "cancellations": 0,
            "rejected_requests": 0,
            "retries": 0,
            "duplicate_requests": 0,
            "broker_confirmed_operations": 0,
            "exchange_ops": 0,
        }
        mapping = {
            KIND_REQUEST: "order_requests",
            KIND_LOCAL_REFUSAL: "local_refusals",
            KIND_SUBMISSION: "actual_submissions",
            KIND_MODIFICATION: "modifications",
            KIND_CANCELLATION: "cancellations",
            KIND_REJECTION: "rejected_requests",
            KIND_RETRY: "retries",
            KIND_DUPLICATE: "duplicate_requests",
            KIND_BROKER_CONFIRMED: "broker_confirmed_operations",
        }
        for item in self.events:
            if item.occurred_at.astimezone(IST).date() != day:
                continue
            key = mapping.get(item.kind)
            if key:
                totals[key] += 1
            if item.kind in EXCHANGE_OPS_KINDS:
                totals["exchange_ops"] += 1
        return totals

    def snapshot(self, now: datetime) -> dict[str, Any]:
        current = self.current_ops(now)
        daily = self.daily_totals(now)
        warnings: list[str] = []
        breaches: list[str] = []
        if current >= self.client_limit_ops:
            warnings.append("client_limit_5_ops")
        if current >= self.exchange_threshold_ops:
            breaches.append("exchange_threshold_10_ops")
        return {
            "as_of": now.astimezone(timezone.utc).isoformat(),
            "current_ops": current,
            "rolling_window_seconds": self.rolling_window_seconds,
            "daily_totals": daily,
            "threshold_warnings": warnings,
            "breach_events": breaches,
            "client_limit_ops": self.client_limit_ops,
            "exchange_threshold_ops": self.exchange_threshold_ops,
            "ops_up_to_10_requires_registration": False,
            "ops_above_10_requires_exchange_registration": True,
            "threshold_is_not_exemption": True,
            "local_refusal_counts_as_exchange_ops": False,
            "audit_records": [item.to_dict() for item in self.events],
            "configuration_provenance": self.configuration_provenance,
            "live_mutation_disabled": True,
        }


def empty_production_ops_snapshot(now: datetime | None = None) -> dict[str, Any]:
    stamp = now or datetime.now(timezone.utc)
    return OpsMonitor().snapshot(stamp)
