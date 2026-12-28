"""Broker account providers for execution safety (M6).

Three surfaces are strictly separated:

* ``MockOfflineAccountProvider`` — synthetic offline tests only. Source ``MOCK_OFFLINE``.
* ``PaperSimulationAccountProvider`` — PAPER OMS simulation. Source ``PAPER_SIMULATION``.
* ``KiteReadOnlyAccountProvider`` — genuine read-only Zerodha account evidence. Source
  ``KITE_READ_ONLY``. Requires a ``ReadOnlyKiteClient``. Never places, modifies, or cancels orders.

Future order execution is a different interface (``OrderExecutionProvider``) and is not implemented
here. Mock or PAPER snapshots must never be labelled ``KITE_READ_ONLY``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol

from src.operations.read_only_kite import ReadOnlyKiteClient, read_only

SOURCE_MOCK_OFFLINE = "MOCK_OFFLINE"
SOURCE_PAPER_SIMULATION = "PAPER_SIMULATION"
SOURCE_KITE_READ_ONLY = "KITE_READ_ONLY"
GENUINE_ACCOUNT_SOURCES = frozenset({SOURCE_KITE_READ_ONLY})
NON_GENUINE_ACCOUNT_SOURCES = frozenset({SOURCE_MOCK_OFFLINE, SOURCE_PAPER_SIMULATION})

CONN_CONNECTED = "CONNECTED"
CONN_UNAVAILABLE = "UNAVAILABLE"


class BrokerAccountError(RuntimeError):
    """Account evidence could not be established. Callers must fail closed."""


@dataclass(frozen=True)
class BrokerAccountSnapshot:
    """Point-in-time broker account evidence with mandatory provenance."""

    source: str
    account_id: str
    connection_status: str
    available_funds: Decimal | None
    available_margin: Decimal | None
    used_margin: Decimal | None
    positions: tuple[dict[str, Any], ...]
    open_orders: tuple[dict[str, Any], ...]
    realised_pnl: Decimal | None
    unrealised_pnl: Decimal | None
    positions_verified: bool
    orders_reconciled: bool
    observed_at: datetime
    provenance_detail: str = ""

    @property
    def genuine(self) -> bool:
        return self.source == SOURCE_KITE_READ_ONLY


class BrokerAccountPort(Protocol):
    def snapshot(self, now: datetime) -> BrokerAccountSnapshot | None: ...


class OrderExecutionProvider(Protocol):
    """Future real order execution. Not implemented in M6."""

    def place_order(self, payload: Any) -> Any: ...

    def modify_order(self, payload: Any) -> Any: ...

    def cancel_order(self, payload: Any) -> Any: ...


class DisabledOrderExecutionProvider:
    """Always refuses. Real order placement is out of scope for this milestone."""

    def place_order(self, payload: Any) -> Any:
        raise BrokerAccountError("order_execution_disabled")

    def modify_order(self, payload: Any) -> Any:
        raise BrokerAccountError("order_execution_disabled")

    def cancel_order(self, payload: Any) -> Any:
        raise BrokerAccountError("order_execution_disabled")


def _dec(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return out if out.is_finite() else None


def _require_aware(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise BrokerAccountError("broker_account_timestamp_naive")
    return now


class MockOfflineAccountProvider:
    """Deterministic synthetic account for isolated tests. Never genuine broker data."""

    source = SOURCE_MOCK_OFFLINE

    def __init__(
        self,
        clock: Any,
        *,
        account_id: str = "MOCK-OFFLINE-ACCOUNT",
        available_funds: Decimal = Decimal("50000"),
        available_margin: Decimal = Decimal("50000"),
        used_margin: Decimal = Decimal("0"),
        realised_pnl: Decimal = Decimal("0"),
        unrealised_pnl: Decimal = Decimal("0"),
        age_seconds: float = 1.0,
        connection_status: str = CONN_CONNECTED,
        positions_verified: bool = True,
        orders_reconciled: bool = True,
        unavailable: bool = False,
    ) -> None:
        self.clock = clock
        self.account_id = account_id
        self.available_funds = available_funds
        self.available_margin = available_margin
        self.used_margin = used_margin
        self.realised_pnl = realised_pnl
        self.unrealised_pnl = unrealised_pnl
        self.age_seconds = age_seconds
        self.connection_status = connection_status
        self.positions_verified = positions_verified
        self.orders_reconciled = orders_reconciled
        self.unavailable = unavailable
        self.positions: tuple[dict[str, Any], ...] = ()
        self.open_orders: tuple[dict[str, Any], ...] = ()

    def snapshot(self, now: datetime) -> BrokerAccountSnapshot | None:
        _require_aware(now)
        if self.unavailable:
            return None
        observed = now if self.age_seconds == 0 else self.clock()
        if self.age_seconds:
            from datetime import timedelta

            observed = self.clock() - timedelta(seconds=float(self.age_seconds))
        return BrokerAccountSnapshot(
            source=SOURCE_MOCK_OFFLINE,
            account_id=self.account_id,
            connection_status=self.connection_status,
            available_funds=self.available_funds,
            available_margin=self.available_margin,
            used_margin=self.used_margin,
            positions=self.positions,
            open_orders=self.open_orders,
            realised_pnl=self.realised_pnl,
            unrealised_pnl=self.unrealised_pnl,
            positions_verified=self.positions_verified,
            orders_reconciled=self.orders_reconciled,
            observed_at=observed,
            provenance_detail="synthetic_offline_fixture",
        )


class PaperSimulationAccountProvider:
    """PAPER OMS buying-power view. Explicitly not genuine broker account data."""

    source = SOURCE_PAPER_SIMULATION

    def __init__(self, clock: Any, *, buying_power: Decimal) -> None:
        self.clock = clock
        self.buying_power = Decimal(str(buying_power))

    def snapshot(self, now: datetime) -> BrokerAccountSnapshot | None:
        _require_aware(now)
        observed = self.clock()
        return BrokerAccountSnapshot(
            source=SOURCE_PAPER_SIMULATION,
            account_id="PAPER-SIMULATION",
            connection_status=CONN_CONNECTED,
            available_funds=self.buying_power,
            available_margin=self.buying_power,
            used_margin=Decimal("0"),
            positions=(),
            open_orders=(),
            realised_pnl=Decimal("0"),
            unrealised_pnl=Decimal("0"),
            positions_verified=True,
            orders_reconciled=True,
            observed_at=observed,
            provenance_detail="paper_simulation_not_broker",
        )


def _margin_block(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise BrokerAccountError("broker_margins_malformed")
    equity = payload.get("equity")
    if isinstance(equity, dict):
        return equity
    if "available" in payload or "net" in payload:
        return payload
    raise BrokerAccountError("broker_margins_malformed")


def _available_funds(block: dict[str, Any]) -> Decimal | None:
    available = block.get("available")
    if isinstance(available, dict):
        for key in ("live_balance", "cash", "adhoc_margin"):
            value = _dec(available.get(key))
            if value is not None:
                return value
    return _dec(block.get("net"))


def _available_margin(block: dict[str, Any]) -> Decimal | None:
    available = block.get("available")
    if isinstance(available, dict):
        for key in ("live_balance", "cash"):
            value = _dec(available.get(key))
            if value is not None:
                return value
    return _dec(block.get("net"))


def _used_margin(block: dict[str, Any]) -> Decimal | None:
    utilised = block.get("utilised")
    if isinstance(utilised, dict):
        for key in ("debits", "span", "exposure"):
            value = _dec(utilised.get(key))
            if value is not None:
                return value
    return _dec(block.get("used"))


def classify_account_exception(exc: BaseException) -> str:
    seen: set[int] = set()
    current: BaseException | None = exc
    fallback = f"broker_account_unavailable:{type(exc).__name__}"
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        name = type(current).__name__
        text = str(current).lower()
        if isinstance(current, TimeoutError) or "timeout" in name.lower() or "timed out" in text:
            return "broker_account_timeout"
        if "429" in text or "too many" in text or "ratelimit" in name.lower() or "rate_limit" in text:
            return "broker_account_rate_limited"
        if (
            "session" in text
            or "expired" in text
            or "token" in name.lower()
            or "token" in text
            or name in {"KiteSessionExpiredError", "TokenException", "KiteAuthError"}
        ):
            return "broker_session_expired"
        current = current.__cause__
    return fallback


def _net_positions(payload: Any) -> tuple[tuple[dict[str, Any], ...], Decimal, Decimal]:
    rows: list[dict[str, Any]] = []
    realised = Decimal("0")
    unrealised = Decimal("0")
    pnl_seen = False
    if payload is None:
        raise BrokerAccountError("broker_positions_unavailable")
    groups: list[Any]
    if isinstance(payload, dict):
        if "net" not in payload and "day" not in payload:
            raise BrokerAccountError("broker_positions_malformed")
        groups = []
        for key in ("net", "day"):
            part = payload.get(key)
            if part is None:
                continue
            if not isinstance(part, list):
                raise BrokerAccountError("broker_positions_malformed")
            groups.extend(part)
    elif isinstance(payload, list):
        groups = payload
    else:
        raise BrokerAccountError("broker_positions_malformed")
    for row in groups:
        if not isinstance(row, dict):
            raise BrokerAccountError("broker_positions_malformed")
        qty = int(row.get("quantity") or 0)
        realised_v = _dec(row.get("realised"))
        unrealised_v = _dec(row.get("unrealised"))
        pnl_v = _dec(row.get("pnl"))
        if qty != 0 and realised_v is None and unrealised_v is None and pnl_v is None:
            raise BrokerAccountError("broker_pnl_unavailable")
        if realised_v is not None or unrealised_v is not None or pnl_v is not None:
            pnl_seen = True
        rows.append(
            {
                "tradingsymbol": str(row.get("tradingsymbol") or ""),
                "exchange": str(row.get("exchange") or ""),
                "quantity": qty,
                "pnl": str(row.get("pnl") if row.get("pnl") is not None else ""),
            }
        )
        realised += realised_v or Decimal("0")
        unrealised += unrealised_v or Decimal("0")
        if realised_v is None and unrealised_v is None and pnl_v is not None:
            unrealised += pnl_v
    if groups and not pnl_seen:
        # Flat books may report zero P&L explicitly; a populated book with no P&L fields is incomplete.
        if any(int(row.get("quantity") or 0) != 0 for row in groups if isinstance(row, dict)):
            raise BrokerAccountError("broker_pnl_unavailable")
    return tuple(rows), realised, unrealised


def _open_orders(payload: Any) -> tuple[dict[str, Any], ...]:
    if payload is None:
        raise BrokerAccountError("broker_orders_unavailable")
    if not isinstance(payload, list):
        raise BrokerAccountError("broker_orders_malformed")
    open_rows = []
    terminal = {"COMPLETE", "CANCELLED", "REJECTED"}
    for row in payload:
        if not isinstance(row, dict):
            raise BrokerAccountError("broker_orders_malformed")
        status = str(row.get("status") or "").upper()
        if status not in terminal:
            open_rows.append(
                {
                    "order_id": str(row.get("order_id") or ""),
                    "tradingsymbol": str(row.get("tradingsymbol") or ""),
                    "status": status,
                    "quantity": int(row.get("quantity") or 0),
                }
            )
    return tuple(open_rows)


class KiteReadOnlyAccountProvider:
    """Genuine read-only Zerodha account provider. Does not place, modify, or cancel orders."""

    source = SOURCE_KITE_READ_ONLY

    def __init__(self, client: Any, *, expected_account_id: str | None = None) -> None:
        if isinstance(client, ReadOnlyKiteClient):
            self._client = client
        else:
            self._client = read_only(client)
        self._client_kind = "read_only_kite"
        self._expected_account_id = (expected_account_id or "").strip() or None

    def snapshot(self, now: datetime) -> BrokerAccountSnapshot | None:
        _require_aware(now)
        try:
            profile = self._client.profile()
            margins = self._client.margins()
            positions = self._client.positions()
            orders = self._client.orders()
        except BrokerAccountError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise BrokerAccountError(classify_account_exception(exc)) from exc
        if not isinstance(profile, dict):
            raise BrokerAccountError("broker_identity_unverified")
        account_id = str(profile.get("user_id") or profile.get("user") or "").strip()
        if not account_id:
            raise BrokerAccountError("broker_identity_unverified")
        if self._expected_account_id and account_id != self._expected_account_id:
            raise BrokerAccountError("broker_account_identity_mismatch")
        block = _margin_block(margins)
        funds = _available_funds(block)
        margin = _available_margin(block)
        used = _used_margin(block)
        pos_rows, realised, unrealised = _net_positions(positions)
        open_orders = _open_orders(orders)
        if funds is None:
            raise BrokerAccountError("broker_funds_unavailable")
        if margin is None:
            raise BrokerAccountError("broker_margin_unavailable")
        if used is None:
            raise BrokerAccountError("broker_used_margin_unavailable")
        observed = now.astimezone(timezone.utc)
        return BrokerAccountSnapshot(
            source=SOURCE_KITE_READ_ONLY,
            account_id=account_id,
            connection_status=CONN_CONNECTED,
            available_funds=funds,
            available_margin=margin,
            used_margin=used,
            positions=pos_rows,
            open_orders=open_orders,
            realised_pnl=realised,
            unrealised_pnl=unrealised,
            positions_verified=False,
            orders_reconciled=False,
            observed_at=observed,
            provenance_detail="kite_read_only_margins_positions_orders_profile",
        )


def assert_not_genuine(snapshot: BrokerAccountSnapshot) -> None:
    if snapshot.source == SOURCE_KITE_READ_ONLY and snapshot.provenance_detail.startswith("synthetic"):
        raise BrokerAccountError("mock_account_masquerading_as_genuine")
    if snapshot.source not in GENUINE_ACCOUNT_SOURCES | NON_GENUINE_ACCOUNT_SOURCES:
        raise BrokerAccountError(f"broker_account_provenance_rejected:{snapshot.source}")
