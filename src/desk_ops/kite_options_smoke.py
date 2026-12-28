"""Bounded NIFTY options live market-data connectivity smoke test.

Market-data only. Never opens the PAPER journal, never calls OptionsPaperService,
never places broker orders. Live WebSocket transport is injected; automated tests
use mocks only.

M12.1 hardening: CE/PE counters, per-contract coverage, duplicate vs out-of-order
classification, quote/book quality counters, and durable JSON evidence under
``.kite/options_smoke/``.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from src.integrations.kite.config import PROJECT_ROOT
from src.integrations.kite.nfo_instruments import (
    InstrumentSelectionError,
    resolve_index_instrument,
    validate_master_rows,
)
from src.integrations.kite.option_quotes import (
    book_verdict,
    extract_index_observation,
    extract_option_quote,
    freshness_verdict,
)
from src.integrations.kite.option_selection import (
    STATUS_FAILED_CLOSED,
    SelectionConfig,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.integrations.kite.options_live_feed import OptionsLiveFeed
from src.integrations.kite.options_ticker_lifecycle import (
    EVENT_CONNECTED_SUBS_RESTORED,
    EVENT_CONNECTION_ERROR,
    EVENT_DISCONNECTED,
    EVENT_RECONNECT_EXHAUSTED,
    EVENT_RECONNECTING,
    EVENT_SHUTDOWN,
    OptionsTickerLifecycle,
    configure_ticker_reconnect_bounds,
)
from src.market_data.session import IST

# Health / recovery timeline events emitted by the smoke runner (not SDK).
EVENT_DATA_HEALTHY = "DATA_HEALTHY"
EVENT_DATA_UNHEALTHY = "DATA_UNHEALTHY"
EVENT_HEALTH_SNAPSHOT = "HEALTH_SNAPSHOT"

DEFAULT_DURATION_SECONDS = 30
MIN_DURATION_SECONDS = 5
MAX_DURATION_SECONDS = 120

ORIGIN_LABEL = "KITE_LIVE"
EVIDENCE_MODE_MOCK = "mocked"
EVIDENCE_MODE_LIVE = "live_websocket"
EVIDENCE_ROOT = PROJECT_ROOT / ".kite" / "options_smoke"

_SECRET_KEY_FRAGMENTS = (
    "access_token",
    "api_secret",
    "api_key",
    "password",
    "request_token",
    "checksum",
    "authorization",
)


class SmokeConfigError(ValueError):
    """Operator arguments for the smoke test are invalid."""


@dataclass
class ContractCoverage:
    """Per-selected-contract packet receipt and acceptance."""

    instrument_token: int
    tradingsymbol: str
    option_type: str
    packets_received: int = 0
    packets_accepted: int = 0
    packets_rejected: int = 0

    @property
    def had_packet(self) -> bool:
        return self.packets_received > 0

    @property
    def had_accepted(self) -> bool:
        return self.packets_accepted > 0


@dataclass
class SmokeCounters:
    packets_total: int = 0
    packets_accepted: int = 0
    packets_rejected: int = 0
    # Ordering: exact duplicate vs strictly older (split; do not conflate).
    packets_exact_duplicate: int = 0
    packets_out_of_order: int = 0
    # Backward-compatible alias field: exact duplicates only (M12.1).
    packets_duplicate: int = 0
    packets_stale: int = 0
    packets_index: int = 0
    packets_option: int = 0
    # CE / PE from OptionContract.option_type metadata.
    packets_ce_received: int = 0
    packets_pe_received: int = 0
    packets_ce_accepted: int = 0
    packets_pe_accepted: int = 0
    packets_ce_rejected: int = 0
    packets_pe_rejected: int = 0
    # Quote / book quality (observational; does not change feed acceptance).
    quotes_valid: int = 0
    quotes_bid_missing: int = 0
    quotes_ask_missing: int = 0
    quotes_bid_non_positive: int = 0
    quotes_ask_non_positive: int = 0
    quotes_crossed_book: int = 0
    depth_missing: int = 0
    depth_invalid: int = 0
    connection_errors: int = 0
    reconnect_attempts: int = 0
    disconnect_events: int = 0
    # B3: accepted option packets after at least one reconnect cycle began.
    post_reconnect_ce_accepted: int = 0
    post_reconnect_pe_accepted: int = 0


@dataclass
class SmokeReport:
    evidence_mode: str
    confirmed_live: bool
    duration_seconds: int
    started_at: datetime | None
    ended_at: datetime | None
    selected_expiry: date | None
    selected_contracts: int
    selected_ce: int
    selected_pe: int
    connection_attempted: bool
    connection_ok: bool
    first_packet_at: datetime | None
    last_packet_at: datetime | None
    counters: SmokeCounters
    clean_shutdown: bool
    interrupted: bool
    live_websocket_observed: bool
    genuine_option_packets_observed: bool
    reason: str | None = None
    reject_reasons: tuple[str, ...] = ()
    contracts_with_packets: int = 0
    contracts_with_accepted: int = 0
    contracts_without_accepted: int = 0
    ce_contracts_with_accepted: int = 0
    pe_contracts_with_accepted: int = 0
    contracts_missing_accepted: tuple[str, ...] = ()
    coverage: tuple[ContractCoverage, ...] = ()
    evidence_path: str | None = None
    # M12.4-B reconnect instrumentation (redacted; no secrets).
    lifecycle_events: tuple[dict[str, Any], ...] = ()
    health_snapshots: tuple[dict[str, Any], ...] = ()
    initial_data_healthy_at: datetime | None = None
    data_healthy_restored_at: datetime | None = None
    saw_data_healthy_before_disconnect: bool = False
    saw_data_healthy_after_reconnect: bool = False
    subscriptions_restored_after_reconnect: bool = False
    reconnect_exhausted: bool = False
    final_connection_state: str | None = None
    final_data_healthy: bool = False
    final_subscriptions_restored: bool = False
    final_reliability: dict[str, Any] | None = None

    def live_options_data_validated(self) -> bool:
        """Pass only with live evidence and both CE and PE accepted packets."""
        return (
            self.live_websocket_observed
            and self.genuine_option_packets_observed
            and self.counters.packets_option > 0
            and self.counters.packets_accepted > 0
            and self.counters.packets_ce_accepted > 0
            and self.counters.packets_pe_accepted > 0
        )

    def format_lines(self) -> list[str]:
        lines = [
            "command=kite-options-smoke",
            "market_data_only=true",
            "paper_trades=disabled",
            "paper_journal=not_used",
            "orders_placed=0",
            "autonomous_execution=disabled",
            f"evidence_mode={self.evidence_mode}",
            f"confirm_live_market_data={str(self.confirmed_live).lower()}",
            f"duration_seconds={self.duration_seconds}",
            f"started_at={self.started_at.isoformat() if self.started_at else 'none'}",
            f"ended_at={self.ended_at.isoformat() if self.ended_at else 'none'}",
            f"selected_expiry={self.selected_expiry.isoformat() if self.selected_expiry else 'none'}",
            f"selected_contracts={self.selected_contracts}",
            f"selected_ce={self.selected_ce}",
            f"selected_pe={self.selected_pe}",
            f"connection_attempted={str(self.connection_attempted).lower()}",
            f"connection_ok={str(self.connection_ok).lower()}",
            f"first_packet_at={self.first_packet_at.isoformat() if self.first_packet_at else 'none'}",
            f"last_packet_at={self.last_packet_at.isoformat() if self.last_packet_at else 'none'}",
            f"packets_total={self.counters.packets_total}",
            f"packets_accepted={self.counters.packets_accepted}",
            f"packets_rejected={self.counters.packets_rejected}",
            f"packets_exact_duplicate={self.counters.packets_exact_duplicate}",
            f"packets_out_of_order={self.counters.packets_out_of_order}",
            f"packets_duplicate={self.counters.packets_duplicate}",
            f"packets_stale={self.counters.packets_stale}",
            f"packets_index={self.counters.packets_index}",
            f"packets_option={self.counters.packets_option}",
            f"packets_ce_received={self.counters.packets_ce_received}",
            f"packets_pe_received={self.counters.packets_pe_received}",
            f"packets_ce_accepted={self.counters.packets_ce_accepted}",
            f"packets_pe_accepted={self.counters.packets_pe_accepted}",
            f"packets_ce_rejected={self.counters.packets_ce_rejected}",
            f"packets_pe_rejected={self.counters.packets_pe_rejected}",
            f"contracts_with_packets={self.contracts_with_packets}",
            f"contracts_with_accepted={self.contracts_with_accepted}",
            f"contracts_without_accepted={self.contracts_without_accepted}",
            f"ce_contracts_with_accepted={self.ce_contracts_with_accepted}",
            f"pe_contracts_with_accepted={self.pe_contracts_with_accepted}",
            f"quotes_valid={self.counters.quotes_valid}",
            f"quotes_bid_missing={self.counters.quotes_bid_missing}",
            f"quotes_ask_missing={self.counters.quotes_ask_missing}",
            f"quotes_bid_non_positive={self.counters.quotes_bid_non_positive}",
            f"quotes_ask_non_positive={self.counters.quotes_ask_non_positive}",
            f"quotes_crossed_book={self.counters.quotes_crossed_book}",
            f"depth_missing={self.counters.depth_missing}",
            f"depth_invalid={self.counters.depth_invalid}",
            f"connection_errors={self.counters.connection_errors}",
            f"reconnect_attempts={self.counters.reconnect_attempts}",
            f"disconnect_events={self.counters.disconnect_events}",
            f"post_reconnect_ce_accepted={self.counters.post_reconnect_ce_accepted}",
            f"post_reconnect_pe_accepted={self.counters.post_reconnect_pe_accepted}",
            f"saw_data_healthy_before_disconnect={str(self.saw_data_healthy_before_disconnect).lower()}",
            f"saw_data_healthy_after_reconnect={str(self.saw_data_healthy_after_reconnect).lower()}",
            f"subscriptions_restored_after_reconnect={str(self.subscriptions_restored_after_reconnect).lower()}",
            f"reconnect_exhausted={str(self.reconnect_exhausted).lower()}",
            f"final_connection_state={self.final_connection_state or 'none'}",
            f"final_data_healthy={str(self.final_data_healthy).lower()}",
            f"final_subscriptions_restored={str(self.final_subscriptions_restored).lower()}",
            f"lifecycle_events={len(self.lifecycle_events)}",
            f"health_snapshots={len(self.health_snapshots)}",
            f"clean_shutdown={str(self.clean_shutdown).lower()}",
            f"interrupted={str(self.interrupted).lower()}",
            f"live_websocket_observed={str(self.live_websocket_observed).lower()}",
            f"genuine_option_packets_observed={str(self.genuine_option_packets_observed).lower()}",
            f"data_origin={ORIGIN_LABEL}",
        ]
        if self.initial_data_healthy_at is not None:
            lines.append(f"initial_data_healthy_at={self.initial_data_healthy_at.isoformat()}")
        if self.data_healthy_restored_at is not None:
            lines.append(f"data_healthy_restored_at={self.data_healthy_restored_at.isoformat()}")
        if self.contracts_missing_accepted:
            # Tradingsymbols only (durable identity); never tokens/secrets.
            preview = ",".join(self.contracts_missing_accepted[:20])
            lines.append(f"contracts_missing_accepted={preview}")
        if self.evidence_path:
            lines.append(f"evidence_path={self.evidence_path}")
        if self.reason:
            lines.append(f"status_reason={self.reason}")
        if self.reject_reasons:
            lines.append("reject_reasons=" + ",".join(self.reject_reasons[:20]))
        lines.append(
            f"live_options_data_validated={str(self.live_options_data_validated()).lower()}"
        )
        return lines

    def to_evidence_dict(self) -> dict[str, Any]:
        """JSON-serialisable report with no credential fields."""
        payload = {
            "command": "kite-options-smoke",
            "market_data_only": True,
            "paper_trades": False,
            "paper_journal": "not_used",
            "orders_placed": 0,
            "autonomous_execution": False,
            "evidence_mode": self.evidence_mode,
            "data_origin": ORIGIN_LABEL,
            "confirm_live_market_data": self.confirmed_live,
            "duration_seconds": self.duration_seconds,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "ended_at": self.ended_at.isoformat() if self.ended_at else None,
            "selected_expiry": (
                self.selected_expiry.isoformat() if self.selected_expiry else None
            ),
            "selected_contracts": self.selected_contracts,
            "selected_ce": self.selected_ce,
            "selected_pe": self.selected_pe,
            "connection_attempted": self.connection_attempted,
            "connection_ok": self.connection_ok,
            "first_packet_at": (
                self.first_packet_at.isoformat() if self.first_packet_at else None
            ),
            "last_packet_at": (
                self.last_packet_at.isoformat() if self.last_packet_at else None
            ),
            "counters": asdict(self.counters),
            "coverage": [asdict(item) for item in self.coverage],
            "contracts_with_packets": self.contracts_with_packets,
            "contracts_with_accepted": self.contracts_with_accepted,
            "contracts_without_accepted": self.contracts_without_accepted,
            "ce_contracts_with_accepted": self.ce_contracts_with_accepted,
            "pe_contracts_with_accepted": self.pe_contracts_with_accepted,
            "contracts_missing_accepted": list(self.contracts_missing_accepted),
            "clean_shutdown": self.clean_shutdown,
            "interrupted": self.interrupted,
            "live_websocket_observed": self.live_websocket_observed,
            "genuine_option_packets_observed": self.genuine_option_packets_observed,
            "live_options_data_validated": self.live_options_data_validated(),
            "status_reason": self.reason,
            "reject_reasons": list(self.reject_reasons),
            "lifecycle_events": list(self.lifecycle_events),
            "health_snapshots": list(self.health_snapshots),
            "initial_data_healthy_at": (
                self.initial_data_healthy_at.isoformat()
                if self.initial_data_healthy_at is not None
                else None
            ),
            "data_healthy_restored_at": (
                self.data_healthy_restored_at.isoformat()
                if self.data_healthy_restored_at is not None
                else None
            ),
            "saw_data_healthy_before_disconnect": self.saw_data_healthy_before_disconnect,
            "saw_data_healthy_after_reconnect": self.saw_data_healthy_after_reconnect,
            "subscriptions_restored_after_reconnect": self.subscriptions_restored_after_reconnect,
            "reconnect_exhausted": self.reconnect_exhausted,
            "final_connection_state": self.final_connection_state,
            "final_data_healthy": self.final_data_healthy,
            "final_subscriptions_restored": self.final_subscriptions_restored,
            "final_reliability": self.final_reliability,
        }
        assert_no_secrets(payload)
        return payload


def assert_no_secrets(payload: Any, *, path: str = "root") -> None:
    """Fail closed if a credential-like key appears in evidence."""
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            key_l = str(key).lower()
            if any(fragment in key_l for fragment in _SECRET_KEY_FRAGMENTS):
                raise SmokeConfigError(f"refusing to persist secret-like key at {path}.{key}")
            assert_no_secrets(value, path=f"{path}.{key}")
    elif isinstance(payload, (list, tuple)):
        for index, item in enumerate(payload):
            assert_no_secrets(item, path=f"{path}[{index}]")


def validate_duration(seconds: int | None) -> int:
    value = DEFAULT_DURATION_SECONDS if seconds is None else seconds
    if isinstance(value, bool) or not isinstance(value, int):
        raise SmokeConfigError("duration-seconds must be an integer")
    if value < MIN_DURATION_SECONDS:
        raise SmokeConfigError(
            f"duration-seconds must be at least {MIN_DURATION_SECONDS}"
        )
    if value > MAX_DURATION_SECONDS:
        raise SmokeConfigError(
            f"duration-seconds must be at most {MAX_DURATION_SECONDS}"
        )
    return value


def build_feed_from_masters(
    *,
    nse_rows: Sequence[Mapping[str, Any]],
    nfo_rows: Sequence[Mapping[str, Any]],
    today: date,
    anchor: Decimal,
    config: SelectionConfig | None = None,
) -> OptionsLiveFeed:
    """Build the NIFTY ATM±10 selection feed. Fail closed on selection errors."""
    settings = SelectionConfig() if config is None else config
    index = resolve_index_instrument(nse_rows)
    master = validate_master_rows(nfo_rows)
    expiry = resolve_expiry(master.contracts, today)
    interval = derive_strike_interval(master.contracts, expiry)
    selection = select_window(
        master.contracts,
        expiry=expiry,
        anchor=anchor,
        interval=interval,
        config=settings,
    )
    if selection.status == STATUS_FAILED_CLOSED:
        raise InstrumentSelectionError(
            "SELECTION_FAILED",
            selection.reason or "selection window failed closed",
        )
    return OptionsLiveFeed(
        index=index,
        contracts=master.contracts,
        selection=selection,
        config=settings,
    )


def _classify_ordering(
    previous: datetime | None,
    exchange_timestamp: datetime | None,
) -> str | None:
    """Return exact-duplicate / out-of-order label, or None if timestamp is advancing."""
    if exchange_timestamp is None:
        return None
    if previous is None:
        return None
    if exchange_timestamp == previous:
        return "EXACT_DUPLICATE"
    if exchange_timestamp < previous:
        return "OUT_OF_ORDER"
    return None


def _record_book_quality(counters: SmokeCounters, book: str | None) -> None:
    if book is None:
        counters.quotes_valid += 1
        return
    if book == "BID_MISSING":
        counters.quotes_bid_missing += 1
    elif book == "ASK_MISSING":
        counters.quotes_ask_missing += 1
    elif book == "BID_NON_POSITIVE":
        counters.quotes_bid_non_positive += 1
    elif book == "ASK_NON_POSITIVE":
        counters.quotes_ask_non_positive += 1
    elif book == "CROSSED_BOOK":
        counters.quotes_crossed_book += 1


def _record_depth_quality(counters: SmokeCounters, packet: Mapping[str, Any], quote: Any) -> None:
    if "depth" not in packet:
        counters.depth_missing += 1
        return
    raw_depth = packet.get("depth")
    if raw_depth is None:
        counters.depth_missing += 1
        return
    if not isinstance(raw_depth, Mapping):
        counters.depth_invalid += 1
        return
    if quote.bid_levels == 0 and quote.ask_levels == 0:
        counters.depth_missing += 1


def write_smoke_evidence(
    report: SmokeReport,
    *,
    root: Path | None = None,
    clock: Callable[[], datetime] | None = None,
) -> Path:
    """Persist report JSON under ``.kite/options_smoke/run_*`` (atomic, no overwrite)."""
    evidence_root = Path(root) if root is not None else EVIDENCE_ROOT
    evidence_root.mkdir(parents=True, exist_ok=True)
    now = (clock or (lambda: datetime.now(IST)))().astimezone(IST)
    stamp = now.strftime("%Y%m%dT%H%M%S%z")
    run_dir = evidence_root / f"run_{stamp}_options_smoke"
    suffix = 0
    while True:
        try:
            run_dir.mkdir(exist_ok=False)
            break
        except FileExistsError:
            suffix += 1
            run_dir = evidence_root / f"run_{stamp}_{suffix:02d}_options_smoke"
    target = run_dir / "smoke_report.json"
    payload = report.to_evidence_dict()
    tmp = run_dir / "smoke_report.json.tmp"
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    with tmp.open("x", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, target)
    report.evidence_path = str(target)
    return target


@dataclass
class KiteOptionsSmokeRunner:
    """Process packets through OptionsLiveFeed without PAPER or order side effects."""

    feed: OptionsLiveFeed
    evidence_mode: str = EVIDENCE_MODE_MOCK
    confirmed_live: bool = False
    duration_seconds: int = DEFAULT_DURATION_SECONDS
    clock: Callable[[], datetime] = field(default_factory=lambda: (lambda: datetime.now(IST)))
    sleeper: Callable[[float], None] = field(default=time.sleep)
    monotonic: Callable[[], float] = field(default=time.monotonic)
    stop_event: threading.Event | None = None
    persist_evidence: bool = False
    evidence_root: Path | None = None
    counters: SmokeCounters = field(default_factory=SmokeCounters)
    _reject_reasons: list[str] = field(default_factory=list, init=False, repr=False)
    _first_packet_at: datetime | None = field(default=None, init=False, repr=False)
    _last_packet_at: datetime | None = field(default=None, init=False, repr=False)
    _connection_attempted: bool = field(default=False, init=False, repr=False)
    _connection_ok: bool = field(default=False, init=False, repr=False)
    _interrupted: bool = field(default=False, init=False, repr=False)
    _clean_shutdown: bool = field(default=False, init=False, repr=False)
    _ticker: Any = field(default=None, init=False, repr=False)
    _lifecycle: OptionsTickerLifecycle | None = field(default=None, init=False, repr=False)
    _coverage: dict[int, ContractCoverage] = field(default_factory=dict, init=False, repr=False)
    _lifecycle_events: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _health_snapshots: list[dict[str, Any]] = field(default_factory=list, init=False, repr=False)
    _last_data_healthy: bool | None = field(default=None, init=False, repr=False)
    _reconnect_phase: bool = field(default=False, init=False, repr=False)
    _saw_disconnect: bool = field(default=False, init=False, repr=False)
    _saw_data_healthy_before_disconnect: bool = field(default=False, init=False, repr=False)
    _saw_data_healthy_after_reconnect: bool = field(default=False, init=False, repr=False)
    _subscriptions_restored_after_reconnect: bool = field(default=False, init=False, repr=False)
    _initial_data_healthy_at: datetime | None = field(default=None, init=False, repr=False)
    _data_healthy_restored_at: datetime | None = field(default=None, init=False, repr=False)
    _reconnect_exhausted: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        for contract in self.feed.selection.selected:
            self._coverage[contract.instrument_token] = ContractCoverage(
                instrument_token=contract.instrument_token,
                tradingsymbol=contract.tradingsymbol,
                option_type=contract.option_type,
            )

    def mark_connection(self, *, attempted: bool, ok: bool, error: str | None = None) -> None:
        self._connection_attempted = attempted
        self._connection_ok = ok
        if error:
            self.counters.connection_errors += 1
            self._reject_reasons.append(error)

    def record_lifecycle_event(
        self,
        event: str,
        detail: Mapping[str, Any] | None = None,
        *,
        at: datetime | None = None,
    ) -> None:
        """Append a redacted lifecycle/health event (no secrets)."""
        ts = at or self.clock()
        entry: dict[str, Any] = {
            "ts": ts.isoformat() if isinstance(ts, datetime) else str(ts),
            "event": event,
        }
        if detail:
            # Shallow copy; values must already be JSON-safe and non-secret.
            entry["detail"] = dict(detail)
        self._lifecycle_events.append(entry)
        if event == EVENT_DISCONNECTED:
            self.counters.disconnect_events += 1
            self._saw_disconnect = True
            self._reconnect_phase = True
        elif event in (EVENT_RECONNECTING, EVENT_RECONNECT_EXHAUSTED):
            self._reconnect_phase = True
            attempts = None if not detail else detail.get("reconnect_attempts")
            attempt = None if not detail else detail.get("attempt")
            if isinstance(attempts, int) and attempts >= 0:
                self.counters.reconnect_attempts = max(
                    self.counters.reconnect_attempts, attempts
                )
            elif isinstance(attempt, int) and attempt >= 0:
                self.counters.reconnect_attempts = max(
                    self.counters.reconnect_attempts, attempt
                )
            elif event == EVENT_RECONNECTING:
                self.counters.reconnect_attempts += 1
            if event == EVENT_RECONNECT_EXHAUSTED:
                self._reconnect_exhausted = True
        elif event == EVENT_CONNECTED_SUBS_RESTORED:
            if self._reconnect_phase and detail and detail.get("subscriptions_restored"):
                self._subscriptions_restored_after_reconnect = True

    def note_lifecycle_callback(self, event: str, detail: Mapping[str, Any]) -> None:
        """SDK lifecycle observer entry point used by OptionsTickerLifecycle.on_event."""
        self.record_lifecycle_event(event, detail)
        # Capture health immediately on transport transitions (may be packet-quiet).
        if event in {
            EVENT_DISCONNECTED,
            EVENT_RECONNECTING,
            EVENT_RECONNECT_EXHAUSTED,
            EVENT_CONNECTED_SUBS_RESTORED,
            EVENT_SHUTDOWN,
        }:
            self.sample_health(force_snapshot=True)

    def sample_health(self, *, force_snapshot: bool = False) -> None:
        """Record data_healthy transitions and optional reliability snapshots."""
        now = self.clock()
        try:
            health = self.feed.health(now)
            report = self.feed.reliability_report(now)
        except Exception as error:  # noqa: BLE001
            self.record_lifecycle_event(
                EVENT_DATA_UNHEALTHY,
                {"reason": f"health_sample_failed:{type(error).__name__}"},
                at=now,
            )
            return
        healthy = bool(health.data_healthy)
        if self._last_data_healthy is None or healthy != self._last_data_healthy:
            self.record_lifecycle_event(
                EVENT_DATA_HEALTHY if healthy else EVENT_DATA_UNHEALTHY,
                {
                    "data_healthy": healthy,
                    "connected": health.connected,
                    "subscriptions_restored": health.subscriptions_restored,
                    "connection_state": health.connection_state,
                    "ce_fresh": health.ce_fresh,
                    "pe_fresh": health.pe_fresh,
                    "reconnect_attempts": health.reconnect_attempts,
                },
                at=now,
            )
            if healthy:
                if self._initial_data_healthy_at is None:
                    self._initial_data_healthy_at = now
                if not self._saw_disconnect:
                    self._saw_data_healthy_before_disconnect = True
                if self._reconnect_phase:
                    self._saw_data_healthy_after_reconnect = True
                    if self._data_healthy_restored_at is None:
                        self._data_healthy_restored_at = now
            self._last_data_healthy = healthy
            force_snapshot = True
        if force_snapshot:
            snap = {
                "ts": now.isoformat(),
                "event": EVENT_HEALTH_SNAPSHOT,
                "reliability": report,
            }
            self._health_snapshots.append(snap)

    def _bump_side_received(self, option_type: str) -> None:
        if option_type == "CE":
            self.counters.packets_ce_received += 1
        elif option_type == "PE":
            self.counters.packets_pe_received += 1

    def _bump_side_accepted(self, option_type: str) -> None:
        if option_type == "CE":
            self.counters.packets_ce_accepted += 1
            if self._reconnect_phase and self.feed._subscriptions_restored:
                self.counters.post_reconnect_ce_accepted += 1
        elif option_type == "PE":
            self.counters.packets_pe_accepted += 1
            if self._reconnect_phase and self.feed._subscriptions_restored:
                self.counters.post_reconnect_pe_accepted += 1

    def _bump_side_rejected(self, option_type: str) -> None:
        if option_type == "CE":
            self.counters.packets_ce_rejected += 1
        elif option_type == "PE":
            self.counters.packets_pe_rejected += 1

    def ingest_packets(
        self,
        packets: Sequence[Mapping[str, Any]],
        *,
        received_at: datetime | None = None,
    ) -> list[str]:
        """Count, classify, and forward packets one-by-one through OptionsLiveFeed."""
        receipt = self.clock() if received_at is None else received_at
        now = self.clock()
        all_rejections: list[str] = []

        for packet in packets:
            self.counters.packets_total += 1
            if self._first_packet_at is None:
                self._first_packet_at = receipt
            self._last_packet_at = receipt

            if not isinstance(packet, Mapping):
                self.counters.packets_rejected += 1
                all_rejections.append("PACKET_NOT_MAPPING")
                self._reject_reasons.append("PACKET_NOT_MAPPING")
                continue
            try:
                token = int(packet.get("instrument_token"))
            except (TypeError, ValueError):
                self.counters.packets_rejected += 1
                all_rejections.append("TOKEN_INVALID")
                self._reject_reasons.append("TOKEN_INVALID")
                continue

            if token == self.feed.index.instrument_token:
                self.counters.packets_index += 1
                previous = self.feed._last_exchange_by_token.get(token)
                try:
                    index_obs = extract_index_observation(
                        packet,
                        received_at=receipt,
                        expected_token=token,
                    )
                    index_tick_ts = index_obs.exchange_timestamp
                except InstrumentSelectionError as error:
                    index_tick_ts = None
                    rejections = self.feed.ingest_packets([packet], received_at=receipt)
                    reasons = rejections or [error.code]
                    self.counters.packets_rejected += 1
                    all_rejections.extend(reasons)
                    self._reject_reasons.extend(reasons)
                    continue
                ordering = _classify_ordering(previous, index_tick_ts)
                rejections = self.feed.ingest_packets([packet], received_at=receipt)
                if rejections:
                    self.counters.packets_rejected += 1
                    all_rejections.extend(rejections)
                    self._reject_reasons.extend(rejections)
                    if (
                        "EXACT_DUPLICATE" in rejections
                        or "OUT_OF_ORDER" in rejections
                        or "OUT_OF_ORDER_OR_DUPLICATE" in rejections
                    ):
                        if ordering == "EXACT_DUPLICATE" or "EXACT_DUPLICATE" in rejections:
                            self.counters.packets_exact_duplicate += 1
                            self.counters.packets_duplicate += 1
                        else:
                            self.counters.packets_out_of_order += 1
                else:
                    self.counters.packets_accepted += 1
                continue

            contract = self.feed._by_token.get(token)
            if contract is None:
                rejections = self.feed.ingest_packets([packet], received_at=receipt)
                self.counters.packets_rejected += 1
                reasons = rejections or ["UNKNOWN_OR_UNSUBSCRIBED_TOKEN"]
                all_rejections.extend(reasons)
                self._reject_reasons.extend(reasons)
                continue

            self.counters.packets_option += 1
            option_type = contract.option_type
            self._bump_side_received(option_type)
            coverage = self._coverage[token]
            coverage.packets_received += 1

            quote = extract_option_quote(packet, received_at=receipt)
            book = book_verdict(quote.bid, quote.ask)
            _record_book_quality(self.counters, book)
            _record_depth_quality(self.counters, packet, quote)

            stale = freshness_verdict(
                quote.exchange_timestamp,
                quote.received_at,
                now,
                self.feed.config.max_quote_age_seconds,
            )
            if stale in ("STALE_EXCHANGE_TIME", "STALE_RECEIPT_TIME"):
                self.counters.packets_stale += 1
                self._reject_reasons.append(stale)

            previous = self.feed._last_exchange_by_token.get(token)
            ordering = _classify_ordering(previous, quote.exchange_timestamp)
            rejections = self.feed.ingest_packets([packet], received_at=receipt)
            if rejections:
                self.counters.packets_rejected += 1
                coverage.packets_rejected += 1
                self._bump_side_rejected(option_type)
                all_rejections.extend(rejections)
                self._reject_reasons.extend(rejections)
                if (
                    "EXACT_DUPLICATE" in rejections
                    or "OUT_OF_ORDER" in rejections
                    or "OUT_OF_ORDER_OR_DUPLICATE" in rejections
                ):
                    if ordering == "EXACT_DUPLICATE" or "EXACT_DUPLICATE" in rejections:
                        self.counters.packets_exact_duplicate += 1
                        self.counters.packets_duplicate += 1
                    elif ordering == "OUT_OF_ORDER" or "OUT_OF_ORDER" in rejections:
                        self.counters.packets_out_of_order += 1
                    else:
                        # Timestamp missing or unclassified; do not call it a duplicate.
                        self.counters.packets_out_of_order += 1
            else:
                self.counters.packets_accepted += 1
                coverage.packets_accepted += 1
                self._bump_side_accepted(option_type)

        self.sample_health()
        return all_rejections

    def _coverage_summary(self) -> dict[str, Any]:
        items = tuple(self._coverage[token] for token in sorted(self._coverage))
        with_packets = sum(1 for item in items if item.had_packet)
        with_accepted = sum(1 for item in items if item.had_accepted)
        missing = tuple(
            item.tradingsymbol for item in items if not item.had_accepted
        )
        ce_ok = sum(
            1 for item in items if item.option_type == "CE" and item.had_accepted
        )
        pe_ok = sum(
            1 for item in items if item.option_type == "PE" and item.had_accepted
        )
        return {
            "coverage": items,
            "contracts_with_packets": with_packets,
            "contracts_with_accepted": with_accepted,
            "contracts_without_accepted": len(items) - with_accepted,
            "ce_contracts_with_accepted": ce_ok,
            "pe_contracts_with_accepted": pe_ok,
            "contracts_missing_accepted": missing,
        }

    def run_bounded(
        self,
        *,
        packet_source: Callable[[], Sequence[Mapping[str, Any]]] | None = None,
        connect: Callable[["KiteOptionsSmokeRunner"], None] | None = None,
        disconnect: Callable[["KiteOptionsSmokeRunner"], None] | None = None,
    ) -> SmokeReport:
        """Run until duration elapses, stop_event is set, or interruption."""
        started = self.clock()
        stop = self.stop_event or threading.Event()
        reason = None
        try:
            if connect is not None:
                self._connection_attempted = True
                try:
                    connect(self)
                    # B5: do not mark_connected here. Threaded KiteTicker.connect()
                    # returns before on_connect; only handle_ticker_connect / an
                    # explicit non-ticker mock path may claim connected+restored.
                    if self._lifecycle is None and self._connection_ok:
                        self.feed.mark_connected(subscribed=self.feed.subscription_tokens())
                        self.sample_health(force_snapshot=True)
                except Exception as error:  # noqa: BLE001 - type name only in report
                    self._connection_ok = False
                    self.counters.connection_errors += 1
                    reason = f"connection_failed:{type(error).__name__}"
                    self._reject_reasons.append(reason)
            deadline = self.monotonic() + self.duration_seconds
            try:
                while self.monotonic() < deadline and not stop.is_set():
                    if packet_source is not None:
                        batch = packet_source()
                        if batch:
                            self.ingest_packets(batch)
                    elif self._lifecycle is not None:
                        # Live ticker path: sample health even between quiet ticks.
                        self.sample_health()
                    self.sleeper(0.05)
            except KeyboardInterrupt:
                stop.set()
                self._interrupted = True
                reason = "keyboard_interrupt"
            if stop.is_set():
                self._interrupted = True
                reason = reason or "interrupted"
            else:
                reason = reason or "duration_elapsed"
        finally:
            try:
                if disconnect is not None:
                    disconnect(self)
                self.feed.mark_disconnected(reason="smoke_shutdown")
                self._clean_shutdown = True
            except Exception as error:  # noqa: BLE001
                self._clean_shutdown = False
                self.counters.connection_errors += 1
                self._reject_reasons.append(f"shutdown_failed:{type(error).__name__}")
        ended = self.clock()
        self.sample_health(force_snapshot=True)
        final_reliability: dict[str, Any] | None = None
        final_subs = False
        final_data_healthy = False
        final_state: str | None = None
        try:
            final_reliability = self.feed.reliability_report(ended)
            final_health = self.feed.health(ended)
            final_subs = final_health.subscriptions_restored
            final_data_healthy = final_health.data_healthy
            final_state = final_health.connection_state
            self._reconnect_exhausted = (
                self._reconnect_exhausted or final_health.reconnect_exhausted
            )
        except Exception:  # noqa: BLE001
            final_reliability = None
        live_obs = self.evidence_mode == EVIDENCE_MODE_LIVE and self._connection_ok
        option_obs = (
            self.counters.packets_option > 0
            and self.counters.packets_accepted > 0
            and self.counters.packets_ce_accepted > 0
            and self.counters.packets_pe_accepted > 0
        )
        summary = self._coverage_summary()
        report = SmokeReport(
            evidence_mode=self.evidence_mode,
            confirmed_live=self.confirmed_live,
            duration_seconds=self.duration_seconds,
            started_at=started,
            ended_at=ended,
            selected_expiry=self.feed.selection.expiry,
            selected_contracts=len(self.feed.selection.selected),
            selected_ce=sum(1 for c in self.feed.selection.selected if c.option_type == "CE"),
            selected_pe=sum(1 for c in self.feed.selection.selected if c.option_type == "PE"),
            connection_attempted=self._connection_attempted,
            connection_ok=self._connection_ok,
            first_packet_at=self._first_packet_at,
            last_packet_at=self._last_packet_at,
            counters=self.counters,
            clean_shutdown=self._clean_shutdown,
            interrupted=self._interrupted,
            live_websocket_observed=live_obs and self.evidence_mode == EVIDENCE_MODE_LIVE,
            genuine_option_packets_observed=(
                live_obs and option_obs and self.evidence_mode == EVIDENCE_MODE_LIVE
            ),
            reason=reason,
            reject_reasons=tuple(dict.fromkeys(self._reject_reasons)),
            contracts_with_packets=summary["contracts_with_packets"],
            contracts_with_accepted=summary["contracts_with_accepted"],
            contracts_without_accepted=summary["contracts_without_accepted"],
            ce_contracts_with_accepted=summary["ce_contracts_with_accepted"],
            pe_contracts_with_accepted=summary["pe_contracts_with_accepted"],
            contracts_missing_accepted=summary["contracts_missing_accepted"],
            coverage=summary["coverage"],
            lifecycle_events=tuple(self._lifecycle_events),
            health_snapshots=tuple(self._health_snapshots),
            initial_data_healthy_at=self._initial_data_healthy_at,
            data_healthy_restored_at=self._data_healthy_restored_at,
            saw_data_healthy_before_disconnect=self._saw_data_healthy_before_disconnect,
            saw_data_healthy_after_reconnect=self._saw_data_healthy_after_reconnect,
            subscriptions_restored_after_reconnect=self._subscriptions_restored_after_reconnect,
            reconnect_exhausted=self._reconnect_exhausted,
            final_connection_state=final_state,
            final_data_healthy=final_data_healthy,
            final_subscriptions_restored=final_subs,
            final_reliability=final_reliability,
        )
        if self.persist_evidence:
            write_smoke_evidence(
                report,
                root=self.evidence_root,
                clock=self.clock,
            )
        return report


def run_mocked_smoke(
    feed: OptionsLiveFeed,
    packets: Sequence[Mapping[str, Any]],
    *,
    duration_seconds: int = MIN_DURATION_SECONDS,
    clock: Callable[[], datetime] | None = None,
    connect_ok: bool = True,
    fail_connect: bool = False,
    interrupt: bool = False,
    raise_keyboard_interrupt: bool = False,
    persist_evidence: bool = False,
    evidence_root: Path | None = None,
) -> SmokeReport:
    """Deterministic smoke path for unit tests. Never opens a network socket."""
    stop = threading.Event()
    emitted = {"done": False}

    def packet_source():
        if emitted["done"]:
            return ()
        emitted["done"] = True
        return packets

    def connect(runner: KiteOptionsSmokeRunner) -> None:
        if fail_connect or not connect_ok:
            raise ConnectionError("mock connection refused")
        runner.mark_connection(attempted=True, ok=True)

    def disconnect(runner: KiteOptionsSmokeRunner) -> None:
        runner._ticker = None

    def sleeper(_seconds: float) -> None:
        if raise_keyboard_interrupt:
            raise KeyboardInterrupt()

    if interrupt:
        stop.set()

    ticks = {"t": 0.0}

    def mono() -> float:
        return ticks["t"]

    def advancing_sleeper(seconds: float) -> None:
        sleeper(seconds)
        ticks["t"] += max(float(seconds), 0.05) + duration_seconds

    runner = KiteOptionsSmokeRunner(
        feed=feed,
        evidence_mode=EVIDENCE_MODE_MOCK,
        confirmed_live=False,
        duration_seconds=duration_seconds,
        clock=clock or (lambda: datetime.now(IST)),
        sleeper=advancing_sleeper,
        monotonic=mono,
        stop_event=stop,
        persist_evidence=persist_evidence,
        evidence_root=evidence_root,
    )
    return runner.run_bounded(
        packet_source=packet_source,
        connect=connect,
        disconnect=disconnect,
    )


def _index_ltp_from_quote_payload(payload: Mapping[str, Any], contract_id: str) -> Decimal:
    block = payload.get(contract_id) if isinstance(payload, Mapping) else None
    if not isinstance(block, Mapping):
        raise InstrumentSelectionError("INDEX_QUOTE_MISSING", f"no quote for {contract_id}")
    last = block.get("last_price")
    if last is None and isinstance(block.get("ohlc"), Mapping):
        last = block["ohlc"].get("close")
    try:
        price = Decimal(str(last))
    except Exception as error:  # noqa: BLE001
        raise InstrumentSelectionError("INDEX_LTP_INVALID", "index last_price is not numeric") from error
    if price <= 0:
        raise InstrumentSelectionError("INDEX_LTP_INVALID", "index last_price must be positive")
    return price


def build_live_kite_session(
    *,
    kite_factory: Callable[[str], Any] | None = None,
    ticker_factory: Callable[[str, str], Any] | None = None,
) -> tuple[Any, Any, tuple[str, ...]]:
    """Load stored Kite session and clients. Secrets are held only for redaction."""
    from kiteconnect import KiteTicker

    from src.integrations.kite.config import load_kite_config
    from src.integrations.kite.errors import KiteSessionExpiredError
    from src.integrations.kite.storage import LocalTokenStore

    config = load_kite_config()
    store = LocalTokenStore(config.token_store_path)
    session = store.load()
    if session is None or not getattr(session, "access_token", None):
        raise KiteSessionExpiredError(
            "No stored Kite session. Authenticate before running kite-options-smoke."
        )
    factory = kite_factory or (
        lambda api_key: __import__(
            "kiteconnect", fromlist=["KiteConnect"]
        ).KiteConnect(api_key=api_key)
    )
    from src.operations.read_only_kite import read_only

    kite = factory(config.api_key)
    kite.set_access_token(session.access_token)
    kite = read_only(kite)
    secrets = (config.api_secret, session.access_token)
    make_ticker = ticker_factory or (
        lambda api_key, access_token: KiteTicker(api_key=api_key, access_token=access_token)
    )
    ticker = make_ticker(config.api_key, session.access_token)
    return kite, ticker, secrets


def fetch_masters_and_anchor(
    kite: Any,
    *,
    secrets: Sequence[str] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Decimal]:
    """Market-data-only REST: NSE + NFO masters and NIFTY index LTP for ATM."""
    from src.integrations.kite.redact import safe_error_text

    try:
        nse_rows = kite.instruments("NSE")
        nfo_rows = kite.instruments("NFO")
    except Exception as error:  # noqa: BLE001
        raise InstrumentSelectionError(
            "MASTER_FETCH_FAILED",
            safe_error_text(error, secrets)[:200],
        ) from error
    if not isinstance(nse_rows, (list, tuple)) or not isinstance(nfo_rows, (list, tuple)):
        raise InstrumentSelectionError("MASTER_INVALID", "instrument masters must be sequences")
    index = resolve_index_instrument(nse_rows)
    try:
        payload = kite.quote([index.contract_id])
    except Exception as error:  # noqa: BLE001
        raise InstrumentSelectionError(
            "INDEX_QUOTE_FAILED",
            safe_error_text(error, secrets)[:200],
        ) from error
    anchor = _index_ltp_from_quote_payload(payload, index.contract_id)
    return [dict(r) for r in nse_rows], [dict(r) for r in nfo_rows], anchor


def attach_ticker_to_runner(
    runner: KiteOptionsSmokeRunner,
    ticker: Any,
    feed: OptionsLiveFeed,
    *,
    stop: threading.Event,
) -> OptionsTickerLifecycle:
    """Wire KiteTicker callbacks into the smoke runner via feed lifecycle.

    KiteTicker owns transport auto-reconnect. Callbacks drive the existing
    reconnect state machine; no competing reconnect loop is started here.
    """

    def on_ticks(batch: Sequence[Mapping[str, Any]]) -> None:
        runner.ingest_packets(batch)

    def on_connection_error(code: Any, _reason: Any) -> None:
        runner.counters.connection_errors += 1
        runner._reject_reasons.append(f"ticker_error:{code}")

    def on_event(event: str, detail: Mapping[str, Any]) -> None:
        runner.note_lifecycle_callback(event, detail)

    configure_ticker_reconnect_bounds(ticker, feed.max_reconnect_attempts)

    # Wrap connect to also mark smoke connection evidence.
    lifecycle = OptionsTickerLifecycle(
        feed=feed,
        on_ticks=on_ticks,
        on_connection_error=on_connection_error,
        on_event=on_event,
        stop_event=stop,
    )
    lifecycle.attach(ticker)
    previous_connect = ticker.on_connect

    def on_connect(ws: Any, response: Any) -> None:
        # connection_ok only after the SDK on_connect callback — never from
        # threaded connect() returning (B5).
        runner.mark_connection(attempted=True, ok=True)
        if callable(previous_connect):
            previous_connect(ws, response)

    ticker.on_connect = on_connect
    runner._ticker = ticker
    runner._lifecycle = lifecycle
    return lifecycle


def close_ticker(ticker: Any, *, timeout_seconds: float = 2.0) -> bool:
    closed = threading.Event()

    def _mark(*_args: Any, **_kwargs: Any) -> None:
        closed.set()

    previous = getattr(ticker, "on_close", None)

    def on_close(ws: Any, code: Any, reason: Any) -> None:
        if callable(previous):
            try:
                previous(ws, code, reason)
            except Exception:  # noqa: BLE001
                pass
        _mark()

    ticker.on_close = on_close
    try:
        close_fn = getattr(ticker, "close", None)
        if close_fn is not None:
            close_fn(1000, "kite-options-smoke complete")
            if not closed.is_set():
                closed.set()
        else:
            stop_fn = getattr(ticker, "stop", None)
            if stop_fn is not None:
                stop_fn()
            closed.set()
    except Exception:  # noqa: BLE001
        return False
    return closed.wait(timeout_seconds)


def run_live_smoke(
    *,
    duration_seconds: int,
    confirmed_live: bool,
    kite: Any | None = None,
    ticker: Any | None = None,
    secrets: Sequence[str] = (),
    nse_rows: Sequence[Mapping[str, Any]] | None = None,
    nfo_rows: Sequence[Mapping[str, Any]] | None = None,
    anchor: Decimal | None = None,
    today: date | None = None,
    clock: Callable[[], datetime] | None = None,
    sleeper: Callable[[float], None] | None = None,
    monotonic: Callable[[], float] | None = None,
    connect_ticker: bool = True,
    persist_evidence: bool = True,
    evidence_root: Path | None = None,
) -> SmokeReport:
    """Operator live path. Requires confirm. Injectable clients keep unit tests offline."""
    if not confirmed_live:
        raise SmokeConfigError("--confirm-live-market-data is required")
    duration = validate_duration(duration_seconds)
    now_fn = clock or (lambda: datetime.now(IST))
    stop = threading.Event()

    if nse_rows is None or nfo_rows is None or anchor is None:
        if kite is None:
            kite, ticker, secrets = build_live_kite_session()
        nse_rows, nfo_rows, anchor = fetch_masters_and_anchor(kite, secrets=secrets)

    feed = build_feed_from_masters(
        nse_rows=nse_rows,
        nfo_rows=nfo_rows,
        today=today or now_fn().date(),
        anchor=anchor,
    )

    sleep_fn = sleeper or time.sleep
    mono_fn = monotonic or time.monotonic
    if sleeper is not None and monotonic is None:
        ticks = {"t": 0.0}

        def mono_fn() -> float:
            return ticks["t"]

        real_sleep = sleep_fn

        def sleep_fn(seconds: float) -> None:
            real_sleep(seconds)
            ticks["t"] += max(float(seconds), 0.05) + duration

    runner = KiteOptionsSmokeRunner(
        feed=feed,
        evidence_mode=EVIDENCE_MODE_LIVE,
        confirmed_live=True,
        duration_seconds=duration,
        clock=now_fn,
        sleeper=sleep_fn,
        monotonic=mono_fn,
        stop_event=stop,
        persist_evidence=persist_evidence,
        evidence_root=evidence_root,
    )

    def connect(active: KiteOptionsSmokeRunner) -> None:
        if not connect_ticker:
            active.mark_connection(attempted=True, ok=True)
            feed.mark_connected(subscribed=feed.subscription_tokens())
            return
        if ticker is None:
            raise ConnectionError("ticker client unavailable")
        attach_ticker_to_runner(active, ticker, feed, stop=stop)
        ticker.connect(threaded=True)

    def disconnect(active: KiteOptionsSmokeRunner) -> None:
        stop.set()
        lifecycle = getattr(active, "_lifecycle", None)
        if isinstance(lifecycle, OptionsTickerLifecycle):
            lifecycle.shutdown(reason="smoke_shutdown")
        else:
            feed.request_shutdown(reason="smoke_shutdown")
        client = active._ticker
        if client is not None:
            close_ticker(client)
        active._ticker = None

    return runner.run_bounded(connect=connect, disconnect=disconnect)
