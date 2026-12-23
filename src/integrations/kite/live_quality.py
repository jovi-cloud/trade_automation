"""Stage L1: Live market-data quality monitoring and anomaly detection.

Detects invalid ticks, missing exchange timestamps, duplicates, out-of-order
timestamps, volume regressions, stale feeds, connection interruptions, and
incomplete market sessions without fabricating data or exposing secrets.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta

from src.integrations.kite.errors import KiteTickError
from src.integrations.kite.redact import redact_text, safe_error_text
from src.integrations.kite.ticks import LiveTick, normalize_ticker_packet
from src.market_data.session import IST, SESSION_CLOSE, SESSION_OPEN, is_weekend

ISSUE_INVALID_TICK = "invalid_tick"
ISSUE_MISSING_EXCHANGE_TS = "missing_exchange_timestamp"
ISSUE_DUPLICATE_TICK = "duplicate_tick"
ISSUE_OUT_OF_ORDER = "out_of_order_timestamp"
ISSUE_LATE_TICK = "late_tick"
ISSUE_VOLUME_REGRESSION = "volume_regression"
ISSUE_STALE_FEED = "stale_feed"
ISSUE_DISCONNECTED = "connection_interrupted"
ISSUE_INCOMPLETE_SESSION = "incomplete_market_session"

# Rejections that indicate genuinely bad or unusable market data. Exact duplicates are not in this
# set: Kite routinely re-sends an identical packet, and dropping it loses nothing.
GENUINE_REJECTION_ISSUES = (
    ISSUE_INVALID_TICK,
    ISSUE_MISSING_EXCHANGE_TS,
    ISSUE_OUT_OF_ORDER,
    ISSUE_LATE_TICK,
    ISSUE_VOLUME_REGRESSION,
)

DEFAULT_STALE_AFTER = timedelta(seconds=15)


def is_regular_market_hours(timestamp_ist):
    """True when timestamp_ist falls within NSE 09:15-15:30 on a weekday."""
    local = timestamp_ist.astimezone(IST)
    if is_weekend(local.date()):
        return False
    clock = local.time()
    return SESSION_OPEN <= clock < SESSION_CLOSE


@dataclass(frozen=True)
class LiveQualityIssue:
    """One recorded live-feed data-quality or connection event."""

    code: str
    symbol: str | None
    timestamp: datetime
    message: str


@dataclass(frozen=True)
class LiveFeedHealthSnapshot:
    """Point-in-time summary of live feed health and quality counters.

    Counter semantics:
    - ``validated_ticks``: packets passing initial validation in ``process_raw_tick()``.
    - ``accepted_ticks``: ticks incorporated into candle processing without late rejection
      (mutually exclusive with ``rejected_ticks`` when ``from_validated=True``).
    - ``rejected_ticks``: packets rejected by initial validation or late-bucket finalisation,
      including exact duplicates.
    - ``duplicate_ticks``: the subset of ``rejected_ticks`` that were exact duplicates.
    """

    connected: bool
    accepted_ticks: int
    rejected_ticks: int
    disconnect_count: int
    interrupted_during_session: bool
    issue_counts: dict[str, int]
    recent_issues: tuple
    last_error: str | None
    validated_ticks: int = 0
    duplicate_ticks: int = 0

    @property
    def genuine_rejected_ticks(self):
        return max(0, self.rejected_ticks - self.duplicate_ticks)

    @property
    def is_healthy(self):
        return (
            self.connected
            and not self.interrupted_during_session
            and self.issue_counts.get(ISSUE_STALE_FEED, 0) == 0
        )


class LiveFeedHealthMonitor:
    """Tracks live tick quality, staleness, and connection interruptions."""

    def __init__(
        self,
        *,
        stale_after=DEFAULT_STALE_AFTER,
        require_exchange_timestamp=True,
        max_recent_issues=50,
    ):
        if not isinstance(stale_after, timedelta) or stale_after <= timedelta(0):
            raise ValueError("stale_after must be a positive timedelta")
        self.stale_after = stale_after
        self.require_exchange_timestamp = bool(require_exchange_timestamp)
        self.max_recent_issues = int(max_recent_issues)

        self.connected = False
        self.validated_ticks = 0
        self.accepted_ticks = 0
        self.rejected_ticks = 0
        self.duplicate_ticks = 0
        self.disconnect_count = 0
        self.interrupted_during_session = False
        self.last_error = None

        self._last_tick_by_symbol = {}
        self._last_received_by_symbol = {}
        self._issue_counts = {}
        self._recent_issues = []

    def _record_issue(self, code, symbol, timestamp, message):
        self._issue_counts[code] = self._issue_counts.get(code, 0) + 1
        issue = LiveQualityIssue(
            code=code,
            symbol=symbol,
            timestamp=timestamp.astimezone(IST),
            message=message,
        )
        self._recent_issues.append(issue)
        if len(self._recent_issues) > self.max_recent_issues:
            self._recent_issues.pop(0)
        return issue

    def record_connect(self, at=None):
        self.connected = True

    def record_clean_shutdown(self):
        """Mark feed disconnected due to an intentional local shutdown."""
        self.connected = False

    def record_late_tick(
        self,
        symbol,
        timestamp=None,
        message="Late tick for already-finalised candle bucket",
        *,
        from_validated: bool = False,
    ):
        """Record a tick that arrived after its target candle bucket was finalised."""
        now_ist = datetime.now(IST) if timestamp is None else timestamp.astimezone(IST)
        norm_symbol = symbol.strip().upper() if isinstance(symbol, str) else None
        if from_validated and self.accepted_ticks > 0:
            self.accepted_ticks -= 1
        self.rejected_ticks += 1
        self._record_issue(ISSUE_LATE_TICK, norm_symbol, now_ist, message)

    def record_disconnect(self, reason="", at=None, secrets=()):
        now = datetime.now(IST) if at is None else at.astimezone(IST)
        self.connected = False
        self.disconnect_count += 1
        if is_regular_market_hours(now):
            self.interrupted_during_session = True
        safe_reason = redact_text(reason or "disconnected", secrets=secrets)
        self.last_error = safe_reason
        self._record_issue(ISSUE_DISCONNECTED, None, now, safe_reason)

    def record_error(self, error, at=None, secrets=()):
        now = datetime.now(IST) if at is None else at.astimezone(IST)
        text = safe_error_text(error, secrets=secrets)
        self.last_error = text
        self._record_issue(ISSUE_DISCONNECTED, None, now, text)

    def process_raw_tick(
        self,
        raw_tick,
        symbol,
        *,
        received_at=None,
        secrets=(),
    ):
        """Normalise and validate one raw tick. Returns LiveTick or None if rejected."""
        now_ist = (
            datetime.now(IST)
            if received_at is None
            else received_at.astimezone(IST)
        )
        norm_symbol = symbol.strip().upper() if isinstance(symbol, str) else None
        try:
            tick = normalize_ticker_packet(
                raw_tick,
                symbol,
                received_at=now_ist,
            )
        except KiteTickError as error:
            self.rejected_ticks += 1
            self._record_issue(
                ISSUE_INVALID_TICK,
                norm_symbol,
                now_ist,
                safe_error_text(error, secrets=secrets),
            )
            return None

        if tick.exchange_timestamp is None and self.require_exchange_timestamp:
            self.rejected_ticks += 1
            self._record_issue(
                ISSUE_MISSING_EXCHANGE_TS,
                tick.symbol,
                tick.received_at,
                "Tick packet is missing exchange_timestamp",
            )
            return None

        prior = self._last_tick_by_symbol.get(tick.symbol)
        if prior is not None and tick.exchange_timestamp is not None and prior.exchange_timestamp is not None:
            if tick.exchange_timestamp < prior.exchange_timestamp:
                self.rejected_ticks += 1
                self._record_issue(
                    ISSUE_OUT_OF_ORDER,
                    tick.symbol,
                    tick.received_at,
                    "Tick exchange_timestamp is earlier than previous tick",
                )
                return None
            if (
                tick.exchange_timestamp == prior.exchange_timestamp
                and tick.last_price == prior.last_price
                and tick.volume_traded == prior.volume_traded
            ):
                self.rejected_ticks += 1
                self.duplicate_ticks += 1
                self._record_issue(
                    ISSUE_DUPLICATE_TICK,
                    tick.symbol,
                    tick.received_at,
                    "Duplicate tick ignored",
                )
                return None
            if (
                tick.volume_traded is not None
                and prior.volume_traded is not None
                and tick.exchange_timestamp.date() == prior.exchange_timestamp.date()
                and tick.volume_traded < prior.volume_traded
            ):
                self.rejected_ticks += 1
                self._record_issue(
                    ISSUE_VOLUME_REGRESSION,
                    tick.symbol,
                    tick.received_at,
                    "Cumulative volume_traded decreased within the same session",
                )
                return None

        self._last_tick_by_symbol[tick.symbol] = tick
        self._last_received_by_symbol[tick.symbol] = tick.received_at
        self.validated_ticks += 1
        self.accepted_ticks += 1
        return tick

    def check_staleness(self, symbol, now=None, *, enforce_market_hours=True):
        """Return True and record ISSUE_STALE_FEED if the feed is stale."""
        now_ist = datetime.now(IST) if now is None else now.astimezone(IST)
        if enforce_market_hours and not is_regular_market_hours(now_ist):
            return False
        norm_symbol = symbol.strip().upper()
        last_recv = self._last_received_by_symbol.get(norm_symbol)
        if last_recv is None or (now_ist - last_recv) > self.stale_after:
            self._record_issue(
                ISSUE_STALE_FEED,
                norm_symbol,
                now_ist,
                f"No tick updates received within {self.stale_after.total_seconds():.0f}s",
            )
            return True
        return False

    def check_session_completeness(self, symbol, session_coverage, at=None):
        """Record ISSUE_INCOMPLETE_SESSION when session_coverage or disconnect shows gaps."""
        now_ist = datetime.now(IST) if at is None else at.astimezone(IST)
        norm_symbol = symbol.strip().upper()
        incomplete = (
            self.interrupted_during_session
            or bool(session_coverage.missing_intervals)
            or bool(session_coverage.unconfirmed_intervals)
            or bool(session_coverage.empty_sessions)
        )
        if incomplete:
            self._record_issue(
                ISSUE_INCOMPLETE_SESSION,
                norm_symbol,
                now_ist,
                "Market session has missing intervals, unconfirmed bars, or interruptions",
            )
            return False
        return True

    def last_received_at(self, symbol):
        """Return the latest IST received_at timestamp for symbol, or None."""
        norm_symbol = symbol.strip().upper()
        return self._last_received_by_symbol.get(norm_symbol)

    def last_tick(self, symbol):
        """Return the latest accepted LiveTick for symbol, or None."""
        norm_symbol = symbol.strip().upper()
        return self._last_tick_by_symbol.get(norm_symbol)

    def snapshot(self):
        return LiveFeedHealthSnapshot(
            connected=self.connected,
            accepted_ticks=self.accepted_ticks,
            rejected_ticks=self.rejected_ticks,
            disconnect_count=self.disconnect_count,
            interrupted_during_session=self.interrupted_during_session,
            issue_counts=dict(self._issue_counts),
            recent_issues=tuple(self._recent_issues),
            last_error=self.last_error,
            validated_ticks=self.validated_ticks,
            duplicate_ticks=self.duplicate_ticks,
        )
