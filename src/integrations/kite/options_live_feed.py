"""Live NIFTY options market-data buffer and subscription controller.

Accepts mocked or real KiteTicker packets. Restores subscriptions after disconnect.
Never places orders, never opens PostgreSQL, never prints secrets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Mapping, Sequence

from src.market_data.observations import MarketObservation
from src.integrations.kite.nfo_instruments import (
    IndexInstrument,
    InstrumentSelectionError,
    OptionContract,
    token_to_contract_map,
)
from src.integrations.kite.option_quotes import (
    ORIGIN_KITE_LIVE,
    IndexObservation,
    QuoteObservation,
    book_verdict,
    extract_index_observation,
    extract_option_quote,
    freshness_verdict,
    to_market_observation,
)
from src.integrations.kite.option_selection import (
    STATUS_FAILED_CLOSED,
    SelectionConfig,
    WindowSelection,
    derive_strike_interval,
    resolve_expiry,
    select_window,
)
from src.market_data.session import IST

FEED_CONNECTED = "CONNECTED"
FEED_DISCONNECTED = "DISCONNECTED"
FEED_DEGRADED = "DEGRADED"

# Transport / recovery lifecycle (distinct from data-healthy).
CONN_DISCONNECTED = "DISCONNECTED"
CONN_CONNECTED = "CONNECTED"
CONN_RECONNECTING = "RECONNECTING"
CONN_EXHAUSTED = "EXHAUSTED"

CONTRACT_FRESH = "FRESH"
CONTRACT_STALE = "STALE"
CONTRACT_MISSING = "MISSING"
CONTRACT_INVALID_BOOK = "INVALID_BOOK"

DEFAULT_MAX_RECONNECT_ATTEMPTS = 5


@dataclass(frozen=True)
class ContractFreshness:
    """Per-selected-contract freshness for reliability reporting."""

    instrument_token: int
    tradingsymbol: str
    option_type: str
    status: str


@dataclass
class LiveFeedHealth:
    state: str
    reason: str | None
    connected: bool
    subscribed_tokens: int
    last_index_at: datetime | None
    last_option_at: datetime | None
    origin: str = ORIGIN_KITE_LIVE
    # M12.2 reliability fields (additive).
    connection_state: str = CONN_DISCONNECTED
    subscriptions_restored: bool = False
    expected_subscriptions: int = 0
    data_healthy: bool = False
    contracts_fresh: int = 0
    contracts_stale: int = 0
    contracts_missing: int = 0
    contracts_invalid_book: int = 0
    ce_fresh: int = 0
    pe_fresh: int = 0
    reconnect_attempts: int = 0
    reconnect_exhausted: bool = False
    max_reconnect_attempts: int = DEFAULT_MAX_RECONNECT_ATTEMPTS


@dataclass
class OptionsLiveFeed:
    """In-memory live options feed. WebSocket transport is injected for tests and live use."""

    index: IndexInstrument
    contracts: tuple[OptionContract, ...]
    selection: WindowSelection
    config: SelectionConfig = field(default_factory=SelectionConfig)
    metadata_version: str = "nfo-master-1"
    ticker_factory: Callable[..., Any] | None = None
    max_reconnect_attempts: int = DEFAULT_MAX_RECONNECT_ATTEMPTS
    _by_token: dict[int, OptionContract] = field(init=False, repr=False)
    _quotes: dict[int, QuoteObservation] = field(default_factory=dict, init=False, repr=False)
    _index_tick: IndexObservation | None = field(default=None, init=False, repr=False)
    _connected: bool = field(default=False, init=False, repr=False)
    _subscribed: tuple[int, ...] = field(default=(), init=False, repr=False)
    _subscriptions_restored: bool = field(default=False, init=False, repr=False)
    _reason: str | None = field(default=None, init=False, repr=False)
    _last_exchange_by_token: dict[int, datetime] = field(default_factory=dict, init=False, repr=False)
    _emitted_keys: set[str] = field(default_factory=set, init=False, repr=False)
    _ticker: Any = field(default=None, init=False, repr=False)
    _connection_state: str = field(default=CONN_DISCONNECTED, init=False, repr=False)
    _reconnect_attempts: int = field(default=0, init=False, repr=False)
    _reconnect_exhausted: bool = field(default=False, init=False, repr=False)
    _stopped: bool = field(default=False, init=False, repr=False)
    _saw_connect: bool = field(default=False, init=False, repr=False)
    # Incremented on each successful subscribe restore; quotes must be accepted
    # after the current generation before data_healthy can become true.
    _subscription_generation: int = field(default=0, init=False, repr=False)
    _quote_generation: dict[int, int] = field(default_factory=dict, init=False, repr=False)
    _index_generation: int = field(default=0, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.max_reconnect_attempts < 1:
            raise ValueError("max_reconnect_attempts must be >= 1")
        if self.selection.status == STATUS_FAILED_CLOSED:
            raise InstrumentSelectionError(
                "SELECTION_FAILED",
                self.selection.reason or "selection window failed closed",
            )
        selected = self.selection.selected
        known_tokens = {item.instrument_token for item in self.contracts}
        for contract in selected:
            if contract.instrument_token not in known_tokens:
                raise InstrumentSelectionError(
                    "UNKNOWN_CONTRACT",
                    f"{contract.contract_id} is not in the validated master set",
                )
        self._by_token = token_to_contract_map(selected)

    @classmethod
    def from_masters(
        cls,
        *,
        nse_rows: Sequence[Mapping[str, Any]],
        nfo_rows: Sequence[Mapping[str, Any]],
        today: date,
        anchor: Decimal,
        config: SelectionConfig | None = None,
        ticker_factory: Callable[..., Any] | None = None,
    ) -> "OptionsLiveFeed":
        from src.integrations.kite.nfo_instruments import resolve_index_instrument, validate_master_rows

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
        return cls(
            index=index,
            contracts=master.contracts,
            selection=selection,
            config=settings,
            ticker_factory=ticker_factory,
        )

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def stopped(self) -> bool:
        """True after operator shutdown; ticker callbacks must not revive the feed."""
        return self._stopped

    @property
    def subscription_generation(self) -> int:
        """Current subscription generation; quotes must match this to count as fresh."""
        return self._subscription_generation

    def has_buffered_quote(self, instrument_token: int) -> bool:
        """True when a quote buffer entry exists (may be ineligible for current generation)."""
        return int(instrument_token) in self._quotes

    @property
    def origin(self) -> str:
        return ORIGIN_KITE_LIVE

    def subscription_tokens(self) -> tuple[int, ...]:
        return (self.index.instrument_token,) + self.selection.option_tokens()

    def contract_freshness(self, now: datetime) -> tuple[ContractFreshness, ...]:
        """Per-contract freshness for the selected window. Never invents quotes."""
        if now.tzinfo is None:
            raise InstrumentSelectionError("CLOCK_NAIVE", "freshness clock must be timezone-aware")
        rows: list[ContractFreshness] = []
        generation = self._subscription_generation
        for contract in self.selection.selected:
            quote = self._quotes.get(contract.instrument_token)
            if quote is None:
                status = CONTRACT_MISSING
            elif self._quote_generation.get(contract.instrument_token, 0) != generation:
                # Retained pre-disconnect/reconnect quotes are not eligible.
                status = CONTRACT_MISSING
            elif book_verdict(quote.bid, quote.ask) is not None:
                status = CONTRACT_INVALID_BOOK
            elif (
                freshness_verdict(
                    quote.exchange_timestamp,
                    quote.received_at,
                    now,
                    self.config.max_quote_age_seconds,
                )
                is not None
            ):
                status = CONTRACT_STALE
            else:
                status = CONTRACT_FRESH
            rows.append(
                ContractFreshness(
                    instrument_token=contract.instrument_token,
                    tradingsymbol=contract.tradingsymbol,
                    option_type=contract.option_type,
                    status=status,
                )
            )
        return tuple(rows)

    def _subscriptions_match_expected(self) -> bool:
        expected = self.subscription_tokens()
        return (
            self._subscriptions_restored
            and len(self._subscribed) == len(expected)
            and set(self._subscribed) == set(expected)
        )

    def health(self, now: datetime) -> LiveFeedHealth:
        """Connectivity vs data quality.

        FEED_CONNECTED requires transport connected, restored subscriptions matching
        the selection, and a fresh index. ``data_healthy`` additionally requires every
        selected option contract to have a fresh, valid book — required for chain
        trading decisions. Stale quotes never count as data-healthy.
        """
        coverage = self.contract_freshness(now) if self.selection.selected else ()
        fresh = sum(1 for row in coverage if row.status == CONTRACT_FRESH)
        stale = sum(1 for row in coverage if row.status == CONTRACT_STALE)
        missing = sum(1 for row in coverage if row.status == CONTRACT_MISSING)
        invalid = sum(1 for row in coverage if row.status == CONTRACT_INVALID_BOOK)
        ce_fresh = sum(
            1 for row in coverage if row.option_type == "CE" and row.status == CONTRACT_FRESH
        )
        pe_fresh = sum(
            1 for row in coverage if row.option_type == "PE" and row.status == CONTRACT_FRESH
        )
        expected = len(self.subscription_tokens())
        subs_ok = self._subscriptions_match_expected()
        index_ok = False
        index_reason = None
        if self._index_tick is None:
            index_reason = "index_quote_missing"
        elif self._index_generation != self._subscription_generation:
            index_reason = "index_quote_missing"
        else:
            index_stale = freshness_verdict(
                self._index_tick.exchange_timestamp,
                self._index_tick.received_at,
                now,
                self.config.max_quote_age_seconds,
            )
            if index_stale is not None:
                index_reason = index_stale
            else:
                index_ok = True
        ce_selected = sum(1 for row in coverage if row.option_type == "CE")
        pe_selected = sum(1 for row in coverage if row.option_type == "PE")
        data_healthy = (
            not self._stopped
            and self._connected
            and subs_ok
            and index_ok
            and fresh == len(coverage)
            and len(coverage) > 0
            and ce_fresh == ce_selected
            and pe_fresh == pe_selected
            and ce_selected > 0
            and pe_selected > 0
            and not self._reconnect_exhausted
            and self._connection_state != CONN_RECONNECTING
        )

        def _pack(*, state: str, reason: str | None, connected: bool) -> LiveFeedHealth:
            return LiveFeedHealth(
                state=state,
                reason=reason,
                connected=connected,
                subscribed_tokens=len(self._subscribed),
                last_index_at=(
                    None if self._index_tick is None else self._index_tick.received_at
                ),
                last_option_at=self._latest_option_receipt(),
                connection_state=self._connection_state,
                subscriptions_restored=subs_ok,
                expected_subscriptions=expected,
                data_healthy=data_healthy,
                contracts_fresh=fresh,
                contracts_stale=stale,
                contracts_missing=missing,
                contracts_invalid_book=invalid,
                ce_fresh=ce_fresh,
                pe_fresh=pe_fresh,
                reconnect_attempts=self._reconnect_attempts,
                reconnect_exhausted=self._reconnect_exhausted,
                max_reconnect_attempts=self.max_reconnect_attempts,
            )

        if self._stopped:
            return _pack(
                state=FEED_DISCONNECTED,
                reason=self._reason or "shutdown",
                connected=False,
            )
        if self._reconnect_exhausted or self._connection_state == CONN_EXHAUSTED:
            return _pack(
                state=FEED_DISCONNECTED,
                reason=self._reason or "reconnect_exhausted",
                connected=False,
            )
        if self._connection_state == CONN_RECONNECTING:
            return _pack(
                state=FEED_DEGRADED,
                reason=self._reason or "reconnecting",
                connected=False,
            )
        if not self._connected:
            return _pack(
                state=FEED_DISCONNECTED,
                reason=self._reason or "disconnected",
                connected=False,
            )
        if not subs_ok:
            return _pack(
                state=FEED_DEGRADED,
                reason="subscriptions_not_restored",
                connected=True,
            )
        if not index_ok:
            return _pack(
                state=FEED_DEGRADED,
                reason=index_reason or "index_quote_missing",
                connected=True,
            )
        return _pack(state=FEED_CONNECTED, reason=None, connected=True)

    def mark_connected(self, *, subscribed: Sequence[int] | None = None) -> None:
        if self._stopped:
            return
        self._connected = True
        self._connection_state = CONN_CONNECTED
        self._reason = None
        self._saw_connect = True
        if subscribed is not None:
            self._subscribed = tuple(int(token) for token in subscribed)
            expected = self.subscription_tokens()
            self._subscriptions_restored = set(self._subscribed) == set(expected)

    def mark_disconnected(self, *, reason: str = "websocket_disconnect") -> None:
        """Invalidate connectivity and subscription restoration immediately.

        Does not invent or clear last quotes; freshness gates keep them ineligible.
        Does not start a transport reconnect loop — KiteTicker owns that.
        """
        self._connected = False
        self._subscriptions_restored = False
        self._reason = reason
        if self._stopped:
            return
        if self._connection_state != CONN_EXHAUSTED:
            self._connection_state = CONN_DISCONNECTED
        # Preserve last quotes; do not invent exits or prices.

    def note_connection_failure(self, *, reason: str = "connection_failed") -> None:
        """Record an initial or reconnect transport failure without claiming health."""
        if self._stopped:
            return
        self._connected = False
        self._subscriptions_restored = False
        self._reason = reason
        if self._connection_state != CONN_EXHAUSTED:
            self._connection_state = CONN_DISCONNECTED

    def begin_reconnect(self, *, reason: str = "websocket_disconnect") -> bool:
        """Start a bounded reconnect attempt. False when exhausted.

        Prefer ``note_sdk_reconnect_attempt`` when mirroring KiteTicker's
        ``on_reconnect`` so the SDK remains the transport owner.
        """
        if self._stopped:
            return False
        if self._reconnect_exhausted:
            self._connection_state = CONN_EXHAUSTED
            self._connected = False
            self._subscriptions_restored = False
            self._reason = "reconnect_exhausted"
            return False
        if self._reconnect_attempts >= self.max_reconnect_attempts:
            self._reconnect_exhausted = True
            self._connection_state = CONN_EXHAUSTED
            self._connected = False
            self._subscriptions_restored = False
            self._reason = "reconnect_exhausted"
            return False
        self._reconnect_attempts += 1
        self._connection_state = CONN_RECONNECTING
        self._connected = False
        self._subscriptions_restored = False
        self._reason = reason
        return True

    def note_sdk_reconnect_attempt(
        self,
        attempts_count: int,
        *,
        reason: str = "websocket_reconnect",
    ) -> bool:
        """Mirror KiteTicker ``on_reconnect(ws, attempts_count)``.

        Does not open a competing reconnect loop. Returns False when the feed's
        bounded attempt budget is exhausted (caller should ask the ticker to
        ``stop_retry``).
        """
        if self._stopped:
            return False
        if self._reconnect_exhausted or self._connection_state == CONN_EXHAUSTED:
            self._connection_state = CONN_EXHAUSTED
            self._connected = False
            self._subscriptions_restored = False
            self._reason = "reconnect_exhausted"
            return False
        try:
            count = int(attempts_count)
        except (TypeError, ValueError):
            count = self._reconnect_attempts + 1
        if count < 1:
            count = 1
        if count > self.max_reconnect_attempts:
            return self.note_reconnect_exhausted(reason="reconnect_exhausted")
        self._reconnect_attempts = max(self._reconnect_attempts, count)
        self._connection_state = CONN_RECONNECTING
        self._connected = False
        self._subscriptions_restored = False
        self._reason = reason
        return True

    def note_reconnect_exhausted(self, *, reason: str = "reconnect_exhausted") -> bool:
        """Mirror KiteTicker ``on_noreconnect``. Always fail-closed."""
        self._reconnect_exhausted = True
        self._connection_state = CONN_EXHAUSTED
        self._connected = False
        self._subscriptions_restored = False
        self._reason = reason
        return False

    def handle_ticker_connect(self, ticker: Any | None = None) -> bool:
        """Handle KiteTicker ``on_connect`` for initial connect or post-reconnect.

        Restores and verifies subscriptions. Never claims ``data_healthy`` —
        that requires fresh valid CE and PE quotes after connect.
        """
        if self._stopped:
            return False
        if self._reconnect_exhausted or self._connection_state == CONN_EXHAUSTED:
            return False
        if self._connection_state == CONN_RECONNECTING or (
            self._saw_connect and not self._connected
        ):
            ok = self.complete_reconnect(ticker)
            if ok:
                self._saw_connect = True
            return ok
        tokens = self.restore_subscriptions(ticker)
        ok = bool(tokens) and self._subscriptions_match_expected()
        if ok:
            self._saw_connect = True
        return ok

    def complete_reconnect(self, ticker: Any | None = None) -> bool:
        """Restore subscriptions after reconnect. Healthy only if subscriptions match."""
        if self._stopped:
            return False
        if self._connection_state == CONN_EXHAUSTED:
            return False
        try:
            self.restore_subscriptions(ticker)
        except Exception as error:  # noqa: BLE001 - type name only in reason
            self._connected = False
            self._subscriptions_restored = False
            self._connection_state = CONN_DISCONNECTED
            self._reason = f"subscription_restore_failed:{type(error).__name__}"
            if self._reconnect_attempts >= self.max_reconnect_attempts:
                self._reconnect_exhausted = True
                self._connection_state = CONN_EXHAUSTED
                self._reason = "reconnect_exhausted"
            return False
        if not self._subscriptions_match_expected():
            self._connected = False
            self._subscriptions_restored = False
            self._connection_state = CONN_DISCONNECTED
            self._reason = "subscriptions_not_restored"
            if self._reconnect_attempts >= self.max_reconnect_attempts:
                self._reconnect_exhausted = True
                self._connection_state = CONN_EXHAUSTED
                self._reason = "reconnect_exhausted"
            return False
        self._connection_state = CONN_CONNECTED
        self._reason = None
        self._saw_connect = True
        return True

    def request_shutdown(self, *, reason: str = "shutdown") -> None:
        """Operator stop: reject further connect/reconnect revival."""
        self._stopped = True
        self._connected = False
        self._subscriptions_restored = False
        if self._connection_state != CONN_EXHAUSTED:
            self._connection_state = CONN_DISCONNECTED
        self._reason = reason

    def shutdown_during_reconnect(self, *, reason: str = "shutdown_during_reconnect") -> None:
        """Operator/clean shutdown while a reconnect is in flight."""
        self.request_shutdown(reason=reason)

    def restore_subscriptions(self, ticker: Any | None = None) -> tuple[int, ...]:
        """Re-subscribe index + selected option tokens after reconnect.

        Does not claim data-healthy. Sets ``subscriptions_restored`` only when the
        local subscribed set matches the expected selection tokens after a successful
        subscribe/set_mode call sequence.
        """
        if self._stopped:
            self._subscribed = ()
            self._subscriptions_restored = False
            self._connected = False
            self._reason = self._reason or "shutdown"
            return ()
        if ticker is not None:
            self._ticker = ticker
        client = self._ticker
        tokens = self.subscription_tokens()
        if client is None:
            self._subscribed = ()
            self._subscriptions_restored = False
            self._connected = False
            self._reason = "ticker_unavailable"
            return ()
        subscribe = getattr(client, "subscribe", None)
        set_mode = getattr(client, "set_mode", None)
        if subscribe is None:
            self._subscribed = ()
            self._subscriptions_restored = False
            self._connected = False
            self._reason = "subscribe_unavailable"
            return ()
        subscribe(list(tokens))
        if set_mode is not None:
            mode = getattr(client, "MODE_FULL", "full")
            set_mode(mode, list(tokens))
        self._subscribed = tokens
        self._subscriptions_restored = True
        self._connected = True
        if self._connection_state != CONN_EXHAUSTED:
            self._connection_state = CONN_CONNECTED
        self._reason = None
        # New subscription generation: retained quotes are ineligible until
        # fresh packets are accepted after this restore.
        self._subscription_generation += 1
        return tokens

    def reliability_report(self, now: datetime) -> dict[str, Any]:
        """Structured reliability snapshot for evidence (no secrets)."""
        health = self.health(now)
        coverage = self.contract_freshness(now)
        return {
            "connection_state": health.connection_state,
            "feed_state": health.state,
            "connected": health.connected,
            "stopped": self._stopped,
            "subscriptions_restored": health.subscriptions_restored,
            "expected_subscriptions": health.expected_subscriptions,
            "subscribed_tokens": health.subscribed_tokens,
            "data_healthy": health.data_healthy,
            "reconnect_attempts": health.reconnect_attempts,
            "reconnect_exhausted": health.reconnect_exhausted,
            "max_reconnect_attempts": health.max_reconnect_attempts,
            "reason": health.reason,
            "contracts_fresh": health.contracts_fresh,
            "contracts_stale": health.contracts_stale,
            "contracts_missing": health.contracts_missing,
            "contracts_invalid_book": health.contracts_invalid_book,
            "ce_fresh": health.ce_fresh,
            "pe_fresh": health.pe_fresh,
            "selected_contracts": len(self.selection.selected),
            "coverage": [
                {
                    "tradingsymbol": row.tradingsymbol,
                    "option_type": row.option_type,
                    "status": row.status,
                }
                for row in coverage
            ],
        }

    def refresh_selection(self, *, today: date, anchor: Decimal) -> WindowSelection:
        """Rebuild the ATM window when the underlying moves. Tokens may change."""
        expiry = resolve_expiry(self.contracts, today)
        interval = derive_strike_interval(self.contracts, expiry)
        selection = select_window(
            self.contracts,
            expiry=expiry,
            anchor=anchor,
            interval=interval,
            config=self.config,
        )
        if selection.status == STATUS_FAILED_CLOSED:
            raise InstrumentSelectionError(
                "SELECTION_FAILED",
                selection.reason or "selection window failed closed",
            )
        self.selection = selection
        self._by_token = token_to_contract_map(selection.selected)
        # Drop quotes for tokens no longer in the window.
        self._quotes = {
            token: quote for token, quote in self._quotes.items() if token in self._by_token
        }
        return selection

    def ingest_packets(
        self,
        packets: Sequence[Mapping[str, Any]],
        *,
        received_at: datetime | None = None,
    ) -> list[str]:
        """Ingest raw ticker packets. Returns rejection reasons for dropped packets."""
        if self._stopped:
            return ["FEED_STOPPED"] * len(packets)
        receipt = datetime.now(IST) if received_at is None else received_at
        if receipt.tzinfo is None:
            raise InstrumentSelectionError("RECEIPT_TIME_NAIVE", "received_at must be timezone-aware")
        rejections: list[str] = []
        for packet in packets:
            if not isinstance(packet, Mapping):
                rejections.append("PACKET_NOT_MAPPING")
                continue
            try:
                token = int(packet.get("instrument_token"))
            except (TypeError, ValueError):
                rejections.append("TOKEN_INVALID")
                continue
            if token == self.index.instrument_token:
                try:
                    index_tick = extract_index_observation(
                        packet,
                        received_at=receipt,
                        expected_token=self.index.instrument_token,
                    )
                except InstrumentSelectionError as error:
                    rejections.append(error.code)
                    continue
                reject = self._timestamp_reject_code(token, index_tick.exchange_timestamp)
                if reject is not None:
                    rejections.append(reject)
                    continue
                self._index_tick = index_tick
                self._index_generation = self._subscription_generation
                continue
            contract = self._by_token.get(token)
            if contract is None:
                rejections.append("UNKNOWN_OR_UNSUBSCRIBED_TOKEN")
                continue
            quote = extract_option_quote(packet, received_at=receipt)
            reject = self._timestamp_reject_code(token, quote.exchange_timestamp)
            if reject is not None:
                rejections.append(reject)
                continue
            self._quotes[token] = quote
            self._quote_generation[token] = self._subscription_generation
        return rejections

    def latest_valid_observation(
        self,
        now: datetime,
        *,
        prefer_option_type: str = "CE",
        tradingsymbol: str | None = None,
    ) -> MarketObservation | None:
        """Build one desk observation from a valid quote.

        When ``tradingsymbol`` is set (open PAPER position), only that contract is
        eligible — never mark an open position with a different option's premium.
        When unset, prefer the ATM window with ``prefer_option_type`` (admission path).

        Fail closed when the feed is not connected with restored subscriptions and a
        fresh index. Stale or invalid books are never eligible. Does not invent quotes
        after freshness expires.
        """
        health = self.health(now)
        if (
            health.state != FEED_CONNECTED
            or not health.subscriptions_restored
            or health.reconnect_exhausted
            or self._stopped
            or self._index_tick is None
            or self._index_generation != self._subscription_generation
        ):
            return None
        spot = self._index_tick.last_price
        generation = self._subscription_generation
        candidates: list[tuple[Decimal, OptionContract, QuoteObservation]] = []
        for token, quote in self._quotes.items():
            contract = self._by_token.get(token)
            if contract is None:
                continue
            if tradingsymbol is not None and contract.tradingsymbol != tradingsymbol:
                continue
            if self._quote_generation.get(token, 0) != generation:
                continue
            if book_verdict(quote.bid, quote.ask) is not None:
                continue
            if (
                freshness_verdict(
                    quote.exchange_timestamp,
                    quote.received_at,
                    now,
                    self.config.max_quote_age_seconds,
                )
                is not None
            ):
                continue
            candidates.append((abs(contract.strike - spot), contract, quote))
        if not candidates:
            return None
        candidates.sort(
            key=lambda item: (
                item[0],
                0 if item[1].option_type == prefer_option_type else 1,
                item[1].tradingsymbol,
            )
        )
        _distance, contract, quote = candidates[0]
        observation = to_market_observation(
            contract=contract,
            quote=quote,
            spot=spot,
            index=self.index,
            config=self.config,
        )
        key = f"{contract.contract_id}:{observation.at.isoformat()}"
        if key in self._emitted_keys:
            return None
        self._emitted_keys.add(key)
        return observation

    def _timestamp_reject_code(self, token: int, exchange_timestamp: datetime | None) -> str | None:
        """Return a reject code, or None when the packet is accepted and recorded."""
        if exchange_timestamp is None:
            return "EXCHANGE_TIMESTAMP_MISSING"
        previous = self._last_exchange_by_token.get(token)
        if previous is not None:
            if exchange_timestamp == previous:
                return "EXACT_DUPLICATE"
            if exchange_timestamp < previous:
                return "OUT_OF_ORDER"
            # exchange_timestamp > previous → accept
        self._last_exchange_by_token[token] = exchange_timestamp
        return None

    def _accept_timestamp(self, token: int, exchange_timestamp: datetime | None) -> bool:
        """Backward-compatible accept check used by older call sites/tests."""
        return self._timestamp_reject_code(token, exchange_timestamp) is None

    def _latest_option_receipt(self) -> datetime | None:
        times = [quote.received_at for quote in self._quotes.values() if quote.received_at is not None]
        return max(times) if times else None
