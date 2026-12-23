"""Recorded NIFTY option quote loader. Fixtures are schema tests, not market data."""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.desk_ops.cli import main
from src.desk_ops.recorded_quotes import (
    ORIGIN_RECORDED,
    ORIGIN_SCHEMA_TEST,
    RECORDED_QUOTE_FIXTURE,
    RecordedQuoteSource,
)
from src.desk_ops.replay import (
    POLL_AVAILABLE,
    POLL_WAITING,
    ReplayClock,
    StoredObservationSource,
    entry_stop,
    entry_target,
    open_runtime,
    run_timed_session,
)
from src.market_data.session import IST

HEADER = (
    "origin,timestamp,timezone,underlying,symbol,option_type,expiry,strike,spot,"
    "underlying_close,bid,ask,last_price,volume,metadata_as_of,lot_size,multiplier,tick_size"
)


def _row(**overrides: str) -> str:
    values = {
        "origin": ORIGIN_SCHEMA_TEST,
        "timestamp": "2030-01-04T10:00:00+05:30",
        "timezone": "",
        "underlying": "NIFTY",
        "symbol": "NIFTY2030010922100CE",
        "option_type": "CE",
        "expiry": "2030-01-09",
        "strike": "22100",
        "spot": "22180",
        "underlying_close": "22180",
        "bid": "50.00",
        "ask": "50.10",
        "last_price": "50.05",
        "volume": "5000",
        "metadata_as_of": "2030-01-03T10:00:00+05:30",
        "lot_size": "10",
        "multiplier": "1",
        "tick_size": "0.05",
    }
    values.update(overrides)
    return ",".join(values[name] for name in HEADER.split(","))


def _write(rows: list[str]) -> Path:
    folder = tempfile.TemporaryDirectory(prefix="recorded_quotes_")
    path = Path(folder.name) / "quotes.csv"
    path.write_text(HEADER + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    _write.folders.append(folder)
    return path


_write.folders = []


def _run(argv: list[str]) -> tuple[int, str]:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = main(argv)
    return code, buffer.getvalue()


class RecordedQuoteTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        for folder in _write.folders:
            folder.cleanup()

    def test_schema_fixture_loads_without_claiming_market_data(self):
        source = RecordedQuoteSource(RECORDED_QUOTE_FIXTURE)
        observations = source.load()
        self.assertEqual(len(observations), 3)
        self.assertEqual(source.origin, ORIGIN_SCHEMA_TEST)
        self.assertFalse(source.recorded_market_data)
        text = RECORDED_QUOTE_FIXTURE.read_text(encoding="utf-8")
        self.assertNotIn(ORIGIN_RECORDED, text)
        first = observations[0]
        self.assertEqual(first.premium, first.last_price)
        self.assertNotEqual(first.premium, (first.bid + first.ask) / 2)
        self.assertEqual(first.bid, Decimal("50.00"))
        self.assertEqual(first.ask, Decimal("50.10"))
        self.assertEqual(first.last_price, Decimal("50.20"))

    def test_ist_timestamp_keeps_the_source_clock(self):
        naive = RecordedQuoteSource(_write([
            _row(timestamp="2030-01-04T10:00:00", timezone="Asia/Kolkata",
                 metadata_as_of="2030-01-03T10:00:00"),
        ])).load()[0]
        explicit = RecordedQuoteSource(_write([
            _row(timestamp="2030-01-04T10:00:00+05:30", timezone="IST",
                 metadata_as_of="2030-01-03T10:00:00+05:30"),
        ])).load()[0]
        self.assertEqual(naive.at, explicit.at)
        self.assertEqual(naive.at.isoformat(), "2030-01-04T10:00:00+05:30")
        self.assertEqual(naive.at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertEqual(naive.at, datetime(2030, 1, 4, 10, 0, tzinfo=IST))

    def test_quotes_replay_in_chronological_order(self):
        source = RecordedQuoteSource(RECORDED_QUOTE_FIXTURE)
        observations = source.load()
        start = observations[0].at
        first = source.poll(start)
        waiting = source.poll(start)
        second = source.poll(start + timedelta(seconds=20))
        self.assertEqual(first.status, POLL_AVAILABLE)
        self.assertEqual(waiting.status, POLL_WAITING)
        self.assertEqual(second.status, POLL_AVAILABLE)
        self.assertLess(first.observation.at, second.observation.at)
        with self.assertRaises(ValueError):
            RecordedQuoteSource(_write([
                _row(timestamp="2030-01-04T10:00:20+05:30"),
                _row(timestamp="2030-01-04T10:00:00+05:30", spot="22200", underlying_close="22200"),
            ])).load()

    def test_ask_below_bid_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            RecordedQuoteSource(_write([_row(bid="50.10", ask="50.00")])).load()
        self.assertIn("ask is below bid", str(caught.exception))

    def test_missing_last_price_is_not_replaced(self):
        with self.assertRaises(ValueError) as caught:
            RecordedQuoteSource(_write([_row(last_price="")])).load()
        self.assertIn("last_price", str(caught.exception))

    def test_missing_required_column_is_rejected(self):
        path = _write([_row()])
        path.write_text("origin,timestamp\nRECORDED_QUOTE_TEST,2030-01-04T10:00:00+05:30\n", encoding="utf-8")
        with self.assertRaises(ValueError) as caught:
            RecordedQuoteSource(path).load()
        self.assertIn("header", str(caught.exception))

    def test_invalid_contract_is_rejected(self):
        for overrides in (
            {"underlying": "BANKNIFTY"},
            {"option_type": "XX"},
            {"symbol": "NIFTY2030010922100PE"},
            {"expiry": "09-01-2030"},
        ):
            with self.assertRaises(ValueError):
                RecordedQuoteSource(_write([_row(**overrides)])).load()

    def test_malformed_timestamp_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            RecordedQuoteSource(_write([_row(timestamp="not-a-time")])).load()
        self.assertIn("timestamp", str(caught.exception))
        with self.assertRaises(ValueError):
            RecordedQuoteSource(_write([
                _row(timestamp="2030-01-04T10:00:00+00:00", timezone="Asia/Kolkata"),
            ])).load()

    def test_synthetic_fixture_is_not_recorded_market_data(self):
        stored = StoredObservationSource()
        stored.load()
        self.assertNotIn(ORIGIN_RECORDED, stored.path.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError) as caught:
            RecordedQuoteSource(_write([_row(origin="SYNTHETIC_TEST")])).load()
        self.assertIn("synthetic", str(caught.exception))

    def test_session_end_stops_before_later_quotes(self):
        source = RecordedQuoteSource(RECORDED_QUOTE_FIXTURE)
        observations = source.load()
        with open_runtime(observations) as runtime:
            timed = run_timed_session(
                runtime,
                source,
                clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                session_end=observations[0].at,
                stop=entry_stop(observations),
                target=entry_target(),
            )
        self.assertEqual(len(timed.report.steps), 1)
        self.assertEqual(timed.report.steps[0].at, observations[0].at)
        self.assertNotIn(observations[-1].at, [step.at for step in timed.report.steps])

    def test_synthetic_replay_command_is_unchanged(self):
        code, text = _run(["--replay", "--synthetic-test"])
        self.assertEqual(code, 0)
        self.assertIn("observation_source=stored-fixture", text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)
        self.assertNotIn("observation_source=recorded-quotes", text)
        self.assertIn("net_pnl=1267.50", text)
        self.assertIn("net_pnl=276.00", text)

    def test_recorded_quotes_use_existing_target_and_stop_rules(self):
        code, text = _run(["--replay", "--recorded-quotes"])
        self.assertEqual(code, 0, text)
        self.assertIn("data_origin=RECORDED_QUOTE_TEST", text)
        self.assertIn("recorded_market_data=absent", text)
        self.assertIn("exit=TARGET_PREMIUM", text)
        self.assertIn("net_pnl=1267.50", text)
        self.assertIn("execution_mode=PAPER", text)
        self.assertIn("autonomous_execution=disabled", text)
        self.assertIn("orders_placed=0", text)
        self.assertNotIn("data_origin=RECORDED_MARKET_DATA", text)
        source = RecordedQuoteSource(_write([
            _row(),
            _row(timestamp="2030-01-04T10:00:20+05:30", spot="22200", underlying_close="22200",
                 bid="51.90", ask="52.10", last_price="52"),
            _row(timestamp="2030-01-04T10:00:40+05:30", spot="22220", underlying_close="22220",
                 bid="44.95", ask="45.05", last_price="45"),
        ]))
        observations = source.load()
        with open_runtime(observations) as runtime:
            timed = run_timed_session(
                runtime,
                source,
                clock=ReplayClock(observations[0].at, timedelta(seconds=20)),
                session_end=observations[-1].at,
                stop=entry_stop(observations),
                target=entry_target(),
            )
        self.assertEqual(timed.report.exits[-1].exit_reason, "STOP_PREMIUM")
        self.assertEqual(timed.report.exits[-1].net_pnl, Decimal("-982.50"))

    def test_recorded_command_rejects_mixed_flags_and_does_not_load_kite(self):
        code, text = _run(["--replay", "--recorded-quotes", "--synthetic-test"])
        self.assertEqual(code, 2)
        self.assertIn("Live mode is not available", text)
        self.assertNotIn("src.integrations.kite", sys.modules)
        self.assertNotIn("src.database.connection", sys.modules)
