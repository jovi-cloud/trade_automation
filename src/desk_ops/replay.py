"""Sequential paper replay for the NIFTY options desk.

Observations are applied in time order. An open position is marked with that
observation's premium. Exit, hold, and P&L come only from the existing mark
rules. A flat desk evaluates the observation through DeskRuntime. This module
does not place orders, load Kite credentials, or open a database.
"""

from __future__ import annotations

import json
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import SimpleNamespace
from typing import Iterator, Protocol, Sequence

from src.desk_ops.config import DeskConfig, synthetic_test_config
from src.desk_ops.feeds import OptionsChainSnapshot, SyntheticOptionsFeed, SyntheticUnderlyingFeed
from src.desk_ops.health import CollectorStatusSource
from src.desk_ops.runtime import DeskRuntime
from src.market_data.models import VOLUME_AVAILABLE, MarketBar
from src.operational_risk import option_sizing as sizing
from src.options_engine.engine import ChainRow
from src.options_paper.repository import InMemoryOptionsPaperRepository, OptionsPaperRepository
from src.options_paper.service import ManualStop, OptionsPaperService, TargetInput

CONTRACT_SYMBOL = "SYNTH_CE_2030-01-09_22100"
STORED_FIXTURE = Path(__file__).with_name("fixtures") / "synthetic_two_trade.json"
_WARMUP_CLOSES = (22000, 22010, 22020, 22030, 22045, 22060, 22080, 22100, 22120, 22140, 22160)
_OBSERVATION_FIELDS = ("at", "spot", "underlying_close", "bid", "ask", "premium")


POLL_AVAILABLE = "available"
POLL_WAITING = "waiting"
POLL_EXHAUSTED = "exhausted"


@dataclass(frozen=True)
class PollResult:
    """One poll of an observation source. Waiting is not an error and not an exit."""

    status: str
    observation: MarketObservation | None = None


class ObservationSource(Protocol):
    """Ordered NIFTY option observations. A live provider can implement this later."""

    def poll(self, as_of: datetime) -> PollResult:
        """Return the next observation that is due at as_of, or waiting, or exhausted."""

    def __iter__(self) -> Iterator["MarketObservation"]: ...


class StoredObservationSource:
    """Load a SYNTHETIC_TEST observation fixture from local JSON. No network and no broker.

    poll() releases the next stored observation only when the replay clock has reached
    its timestamp. It does not sleep.
    """

    def __init__(self, path: Path = STORED_FIXTURE) -> None:
        self.path = Path(path)
        self._observations: tuple[MarketObservation, ...] | None = None
        self._cursor = 0

    def __iter__(self) -> Iterator[MarketObservation]:
        yield from self.load()

    def load(self) -> tuple[MarketObservation, ...]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"observation fixture is not readable JSON: {type(error).__name__}") from error
        if not isinstance(payload, dict):
            raise ValueError("observation fixture must be a JSON object")
        if payload.get("label") != "SYNTHETIC_TEST":
            raise ValueError("observation fixture label must be SYNTHETIC_TEST")
        rows = payload.get("observations")
        if not isinstance(rows, list) or not rows:
            raise ValueError("observation fixture needs a non-empty observations list")
        observations = tuple(_observation_from_row(row, index) for index, row in enumerate(rows, start=1))
        self._observations = _chronological(observations)
        self._cursor = 0
        return self._observations

    def seek_after(self, at: datetime) -> int:
        """Skip observations at or before `at`. Used when a timed session resumes."""
        if at.tzinfo is None:
            raise ValueError("resume time must be timezone-aware")
        if self._observations is None:
            self.load()
        assert self._observations is not None
        skipped = 0
        while self._cursor < len(self._observations) and self._observations[self._cursor].at <= at:
            self._cursor += 1
            skipped += 1
        return skipped

    def poll(self, as_of: datetime) -> PollResult:
        if as_of.tzinfo is None:
            raise ValueError("replay clock must be timezone-aware")
        if self._observations is None:
            self.load()
        assert self._observations is not None
        if self._cursor >= len(self._observations):
            return PollResult(POLL_EXHAUSTED)
        upcoming = self._observations[self._cursor]
        if upcoming.at > as_of:
            return PollResult(POLL_WAITING)
        self._cursor += 1
        return PollResult(POLL_AVAILABLE, upcoming)


class ReplayClock:
    """Virtual clock. advance() moves replay time and does not sleep."""

    def __init__(self, start: datetime, step: timedelta) -> None:
        if start.tzinfo is None:
            raise ValueError("replay clock must be timezone-aware")
        if not isinstance(step, timedelta) or step <= timedelta(0):
            raise ValueError("replay step must be a positive duration")
        self._now = start
        self.step = step
        self.waits = 0

    def now(self) -> datetime:
        return self._now

    def advance(self) -> datetime:
        self._now += self.step
        self.waits += 1
        return self._now


@dataclass(frozen=True)
class MarketObservation:
    """One synthetic NIFTY option observation. `premium` is the print passed to mark."""

    at: datetime
    spot: Decimal
    underlying_close: Decimal
    bid: Decimal
    ask: Decimal
    premium: Decimal
    origin: str = "SYNTHETIC_TEST"
    last_price: Decimal | None = None
    symbol: str | None = None
    option_type: str | None = None
    expiry: date | None = None
    strike: Decimal | None = None
    lot_size: int | None = None
    multiplier: Decimal | None = None
    tick_size: Decimal | None = None
    metadata_as_of: datetime | None = None
    volume: int | None = None

    def __post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("observation time must be timezone-aware")


@dataclass(frozen=True)
class ReplayStep:
    index: int
    at: datetime
    premium: Decimal
    position: str
    trace_status: str | None
    trace_reason: str | None
    exit_reason: str | None
    net_pnl: Decimal | None
    admission_count: int


@dataclass(frozen=True)
class ReplayReport:
    steps: tuple[ReplayStep, ...]

    @property
    def exits(self) -> tuple[ReplayStep, ...]:
        return tuple(step for step in self.steps if step.exit_reason is not None)


def target_scenario(start: datetime) -> tuple[MarketObservation, ...]:
    """Entry, a holding print, then a print at the target. The loop does not decide the exit."""
    return (
        _quote(start, "22180", "50.00", "50.10", "50.05"),
        _quote(start + timedelta(seconds=20), "22190", "51.95", "52.05", "52"),
        _quote(start + timedelta(seconds=40), "22200", "59.95", "60.05", "60"),
    )


def stop_scenario(start: datetime) -> tuple[MarketObservation, ...]:
    """Entry, a holding print, then a print at the stop."""
    return (
        _quote(start, "22180", "50.00", "50.10", "50.05"),
        _quote(start + timedelta(seconds=20), "22170", "47.95", "48.05", "48"),
        _quote(start + timedelta(seconds=40), "22150", "44.95", "45.05", "45"),
    )


def wide_spread_scenario(start: datetime) -> tuple[MarketObservation, ...]:
    """One bullish observation whose quote fails the existing spread gate."""
    return (_quote(start, "22180", "40.00", "50.00", "45"),)


def repeated_entry_scenario(start: datetime) -> tuple[MarketObservation, ...]:
    """The same option quote three times. Later prints stay between stop and target."""
    return tuple(
        _quote(
            start + timedelta(seconds=20 * offset),
            str(22180 + offset * 10),
            "50.00",
            "50.10",
            "50.05",
        )
        for offset in range(3)
    )


def open_to_completion_scenario(start: datetime) -> tuple[MarketObservation, ...]:
    """Prints that stay strictly between the stop and the target through the last observation."""
    return (
        _quote(start, "22180", "50.00", "50.10", "50.05"),
        _quote(start + timedelta(seconds=20), "22190", "51.95", "52.05", "52"),
        _quote(start + timedelta(seconds=40), "22200", "52.95", "53.05", "53"),
    )


def entry_stop(observations: Sequence[MarketObservation]) -> ManualStop:
    symbol = observations[0].symbol or CONTRACT_SYMBOL
    return ManualStop(Decimal("45"), observations[0].origin, observations[0].at, symbol)


def entry_target() -> TargetInput:
    return TargetInput(Decimal("60"), "SYNTHETIC_TEST")


def run_replay(
    runtime: DeskRuntime,
    observations: Sequence[MarketObservation],
    *,
    stop: ManualStop,
    target: TargetInput | None,
) -> ReplayReport:
    """Process observations in order. Do not decide exits here."""
    ordered = _chronological(observations)
    steps = [
        _apply_observation(runtime, observation, index, stop=stop, target=target)
        for index, observation in enumerate(ordered, start=1)
    ]
    return ReplayReport(tuple(steps))


@dataclass(frozen=True)
class TimedReplay:
    report: ReplayReport
    waits: int
    session_start: datetime
    session_end: datetime
    timing: str
    skipped: int = 0


def run_timed_session(
    runtime: DeskRuntime,
    source: ObservationSource,
    *,
    clock: ReplayClock,
    session_end: datetime,
    stop: ManualStop,
    target: TargetInput | None,
    sleeper=None,
    resume_after: datetime | None = None,
    stop_after: int | None = None,
    on_observation=None,
) -> TimedReplay:
    """Poll for observations until the source is exhausted or the session end is reached.

    The clock advances by its step while the source is waiting. sleeper, when supplied,
    is called with that step. The default does not sleep, so tests do not wait on wall time.
    An observation later than session_end is not applied.
    resume_after skips already persisted observations. stop_after ends early after that many
    newly applied observations so a caller can simulate an unexpected process stop.
    on_observation, when supplied, runs after each successful apply.
    """
    if session_end.tzinfo is None or clock.now().tzinfo is None:
        raise ValueError("session clock must be timezone-aware")
    if session_end < clock.now():
        raise ValueError("session end is before the replay clock")
    if stop_after is not None and stop_after < 1:
        raise ValueError("stop_after must be a positive observation count")
    skipped = 0
    if resume_after is not None:
        if resume_after.tzinfo is None:
            raise ValueError("resume time must be timezone-aware")
        seek = getattr(source, "seek_after", None)
        if seek is None:
            raise ValueError("observation source cannot resume after a prior observation")
        skipped = int(seek(resume_after))
    steps: list[ReplayStep] = []
    while clock.now() <= session_end:
        result = source.poll(clock.now())
        if result.status == POLL_EXHAUSTED:
            break
        if result.status == POLL_WAITING:
            if sleeper is not None:
                sleeper(clock.step)
            if clock.advance() > session_end:
                break
            continue
        if result.status != POLL_AVAILABLE or result.observation is None:
            raise ValueError(f"observation source returned {result.status}")
        if result.observation.at > session_end:
            break
        steps.append(
            _apply_observation(
                runtime,
                result.observation,
                len(steps) + 1,
                stop=stop,
                target=target,
            )
        )
        if on_observation is not None:
            on_observation(result.observation)
        if stop_after is not None and len(steps) >= stop_after:
            break
    return TimedReplay(
        report=ReplayReport(tuple(steps)),
        waits=clock.waits,
        session_start=clock.now() - (clock.step * clock.waits),
        session_end=session_end,
        timing="accelerated",
        skipped=skipped,
    )


def _apply_observation(
    runtime: DeskRuntime,
    observation: MarketObservation,
    index: int,
    *,
    stop: ManualStop,
    target: TargetInput | None,
) -> ReplayStep:
    """Apply one observation. Exit decisions stay inside the existing mark rules."""
    was_open = runtime.ledger.open is not None
    mark = runtime.on_mark(observation.premium, observation.at) if was_open else None
    closed_by_mark = mark is not None
    trace = None
    if not (was_open and closed_by_mark):
        trace = runtime.evaluate(now=observation.at, stop=stop, target=target)
    position = "OPEN" if runtime.ledger.open is not None else "FLAT"
    return ReplayStep(
        index=index,
        at=observation.at,
        premium=observation.premium,
        position=position,
        trace_status=None if trace is None else trace.status,
        trace_reason=None if trace is None else trace.reason_code,
        exit_reason=None if mark is None else mark.exit_reason,
        net_pnl=None if mark is None else mark.net_pnl,
        admission_count=runtime.ledger.trade_count,
    )


def format_replay(report: ReplayReport) -> list[str]:
    """Operator lines. An exit line is printed only when mark returned one."""
    lines = [
        "execution_mode=PAPER",
        "autonomous_execution=disabled",
        f"replay_observations={len(report.steps)}",
    ]
    for step in report.steps:
        reason = step.trace_reason or "none"
        status = step.trace_status or "none"
        if step.exit_reason is None:
            lines.append(
                f"step={step.index} at={step.at.isoformat()} action=OBSERVE "
                f"premium={step.premium} position={step.position} "
                f"trace_status={status} trace_reason={reason} exit=none "
                f"admission_count={step.admission_count}"
            )
        else:
            lines.append(
                f"step={step.index} at={step.at.isoformat()} action=OBSERVE "
                f"premium={step.premium} position={step.position} "
                f"trace_status={status} trace_reason={reason} "
                f"exit={step.exit_reason} net_pnl={step.net_pnl} "
                f"admission_count={step.admission_count}"
            )
    closed = len(report.exits)
    open_positions = 1 if report.steps and report.steps[-1].position == "OPEN" else 0
    trade_count = report.steps[-1].admission_count if report.steps else 0
    lines.append(f"replay_closed={closed}")
    lines.append(f"replay_open={open_positions}")
    lines.append(f"replay_trade_count={trade_count}")
    lines.append("orders_placed=0")
    return lines


@contextmanager
def prepare_runtime(
    observations: Sequence[MarketObservation],
    *,
    config: DeskConfig | None = None,
    database_ping=None,
    store=None,
    bars: Sequence[MarketBar] | None = None,
    repository: OptionsPaperRepository | None = None,
    options=None,
    underlying=None,
    collector=None,
    reconciliation=None,
    allow_synthetic_options: bool = True,
):
    """Build a paper DeskRuntime without starting or shutting it down.

    Continuous session control owns start/shutdown. When bars is omitted, the
    synthetic underlying series is built. When repository is supplied, that ledger
    is used instead of a new in-memory one.

    Live-data PAPER (M16): pass ``options`` / ``underlying`` / ``collector`` /
    ``reconciliation`` explicitly and set ``allow_synthetic_options=False`` so
    synthetic options cannot silently enter the live path.
    """
    ordered = _chronological(observations) if observations else ()
    chosen = synthetic_test_config() if config is None else config
    repository = InMemoryOptionsPaperRepository() if repository is None else repository
    ledger = OptionsPaperService(repository)
    if database_ping is not None:
        ping = database_ping
    elif hasattr(repository, "ping"):
        ping = lambda: bool(repository.ping())
    else:
        ping = _memory_ping(repository)
    if underlying is None:
        if not ordered:
            raise ValueError("observations or underlying feed required")
        if bars is None:
            underlying = SyntheticUnderlyingFeed(underlying_bars(ordered))
        else:
            from src.desk_ops.dataset import CompletedBarFeed

            underlying = CompletedBarFeed(bars)
    if options is None:
        if not allow_synthetic_options:
            raise ValueError("live-data PAPER forbids silent synthetic options injection")
        if not ordered:
            raise ValueError("observations or options feed required")
        options = SyntheticOptionsFeed(option_snapshots(ordered))
    elif not allow_synthetic_options and type(options).__name__ == "SyntheticOptionsFeed":
        raise ValueError("synthetic options feed cannot enter live-data PAPER mode")
    recon = reconciliation if reconciliation is not None else _SyntheticReconciliation()
    runtime = DeskRuntime(
        config=chosen,
        underlying=underlying,
        options=options,
        ledger=ledger,
        database_ping=ping,
        store=store,
        collector=collector,
        reconciliation=recon,
    )
    with tempfile.TemporaryDirectory(prefix="desk_ops_replay_") as folder:
        if runtime.collector is None:
            if not ordered:
                raise ValueError("collector health source required when observations are empty")
            runtime.collector = _prime_collector(Path(folder), ordered[0].at)
        yield runtime


@contextmanager
def open_runtime(
    observations: Sequence[MarketObservation],
    *,
    config: DeskConfig | None = None,
    database_ping=None,
    store=None,
    bars: Sequence[MarketBar] | None = None,
    repository: OptionsPaperRepository | None = None,
):
    """Start a paper DeskRuntime for these observations and always shut it down.

    When bars is omitted, the synthetic replay builds its own underlying series.
    When bars is supplied, those candles are used as given. No warmup closes are added.
    When repository is supplied, that ledger is used instead of a new in-memory one.
    """
    ordered = _chronological(observations)
    with prepare_runtime(
        ordered,
        config=config,
        database_ping=database_ping,
        store=store,
        bars=bars,
        repository=repository,
    ) as runtime:
        try:
            runtime.start(ordered[0].at)
            yield runtime
        finally:
            runtime.shutdown()


def underlying_bars(observations: Sequence[MarketObservation]) -> list[MarketBar]:
    anchor = observations[0].at
    closes = list(_WARMUP_CLOSES) + [observation.underlying_close for observation in observations]
    completion_times = [
        anchor - timedelta(minutes=5 * (len(_WARMUP_CLOSES) - index + 1))
        for index in range(len(_WARMUP_CLOSES))
    ]
    completion_times.extend(observation.at for observation in observations)
    bars: list[MarketBar] = []
    previous = Decimal(closes[0])
    for close_value, completed in zip(closes, completion_times):
        close = Decimal(close_value)
        bars.append(_bar(completed, previous, close))
        previous = close
    return bars


def option_snapshots(observations: Sequence[MarketObservation]) -> tuple[OptionsChainSnapshot, ...]:
    anchor = observations[0].at
    snapshots = []
    for observation in observations:
        contract = _contract_for(observation, anchor)
        quote_time = observation.at - timedelta(seconds=2)
        volume = 5000
        if observation.origin != "SYNTHETIC_TEST":
            quote_time = observation.at
            volume = observation.volume
        quote = sizing.OptionQuote(
            symbol=contract.symbol,
            bid=observation.bid,
            ask=observation.ask,
            quote_time=quote_time,
            volume=volume,
            open_interest=None,
        )
        snapshots.append(
            OptionsChainSnapshot(
                as_of=observation.at,
                spot=observation.spot,
                rows=(ChainRow(contract, quote),),
            )
        )
    return tuple(snapshots)


def _chronological(observations: Sequence[MarketObservation]) -> tuple[MarketObservation, ...]:
    ordered = tuple(observations)
    if not ordered:
        raise ValueError("replay has no observations")
    previous = None
    for observation in ordered:
        if previous is not None and observation.at <= previous:
            raise ValueError("observations must be strictly chronological")
        previous = observation.at
    return ordered


def _observation_from_row(row: object, index: int) -> MarketObservation:
    if not isinstance(row, dict):
        raise ValueError(f"observation {index} must be an object")
    missing = [name for name in _OBSERVATION_FIELDS if name not in row]
    if missing:
        raise ValueError(f"observation {index} is missing {', '.join(missing)}")
    at = _timestamp_field(row["at"], index)
    spot = _decimal_field(row["spot"], "spot", index)
    underlying = _decimal_field(row["underlying_close"], "underlying_close", index)
    bid = _decimal_field(row["bid"], "bid", index)
    ask = _decimal_field(row["ask"], "ask", index)
    premium = _decimal_field(row["premium"], "premium", index)
    if ask < bid:
        raise ValueError(f"observation {index} ask is below bid")
    return MarketObservation(
        at=at,
        spot=spot,
        underlying_close=underlying,
        bid=bid,
        ask=ask,
        premium=premium,
    )


def _timestamp_field(value: object, index: int) -> datetime:
    if not isinstance(value, str) or value.strip() == "":
        raise ValueError(f"observation {index} at must be a timezone-aware timestamp")
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as error:
        raise ValueError(f"observation {index} at must be a timezone-aware timestamp") from error
    if parsed.tzinfo is None:
        raise ValueError(f"observation {index} at must be a timezone-aware timestamp")
    return parsed


def _decimal_field(value: object, name: str, index: int) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, str):
        raise ValueError(f"observation {index} {name} must be a positive decimal string")
    try:
        number = Decimal(value.strip())
    except (InvalidOperation, AttributeError) as error:
        raise ValueError(f"observation {index} {name} must be a positive decimal string") from error
    if not number.is_finite() or number <= 0:
        raise ValueError(f"observation {index} {name} must be a positive decimal string")
    return number


def _quote(at: datetime, close: str, bid: str, ask: str, premium: str) -> MarketObservation:
    return MarketObservation(
        at=at,
        spot=Decimal(close),
        underlying_close=Decimal(close),
        bid=Decimal(bid),
        ask=Decimal(ask),
        premium=Decimal(premium),
    )


def _contract_for(observation: MarketObservation, anchor: datetime) -> sizing.ContractMetadata:
    if observation.symbol is None:
        return _contract(anchor)
    return sizing.ContractMetadata(
        symbol=observation.symbol,
        underlying="NIFTY",
        option_type=observation.option_type,
        expiry=observation.expiry,
        strike=observation.strike,
        lot_size=observation.lot_size,
        multiplier=observation.multiplier,
        tick_size=observation.tick_size,
        as_of=observation.metadata_as_of,
    )


def _contract(now: datetime) -> sizing.ContractMetadata:
    return sizing.ContractMetadata(
        symbol=CONTRACT_SYMBOL,
        underlying="NIFTY",
        option_type="CE",
        expiry=date(2030, 1, 9),
        strike=Decimal("22100"),
        lot_size=10,
        multiplier=Decimal("1"),
        tick_size=Decimal("0.05"),
        as_of=now - timedelta(days=1),
    )


def _bar(completed: datetime, previous: Decimal, close: Decimal) -> MarketBar:
    return MarketBar(
        symbol="NIFTY 50",
        exchange="NSE",
        timeframe="5m",
        timestamp=completed - timedelta(minutes=5),
        open=previous,
        high=max(previous, close) + Decimal("0.5"),
        low=min(previous, close) - Decimal("0.5"),
        close=close,
        volume=1000,
        source="synthetic",
        is_complete=True,
        volume_status=VOLUME_AVAILABLE,
    )


def _memory_ping(repository: InMemoryOptionsPaperRepository):
    def ping() -> bool:
        repository.list_events()
        return True

    return ping


class _SyntheticReconciliation:
    def status(self) -> SimpleNamespace:
        return SimpleNamespace(
            reconcile_healthy=True,
            session_expired=False,
            capacity_exhausted=False,
            pending_windows=0,
            retry_pending_windows=0,
            in_flight_windows=0,
            failed_windows=0,
            reconcile_errors=0,
            historical_api_calls_failed=0,
            caught_up=True,
            startup_scan_pending=False,
            unresolved_gap_windows=0,
            unresolved_missing_bars=0,
            exhausted_gap_windows=0,
            calendar_coverage_unknown=False,
        )


def _prime_collector(folder: Path, now: datetime) -> CollectorStatusSource:
    path = folder / "collector_status.jsonl"
    source = CollectorStatusSource(status_log_path=path, process_alive=lambda: True)
    source.observe(now, max_age_seconds=120)
    record = {
        "persistence_enabled": True,
        "persistence_healthy": True,
        "unpersisted_candles": 0,
        "capacity_exhausted": False,
        "overflow_events": 0,
        "backpressure_active": False,
        "dropped_ticks": 0,
        "backpressure_dropped_ticks": 0,
        "connected": True,
        "shutdown_clean": True,
    }
    path.write_text(json.dumps({"event": "status", "status": record}) + "\n", encoding="utf-8")
    return source
