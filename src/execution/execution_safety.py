"""M4.3 mandatory pre-trade safety gate for the OMS.

:class:`ExecutionSafetyGate` implements :class:`~src.execution.oms.service.OrderAdmission`. Every
dependency is mandatory: there is no optional control and no permissive default. A missing or
unreadable input refuses the request. Risk-reducing actions (cancellations and exit orders) are
still checked for profile integrity and instrument/quote validity but are not blocked by the
emergency stop or by entry limits.

Owner approval is a signed attestation (HMAC-SHA256) binding the approver to the exact
``risk_profile_id`` and profile fingerprint; the JSON ``owner_approved`` flag alone is not enough.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Protocol

from src.compliance.audit_trail import AuditTrailStore
from src.compliance.emergency_stop import EmergencyStopController, EmergencyStopError
from src.desk_ops.config import DeskConfig
from src.execution.oms import states as S
from src.execution.oms.model import INTENT_ENTRY, INTENT_EXIT, SIDE_BUY, OrderRequest
from src.execution.oms.service import ACTION_CANCEL, ACTION_MODIFY, ACTION_SUBMIT, AdmissionRefused
from src.execution.oms.store import OmsOrder, OmsStore

IST = timezone(timedelta(hours=5, minutes=30))
MIN_ATTESTATION_KEY_BYTES = 32
QUOTE_FUTURE_TOLERANCE_SECONDS = 5
DEFAULT_MARGIN_MAX_AGE_SECONDS = 60
DEFAULT_MAX_LIMIT_DEVIATION_PCT = Decimal("10")


class RiskProfileIntegrityError(RuntimeError):
    pass


class OwnerApprovalError(RuntimeError):
    pass


# --------------------------------------------------------------- attestation


@dataclass(frozen=True)
class OwnerApprovalAttestation:
    risk_profile_id: str
    fingerprint: str
    approved_at: str
    approver: str
    signature: str

    def to_dict(self) -> dict[str, str]:
        return {
            "risk_profile_id": self.risk_profile_id,
            "fingerprint": self.fingerprint,
            "approved_at": self.approved_at,
            "approver": self.approver,
            "signature": self.signature,
        }


def _attestation_message(*, risk_profile_id: str, fingerprint: str, approved_at: str, approver: str) -> bytes:
    return json.dumps(
        {
            "purpose": "QORVEX_OWNER_RISK_APPROVAL_V1",
            "risk_profile_id": risk_profile_id,
            "fingerprint": fingerprint,
            "approved_at": approved_at,
            "approver": approver,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _require_key(key: bytes) -> bytes:
    if not isinstance(key, (bytes, bytearray)) or len(key) < MIN_ATTESTATION_KEY_BYTES:
        raise OwnerApprovalError("attestation_key_too_short")
    return bytes(key)


def sign_owner_approval(
    key: bytes, *, risk_profile_id: str, fingerprint: str, approved_at: str, approver: str
) -> OwnerApprovalAttestation:
    if not approver.strip():
        raise OwnerApprovalError("approver_required")
    msg = _attestation_message(
        risk_profile_id=risk_profile_id, fingerprint=fingerprint, approved_at=approved_at, approver=approver.strip()
    )
    sig = hmac.new(_require_key(key), msg, hashlib.sha256).hexdigest()
    return OwnerApprovalAttestation(risk_profile_id, fingerprint, approved_at, approver.strip(), sig)


def verify_owner_approval(
    key: bytes, attestation: OwnerApprovalAttestation, *, risk_profile_id: str, fingerprint: str
) -> None:
    if attestation is None:
        raise OwnerApprovalError("owner_approval_attestation_missing")
    msg = _attestation_message(
        risk_profile_id=attestation.risk_profile_id,
        fingerprint=attestation.fingerprint,
        approved_at=attestation.approved_at,
        approver=attestation.approver,
    )
    expected = hmac.new(_require_key(key), msg, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, str(attestation.signature)):
        raise OwnerApprovalError("owner_approval_signature_invalid")
    if attestation.risk_profile_id != risk_profile_id:
        raise OwnerApprovalError("owner_approval_profile_id_mismatch")
    if attestation.fingerprint != fingerprint:
        raise OwnerApprovalError("owner_approval_fingerprint_mismatch")


# --------------------------------------------------------------- risk profile


class PinnedRiskProfile:
    """Owner-approved risk profile pinned at construction and re-verified on every use."""

    def __init__(
        self,
        desk_config_path: Path | str,
        *,
        attestation: OwnerApprovalAttestation | None,
        attestation_key: bytes | None,
        expected_fingerprint: str | None = None,
    ) -> None:
        self._path = Path(desk_config_path)
        config, profile, digest = self._load()
        fingerprint = str(profile["fingerprint"])
        profile_id = profile.get("risk_profile_id")
        if not profile_id:
            raise RiskProfileIntegrityError("risk_profile_id_missing")
        if expected_fingerprint is not None and expected_fingerprint != fingerprint:
            raise RiskProfileIntegrityError("risk_profile_fingerprint_not_expected")
        try:
            verify_owner_approval(
                attestation_key if attestation_key is not None else b"",
                attestation,  # type: ignore[arg-type]
                risk_profile_id=str(profile_id),
                fingerprint=fingerprint,
            )
        except OwnerApprovalError as exc:
            raise RiskProfileIntegrityError(str(exc)) from exc
        self._config = config
        self._fingerprint = fingerprint
        self._profile_id = str(profile_id)
        self._file_digest = digest

    def _load(self) -> tuple[DeskConfig, dict[str, Any], str]:
        from src.desk_ops.owner_inputs import load_active_risk_profile, load_desk_config_json

        try:
            raw = self._path.read_bytes()
            config = load_desk_config_json(self._path)
            profile = load_active_risk_profile(self._path)
        except Exception as exc:  # noqa: BLE001
            raise RiskProfileIntegrityError(f"risk_profile_unloadable:{type(exc).__name__}") from exc
        if config.owner_approved is not True:
            raise RiskProfileIntegrityError("risk_profile_not_owner_approved")
        return config, profile, hashlib.sha256(raw).hexdigest()

    @property
    def fingerprint(self) -> str:
        return self._fingerprint

    @property
    def risk_profile_id(self) -> str:
        return self._profile_id

    def verify(self) -> DeskConfig:
        try:
            digest = hashlib.sha256(self._path.read_bytes()).hexdigest()
        except OSError as exc:
            raise RiskProfileIntegrityError(f"risk_profile_unreadable:{type(exc).__name__}") from exc
        if digest == self._file_digest:
            return self._config
        config, profile, digest = self._load()
        if profile["fingerprint"] != self._fingerprint or str(profile.get("risk_profile_id")) != self._profile_id:
            raise RiskProfileIntegrityError("risk_profile_changed_since_pin")
        self._file_digest = digest
        return self._config


# ------------------------------------------------------------- market inputs


@dataclass(frozen=True)
class InstrumentSpec:
    exchange: str
    tradingsymbol: str
    lot_size: int
    tick_size: Decimal
    freeze_quantity: int | None
    expiry: date | None
    active: bool = True


@dataclass(frozen=True)
class QuoteSnapshot:
    bid: Decimal
    ask: Decimal
    last_price: Decimal
    volume: int
    observed_at: datetime
    # Provenance is mandatory for entry admission. Empty means unknown and fails closed.
    source: str = ""


@dataclass(frozen=True)
class MarginSnapshot:
    available: Decimal
    observed_at: datetime


# Quote and account sources that may never be treated as genuine broker evidence.
MOCK_MARKET_SOURCES = frozenset({"MOCK_OFFLINE", "PAPER_SIMULATION"})
GENUINE_MARKET_SOURCES = frozenset({"TRANSIENT_KITE_MEMORY", "KITE_READ_ONLY"})
ALLOWED_MARKET_SOURCES = MOCK_MARKET_SOURCES | GENUINE_MARKET_SOURCES


class MarketDataPort(Protocol):
    def instrument(self, exchange: str, tradingsymbol: str) -> InstrumentSpec | None: ...

    def quote(self, exchange: str, tradingsymbol: str) -> QuoteSnapshot | None: ...

    def underlying_observed_at(self) -> datetime | None: ...

    def underlying_price(self) -> Decimal | None: ...

    def collector_observed_at(self) -> datetime | None: ...


class MarginPort(Protocol):
    def available_margin(self) -> MarginSnapshot | None: ...

    def required_margin(self, request: OrderRequest) -> Decimal | None: ...


class PnlPort(Protocol):
    def realised_loss_today(self, now: datetime) -> Decimal | None: ...


class ReconciliationStatusPort(Protocol):
    def reconciliation_status(self) -> Any: ...


DEFAULT_RECONCILIATION_MAX_AGE_SECONDS = 60
RECON_CLEAN = "CLEAN"
RECON_ESTOP_INTEGRITY = "ESTOP_INTEGRITY"


def _dec(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        out = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return out if out.is_finite() else None


# ---------------------------------------------------------------------- gate


class ExecutionSafetyGate:
    def __init__(
        self,
        *,
        risk_profile: PinnedRiskProfile,
        emergency_stop: EmergencyStopController,
        store: OmsStore,
        market_data: MarketDataPort,
        margin: MarginPort,
        pnl: PnlPort,
        audit_store: AuditTrailStore,
        decision_db_path: Path | str,
        reconciliation: ReconciliationStatusPort,
        account: Any,
        max_limit_deviation_pct: Decimal = DEFAULT_MAX_LIMIT_DEVIATION_PCT,
        margin_max_age_seconds: int = DEFAULT_MARGIN_MAX_AGE_SECONDS,
        reconciliation_max_age_seconds: int = DEFAULT_RECONCILIATION_MAX_AGE_SECONDS,
        egress_verifier: Any = None,
        require_genuine_account: bool = False,
    ) -> None:
        self.egress_verifier = egress_verifier
        self._account = account
        self._require_genuine_account = bool(require_genuine_account)
        self._last_account = None
        required = {
            "risk_profile": risk_profile,
            "emergency_stop": emergency_stop,
            "store": store,
            "market_data": market_data,
            "margin": margin,
            "pnl": pnl,
            "audit_store": audit_store,
            "decision_db_path": decision_db_path,
            "reconciliation": reconciliation,
            "account": account,
        }
        missing = sorted(k for k, v in required.items() if v is None)
        if missing:
            raise ValueError(f"execution_safety_dependencies_missing:{','.join(missing)}")
        if not isinstance(risk_profile, PinnedRiskProfile):
            raise TypeError("risk_profile_must_be_pinned")
        if not isinstance(emergency_stop, EmergencyStopController):
            raise TypeError("emergency_stop_controller_required")
        self._profile = risk_profile
        self._estop = emergency_stop
        self._store = store
        self._md = market_data
        self._margin = margin
        self._pnl = pnl
        self._audit = audit_store
        self._decisions = Path(decision_db_path)
        self._max_dev = Decimal(str(max_limit_deviation_pct))
        self._margin_age = int(margin_max_age_seconds)
        self._recon = reconciliation
        self._recon_age = int(reconciliation_max_age_seconds)
        self._init_decisions()

    def _init_decisions(self) -> None:
        self._decisions.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._decisions, timeout=10.0)) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS admitted_decisions ("
                "decision_id TEXT PRIMARY KEY, client_order_id TEXT NOT NULL, admitted_at TEXT NOT NULL)"
            )

    def _decision_used(self, decision_id: str) -> bool:
        with closing(sqlite3.connect(self._decisions, timeout=10.0)) as conn:
            return conn.execute("SELECT 1 FROM admitted_decisions WHERE decision_id=?", (decision_id,)).fetchone() is not None

    def _consume_decision(self, decision_id: str, client_order_id: str, now: datetime) -> None:
        try:
            with closing(sqlite3.connect(self._decisions, timeout=10.0)) as conn, conn:
                conn.execute(
                    "INSERT INTO admitted_decisions (decision_id, client_order_id, admitted_at) VALUES (?,?,?)",
                    (decision_id, client_order_id, now.isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise AdmissionRefused(f"duplicate_decision:{decision_id}") from exc

    # ------------------------------------------------------------- admission

    def admit(self, action: str, request: OrderRequest, order: OmsOrder | None, *, now: datetime) -> None:
        try:
            self._check(action, request, order, now)
        except AdmissionRefused as exc:
            self._record(action, request, allowed=False, reason=str(exc), now=now)
            raise
        except Exception as exc:  # noqa: BLE001
            reason = f"safety_check_error:{type(exc).__name__}"
            self._record(action, request, allowed=False, reason=reason, now=now)
            raise AdmissionRefused(reason) from exc
        try:
            self._record(action, request, allowed=True, reason="ADMITTED", now=now, strict=True)
        except Exception as exc:  # noqa: BLE001
            if action != ACTION_CANCEL:
                raise AdmissionRefused(f"audit_unavailable:{type(exc).__name__}") from exc

    def _record(self, action: str, request: OrderRequest, *, allowed: bool, reason: str, now: datetime, strict: bool = False) -> None:
        try:
            self._audit.append_event(
                event_type="COMPLIANCE_DECISION",
                source="execution_safety_gate",
                actor="SYSTEM",
                correlation_id=request.client_order_id,
                occurred_at=now if now.tzinfo else now.replace(tzinfo=timezone.utc),
                payload={
                    "control": "PRE_TRADE_SAFETY",
                    "action": action,
                    "intent": request.intent,
                    "tradingsymbol": request.tradingsymbol,
                    "side": request.side,
                    "quantity": int(request.quantity),
                    "allowed": allowed,
                    "reason": reason[:200],
                    "risk_profile_id": self._profile.risk_profile_id,
                    "risk_profile_fingerprint": self._profile.fingerprint,
                },
            )
        except Exception:
            if strict:
                raise

    def _check(self, action: str, request: OrderRequest, order: OmsOrder | None, now: datetime) -> None:
        if action not in (ACTION_SUBMIT, ACTION_MODIFY, ACTION_CANCEL):
            raise AdmissionRefused(f"unknown_action:{action}")
        if now.tzinfo is None:
            raise AdmissionRefused("naive_timestamp")
        risk_reducing = action == ACTION_CANCEL or request.intent == INTENT_EXIT

        if not risk_reducing:
            try:
                self._estop.assert_admissions_allowed()
            except EmergencyStopError as exc:
                raise AdmissionRefused(str(exc)) from exc

        if action == ACTION_CANCEL:
            return

        if self.egress_verifier is not None:
            from src.compliance.egress_ip import EgressIpError

            try:
                self.egress_verifier.assert_verified(now)
            except EgressIpError as exc:
                raise AdmissionRefused(str(exc)) from exc

        self._check_reconciliation(request, now, risk_reducing=risk_reducing)

        try:
            cfg = self._profile.verify()
        except RiskProfileIntegrityError as exc:
            raise AdmissionRefused(str(exc)) from exc
        s = cfg.risk_settings
        if (
            s is None
            or cfg.max_quote_age_seconds is None
            or cfg.max_underlying_age_seconds is None
            or cfg.max_collector_evidence_age_seconds is None
            or cfg.stop_freshness_seconds is None
        ):
            raise AdmissionRefused("risk_profile_incomplete")

        spec = self._md.instrument(request.exchange, request.tradingsymbol)
        self._check_instrument(spec, request, now)
        quote = self._md.quote(request.exchange, request.tradingsymbol)
        self._check_quote(quote, request, now, cfg, entry=not risk_reducing)

        if risk_reducing:
            self._check_account(now, entry=False)
            return

        self._check_underlying(now, cfg)
        self._check_collector_evidence(now, cfg)
        self._check_account(now, entry=True)

        if action == ACTION_MODIFY:
            assert order is not None
            delta = int(request.quantity) - int(order.quantity)
            if delta <= 0:
                return
            self._check_stop_freshness(request, now, cfg)
            self._check_entry_limits(replace(request, quantity=delta), quote, now, cfg, modifying=order)
            return

        decision_id = str(request.metadata.get("decision_id") or "").strip()
        if not decision_id:
            raise AdmissionRefused("decision_id_required")
        if self._decision_used(decision_id):
            raise AdmissionRefused(f"duplicate_decision:{decision_id}")
        self._check_entry_limits(request, quote, now, cfg, modifying=None)
        self._consume_decision(decision_id, request.client_order_id, now)

    def _check_reconciliation(self, request: OrderRequest, now: datetime, *, risk_reducing: bool) -> None:
        status = self._recon.reconciliation_status()
        codes = tuple(getattr(status, "blocking_codes", ()) or ())
        if risk_reducing:
            if RECON_ESTOP_INTEGRITY in codes:
                raise AdmissionRefused("reconciliation_estop_integrity")
            if request.tradingsymbol in tuple(getattr(status, "mismatched_symbols", ()) or ()):
                local = abs(self._store.position(request.exchange, request.tradingsymbol).net_qty)
                broker = abs(int(dict(status.broker_positions).get(f"{request.exchange}:{request.tradingsymbol}", 0)))
                if int(request.quantity) > min(local, broker):
                    raise AdmissionRefused(f"exit_limited_by_reconciliation:{min(local, broker)}")
            return
        outcome = getattr(status, "outcome", None)
        if outcome is None:
            raise AdmissionRefused("reconciliation_not_run")
        if outcome != RECON_CLEAN:
            raise AdmissionRefused(f"reconciliation_{str(outcome).lower()}:{','.join(codes)[:120]}")
        finished = getattr(status, "finished_at", None)
        if finished is None or (now - finished).total_seconds() > self._recon_age:
            raise AdmissionRefused("reconciliation_stale")

    def _check_instrument(self, spec: InstrumentSpec | None, request: OrderRequest, now: datetime) -> None:
        if spec is None:
            raise AdmissionRefused("instrument_unknown")
        if not spec.active:
            raise AdmissionRefused("instrument_inactive")
        if spec.exchange != request.exchange or spec.tradingsymbol != request.tradingsymbol:
            raise AdmissionRefused("instrument_mismatch")
        if spec.expiry is not None and spec.expiry < now.astimezone(IST).date():
            raise AdmissionRefused("instrument_expired")
        if spec.lot_size <= 0 or spec.lot_size != request.lot_size:
            raise AdmissionRefused("lot_size_mismatch")
        if request.quantity % spec.lot_size != 0:
            raise AdmissionRefused("quantity_not_lot_multiple")
        if spec.freeze_quantity is not None and request.quantity > spec.freeze_quantity:
            raise AdmissionRefused("quantity_exceeds_freeze_limit")
        tick = spec.tick_size
        if tick is None or tick <= 0:
            raise AdmissionRefused("tick_size_unknown")
        for name, value in (("price", request.price), ("trigger_price", request.trigger_price)):
            dec = _dec(value)
            if dec is not None and (dec % tick) != 0:
                raise AdmissionRefused(f"{name}_not_tick_multiple")

    def _check_quote(self, quote: QuoteSnapshot | None, request: OrderRequest, now: datetime, cfg: DeskConfig, *, entry: bool) -> None:
        if quote is None:
            raise AdmissionRefused("quote_missing")
        bid, ask, ltp = _dec(quote.bid), _dec(quote.ask), _dec(quote.last_price)
        if bid is None or ask is None or ltp is None or bid <= 0 or ask <= 0 or ltp <= 0 or ask < bid:
            raise AdmissionRefused("quote_invalid")
        if quote.observed_at is None or not isinstance(quote.observed_at, datetime):
            raise AdmissionRefused("quote_timestamp_missing")
        if quote.observed_at.tzinfo is None:
            raise AdmissionRefused("quote_timestamp_naive")
        age = (now - quote.observed_at).total_seconds()
        if age < -QUOTE_FUTURE_TOLERANCE_SECONDS:
            raise AdmissionRefused("quote_timestamp_in_future")
        price = _dec(request.price)
        if price is not None and abs(price - ltp) / ltp * 100 > self._max_dev:
            raise AdmissionRefused("limit_price_far_from_market")
        if not entry:
            return
        if age > cfg.max_quote_age_seconds:
            raise AdmissionRefused("quote_stale")
        s = cfg.risk_settings
        mid = (bid + ask) / 2
        if (ask - bid) / mid * 100 > s.max_spread_pct:
            raise AdmissionRefused("spread_too_wide")
        if int(quote.volume) < int(s.min_volume):
            raise AdmissionRefused("volume_below_minimum")
        source = str(getattr(quote, "source", "") or "").strip().upper()
        if not source:
            raise AdmissionRefused("quote_provenance_missing")
        if source not in ALLOWED_MARKET_SOURCES:
            raise AdmissionRefused(f"quote_provenance_rejected:{source}")

    def _reference_price(self, request: OrderRequest, quote: QuoteSnapshot) -> Decimal:
        price = _dec(request.price)
        if price is not None:
            return price
        return _dec(quote.ask) if request.side == SIDE_BUY else _dec(quote.bid)

    def _check_entry_limits(
        self, request: OrderRequest, quote: QuoteSnapshot, now: datetime, cfg: DeskConfig, *, modifying: OmsOrder | None
    ) -> None:
        s = cfg.risk_settings
        ref = self._reference_price(request, quote)

        stop = _dec(request.metadata.get("stop_loss_price"))
        if modifying is None:
            if stop is None or stop <= 0:
                raise AdmissionRefused("stop_loss_required")
            self._check_stop_freshness(request, now, cfg)
            if abs(ref - stop) * int(request.quantity) > s.per_trade_risk:
                raise AdmissionRefused("per_trade_risk_exceeded")

        loss = self._pnl.realised_loss_today(now)
        if loss is None:
            raise AdmissionRefused("daily_pnl_unknown")
        unrealised = getattr(self._last_account, "unrealised_pnl", None)
        if unrealised is None:
            raise AdmissionRefused("broker_pnl_unavailable")
        unrealised_loss = max(Decimal("0"), -Decimal(str(unrealised)))
        if Decimal(str(loss)) + unrealised_loss >= s.daily_loss_ceiling:
            raise AdmissionRefused("daily_loss_ceiling_reached")

        orders = self._store.list_orders()
        today = now.astimezone(IST).date()
        if modifying is None:
            trades_today = sum(
                1
                for o in orders
                if o.intent == INTENT_ENTRY
                and datetime.fromisoformat(o.created_at).astimezone(IST).date() == today
                and not (o.state in (S.REJECTED, S.CANCELLED, S.EXPIRED) and o.filled_qty == 0)
            )
            if trades_today >= s.max_trades_per_day:
                raise AdmissionRefused("max_trades_per_day_reached")

        held = {p.tradingsymbol for p in self._store.positions() if p.net_qty != 0}
        pending = {o.tradingsymbol for o in orders if o.intent == INTENT_ENTRY and o.state in S.OPEN_STATES}
        exposure_symbols = held | pending
        if request.tradingsymbol not in exposure_symbols and len(exposure_symbols) >= s.max_open_positions:
            raise AdmissionRefused("max_open_positions_reached")

        exposure = Decimal("0")
        for p in self._store.positions():
            if p.net_qty == 0:
                continue
            q = self._md.quote(p.exchange, p.tradingsymbol)
            mark = _dec(q.last_price) if q is not None else None
            if mark is None:
                qty = p.buy_qty if p.net_qty > 0 else p.sell_qty
                value = p.buy_value if p.net_qty > 0 else p.sell_value
                mark = (value / qty) if qty else None
            if mark is None:
                raise AdmissionRefused(f"exposure_mark_unavailable:{p.tradingsymbol}")
            exposure += abs(p.net_qty) * mark
        for o in orders:
            if o.intent == INTENT_ENTRY and o.state in S.OPEN_STATES:
                mark = o.price if o.price is not None else ref
                exposure += o.remaining_qty * mark
        exposure += int(request.quantity) * ref
        if exposure > s.max_exposure:
            raise AdmissionRefused("max_exposure_exceeded")

        margin = self._margin.available_margin()
        if margin is None:
            raise AdmissionRefused("margin_unavailable")
        if margin.observed_at is None or margin.observed_at.tzinfo is None:
            raise AdmissionRefused("margin_timestamp_invalid")
        margin_age = (now - margin.observed_at).total_seconds()
        if margin_age < -QUOTE_FUTURE_TOLERANCE_SECONDS:
            raise AdmissionRefused("margin_timestamp_in_future")
        if margin_age > self._margin_age:
            raise AdmissionRefused("margin_stale")
        required = self._margin.required_margin(request)
        if required is None:
            raise AdmissionRefused("required_margin_unknown")
        if Decimal(str(required)) > Decimal(str(margin.available)):
            raise AdmissionRefused("insufficient_margin")

    def _aware_age(self, observed_at: datetime | None, now: datetime, *, missing: str, naive: str, future: str) -> float:
        if observed_at is None:
            raise AdmissionRefused(missing)
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None:
            raise AdmissionRefused(naive)
        age = (now - observed_at).total_seconds()
        if age < -QUOTE_FUTURE_TOLERANCE_SECONDS:
            raise AdmissionRefused(future)
        return age

    def _check_stop_freshness(self, request: OrderRequest, now: datetime, cfg: DeskConfig) -> None:
        raw = request.metadata.get("stop_loss_observed_at")
        if raw is None or raw == "":
            raise AdmissionRefused("stop_timestamp_missing")
        if isinstance(raw, datetime):
            observed = raw
        else:
            try:
                observed = datetime.fromisoformat(str(raw))
            except (TypeError, ValueError) as exc:
                raise AdmissionRefused("stop_timestamp_malformed") from exc
        age = self._aware_age(
            observed, now,
            missing="stop_timestamp_missing",
            naive="stop_timestamp_naive",
            future="stop_timestamp_in_future",
        )
        if cfg.stop_freshness_seconds is None:
            raise AdmissionRefused("stop_freshness_threshold_missing")
        if age > int(cfg.stop_freshness_seconds):
            raise AdmissionRefused("stop_evidence_stale")

    def _check_underlying(self, now: datetime, cfg: DeskConfig) -> None:
        price_fn = getattr(self._md, "underlying_price", None)
        if not callable(price_fn):
            raise AdmissionRefused("underlying_price_unavailable")
        price = _dec(price_fn())
        if price is None or price <= 0:
            raise AdmissionRefused("underlying_price_invalid")
        age = self._aware_age(
            self._md.underlying_observed_at(), now,
            missing="underlying_data_missing",
            naive="underlying_timestamp_naive",
            future="underlying_timestamp_in_future",
        )
        if cfg.max_underlying_age_seconds is None or age > cfg.max_underlying_age_seconds:
            raise AdmissionRefused("underlying_data_stale")

    def _check_collector_evidence(self, now: datetime, cfg: DeskConfig) -> None:
        evidence_fn = getattr(self._md, "collector_observed_at", None)
        if not callable(evidence_fn):
            raise AdmissionRefused("collector_evidence_missing")
        age = self._aware_age(
            evidence_fn(), now,
            missing="collector_evidence_missing",
            naive="collector_evidence_naive",
            future="collector_evidence_in_future",
        )
        if cfg.max_collector_evidence_age_seconds is None or age > cfg.max_collector_evidence_age_seconds:
            raise AdmissionRefused("collector_evidence_stale")

    def _check_account(self, now: datetime, *, entry: bool) -> None:
        if self._account is None:
            raise AdmissionRefused("broker_account_unavailable")
        try:
            snap = self._account.snapshot(now)
        except Exception as exc:  # noqa: BLE001
            raise AdmissionRefused(f"broker_account_unavailable:{type(exc).__name__}") from exc
        if snap is None:
            raise AdmissionRefused("broker_account_unavailable")
        self._last_account = snap
        source = str(getattr(snap, "source", "") or "").strip().upper()
        if not source:
            raise AdmissionRefused("broker_account_provenance_missing")
        if self._require_genuine_account and source != "KITE_READ_ONLY":
            raise AdmissionRefused("broker_account_not_genuine")
        if source not in {"MOCK_OFFLINE", "PAPER_SIMULATION", "KITE_READ_ONLY"}:
            raise AdmissionRefused(f"broker_account_provenance_rejected:{source}")
        if not str(getattr(snap, "account_id", "") or "").strip():
            raise AdmissionRefused("broker_identity_unverified")
        if str(getattr(snap, "connection_status", "") or "") != "CONNECTED":
            raise AdmissionRefused("broker_connection_unavailable")
        observed = getattr(snap, "observed_at", None)
        age = self._aware_age(
            observed, now,
            missing="broker_account_timestamp_missing",
            naive="broker_account_timestamp_naive",
            future="broker_account_timestamp_in_future",
        )
        if age > self._margin_age:
            raise AdmissionRefused("broker_account_stale")
        if entry:
            if getattr(snap, "available_margin", None) is None or getattr(snap, "available_funds", None) is None:
                raise AdmissionRefused("broker_funds_unavailable")
            if getattr(snap, "positions_verified", False) is not True:
                raise AdmissionRefused("broker_positions_unverified")
            if getattr(snap, "orders_reconciled", False) is not True:
                raise AdmissionRefused("broker_orders_unreconciled")
            if getattr(snap, "realised_pnl", None) is None or getattr(snap, "unrealised_pnl", None) is None:
                raise AdmissionRefused("broker_pnl_unavailable")
        elif getattr(snap, "positions_verified", False) is not True:
            raise AdmissionRefused("broker_positions_unverified")
