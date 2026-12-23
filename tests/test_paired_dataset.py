"""Paired NIFTY bars and option quotes. Fixtures are schema tests, not market data."""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import time
from decimal import Decimal
from pathlib import Path

from src.desk_ops.cli import main
from src.desk_ops.dataset import (
    ALIGNMENT_POLICY,
    PAIRED_DATASET_FIXTURE,
    CompletedBarFeed,
    PairedDataset,
)
from src.desk_ops.recorded_quotes import ORIGIN_RECORDED, ORIGIN_SCHEMA_TEST
from src.market_data.session import IST

BAR_HEADER = (
    "Symbol,Timestamp,Open,High,Low,Close,Volume,Exchange,Timeframe,Source,Is_Complete"
)
QUOTE_HEADER = (
    "origin,timestamp,timezone,underlying,symbol,option_type,expiry,strike,spot,"
    "underlying_close,bid,ask,last_price,volume,metadata_as_of,lot_size,multiplier,tick_size"
)
_FOLDERS: list[tempfile.TemporaryDirectory] = []


def _run(argv: list[str]) -> tuple[int, str]:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = main(argv)
    return code, buffer.getvalue()


def _bar(timestamp: str, close: str, *, symbol: str = "NIFTY 50", complete: str = "true") -> str:
    close_price = Decimal(close)
    opened = close_price - Decimal("20")
    return (
        f"{symbol},{timestamp},{opened},{close_price},{opened},{close_price},"
        f"1000,NSE,5m,{ORIGIN_SCHEMA_TEST},{complete}"
    )


def _quote(**overrides: str) -> str:
    values = {
        "origin": ORIGIN_SCHEMA_TEST,
        "timestamp": "2030-01-04T09:25:00+05:30",
        "timezone": "",
        "underlying": "NIFTY",
        "symbol": "NIFTY2030010922100CE",
        "option_type": "CE",
        "expiry": "2030-01-09",
        "strike": "22100",
        "spot": "22130",
        "underlying_close": "22120",
        "bid": "50.00",
        "ask": "50.10",
        "last_price": "50.20",
        "volume": "5000",
        "metadata_as_of": "2030-01-03T09:00:00+05:30",
        "lot_size": "10",
        "multiplier": "1",
        "tick_size": "0.05",
    }
    values.update(overrides)
    return ",".join(values[name] for name in QUOTE_HEADER.split(","))


def _dataset(
    bars: list[str] | None = None,
    quotes: list[str] | None = None,
    *,
    origin: str = ORIGIN_SCHEMA_TEST,
    session_date: str = "2030-01-04",
    manifest: dict[str, str] | None = None,
) -> Path:
    folder = tempfile.TemporaryDirectory(prefix="paired_dataset_")
    _FOLDERS.append(folder)
    root = Path(folder.name)
    payload = {
        "origin": origin,
        "session_date": session_date,
        "underlying": "underlying.csv",
        "options": "options.csv",
    }
    if manifest is not None:
        payload = manifest
    (root / "dataset.json").write_text(json.dumps(payload), encoding="utf-8")
    bar_rows = bars if bars is not None else [
        _bar("2030-01-04 09:15:00", "22100"),
        _bar("2030-01-04 09:20:00", "22120"),
    ]
    quote_rows = quotes if quotes is not None else [_quote()]
    (root / "underlying.csv").write_text(BAR_HEADER + "\n" + "\n".join(bar_rows) + "\n", encoding="utf-8")
    (root / "options.csv").write_text(QUOTE_HEADER + "\n" + "\n".join(quote_rows) + "\n", encoding="utf-8")
    return root


def _copy_fixture() -> Path:
    folder = tempfile.TemporaryDirectory(prefix="paired_fixture_")
    _FOLDERS.append(folder)
    dest = Path(folder.name) / "paired_session"
    shutil.copytree(PAIRED_DATASET_FIXTURE, dest)
    return dest


class PairedDatasetTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        for folder in _FOLDERS:
            folder.cleanup()

    def test_matching_trading_dates(self):
        session = PairedDataset(PAIRED_DATASET_FIXTURE).load()
        self.assertEqual(session.session_date.isoformat(), "2030-01-04")
        self.assertTrue(all(bar.timestamp.astimezone(IST).date() == session.session_date for bar in session.bars))
        self.assertTrue(
            all(observation.at.astimezone(IST).date() == session.session_date for observation in session.observations)
        )
        self.assertEqual(session.session_start.astimezone(IST).time(), time(9, 15))
        self.assertEqual(session.session_end.astimezone(IST).time(), time(10, 20))

    def test_timezone_is_ist(self):
        naive = PairedDataset(_dataset()).load()
        self.assertEqual(naive.bars[0].timestamp.isoformat(), "2030-01-04T09:15:00+05:30")
        explicit = PairedDataset(_dataset(bars=[
            _bar("2030-01-04T09:15:00+05:30", "22100"),
            _bar("2030-01-04T09:20:00+05:30", "22120"),
        ])).load()
        self.assertEqual(explicit.bars[0].timestamp, naive.bars[0].timestamp)
        converted = PairedDataset(_dataset(bars=[
            _bar("2030-01-04T03:45:00+00:00", "22100"),
            _bar("2030-01-04T03:50:00+00:00", "22120"),
        ])).load()
        self.assertEqual(converted.bars[0].timestamp, naive.bars[0].timestamp)
        self.assertEqual(converted.bars[0].timestamp.astimezone(IST).hour, 9)

    def test_quote_aligns_to_the_completed_bar(self):
        session = PairedDataset(PAIRED_DATASET_FIXTURE).load()
        self.assertEqual(session.alignments[0].bar_open.astimezone(IST).time(), time(10, 10))
        self.assertEqual(session.alignments[0].bar_close_time.astimezone(IST).time(), time(10, 15))
        self.assertEqual(session.alignments[0].bar_close, Decimal("22320"))
        self.assertNotEqual(session.observations[0].spot, session.alignments[0].bar_close)
        visible = CompletedBarFeed(session.bars).latest_bars(session.observations[0].at, 20)
        self.assertEqual(len(visible), 12)
        self.assertNotIn(time(10, 15), [bar.timestamp.astimezone(IST).time() for bar in visible])
        self.assertEqual(ALIGNMENT_POLICY, "completed-bar")

    def test_missing_underlying_bar_is_rejected(self):
        root = _copy_fixture()
        text = (root / "underlying.csv").read_text(encoding="utf-8")
        removed = "\n".join(line for line in text.splitlines() if "09:45:00" not in line)
        (root / "underlying.csv").write_text(removed + "\n", encoding="utf-8")
        with self.assertRaises(ValueError) as caught:
            PairedDataset(root).load()
        self.assertIn("missing underlying bar", str(caught.exception))

    def test_quote_outside_the_session_is_rejected(self):
        with self.assertRaises(ValueError) as outside:
            PairedDataset(_dataset(quotes=[_quote(timestamp="2030-01-04T15:31:00+05:30")])).load()
        self.assertIn("outside the underlying session", str(outside.exception))
        with self.assertRaises(ValueError) as unaligned:
            PairedDataset(_dataset(quotes=[_quote(timestamp="2030-01-04T09:16:00+05:30")])).load()
        self.assertIn("no completed underlying bar", str(unaligned.exception))

    def test_mismatched_trading_date_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            PairedDataset(_dataset(session_date="2030-01-07")).load()
        self.assertIn("trading date", str(caught.exception))

    def test_invalid_underlying_identity_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            PairedDataset(_dataset(bars=[
                _bar("2030-01-04 09:15:00", "22100", symbol="BANKNIFTY"),
                _bar("2030-01-04 09:20:00", "22120", symbol="BANKNIFTY"),
            ])).load()
        self.assertIn("NIFTY 50", str(caught.exception))

    def test_invalid_option_contract_is_rejected(self):
        with self.assertRaises(ValueError) as caught:
            PairedDataset(_dataset(quotes=[_quote(option_type="XX")])).load()
        self.assertIn("option_type", str(caught.exception))

    def test_missing_and_malformed_observations_are_rejected(self):
        with self.assertRaises(ValueError) as missing:
            PairedDataset(_dataset(quotes=[_quote(last_price="")])).load()
        self.assertIn("last_price", str(missing.exception))
        with self.assertRaises(ValueError) as malformed:
            PairedDataset(_dataset(quotes=[_quote(timestamp="not-a-time")])).load()
        self.assertIn("timestamp", str(malformed.exception))
        with self.assertRaises(ValueError) as bad_bar:
            PairedDataset(_dataset(bars=[
                "NIFTY 50,2030-01-04 09:15:00,22080,22100,22080,not-a-price,1000,NSE,5m,"
                "RECORDED_QUOTE_TEST,true",
                _bar("2030-01-04 09:20:00", "22120"),
            ])).load()
        self.assertIn("malformed", str(bad_bar.exception))
        with self.assertRaises(ValueError) as mismatch:
            PairedDataset(_dataset(quotes=[_quote(underlying_close="22121")])).load()
        self.assertIn("does not match", str(mismatch.exception))

    def test_warmup_bars_are_not_added(self):
        session = PairedDataset(PAIRED_DATASET_FIXTURE).load()
        self.assertEqual(len(session.bars), 13)
        self.assertEqual(session.bars[0].timestamp.astimezone(IST).time(), time(9, 15))
        self.assertNotIn(Decimal("22000"), [bar.close for bar in session.bars])
        self.assertTrue(all(bar.source == ORIGIN_SCHEMA_TEST for bar in session.bars))
        visible = CompletedBarFeed(session.bars).latest_bars(session.observations[-1].at, 50)
        self.assertLessEqual(len(visible), len(session.bars))
        self.assertGreaterEqual(visible[0].timestamp, session.bars[0].timestamp)

    def test_provenance_is_not_recorded_market_data(self):
        session = PairedDataset(PAIRED_DATASET_FIXTURE).load()
        self.assertEqual(session.origin, ORIGIN_SCHEMA_TEST)
        self.assertFalse(session.recorded_market_data)
        for path in PAIRED_DATASET_FIXTURE.iterdir():
            self.assertNotIn(ORIGIN_RECORDED, path.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError) as caught:
            PairedDataset(_dataset(origin="SYNTHETIC_TEST")).load()
        self.assertIn("synthetic", str(caught.exception))

    def test_synthetic_replay_command_is_unchanged(self):
        code, text = _run(["--replay", "--synthetic-test"])
        self.assertEqual(code, 0, text)
        self.assertIn("observation_source=stored-fixture", text)
        self.assertIn("operating_mode=SYNTHETIC_TEST", text)
        self.assertNotIn("observation_source=paired-dataset", text)
        self.assertIn("net_pnl=1267.50", text)
        self.assertIn("net_pnl=276.00", text)

    def test_dataset_command_reaches_the_existing_replay_engine(self):
        code, text = _run(["--replay", "--dataset", str(PAIRED_DATASET_FIXTURE)])
        self.assertEqual(code, 0, text)
        self.assertIn("observation_source=paired-dataset", text)
        self.assertIn("data_origin=RECORDED_QUOTE_TEST", text)
        self.assertIn("recorded_market_data=absent", text)
        self.assertIn("alignment=completed-bar", text)
        self.assertIn("underlying_bars=13", text)
        self.assertIn("exit=TARGET_PREMIUM", text)
        self.assertIn("net_pnl=1267.50", text)
        self.assertIn("execution_mode=PAPER", text)
        self.assertIn("autonomous_execution=disabled", text)
        self.assertIn("orders_placed=0", text)
        self.assertNotIn("data_origin=RECORDED_MARKET_DATA", text)
        self.assertNotIn("src.integrations.kite", sys.modules)
        self.assertNotIn("src.database.connection", sys.modules)

    def test_dataset_flag_preserves_existing_commands(self):
        code, text = _run(["--replay", "--dataset"])
        self.assertEqual(code, 2)
        self.assertIn("Live mode is not available", text)
        code, text = _run(["--once", "--dataset", str(PAIRED_DATASET_FIXTURE)])
        self.assertEqual(code, 2)
        self.assertIn("Live mode is not available", text)
