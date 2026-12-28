"""Fail-closed account snapshot management (M7).

Holds the current and last-successful broker-account observations. A stale
cached snapshot is never presented as current. Isolated tests never load
session files. Production composition uses the narrow read-only account gate
and remains fail-closed when the stored session is missing or expired.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Mapping

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, read_only_account_access_enabled
from src.execution.account_reconciliation import (
    RECON_UNAVAILABLE,
    AccountReconciliationReport,
    reconcile_account_records,
)
from src.execution.broker_account import (
    CONN_UNAVAILABLE,
    SOURCE_KITE_READ_ONLY,
    BrokerAccountError,
    BrokerAccountPort,
    BrokerAccountSnapshot,
)
from src.execution.execution_safety import DEFAULT_MARGIN_MAX_AGE_SECONDS

FRESH = "FRESH"
STALE = "STALE"
UNAVAILABLE = "UNAVAILABLE"


def mask_account_id(account_id: str) -> str:
    text = str(account_id or "").strip()
    if not text:
        return "UNAVAILABLE"
    if len(text) <= 4:
        return "*" * len(text)
    return f"{'*' * (len(text) - 4)}{text[-4:]}"


def _aware(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise BrokerAccountError("broker_account_timestamp_naive")
    return now


@dataclass(frozen=True)
class AccountObservation:
    connection_state: str
    source: str
    genuine: bool
    freshness: str
    reason: str
    current: BrokerAccountSnapshot | None
    last_successful: BrokerAccountSnapshot | None
    last_successful_freshness: str
    reconciliation: AccountReconciliationReport | None
    observed_at: datetime | None
    age_seconds: float | None
    identity_masked: str
    provider_health: str

    def to_public_dict(self) -> dict[str, Any]:
        """UI/API payload. Never includes credentials, tokens, or unmasked identity."""
        snap = self.current
        recon = None if self.reconciliation is None else self.reconciliation.to_dict()
        figures_ok = snap is not None and self.genuine and self.freshness == FRESH
        return {
            "connection_state": self.connection_state,
            "source": self.source,
            "genuine": bool(self.genuine and figures_ok),
            "freshness": self.freshness,
            "reason": self.reason,
            "provider_health": self.provider_health,
            "identity_masked": self.identity_masked if figures_ok else "UNAVAILABLE",
            "available_funds": None if not figures_ok else str(snap.available_funds),
            "available_margin": None if not figures_ok else str(snap.available_margin),
            "used_margin": None if not figures_ok else (None if snap.used_margin is None else str(snap.used_margin)),
            "realised_pnl": None if not figures_ok else (None if snap.realised_pnl is None else str(snap.realised_pnl)),
            "unrealised_pnl": None if not figures_ok else (None if snap.unrealised_pnl is None else str(snap.unrealised_pnl)),
            "positions": [] if not figures_ok else [dict(row) for row in snap.positions],
            "open_orders": [] if not figures_ok else [dict(row) for row in snap.open_orders],
            "observed_at": None if self.observed_at is None else self.observed_at.astimezone(timezone.utc).isoformat(),
            "age_seconds": self.age_seconds,
            "positions_verified": bool(figures_ok and snap.positions_verified),
            "orders_reconciled": bool(figures_ok and snap.orders_reconciled),
            "reconciliation": recon,
            "last_successful_present": self.last_successful is not None,
            "last_successful_freshness": self.last_successful_freshness,
            "live_broker_auth_enabled": bool(LIVE_BROKER_AUTH_ENABLED),
            "read_only_account_access_enabled": bool(read_only_account_access_enabled()),
            "figures_display": "GENUINE" if figures_ok else "UNAVAILABLE",
        }


class AccountSnapshotService:
    """Independent account observation service. Failures do not affect market data."""

    def __init__(
        self,
        provider: BrokerAccountPort | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
        expected_account_id: str | None = None,
        max_age_seconds: float = DEFAULT_MARGIN_MAX_AGE_SECONDS,
        internal_positions: Callable[[], Iterable[Mapping[str, Any]]] | None = None,
        internal_orders: Callable[[], Iterable[Mapping[str, Any]]] | None = None,
        require_genuine: bool = True,
    ) -> None:
        self._provider = provider
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._expected_account_id = (expected_account_id or "").strip() or None
        self._bound_account_id: str | None = self._expected_account_id
        self._max_age = float(max_age_seconds)
        self._internal_positions = internal_positions or (lambda: ())
        self._internal_orders = internal_orders or (lambda: ())
        self._require_genuine = require_genuine
        self._last_successful: BrokerAccountSnapshot | None = None
        self._last_observation: AccountObservation | None = None

    def _unavailable(self, now: datetime, reason: str, *, health: str = "UNAVAILABLE") -> AccountObservation:
        last = self._last_successful
        last_fresh = UNAVAILABLE
        if last is not None and last.observed_at.tzinfo is not None:
            age = (now - last.observed_at.astimezone(now.tzinfo)).total_seconds()
            last_fresh = FRESH if 0 <= age <= self._max_age else STALE
        obs = AccountObservation(
            connection_state=CONN_UNAVAILABLE,
            source="UNAVAILABLE",
            genuine=False,
            freshness=UNAVAILABLE,
            reason=reason,
            current=None,
            last_successful=last,
            last_successful_freshness=last_fresh,
            reconciliation=AccountReconciliationReport(
                status=RECON_UNAVAILABLE,
                positions_verified=False,
                orders_reconciled=False,
                discrepancies=(),
                detail=reason,
            ),
            observed_at=None,
            age_seconds=None,
            identity_masked="UNAVAILABLE",
            provider_health=health,
        )
        self._last_observation = obs
        return obs

    def _reuse_fresh(self, stamp: datetime) -> AccountObservation | None:
        """Return a still-fresh genuine observation without another broker round-trip.

        Stale or unavailable caches are never reused as current. Age is recomputed
        against ``stamp`` so a cached snapshot cannot outlive the freshness gate.
        """
        last = self._last_observation
        if last is None or last.current is None or last.freshness != FRESH:
            return None
        if last.observed_at is None or last.observed_at.tzinfo is None:
            return None
        age = (stamp - last.observed_at.astimezone(stamp.tzinfo)).total_seconds()
        if age < 0 or age > self._max_age:
            return None
        reused = replace(last, age_seconds=age)
        self._last_observation = reused
        return reused

    def observe(self, now: datetime | None = None) -> AccountObservation:
        stamp = _aware(now or self._clock())
        reused = self._reuse_fresh(stamp)
        if reused is not None:
            return reused
        if self._provider is None:
            if not read_only_account_access_enabled() and not LIVE_BROKER_AUTH_ENABLED:
                reason = "live_broker_auth_disabled"
            elif not read_only_account_access_enabled():
                reason = "read_only_account_access_disabled"
            else:
                reason = "broker_account_provider_unwired"
            return self._unavailable(stamp, reason, health="DISABLED")
        try:
            snap = self._provider.snapshot(stamp)
        except BrokerAccountError as exc:
            return self._unavailable(stamp, str(exc), health="ERROR")
        except TimeoutError:
            return self._unavailable(stamp, "broker_account_timeout", health="ERROR")
        except Exception as exc:  # noqa: BLE001
            return self._unavailable(stamp, f"broker_account_unavailable:{type(exc).__name__}", health="ERROR")
        if snap is None:
            return self._unavailable(stamp, "broker_account_unavailable", health="UNAVAILABLE")
        if snap.observed_at.tzinfo is None:
            return self._unavailable(stamp, "broker_account_timestamp_naive", health="ERROR")
        if snap.observed_at > stamp and (snap.observed_at - stamp).total_seconds() > 5:
            return self._unavailable(stamp, "broker_account_timestamp_in_future", health="ERROR")
        if self._require_genuine and snap.source != SOURCE_KITE_READ_ONLY:
            return self._unavailable(stamp, "broker_account_not_genuine", health="REJECTED")
        if not snap.account_id:
            return self._unavailable(stamp, "broker_identity_unverified", health="ERROR")
        if self._bound_account_id and snap.account_id != self._bound_account_id:
            return self._unavailable(stamp, "broker_account_identity_mismatch", health="ERROR")
        if self._bound_account_id is None:
            self._bound_account_id = snap.account_id

        recon = reconcile_account_records(
            broker_positions=snap.positions,
            broker_orders=snap.open_orders,
            internal_positions=tuple(self._internal_positions()),
            internal_orders=tuple(self._internal_orders()),
            snapshot_complete=True,
        )
        verified = replace(
            snap,
            positions_verified=recon.positions_verified,
            orders_reconciled=recon.orders_reconciled,
        )
        age = (stamp - verified.observed_at.astimezone(stamp.tzinfo)).total_seconds()
        if age < 0:
            age = 0.0
        freshness = FRESH if age <= self._max_age else STALE
        self._last_successful = verified
        if freshness != FRESH:
            obs = AccountObservation(
                connection_state=verified.connection_status,
                source=verified.source,
                genuine=verified.genuine,
                freshness=STALE,
                reason="broker_account_stale",
                current=None,
                last_successful=verified,
                last_successful_freshness=STALE,
                reconciliation=recon,
                observed_at=verified.observed_at,
                age_seconds=age,
                identity_masked="UNAVAILABLE",
                provider_health="STALE",
            )
            self._last_observation = obs
            return obs
        genuine_ready = verified.genuine and recon.positions_verified and recon.orders_reconciled
        reason = "ok" if genuine_ready else (recon.detail if recon.status != "CLEAN" else "broker_account_unverified")
        obs = AccountObservation(
            connection_state=verified.connection_status,
            source=verified.source,
            genuine=verified.genuine,
            freshness=FRESH,
            reason=reason,
            current=verified,
            last_successful=verified,
            last_successful_freshness=FRESH,
            reconciliation=recon,
            observed_at=verified.observed_at,
            age_seconds=age,
            identity_masked=mask_account_id(verified.account_id),
            provider_health="OK" if genuine_ready else "DEGRADED",
        )
        self._last_observation = obs
        return obs

    def current(self) -> AccountObservation | None:
        return self._last_observation

    def readiness_snapshot(self, now: datetime | None = None) -> BrokerAccountSnapshot | None:
        """Return a current genuine snapshot only when fresh and reconciled."""
        obs = self.observe(now)
        if (
            obs.current is not None
            and obs.genuine
            and obs.freshness == FRESH
            and obs.current.positions_verified
            and obs.current.orders_reconciled
        ):
            return obs.current
        return None
