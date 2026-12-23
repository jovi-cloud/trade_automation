"""Isolated mocked tests for Milestone 12 kite-options-smoke (no live network)."""

from __future__ import annotations

import gc
import io
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from src.desk_ops.cli import main
import json
import tempfile
from pathlib import Path

from src.desk_ops.kite_options_smoke import (
    DEFAULT_DURATION_SECONDS,
    EVIDENCE_MODE_LIVE,
    EVIDENCE_MODE_MOCK,
    MAX_DURATION_SECONDS,
    MIN_DURATION_SECONDS,
    SmokeConfigError,
    assert_no_secrets,
    build_feed_from_masters,
    run_live_smoke,
    run_mocked_smoke,
    validate_duration,
)
from src.integrations.kite.nfo_instruments import InstrumentSelectionError
from src.integrations.kite.option_selection import SelectionConfig

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2030, 1, 4, 10, 0, tzinfo=IST)


def _nse_rows():
    return [
        {
            "tradingsymbol": "NIFTY 50",
            "segment": "INDICES",
            "exchange": "NSE",
            "instrument_token": 256265,
        }
    ]


def _option_row(token, symbol, opt, strike, expiry="2030-01-09"):
    return {
        "instrument_token": token,
        "tradingsymbol": symbol,
        "name": "NIFTY",
        "instrument_type": opt,
        "exchange": "NFO",
        "segment": "NFO-OPT",
        "expiry": expiry,
        "strike": strike,
        "lot_size": 65,
        "tick_size": "0.05",
    }


def _nfo_rows(atm=22100):
    rows = []
    token = 100000
    for step in range(-12, 13):
        strike = atm + step * 50
        for opt in ("CE", "PE"):
            token += 1
            rows.append(_option_row(token, f"NIFTY30JAN{strike}{opt}", opt, strike))
    rows.append(
        _option_row(999001, "BANKNIFTY30JAN50000CE", "CE", 50000) | {"name": "BANKNIFTY"}
    )
    return rows


def _depth(bid, ask):
    return {
        "buy": [{"price": bid, "quantity": 100, "orders": 1}] * 5,
        "sell": [{"price": ask, "quantity": 100, "orders": 1}] * 5,
    }


def _option_packet(token, bid, ask, last, at):
    return {
        "instrument_token": token,
        "last_price": last,
        "exchange_timestamp": at,
        "mode": "full",
        "oi": 1200,
        "volume_traded": 5000,
        "depth": _depth(bid, ask),
    }


def _index_packet(token, last, at):
    return {
        "instrument_token": token,
        "last_price": last,
        "exchange_timestamp": at,
        "mode": "full",
        "tradable": False,
    }


def _feed(anchor=Decimal("22180")):
    return build_feed_from_masters(
        nse_rows=_nse_rows(),
        nfo_rows=_nfo_rows(),
        today=date(2030, 1, 4),
        anchor=anchor,
        config=SelectionConfig(),
    )


def _unload_kite_modules() -> None:
    for name in list(sys.modules):
        if (
            name.startswith("src.integrations.kite")
            or name == "src.desk_ops.kite_live_source"
            or name == "src.desk_ops.kite_options_smoke"
        ):
            del sys.modules[name]


class DurationAndConfirmTests(unittest.TestCase):
    def test_duration_bounds(self):
        self.assertEqual(validate_duration(None), DEFAULT_DURATION_SECONDS)
        self.assertEqual(validate_duration(MIN_DURATION_SECONDS), MIN_DURATION_SECONDS)
        self.assertEqual(validate_duration(MAX_DURATION_SECONDS), MAX_DURATION_SECONDS)
        with self.assertRaises(SmokeConfigError):
            validate_duration(MIN_DURATION_SECONDS - 1)
        with self.assertRaises(SmokeConfigError):
            validate_duration(MAX_DURATION_SECONDS + 1)
        with self.assertRaises(SmokeConfigError):
            validate_duration(True)  # type: ignore[arg-type]

    def test_cli_rejects_missing_confirm(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--kite-options-smoke", "--duration-seconds", "30"])
        text = buffer.getvalue()
        self.assertEqual(code, 2)
        self.assertIn("--confirm-live-market-data is required", text)
        self.assertIn("live_websocket_attempted=false", text)
        self.assertIn("orders_placed=0", text)
        self.assertIn("paper_journal=not_used", text)

    def test_cli_rejects_invalid_duration(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(
                [
                    "--kite-options-smoke",
                    "--confirm-live-market-data",
                    "--duration-seconds",
                    "999",
                ]
            )
        self.assertEqual(code, 2)
        self.assertIn("at most", buffer.getvalue())

    def test_cli_confirm_uses_injected_live_path_not_network(self):
        feed = _feed()
        fake_report = run_mocked_smoke(feed, [], duration_seconds=MIN_DURATION_SECONDS)
        # Re-label as refused live evidence for CLI contract.
        fake_report.evidence_mode = EVIDENCE_MODE_MOCK
        buffer = io.StringIO()
        with mock.patch(
            "src.desk_ops.kite_options_smoke.run_live_smoke",
            return_value=fake_report,
        ) as live:
            with redirect_stdout(buffer):
                code = main(
                    [
                        "--kite-options-smoke",
                        "--confirm-live-market-data",
                        "--duration-seconds",
                        str(MIN_DURATION_SECONDS),
                    ]
                )
        live.assert_called_once()
        kwargs = live.call_args.kwargs
        self.assertTrue(kwargs["confirmed_live"])
        self.assertEqual(kwargs["duration_seconds"], MIN_DURATION_SECONDS)
        text = buffer.getvalue()
        self.assertIn("evidence_mode=mocked", text)
        self.assertIn("orders_placed=0", text)
        self.assertNotIn("access_token", text.lower())
        self.assertNotIn("api_secret", text.lower())
        self.assertIn(code, (0, 3))


class SelectionTests(unittest.TestCase):
    def test_nifty_ce_pe_selection(self):
        feed = _feed()
        self.assertEqual(feed.selection.expiry, date(2030, 1, 9))
        self.assertEqual(len(feed.selection.selected), 42)
        ce = sum(1 for c in feed.selection.selected if c.option_type == "CE")
        pe = sum(1 for c in feed.selection.selected if c.option_type == "PE")
        self.assertEqual(ce, 21)
        self.assertEqual(pe, 21)
        self.assertTrue(all(c.tradingsymbol.startswith("NIFTY") for c in feed.selection.selected))
        self.assertTrue(all(c.exchange == "NFO" for c in feed.selection.selected))

    def test_selection_failure_fails_closed(self):
        rows = [
            _option_row(1, "NIFTY30JAN22100CE", "CE", 22100),
            _option_row(2, "NIFTY30JAN22050CE", "CE", 22050),
            _option_row(3, "NIFTY30JAN22050PE", "PE", 22050),
        ]
        with self.assertRaises(InstrumentSelectionError):
            build_feed_from_masters(
                nse_rows=_nse_rows(),
                nfo_rows=rows,
                today=date(2030, 1, 4),
                anchor=Decimal("22100"),
                config=SelectionConfig(strike_steps_each_side=1),
            )


class SmokeRunnerBehaviourTests(unittest.TestCase):
    def test_successful_mocked_connection_and_packet_counts(self):
        feed = _feed()
        contract = next(c for c in feed.selection.selected if c.option_type == "CE")
        packets = [
            _index_packet(256265, 22180, NOW),
            _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW),
        ]
        report = run_mocked_smoke(
            feed,
            packets,
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertEqual(report.evidence_mode, EVIDENCE_MODE_MOCK)
        self.assertTrue(report.connection_attempted)
        self.assertTrue(report.connection_ok)
        self.assertEqual(report.counters.packets_total, 2)
        self.assertEqual(report.counters.packets_accepted, 2)
        self.assertEqual(report.counters.packets_rejected, 0)
        self.assertEqual(report.counters.packets_option, 1)
        self.assertEqual(report.counters.packets_index, 1)
        self.assertTrue(report.clean_shutdown)
        self.assertFalse(report.live_websocket_observed)
        self.assertFalse(report.genuine_option_packets_observed)
        self.assertIn("live_options_data_validated=false", "\n".join(report.format_lines()))

    def test_duplicate_and_stale_counting(self):
        feed = _feed()
        contract = next(c for c in feed.selection.selected if c.option_type == "CE")
        first = _option_packet(contract.instrument_token, "50.00", "50.10", 50.05, NOW)
        stale = _option_packet(
            contract.instrument_token,
            "50.00",
            "50.10",
            50.05,
            NOW - timedelta(seconds=60),
        )
        # First accepted, then duplicate of first, plus a stale-exchange packet.
        report = run_mocked_smoke(
            feed,
            [_index_packet(256265, 22180, NOW), first, first, stale],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertGreaterEqual(report.counters.packets_duplicate, 1)
        self.assertGreaterEqual(report.counters.packets_stale, 1)
        self.assertGreaterEqual(report.counters.packets_rejected, 1)

    def test_empty_packet_session(self):
        report = run_mocked_smoke(
            _feed(),
            [],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertEqual(report.counters.packets_total, 0)
        self.assertTrue(report.connection_ok)
        self.assertIsNone(report.first_packet_at)
        self.assertFalse(report.genuine_option_packets_observed)
        self.assertIn("live_options_data_validated=false", "\n".join(report.format_lines()))

    def test_connection_failure(self):
        report = run_mocked_smoke(
            _feed(),
            [],
            duration_seconds=MIN_DURATION_SECONDS,
            fail_connect=True,
            clock=lambda: NOW,
        )
        self.assertTrue(report.connection_attempted)
        self.assertFalse(report.connection_ok)
        self.assertGreaterEqual(report.counters.connection_errors, 1)
        self.assertTrue(report.clean_shutdown)
        self.assertIn("connection_failed", report.reason or "")

    def test_timeout_duration_elapsed(self):
        report = run_mocked_smoke(
            _feed(),
            [],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertEqual(report.reason, "duration_elapsed")
        self.assertFalse(report.interrupted)

    def test_interrupt_and_keyboard_interrupt(self):
        interrupted = run_mocked_smoke(
            _feed(),
            [],
            duration_seconds=MIN_DURATION_SECONDS,
            interrupt=True,
            clock=lambda: NOW,
        )
        self.assertTrue(interrupted.interrupted)
        self.assertTrue(interrupted.clean_shutdown)

        keyed = run_mocked_smoke(
            _feed(),
            [_index_packet(256265, 22180, NOW)],
            duration_seconds=MIN_DURATION_SECONDS,
            raise_keyboard_interrupt=True,
            clock=lambda: NOW,
        )
        self.assertTrue(keyed.interrupted)
        self.assertEqual(keyed.reason, "keyboard_interrupt")
        self.assertTrue(keyed.clean_shutdown)

    def test_live_evidence_mode_requires_option_packets(self):
        feed = _feed()
        report = run_live_smoke(
            duration_seconds=MIN_DURATION_SECONDS,
            confirmed_live=True,
            nse_rows=_nse_rows(),
            nfo_rows=_nfo_rows(),
            anchor=Decimal("22180"),
            today=date(2030, 1, 4),
            clock=lambda: NOW,
            sleeper=lambda _seconds: None,
            connect_ticker=False,
            persist_evidence=False,
        )
        self.assertEqual(report.evidence_mode, EVIDENCE_MODE_LIVE)
        self.assertTrue(report.connection_ok)
        self.assertTrue(report.live_websocket_observed)
        self.assertFalse(report.genuine_option_packets_observed)
        lines = "\n".join(report.format_lines())
        self.assertIn("live_options_data_validated=false", lines)
        self.assertNotIn("access_token=", lines)

    def test_live_smoke_requires_confirm(self):
        with self.assertRaises(SmokeConfigError):
            run_live_smoke(
                duration_seconds=MIN_DURATION_SECONDS,
                confirmed_live=False,
                nse_rows=_nse_rows(),
                nfo_rows=_nfo_rows(),
                anchor=Decimal("22180"),
                connect_ticker=False,
            )


class SafetyIsolationTests(unittest.TestCase):
    def test_no_paper_service_or_journal_or_orders(self):
        feed = _feed()
        contract = next(c for c in feed.selection.selected if c.option_type == "PE")
        packets = [
            _index_packet(256265, 22180, NOW),
            _option_packet(contract.instrument_token, "40.00", "40.20", 40.10, NOW),
        ]
        with mock.patch("src.options_paper.service.OptionsPaperService") as paper:
            with mock.patch(
                "src.options_paper.sqlite_repository.SqliteOptionsPaperRepository"
            ) as journal:
                report = run_mocked_smoke(
                    feed,
                    packets,
                    duration_seconds=MIN_DURATION_SECONDS,
                    clock=lambda: NOW,
                )
        paper.assert_not_called()
        journal.assert_not_called()
        self.assertEqual(report.counters.packets_option, 1)

        class OrderProbe:
            MODE_FULL = "full"

            def __init__(self):
                self.connected = False

            def connect(self, threaded=True):
                self.connected = True
                if hasattr(self, "on_connect"):
                    self.on_connect(self, {})

            def subscribe(self, tokens):
                self.tokens = list(tokens)

            def set_mode(self, mode, tokens):
                self.mode = (mode, list(tokens))

            def close(self, *_args, **_kwargs):
                if hasattr(self, "on_close"):
                    self.on_close(self, 1000, "done")

            def place_order(self, *args, **kwargs):
                raise AssertionError("place_order must never be called")

            def orders(self, *args, **kwargs):
                raise AssertionError("orders must never be called")

        ticker = OrderProbe()
        report = run_live_smoke(
            duration_seconds=MIN_DURATION_SECONDS,
            confirmed_live=True,
            nse_rows=_nse_rows(),
            nfo_rows=_nfo_rows(),
            anchor=Decimal("22180"),
            today=date(2030, 1, 4),
            clock=lambda: NOW,
            sleeper=lambda _seconds: None,
            ticker=ticker,
            connect_ticker=True,
        )
        self.assertTrue(ticker.connected)
        self.assertTrue(report.clean_shutdown)
        self.assertEqual(report.evidence_mode, EVIDENCE_MODE_LIVE)

    def test_smoke_does_not_fall_through_to_continuous(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(["--kite-options-smoke"])
        text = buffer.getvalue()
        self.assertEqual(code, 2)
        self.assertNotIn("command=continuous", text)
        self.assertIn("command=kite-options-smoke", text)

    def test_report_never_discloses_secret_keywords_as_values(self):
        report = run_mocked_smoke(
            _feed(),
            [],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        blob = "\n".join(report.format_lines()).lower()
        self.assertNotIn("api_key=", blob)
        self.assertNotIn("api_secret=", blob)
        self.assertNotIn("access_token=", blob)
        self.assertNotIn("password=", blob)


class EvidenceHardeningTests(unittest.TestCase):
    def test_ce_pe_counters_and_coverage(self):
        feed = _feed()
        ce = next(c for c in feed.selection.selected if c.option_type == "CE")
        pe = next(c for c in feed.selection.selected if c.option_type == "PE")
        packets = [
            _index_packet(256265, 22180, NOW),
            _option_packet(ce.instrument_token, "50.00", "50.10", 50.05, NOW),
            _option_packet(pe.instrument_token, "40.00", "40.20", 40.10, NOW),
        ]
        report = run_mocked_smoke(
            feed, packets, duration_seconds=MIN_DURATION_SECONDS, clock=lambda: NOW
        )
        self.assertEqual(report.counters.packets_ce_received, 1)
        self.assertEqual(report.counters.packets_pe_received, 1)
        self.assertEqual(report.counters.packets_ce_accepted, 1)
        self.assertEqual(report.counters.packets_pe_accepted, 1)
        self.assertEqual(report.counters.packets_ce_rejected, 0)
        self.assertEqual(report.counters.packets_pe_rejected, 0)
        self.assertEqual(report.contracts_with_packets, 2)
        self.assertEqual(report.contracts_with_accepted, 2)
        self.assertEqual(report.ce_contracts_with_accepted, 1)
        self.assertEqual(report.pe_contracts_with_accepted, 1)
        self.assertGreater(report.contracts_without_accepted, 0)
        self.assertTrue(all("access_token" not in s.lower() for s in report.contracts_missing_accepted))

    def test_exact_duplicate_vs_out_of_order(self):
        feed = _feed()
        ce = next(c for c in feed.selection.selected if c.option_type == "CE")
        first = _option_packet(ce.instrument_token, "50.00", "50.10", 50.05, NOW)
        older = _option_packet(
            ce.instrument_token, "49.00", "49.10", 49.05, NOW - timedelta(seconds=2)
        )
        report = run_mocked_smoke(
            feed,
            [_index_packet(256265, 22180, NOW), first, first, older],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertEqual(report.counters.packets_exact_duplicate, 1)
        self.assertEqual(report.counters.packets_duplicate, 1)
        self.assertEqual(report.counters.packets_out_of_order, 1)
        self.assertEqual(report.counters.packets_ce_rejected, 2)

    def test_stale_classification_is_observational(self):
        feed = _feed()
        ce = next(c for c in feed.selection.selected if c.option_type == "CE")
        fresh = _option_packet(ce.instrument_token, "50.00", "50.10", 50.05, NOW)
        stale = _option_packet(
            ce.instrument_token, "50.00", "50.10", 50.05, NOW - timedelta(seconds=60)
        )
        report = run_mocked_smoke(
            feed,
            [_index_packet(256265, 22180, NOW), fresh, stale],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertGreaterEqual(report.counters.packets_stale, 1)
        # Stale older timestamp is also out-of-order relative to accepted fresh.
        self.assertGreaterEqual(report.counters.packets_out_of_order, 1)

    def test_quote_and_book_quality_counters(self):
        feed = _feed()
        ce = next(c for c in feed.selection.selected if c.option_type == "CE")
        pe = next(c for c in feed.selection.selected if c.option_type == "PE")
        valid = _option_packet(ce.instrument_token, "50.00", "50.10", 50.05, NOW)
        crossed = {
            "instrument_token": pe.instrument_token,
            "last_price": 40.0,
            "exchange_timestamp": NOW,
            "mode": "full",
            "depth": {
                "buy": [{"price": 41.0, "quantity": 1, "orders": 1}],
                "sell": [{"price": 40.0, "quantity": 1, "orders": 1}],
            },
        }
        missing_depth = {
            "instrument_token": pe.instrument_token,
            "last_price": 40.0,
            "exchange_timestamp": NOW + timedelta(seconds=1),
            "mode": "full",
        }
        invalid_depth = {
            "instrument_token": ce.instrument_token,
            "last_price": 50.0,
            "exchange_timestamp": NOW + timedelta(seconds=2),
            "mode": "full",
            "depth": "not-a-mapping",
        }
        report = run_mocked_smoke(
            feed,
            [_index_packet(256265, 22180, NOW), valid, crossed, missing_depth, invalid_depth],
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
        )
        self.assertGreaterEqual(report.counters.quotes_valid, 1)
        self.assertGreaterEqual(report.counters.quotes_crossed_book, 1)
        self.assertGreaterEqual(report.counters.depth_missing, 1)
        self.assertGreaterEqual(report.counters.depth_invalid, 1)

    def test_json_evidence_persistence_and_secret_redaction(self):
        feed = _feed()
        ce = next(c for c in feed.selection.selected if c.option_type == "CE")
        pe = next(c for c in feed.selection.selected if c.option_type == "PE")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "options_smoke"
            report = run_mocked_smoke(
                feed,
                [
                    _index_packet(256265, 22180, NOW),
                    _option_packet(ce.instrument_token, "50.00", "50.10", 50.05, NOW),
                    _option_packet(pe.instrument_token, "40.00", "40.20", 40.10, NOW),
                ],
                duration_seconds=MIN_DURATION_SECONDS,
                clock=lambda: NOW,
                persist_evidence=True,
                evidence_root=root,
            )
            self.assertIsNotNone(report.evidence_path)
            path = Path(report.evidence_path)
            self.assertTrue(path.is_file())
            self.assertTrue(path.parent.name.startswith("run_"))
            payload = json.loads(path.read_text(encoding="utf-8"))
            assert_no_secrets(payload)
            self.assertEqual(payload["evidence_mode"], EVIDENCE_MODE_MOCK)
            self.assertEqual(payload["counters"]["packets_ce_accepted"], 1)
            self.assertEqual(payload["counters"]["packets_pe_accepted"], 1)
            self.assertIn("coverage", payload)
            blob = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("access_token", blob)
            self.assertNotIn("api_secret", blob)
            with self.assertRaises(SmokeConfigError):
                assert_no_secrets({"access_token": "secret"})

    def test_live_validation_requires_both_ce_and_pe(self):
        feed = _feed()
        ce = next(c for c in feed.selection.selected if c.option_type == "CE")
        only_ce = run_live_smoke(
            duration_seconds=MIN_DURATION_SECONDS,
            confirmed_live=True,
            nse_rows=_nse_rows(),
            nfo_rows=_nfo_rows(),
            anchor=Decimal("22180"),
            today=date(2030, 1, 4),
            clock=lambda: NOW,
            sleeper=lambda _seconds: None,
            connect_ticker=False,
            persist_evidence=False,
        )
        # No packets → not validated.
        self.assertFalse(only_ce.live_options_data_validated())

        feed2 = _feed()
        ce2 = next(c for c in feed2.selection.selected if c.option_type == "CE")
        pe2 = next(c for c in feed2.selection.selected if c.option_type == "PE")
        runner_packets = [
            _index_packet(256265, 22180, NOW),
            _option_packet(ce2.instrument_token, "50.00", "50.10", 50.05, NOW),
            _option_packet(pe2.instrument_token, "40.00", "40.20", 40.10, NOW),
        ]
        from src.desk_ops.kite_options_smoke import KiteOptionsSmokeRunner, EVIDENCE_MODE_LIVE
        import threading

        stop = threading.Event()
        ticks = {"t": 0.0}
        runner = KiteOptionsSmokeRunner(
            feed=feed2,
            evidence_mode=EVIDENCE_MODE_LIVE,
            confirmed_live=True,
            duration_seconds=MIN_DURATION_SECONDS,
            clock=lambda: NOW,
            sleeper=lambda s: ticks.__setitem__("t", ticks["t"] + MIN_DURATION_SECONDS + 1),
            monotonic=lambda: ticks["t"],
            stop_event=stop,
            persist_evidence=False,
        )
        emitted = {"done": False}

        def source():
            if emitted["done"]:
                return ()
            emitted["done"] = True
            return runner_packets

        report = runner.run_bounded(
            packet_source=source,
            connect=lambda r: r.mark_connection(attempted=True, ok=True),
            disconnect=lambda r: None,
        )
        self.assertTrue(report.live_options_data_validated())
        self.assertEqual(report.counters.packets_ce_accepted, 1)
        self.assertEqual(report.counters.packets_pe_accepted, 1)
        # silence unused
        self.assertIsNotNone(ce)


class ZzSmokeImportCleanupTests(unittest.TestCase):
    def test_unload_after_suite(self):
        _unload_kite_modules()
        gc.collect()
        self.assertNotIn("src.desk_ops.kite_options_smoke", sys.modules)


if __name__ == "__main__":
    unittest.main()
