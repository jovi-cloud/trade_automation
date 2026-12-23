"""Focused tests for the L12.2 S0 read-only probe. Fixtures and fake tickers only; no broker or database access."""

from __future__ import annotations

import ast
import contextlib
import io
import json
import tempfile
import threading
import unittest
from unittest import mock
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from kiteconnect import exceptions as kite_exceptions

from src.integrations.kite import s0_probe as probe
from src.integrations.kite.config import PROJECT_ROOT
from src.integrations.kite.errors import KiteMappingError, KiteSessionExpiredError
from src.market_data.session import IST

NOW = datetime(2026, 12, 14, 13, 41, 30, tzinfo=IST)
TODAY = NOW.date()
NEAR = "2026-12-17"
FAR = "2026-12-24"
ANCHOR = Decimal("25855.45")  # nearest listed strike 25850
ACCESS_TOKEN = "TEST_ACCESS_TOKEN_XYZ"
API_SECRET = "TEST_API_SECRET_XYZ"


def nfo_row(strike, opt, expiry=NEAR, token=None, symbol=None, **overrides):
    key = f"{int(Decimal(str(strike)))}{opt}{expiry}"
    deterministic_token = 1_000_000 + int(Decimal(str(strike))) * 2 + (1 if opt == "PE" else 0)
    if expiry == FAR:
        deterministic_token += 10_000_000
    row = {
        "instrument_token": token if token is not None else deterministic_token,
        "tradingsymbol": symbol if symbol is not None else f"NIFTY-{key}",
        "name": "NIFTY",
        "instrument_type": opt,
        "expiry": expiry,
        "strike": float(strike),
        "lot_size": 75,
        "tick_size": 0.05,
        "exchange": "NFO",
        "segment": "NFO-OPT",
    }
    row.update(overrides)
    return row


def full_chain(expiry=NEAR, low=25350, high=26350, step=50):
    rows = []
    for strike in range(low, high + 1, step):
        rows.append(nfo_row(strike, "CE", expiry))
        rows.append(nfo_row(strike, "PE", expiry))
    return rows


def contracts_from(rows):
    return probe.validate_master_rows(rows).contracts


ANCHOR_TIME = NOW - timedelta(seconds=5)


def raw_quote(token, bid, ask, ts=None, oi=1000, depth=True, mode="full", last_price=100.0, levels=5):
    """A raw packet shaped like the SDK's full-mode output: five levels per side unless told otherwise."""
    raw = {"instrument_token": token, "mode": mode, "last_price": last_price, "oi": oi,
           "exchange_timestamp": ts if ts is not None else NOW - timedelta(seconds=2)}
    if depth:
        raw["depth"] = {
            "buy": [{"price": bid - 0.05 * i, "quantity": 10, "orders": 1} for i in range(levels)],
            "sell": [{"price": ask + 0.05 * i, "quantity": 10, "orders": 1} for i in range(levels)],
        }
    return raw


def selection_for(rows, anchor=ANCHOR, expiry=NEAR):
    contracts = contracts_from(rows)
    exp = probe.resolve_expiry(contracts, TODAY) if expiry is None else date.fromisoformat(expiry)
    interval = probe.derive_strike_interval(contracts, exp)
    return probe.select_window(contracts, expiry=exp, anchor=anchor, interval=interval)


class FakeTicker:
    """Mimics the SDK surface the probe uses: callbacks receive the ticker itself, subscribe/set_mode record requests,
    close() fires on_close, and stop() is deliberately not used by the probe (it only stops the reactor)."""

    MODE_FULL = "full"

    def __init__(self, packets=(), close_reason=None, close_acknowledged=True, connect_error=None,
                 subscribe_error=None, batches=None):
        self.batches = [list(b) for b in batches] if batches is not None else [list(packets)]
        self.subscribe_calls = []
        self.close_reason = close_reason
        self.close_acknowledged = close_acknowledged
        self.connect_error = connect_error
        self.subscribe_error = subscribe_error
        self.on_connect = self.on_ticks = self.on_close = self.on_error = None
        self.subscribed = None
        self.mode_set = None
        self.subscribed_tokens = {}
        self.close_calls = []
        self.stop_calls = 0

    @property
    def ws(self):
        return self

    def subscribe(self, tokens):
        self.subscribe_calls.append(list(tokens))
        if self.subscribe_error is not None:
            raise self.subscribe_error
        self.subscribed = list(tokens)
        for t in tokens:
            self.subscribed_tokens[t] = "quote"

    def set_mode(self, mode, tokens):
        self.mode_set = (mode, list(tokens))
        for t in tokens:
            self.subscribed_tokens[t] = mode

    def connect(self, threaded=True):
        if self.connect_error is not None:
            raise self.connect_error
        self.on_connect(self, {})
        for batch in self.batches:
            self.on_ticks(self, batch)
        if self.close_reason is not None:
            self.on_close(self, 1006, self.close_reason)

    def close(self, code=None, reason=None):
        self.close_calls.append((code, reason))
        if self.close_acknowledged:
            self.on_close(self, code, reason)

    def stop(self):
        self.stop_calls += 1


class ProbeBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name) / "s0"
        self.addCleanup(self._tmp.cleanup)


class MasterValidationTests(ProbeBase):
    def test_valid_chain_accepted_and_sorted(self):
        result = probe.validate_master_rows(full_chain())
        self.assertEqual(len(result.contracts), 42)
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.nifty_option_rows, 42)

    def test_empty_master_fails_closed(self):
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.validate_master_rows([])
        self.assertEqual(ctx.exception.code, "MASTER_EMPTY")

    def test_non_option_and_other_underlying_rows_are_not_rejections(self):
        rows = full_chain() + [
            {"tradingsymbol": "NIFTYFUT", "name": "NIFTY", "segment": "NFO-FUT", "instrument_type": "FUT"},
            nfo_row(60000, "CE", symbol="BANKNIFTY-X", name="BANKNIFTY"),
        ]
        result = probe.validate_master_rows(rows)
        self.assertEqual(len(result.contracts), 42)
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.other_underlying_option_rows, 1)

    def test_invalid_fields_are_rejected_with_reasons(self):
        rows = [
            {**nfo_row(25850, "CE", symbol="BAD-STRIKE"), "strike": 0},
            nfo_row(25850, "CE", symbol="BAD-TICK", tick_size=None),
            nfo_row(25850, "XX", symbol="BAD-TYPE"),
            nfo_row(25850, "PE", symbol="BAD-EXCHANGE", exchange="BFO"),
        ]
        result = probe.validate_master_rows(rows)
        reasons = {r["tradingsymbol"]: r["reason"] for r in result.rejections}
        self.assertTrue(reasons["BAD-STRIKE"].startswith("INVALID_FIELD:"))
        self.assertEqual(reasons["BAD-TICK"], "MISSING_FIELD:tick_size")
        self.assertTrue(reasons["BAD-TYPE"].startswith("INVALID_FIELD:"))
        self.assertTrue(reasons["BAD-EXCHANGE"].startswith("INVALID_FIELD:"))
        self.assertEqual(result.contracts, ())

    def test_duplicate_symbol_rejects_every_involved_row(self):
        rows = [nfo_row(25850, "CE", symbol="DUP", token=1), nfo_row(25900, "CE", symbol="DUP", token=2)]
        result = probe.validate_master_rows(rows)
        self.assertEqual(result.contracts, ())
        self.assertEqual({r["reason"] for r in result.rejections}, {"DUPLICATE_CONTRACT"})

    def test_ambiguous_expiry_strike_type_rejects_both(self):
        rows = [nfo_row(25850, "CE", symbol="A", token=1), nfo_row(25850, "CE", symbol="B", token=2)]
        result = probe.validate_master_rows(rows)
        self.assertEqual(result.contracts, ())
        self.assertEqual({r["reason"] for r in result.rejections}, {"AMBIGUOUS_EXPIRY_STRIKE_TYPE"})


class ExpiryAndIntervalTests(ProbeBase):
    def test_nearest_valid_expiry_selected(self):
        contracts = contracts_from(full_chain(NEAR) + full_chain(FAR))
        self.assertEqual(probe.resolve_expiry(contracts, TODAY), date(2026, 12, 17))

    def test_expiry_today_is_still_valid(self):
        contracts = contracts_from(full_chain("2026-12-14"))
        self.assertEqual(probe.resolve_expiry(contracts, TODAY), TODAY)

    def test_no_valid_expiry_fails_closed(self):
        contracts = contracts_from(full_chain("2020-01-02"))
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.resolve_expiry(contracts, TODAY)
        self.assertEqual(ctx.exception.code, "NO_VALID_EXPIRY")

    def test_interval_derived_from_master(self):
        contracts = contracts_from(full_chain())
        self.assertEqual(probe.derive_strike_interval(contracts, date(2026, 12, 17)), Decimal("50"))

    def test_ambiguous_interval_fails_closed(self):
        rows = [nfo_row(s, "CE", symbol=f"S{s}") for s in (100, 150, 250)]
        contracts = contracts_from(rows)
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.derive_strike_interval(contracts, date(2026, 12, 17))
        self.assertEqual(ctx.exception.code, "INTERVAL_AMBIGUOUS")


class WindowSelectionTests(ProbeBase):
    def test_full_window_is_42_contracts_complete(self):
        selection = selection_for(full_chain())
        self.assertEqual(selection.status, probe.STATUS_COMPLETE)
        self.assertEqual(len(selection.selected), 42)
        self.assertEqual(selection.atm_strike, Decimal("25850"))
        self.assertEqual(selection.target_contracts, 42)

    def test_missing_non_atm_counterpart_excludes_both_sides(self):
        rows = [r for r in full_chain() if not (r["strike"] == 26000.0 and r["instrument_type"] == "PE")]
        selection = selection_for(rows)
        self.assertEqual(selection.status, probe.STATUS_DEGRADED)
        self.assertEqual(len(selection.selected), 40)
        excluded = selection.exclusions[0]
        self.assertEqual(Decimal(excluded["strike"]), Decimal("26000"))
        self.assertEqual(excluded["missing_sides"], ["PE"])
        self.assertEqual(excluded["excluded_sides"], ["CE", "PE"])
        self.assertNotIn(26000.0, [float(c.strike) for c in selection.selected])

    def test_unlisted_strike_at_window_edge_is_recorded(self):
        rows = [r for r in full_chain() if r["strike"] != 25350.0]
        selection = selection_for(rows)
        self.assertEqual(selection.status, probe.STATUS_DEGRADED)
        self.assertEqual(len(selection.selected), 40)
        self.assertEqual(selection.exclusions[0]["reason"], "STRIKE_NOT_LISTED")

    def test_missing_atm_leg_fails_closed_for_whole_window(self):
        rows = [r for r in full_chain() if not (r["strike"] == 25850.0 and r["instrument_type"] == "CE")]
        selection = selection_for(rows)
        self.assertEqual(selection.status, probe.STATUS_FAILED_CLOSED)
        self.assertTrue(selection.reason.startswith("ATM_CONTRACT_MISSING"))
        self.assertEqual(selection.selected, ())

    def test_invalid_anchor_fails_closed(self):
        contracts = contracts_from(full_chain())
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.select_window(contracts, expiry=date(2026, 12, 17), anchor=None, interval=Decimal("50"))
        self.assertEqual(ctx.exception.code, "ANCHOR_INVALID")

    def test_selected_tokens_match_contracts(self):
        selection = selection_for(full_chain())
        self.assertEqual(len(set(selection.option_tokens())), 42)


class BookAndFreshnessTests(unittest.TestCase):
    def test_book_rules(self):
        self.assertIsNone(probe.book_verdict(Decimal("10"), Decimal("10.5")))
        self.assertIsNone(probe.book_verdict(Decimal("10"), Decimal("10")))  # ask == bid passes
        self.assertEqual(probe.book_verdict(None, Decimal("1")), "BID_MISSING")
        self.assertEqual(probe.book_verdict(Decimal("1"), None), "ASK_MISSING")
        self.assertEqual(probe.book_verdict("abc", Decimal("1")), "BID_MISSING")
        self.assertEqual(probe.book_verdict("NaN", Decimal("1")), "BID_MISSING")
        self.assertEqual(probe.book_verdict(Decimal("0"), Decimal("1")), "BID_NON_POSITIVE")
        self.assertEqual(probe.book_verdict(Decimal("-1"), Decimal("1")), "BID_NON_POSITIVE")
        self.assertEqual(probe.book_verdict(Decimal("1"), Decimal("0")), "ASK_NON_POSITIVE")
        self.assertEqual(probe.book_verdict(Decimal("2"), Decimal("1")), "CROSSED_BOOK")

    def test_freshness_rules(self):
        self.assertIsNone(probe.freshness_verdict(NOW - timedelta(seconds=15), None, NOW))  # boundary passes
        self.assertEqual(probe.freshness_verdict(NOW - timedelta(seconds=16), None, NOW), "STALE_EXCHANGE_TIME")
        self.assertEqual(probe.freshness_verdict(None, None, NOW), "EXCHANGE_TIMESTAMP_MISSING")
        self.assertEqual(probe.freshness_verdict(datetime(2026, 12, 14, 13, 41), None, NOW),
                         "EXCHANGE_TIMESTAMP_NAIVE")
        self.assertEqual(probe.freshness_verdict(NOW + timedelta(seconds=20), None, NOW),
                         "EXCHANGE_TIMESTAMP_IN_FUTURE")
        self.assertEqual(probe.freshness_verdict(NOW, NOW - timedelta(seconds=16), NOW), "STALE_RECEIPT_TIME")

    def test_extract_quote_reads_depth_oi_and_time(self):
        q = probe.extract_quote(raw_quote(42, 10.0, 10.5, oi=77), received_at=NOW)
        self.assertEqual((q.bid, q.ask, q.open_interest), (Decimal("10.0"), Decimal("10.5"), 77))
        self.assertIsNotNone(q.exchange_timestamp)

    def test_extract_quote_without_depth_keeps_none(self):
        q = probe.extract_quote(raw_quote(42, 10.0, 10.5, depth=False))
        self.assertIsNone(q.bid)
        self.assertIsNone(q.ask)


class CoverageAssessmentTests(unittest.TestCase):
    def _quotes(self, selection, **overrides):
        quotes = {}
        for c in selection.selected:
            quotes[c.instrument_token] = probe.extract_quote(raw_quote(c.instrument_token, 10.0, 10.5))
        for token, override in overrides.items():
            quotes[int(token)] = override
        return quotes

    def test_all_valid_is_complete_with_full_coverage(self):
        selection = selection_for(full_chain())
        report = probe.assess_selection(selection, self._quotes(selection), now=NOW)
        self.assertEqual(report.status, probe.STATUS_COMPLETE)
        self.assertEqual(report.subscribed_coverage, "42 of 42")
        self.assertEqual(report.valid_quote_coverage, "42 of 42")

    def test_non_atm_zero_bid_degrades_and_is_recorded(self):
        selection = selection_for(full_chain())
        far = next(c for c in selection.selected if c.strike == Decimal("25500"))
        quotes = self._quotes(selection)
        quotes[far.instrument_token] = probe.extract_quote(raw_quote(far.instrument_token, 0, 10.5))
        report = probe.assess_selection(selection, quotes, now=NOW)
        self.assertEqual(report.status, probe.STATUS_DEGRADED)
        self.assertEqual(report.subscribed_coverage, "42 of 42")
        self.assertEqual(report.valid_quote_coverage, "41 of 42")
        self.assertEqual(report.rejections[0]["reason"], "BID_NON_POSITIVE")
        self.assertEqual(report.rejections[0]["tradingsymbol"], far.tradingsymbol)

    def test_atm_crossed_book_fails_closed(self):
        selection = selection_for(full_chain())
        atm_ce = next(c for c in selection.selected if c.strike == Decimal("25850") and c.option_type == "CE")
        quotes = self._quotes(selection)
        quotes[atm_ce.instrument_token] = probe.extract_quote(raw_quote(atm_ce.instrument_token, 12, 10))
        report = probe.assess_selection(selection, quotes, now=NOW)
        self.assertEqual(report.status, probe.STATUS_FAILED_CLOSED)
        self.assertTrue(report.reason.startswith("ATM_QUOTE_INVALID"))
        self.assertIn("CROSSED_BOOK", report.reason)

    def test_atm_missing_quote_fails_closed(self):
        selection = selection_for(full_chain())
        atm_pe = next(c for c in selection.selected if c.strike == Decimal("25850") and c.option_type == "PE")
        quotes = self._quotes(selection)
        del quotes[atm_pe.instrument_token]
        report = probe.assess_selection(selection, quotes, now=NOW)
        self.assertEqual(report.status, probe.STATUS_FAILED_CLOSED)
        self.assertIn("QUOTE_NOT_RECEIVED", report.reason)

    def test_stale_quote_rejected_from_admission(self):
        selection = selection_for(full_chain())
        far = next(c for c in selection.selected if c.strike == Decimal("25500"))
        quotes = self._quotes(selection)
        quotes[far.instrument_token] = probe.extract_quote(
            raw_quote(far.instrument_token, 10, 10.5, ts=NOW - timedelta(seconds=40)))
        report = probe.assess_selection(selection, quotes, now=NOW)
        self.assertEqual(report.status, probe.STATUS_DEGRADED)
        self.assertEqual(report.valid_quote_coverage, "41 of 42")
        self.assertEqual(report.rejections[0]["reason"], "STALE_EXCHANGE_TIME")

    def test_subscribed_and_valid_coverage_reported_separately(self):
        selection = selection_for(full_chain())
        quotes = self._quotes(selection)
        quotes.pop(selection.selected[0].instrument_token)
        quotes[selection.selected[2].instrument_token] = probe.extract_quote(
            raw_quote(selection.selected[2].instrument_token, 0, 1))
        report = probe.assess_selection(selection, quotes, now=NOW)
        self.assertEqual(report.subscribed_contracts, 42)
        self.assertEqual(report.valid_quote_contracts, 40)
        self.assertNotEqual(report.subscribed_coverage, report.valid_quote_coverage)

    def test_failed_closed_selection_reports_zero_coverage(self):
        rows = [r for r in full_chain() if not (r["strike"] == 25850.0 and r["instrument_type"] == "PE")]
        selection = selection_for(rows)
        report = probe.assess_selection(selection, {}, now=NOW)
        self.assertEqual(report.status, probe.STATUS_FAILED_CLOSED)
        self.assertEqual(report.valid_quote_coverage, "0 of 42")


class IndexAndFetchTests(unittest.TestCase):
    def test_index_token_resolved_from_single_match(self):
        rows = [{"tradingsymbol": "NIFTY 50", "segment": "INDICES", "exchange": "NSE",
                 "instrument_token": 256265}]
        self.assertEqual(probe.resolve_index_token(rows), 256265)

    def test_index_token_ambiguous_or_missing_fails_closed(self):
        with self.assertRaises(probe.S0Failure):
            probe.resolve_index_token([])
        dup = [{"tradingsymbol": "NIFTY 50", "segment": "INDICES", "exchange": "NSE", "instrument_token": 1}] * 2
        with self.assertRaises(probe.S0Failure):
            probe.resolve_index_token(dup)

    def test_nfo_master_fetch_uses_nfo_and_maps_token_expiry(self):
        seen = []

        class Kite:
            def set_access_token(self, token):
                seen.append(("token", token))

            def instruments(self, exchange):
                seen.append(("exchange", exchange))
                raise kite_exceptions.TokenException("expired")

        store = SimpleNamespace(load=lambda: SimpleNamespace(access_token=ACCESS_TOKEN))
        config = SimpleNamespace(api_key="KEY", api_secret=API_SECRET)
        with self.assertRaises(KiteSessionExpiredError):
            probe.fetch_nfo_master(config, token_store=store, kite_factory=lambda k: Kite())
        self.assertIn(("exchange", "NFO"), seen)

    def test_nfo_master_fetch_errors_are_redacted(self):
        class Kite:
            def set_access_token(self, token):
                pass

            def instruments(self, exchange):
                raise RuntimeError(f"upstream said {ACCESS_TOKEN} and {API_SECRET}")

        store = SimpleNamespace(load=lambda: SimpleNamespace(access_token=ACCESS_TOKEN))
        config = SimpleNamespace(api_key="KEY", api_secret=API_SECRET)
        with self.assertRaises(KiteMappingError) as ctx:
            probe.fetch_nfo_master(config, token_store=store, kite_factory=lambda k: Kite())
        self.assertNotIn(ACCESS_TOKEN, str(ctx.exception))
        self.assertNotIn(API_SECRET, str(ctx.exception))

    def test_missing_session_fails_before_any_call(self):
        store = SimpleNamespace(load=lambda: None)
        with self.assertRaises(KiteSessionExpiredError):
            probe.fetch_nfo_master(SimpleNamespace(api_key="K", api_secret="S"), token_store=store,
                                   kite_factory=lambda k: self.fail("client must not be created"))


class EvidenceWriterTests(ProbeBase):
    def test_writes_only_inside_new_run_folder(self):
        writer = probe.EvidenceWriter(self.root, "offline", NOW)
        writer.write_json("s0_summary.json", {"a": 1})
        writer.write_jsonl("x.jsonl", [{"k": 1}])
        writer.write_csv("x.csv", ["k"], [{"k": 1}])
        files = [p for p in self.root.rglob("*") if p.is_file()]
        self.assertEqual(len(files), 3)
        for path in files:
            self.assertIn(writer.run_dir, path.parents)

    def test_refuses_path_traversal_and_nested_names(self):
        writer = probe.EvidenceWriter(self.root, "offline", NOW)
        for bad in ("../escape.json", "sub/x.json", "..", ""):
            with self.assertRaises(ValueError):
                writer.write_json(bad, {})

    def test_never_overwrites_existing_file_or_run(self):
        writer = probe.EvidenceWriter(self.root, "offline", NOW)
        writer.write_json("s0_summary.json", {"a": 1})
        with self.assertRaises(FileExistsError):
            writer.write_json("s0_summary.json", {"a": 2})
        with self.assertRaises(FileExistsError):
            probe.EvidenceWriter(self.root, "offline", NOW)

    def test_invalid_phase_rejected(self):
        with self.assertRaises(ValueError):
            probe.EvidenceWriter(self.root, "live", NOW)


class OfflineRunTests(ProbeBase):
    def test_offline_complete_writes_evidence_and_no_secrets(self):
        result = probe.run_offline(rows=full_chain(), anchor=ANCHOR, anchor_time=ANCHOR_TIME, now=NOW, root=self.root)
        summary = result["summary"]
        # Offline ATM cannot be verified against a live index, so a complete selection is PROVISIONAL DEGRADED.
        self.assertEqual(result["outcome"], probe.STATUS_DEGRADED)
        self.assertIn("PROVISIONAL", summary["outcome_reason"])
        self.assertEqual(summary["checks"]["S0-13"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["checks"]["S0-1"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["checks"]["S0-4"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["selection"]["subscribed_coverage"], "42 of 42")
        self.assertEqual(len(summary["selection"]["selected_tokens"]), 42)
        self.assertEqual(summary["checks"]["S0-11_planned"]["status"], probe.CHECK_PASS)
        names = {p.name for p in result["run_dir"].iterdir()}
        self.assertEqual(names, {"s0_summary.json", "nfo_master_rejections.csv", "nifty_option_contracts.csv"})
        text = (result["run_dir"] / "s0_summary.json").read_text(encoding="utf-8")
        self.assertNotIn("access_token", text)
        json.loads(text)

    def test_offline_no_valid_expiry_fails_closed_without_exception(self):
        result = probe.run_offline(rows=full_chain("2020-01-02"), anchor=ANCHOR, anchor_time=ANCHOR_TIME, now=NOW, root=self.root)
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(result["summary"]["failure"]["code"], "NO_VALID_EXPIRY")

    def test_offline_missing_atm_fails_closed(self):
        rows = [r for r in full_chain() if not (r["strike"] == 25850.0 and r["instrument_type"] == "CE")]
        result = probe.run_offline(rows=rows, anchor=ANCHOR, anchor_time=ANCHOR_TIME, now=NOW, root=self.root)
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(result["summary"]["checks"]["S0-4"]["status"], probe.CHECK_FAIL)

    def test_offline_degraded_when_non_atm_pair_missing(self):
        rows = [r for r in full_chain() if not (r["strike"] == 26000.0 and r["instrument_type"] == "PE")]
        result = probe.run_offline(rows=rows, anchor=ANCHOR, anchor_time=ANCHOR_TIME, now=NOW, root=self.root)
        self.assertEqual(result["outcome"], probe.STATUS_DEGRADED)
        self.assertEqual(result["summary"]["checks"]["S0-4"]["status"], probe.CHECK_DEGRADED)
        self.assertEqual(result["summary"]["selection"]["subscribed_coverage"], "40 of 42")


class MarketRunTests(ProbeBase):
    def _packets_for(self, selection, index_token=256265):
        packets = [raw_quote(index_token, 0, 0, depth=False, oi=None, last_price=float(ANCHOR))]
        for c in selection.selected:
            packets.append(raw_quote(c.instrument_token, 10.0, 10.5))
        return packets

    def _run(self, rows, ticker, minutes=0.5):
        stop = threading.Event()
        stop.set()
        return probe.run_market(
            rows=rows, now=NOW, index_token=256265, access_token=ACCESS_TOKEN,
            api_key="KEY", minutes=minutes, ticker_factory=lambda k, t: ticker,
            clock=lambda: NOW, stop_event=stop, root=self.root, secrets=(API_SECRET, ACCESS_TOKEN),
            host_offset_seconds=19800, index_wait_seconds=0.2,
        )

    def test_market_complete_run_uses_fake_ticker_only(self):
        rows = full_chain()
        selection = selection_for(rows)
        ticker = FakeTicker(packets=self._packets_for(selection))
        result = self._run(rows, ticker)
        self.assertEqual(result["outcome"], probe.STATUS_COMPLETE)
        self.assertEqual(ticker.close_calls, [(1000, "S0 probe complete")])
        self.assertEqual(ticker.stop_calls, 0)
        self.assertEqual(ticker.subscribe_calls[0], [256265])  # index first
        self.assertEqual(len(ticker.subscribe_calls[1]), 42)  # options only after the index tick
        self.assertEqual(ticker.mode_set[0], "full")
        summary = result["summary"]
        self.assertEqual(summary["checks"]["S0-5"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["checks"]["S0-6"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["checks"]["S0-10"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["checks"]["S0-12"]["status"], probe.CHECK_PASS)
        self.assertEqual(summary["coverage"]["valid_quote"], "42 of 42")
        self.assertEqual(summary["anchor"]["price"], ANCHOR)
        self.assertEqual(summary["anchor"]["source"], "kite_live_index_tick")
        self.assertEqual(summary["checks"]["S0-12"]["status"], probe.CHECK_PASS)

    def test_market_depth_missing_on_all_atm_fails_closed(self):
        rows = full_chain()
        selection = selection_for(rows)
        packets = [raw_quote(c.instrument_token, 0, 0, depth=False) for c in selection.selected]
        result = self._run(rows, FakeTicker(packets=packets))
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(result["summary"]["checks"]["S0-6"]["status"], probe.CHECK_FAIL)

    def test_market_crossed_non_atm_records_rejection_and_degrades(self):
        rows = full_chain()
        selection = selection_for(rows)
        packets = self._packets_for(selection)
        far = next(c for c in selection.selected if c.strike == Decimal("25500"))
        packets = [p for p in packets if p["instrument_token"] != far.instrument_token]
        packets.append(raw_quote(far.instrument_token, 12, 10))
        result = self._run(rows, FakeTicker(packets=packets))
        self.assertEqual(result["outcome"], probe.STATUS_DEGRADED)
        lines = (result["run_dir"] / "s0_book_rejections.jsonl").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["reason"], "CROSSED_BOOK")
        self.assertEqual(result["summary"]["coverage"]["valid_quote"], "41 of 42")

    def test_market_writes_only_under_run_folder_and_no_secrets(self):
        rows = full_chain()
        selection = selection_for(rows)
        result = self._run(rows, FakeTicker(packets=self._packets_for(selection)))
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertIn(result["run_dir"], path.parents)
                self.assertNotIn(ACCESS_TOKEN, path.read_text(encoding="utf-8"))
                self.assertNotIn(API_SECRET, path.read_text(encoding="utf-8"))

    def test_market_fails_closed_on_empty_master_without_subscribing(self):
        ticker = FakeTicker(packets=[])
        result = self._run([], ticker)
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(ticker.subscribe_calls, [])
        self.assertEqual(result["summary"]["failure"]["code"], "MASTER_EMPTY")

    def test_market_rejects_invalid_duration(self):
        with self.assertRaises(ValueError):
            self._run(full_chain(), FakeTicker(), minutes=0)
        with self.assertRaises(ValueError):
            self._run(full_chain(), FakeTicker(), minutes=61)

    def test_close_reason_is_redacted(self):
        stop = threading.Event()
        stop.set()
        ticker = FakeTicker(packets=[], close_reason=f"closed by {ACCESS_TOKEN}")
        result = probe.capture_quotes(ticker_factory=lambda k, t: ticker, api_key="KEY",
                                      access_token=ACCESS_TOKEN, index_token=256265,
                                      resolve_window=lambda obs: None, duration_seconds=0,
                                      index_wait_seconds=0.05, clock=lambda: NOW, stop_event=stop,
                                      secrets=(ACCESS_TOKEN,), close_timeout_seconds=0.2)
        # One event from the simulated drop and one from the probe's own acknowledged close; both must be redacted.
        self.assertEqual(len(result.close_events), 2)
        self.assertNotIn(ACCESS_TOKEN, json.dumps(result.close_events))
        self.assertTrue(result.closed_event_seen)
        self.assertEqual(result.index_failure, "INDEX_TICK_TIMEOUT")


class IndexTickVerdictTests(unittest.TestCase):
    def _obs(self, **overrides):
        raw = raw_quote(256265, 0, 0, depth=False, oi=None, last_price=25855.45)
        raw.update(overrides)
        return probe.extract_quote(raw, received_at=NOW)

    def test_valid_fresh_full_mode_tick_passes(self):
        self.assertIsNone(probe.index_tick_verdict(self._obs(), NOW, 256265))

    def test_wrong_token_rejected(self):
        self.assertEqual(probe.index_tick_verdict(self._obs(instrument_token=1), NOW, 256265), "WRONG_TOKEN")

    def test_quote_mode_has_no_timestamp_and_is_rejected(self):
        self.assertEqual(probe.index_tick_verdict(self._obs(mode="quote"), NOW, 256265), "PACKET_NOT_FULL_MODE")

    def test_non_positive_or_non_finite_price_rejected(self):
        for bad in (0.0, -5.0, "nan"):
            self.assertEqual(probe.index_tick_verdict(self._obs(last_price=bad), NOW, 256265), "PRICE_INVALID", bad)

    def test_missing_timestamp_rejected(self):
        self.assertEqual(probe.index_tick_verdict(self._obs(exchange_timestamp=None), NOW, 256265),
                         "EXCHANGE_TIMESTAMP_MISSING")

    def test_freshness_boundary_and_future_ticks(self):
        self.assertIsNone(probe.index_tick_verdict(self._obs(exchange_timestamp=NOW - timedelta(seconds=15)),
                                                   NOW, 256265))
        self.assertEqual(probe.index_tick_verdict(self._obs(exchange_timestamp=NOW - timedelta(seconds=16)),
                                                  NOW, 256265), "STALE_EXCHANGE_TIME")
        self.assertEqual(probe.index_tick_verdict(self._obs(exchange_timestamp=NOW + timedelta(seconds=20)),
                                                  NOW, 256265), "EXCHANGE_TIMESTAMP_IN_FUTURE")

    def test_naive_exchange_time_is_read_as_ist(self):
        naive = datetime(2026, 12, 14, 13, 41, 20)  # 10 seconds before NOW in IST
        self.assertIsNone(probe.index_tick_verdict(self._obs(exchange_timestamp=naive), NOW, 256265))


class OutputAndSafetyStaticTests(unittest.TestCase):
    def test_default_evidence_root_is_kite_s0(self):
        self.assertEqual(probe.EVIDENCE_ROOT, PROJECT_ROOT / ".kite" / "s0")

    def test_module_imports_no_database_order_or_persistence(self):
        source = Path(probe.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module)
        forbidden = ("psycopg", "src.database", "src.monitoring", "src.options_paper", "src.desk_ops",
                     "src.integrations.kite.persistence", "src.integrations.kite.collector_cli")
        for name in imported:
            for prefix in forbidden:
                self.assertFalse(name == prefix or name.startswith(prefix + "."), name)
        for word in ("place_order", "modify_order", "cancel_order", "get_connection"):
            self.assertNotIn(word, source)

    def test_no_instrument_cache_write_path_used(self):
        source = Path(probe.__file__).read_text(encoding="utf-8")
        self.assertNotIn("get_catalog", source)
        self.assertNotIn("KiteInstrumentCache", source)


class AnchorValidationTests(ProbeBase):
    def test_invalid_price_rejected(self):
        for bad in (0, -1, None, "abc", "NaN", "inf"):
            with self.assertRaises(probe.S0Failure) as ctx:
                probe.validate_anchor(bad, ANCHOR_TIME, NOW)
            self.assertEqual(ctx.exception.code, "ANCHOR_INVALID", bad)

    def test_naive_time_rejected(self):
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.validate_anchor(ANCHOR, datetime(2026, 12, 14, 13, 41), NOW)
        self.assertEqual(ctx.exception.code, "ANCHOR_TIME_INVALID")

    def test_stale_and_future_rejected_with_boundary(self):
        self.assertEqual(probe.validate_anchor(ANCHOR, NOW - timedelta(seconds=60), NOW)["price"], ANCHOR)
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.validate_anchor(ANCHOR, NOW - timedelta(seconds=61), NOW)
        self.assertEqual(ctx.exception.code, "ANCHOR_STALE")
        with self.assertRaises(probe.S0Failure) as ctx:
            probe.validate_anchor(ANCHOR, NOW + timedelta(seconds=10), NOW)
        self.assertEqual(ctx.exception.code, "ANCHOR_TIME_IN_FUTURE")

    def test_valid_anchor_records_price_time_and_source(self):
        record = probe.validate_anchor(ANCHOR, ANCHOR_TIME, NOW)
        self.assertEqual(record["price"], ANCHOR)
        self.assertEqual(record["source"], probe.ANCHOR_SOURCE)
        self.assertEqual(record["time"].utcoffset(), timedelta(hours=5, minutes=30))

    def test_offline_with_stale_anchor_fails_closed(self):
        result = probe.run_offline(rows=full_chain(), anchor=ANCHOR, anchor_time=NOW - timedelta(minutes=5),
                                   now=NOW, root=self.root)
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(result["summary"]["failure"]["code"], "ANCHOR_STALE")
        self.assertIsNone(result["summary"]["selection"])


class ReviewFindingTests(ProbeBase):
    def _run(self, rows, ticker, host=19800, minutes=0.5, anchor_time=ANCHOR_TIME):
        stop = threading.Event()
        stop.set()
        return probe.run_market(
            rows=rows, now=NOW, index_token=256265,
            access_token=ACCESS_TOKEN, api_key="KEY", minutes=minutes,
            ticker_factory=lambda k, t: ticker, clock=lambda: NOW, stop_event=stop, root=self.root,
            secrets=(API_SECRET, ACCESS_TOKEN), host_offset_seconds=host, close_timeout_seconds=0.2, index_wait_seconds=0.2,
        )

    def _packets(self, rows, option_kwargs=None, index_kwargs=None):
        selection = selection_for(rows)
        index = dict(depth=False, oi=None, last_price=float(ANCHOR))
        index.update(index_kwargs or {})
        packets = [raw_quote(256265, 0, 0, **index)]
        packets += [raw_quote(c.instrument_token, 10, 10.5, **(option_kwargs or {})) for c in selection.selected]
        return packets

    # S0-6: depth is verified by levels, not top-of-book

    def test_top_of_book_only_is_not_full_depth(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows, {"levels": 1})))
        s6 = result["summary"]["checks"]["S0-6"]
        self.assertEqual(s6["status"], probe.CHECK_FAIL)
        self.assertIn("5+ bid levels 0", s6["detail"])
        self.assertIn("top-of-book bid and ask 42", s6["detail"])
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)

    def test_four_levels_per_side_fails_s0_6(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows, {"levels": 4})))
        self.assertEqual(result["summary"]["checks"]["S0-6"]["status"], probe.CHECK_FAIL)
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)

    def test_missing_open_interest_fails_s0_6_and_is_reported(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows, {"oi": None})))
        s6 = result["summary"]["checks"]["S0-6"]
        self.assertEqual(s6["status"], probe.CHECK_FAIL)
        self.assertIn("open interest 0", s6["detail"])
        self.assertIn("5+ bid levels 42", s6["detail"])

    def test_five_levels_with_oi_passes_s0_6(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows)))
        s6 = result["summary"]["checks"]["S0-6"]
        self.assertEqual(s6["status"], probe.CHECK_PASS)
        self.assertIn("open interest 42", s6["detail"])
        self.assertIn("5+ ask levels 42", s6["detail"])

    def test_extract_quote_counts_levels_and_oi_independently(self):
        q = probe.extract_quote(raw_quote(42, 10, 10.5, levels=5, oi=7))
        self.assertEqual((q.bid_levels, q.ask_levels, q.oi_present, q.packet_mode), (5, 5, True, "full"))
        q = probe.extract_quote(raw_quote(42, 10, 10.5, depth=False, oi=None))
        self.assertEqual((q.bid_levels, q.ask_levels, q.oi_present, q.bid, q.ask), (0, 0, False, None, None))

    # S0-5: the requested mode is verified by packets, not assumed from the request

    def test_quote_mode_packets_fail_s0_5_and_closed(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows, {"mode": "quote"})))
        s5 = result["summary"]["checks"]["S0-5"]
        self.assertEqual(s5["status"], probe.CHECK_FAIL)
        self.assertIn("without full-mode packets", s5["detail"])
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)

    def test_subscribe_exception_is_recorded_and_fails_s0_5(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows),
                                            subscribe_error=RuntimeError("TOKEN_LEAK_CHECK")))
        self.assertEqual(result["summary"]["checks"]["S0-5"]["status"], probe.CHECK_FAIL)
        self.assertIn("subscribe:RuntimeError", result["summary"]["checks"]["S0-5"]["detail"])
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        text = (result["run_dir"] / "s0_subscribe.json").read_text(encoding="utf-8")
        self.assertIn("subscribe:RuntimeError", text)
        self.assertNotIn("TOKEN_LEAK_CHECK", text)

    def test_connect_error_fails_closed_without_quotes(self):
        rows = full_chain()
        ticker = FakeTicker(packets=self._packets(rows), connect_error=OSError("boom"))
        result = self._run(rows, ticker)
        self.assertEqual(result["summary"]["checks"]["S0-5"]["status"], probe.CHECK_FAIL)
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(result["summary"]["counts"]["packets_total"], 0)

    # S0-12: a clean shutdown means an acknowledged close, not a reactor stop

    def test_unacknowledged_close_fails_s0_12(self):
        rows = full_chain()
        ticker = FakeTicker(packets=self._packets(rows), close_acknowledged=False)
        result = self._run(rows, ticker)
        s12 = result["summary"]["checks"]["S0-12"]
        self.assertEqual(s12["status"], probe.CHECK_FAIL)
        self.assertIn("CLOSE_TIMEOUT", s12["detail"])
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(ticker.stop_calls, 0)

    # Index-first live anchor: the authoritative ATM comes from a validated, fresh index tick

    def test_live_index_sets_the_atm_not_a_manual_anchor(self):
        rows = full_chain()
        window = selection_for(rows, anchor=Decimal("25500"))
        packets = [raw_quote(256265, 0, 0, depth=False, oi=None, last_price=25500.0)]
        packets += [raw_quote(c.instrument_token, 10, 10.5) for c in window.selected]
        ticker = FakeTicker(packets=packets)
        result = self._run(rows, ticker)
        self.assertEqual(result["summary"]["selection"]["atm_strike"], Decimal("25500"))
        self.assertEqual(ticker.subscribe_calls[1], list(window.option_tokens()))
        self.assertEqual(result["summary"]["anchor"]["source"], "kite_live_index_tick")
        self.assertEqual(result["summary"]["anchor"]["price"], Decimal("25500"))
        self.assertEqual(result["outcome"], probe.STATUS_DEGRADED)  # strikes below 25350 are unlisted

    def test_missing_index_tick_times_out_and_subscribes_no_options(self):
        rows = full_chain()
        packets = [p for p in self._packets(rows) if p["instrument_token"] != 256265]
        ticker = FakeTicker(packets=packets)
        result = self._run(rows, ticker)
        self.assertEqual(result["summary"]["outcome_reason"], "INDEX_TICK_TIMEOUT")
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)
        self.assertEqual(ticker.subscribe_calls, [[256265]])

    def test_stale_index_tick_is_rejected_then_times_out(self):
        rows = full_chain()
        ticker = FakeTicker(packets=self._packets(rows, index_kwargs={"ts": NOW - timedelta(seconds=30)}))
        result = self._run(rows, ticker)
        self.assertEqual(result["summary"]["counts"]["index_rejections"], 1)
        self.assertEqual(result["summary"]["outcome_reason"], "INDEX_TICK_TIMEOUT")
        self.assertEqual(ticker.subscribe_calls, [[256265]])
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)

    def test_invalid_index_price_never_anchors(self):
        rows = full_chain()
        ticker = FakeTicker(packets=self._packets(rows, index_kwargs={"last_price": 0.0}))
        result = self._run(rows, ticker)
        self.assertEqual(result["summary"]["outcome_reason"], "INDEX_TICK_TIMEOUT")
        self.assertEqual(ticker.subscribe_calls, [[256265]])

    def test_later_valid_index_tick_anchors_after_a_stale_one(self):
        rows = full_chain()
        stale = self._packets(rows, index_kwargs={"ts": NOW - timedelta(seconds=30)})[:1]
        ticker = FakeTicker(batches=[stale, self._packets(rows)])
        result = self._run(rows, ticker)
        self.assertEqual(result["summary"]["counts"]["index_rejections"], 1)
        self.assertEqual(len(ticker.subscribe_calls), 2)
        self.assertEqual(result["outcome"], probe.STATUS_COMPLETE)

    def test_failed_window_subscribes_no_options(self):
        rows = [r for r in full_chain() if not (r["strike"] == 25850.0 and r["instrument_type"] == "CE")]
        ticker = FakeTicker(packets=self._packets(rows))
        result = self._run(rows, ticker)
        self.assertTrue(result["summary"]["outcome_reason"].startswith("ATM_WINDOW_FAILED_CLOSED"))
        self.assertEqual(ticker.subscribe_calls, [[256265]])
        self.assertEqual(result["outcome"], probe.STATUS_FAILED_CLOSED)

    def test_index_tick_evidence_is_recorded(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows)))
        lines = (result["run_dir"] / "s0_index_ticks.jsonl").read_text(encoding="utf-8").strip().splitlines()
        self.assertEqual(json.loads(lines[0])["verdict"], "VALID")

    # Host time zone: naive exchange timestamps are read as IST

    def test_non_ist_host_fails_closed_before_subscription(self):
        rows = full_chain()
        ticker = FakeTicker(packets=self._packets(rows))
        result = self._run(rows, ticker, host=0)
        self.assertEqual(result["summary"]["failure"]["code"], "HOST_TIMEZONE_NOT_IST")
        self.assertEqual(ticker.subscribe_calls, [])

    # S0-13 is computed, not asserted; errors never leave files outside the evidence root

    def test_s0_13_is_computed_and_written_into_summary(self):
        rows = full_chain()
        result = self._run(rows, FakeTicker(packets=self._packets(rows)))
        written = json.loads((result["run_dir"] / "s0_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(written["checks"]["S0-13"]["status"], probe.CHECK_PASS)

    def test_unexpected_exception_writes_only_under_root(self):
        rows = full_chain()

        def raising_factory(_key, _token):
            raise RuntimeError("unexpected")

        stop = threading.Event()
        stop.set()
        with self.assertRaises(RuntimeError):
            probe.run_market(rows=rows, now=NOW, index_token=256265,
                             access_token=ACCESS_TOKEN, api_key="KEY", minutes=0.5,
                             ticker_factory=raising_factory, clock=lambda: NOW, stop_event=stop,
                             root=self.root, host_offset_seconds=19800, index_wait_seconds=0.2)
        written = [p for p in self.root.rglob("*") if p.is_file()]
        self.assertTrue(written)  # partial evidence exists, but only inside the root
        for path in written:
            self.assertIn(self.root.resolve(), path.resolve().parents)

    def test_cli_error_prints_type_only_and_exits_two(self):
        buffer = io.StringIO()
        with mock.patch.object(probe, "load_kite_config", side_effect=RuntimeError("secret TOKEN_X")), \
                contextlib.redirect_stdout(buffer):
            code = probe.main(["--phase", "offline", "--anchor-price", "25855.45",
                               "--anchor-time", "2026-12-14T13:41:25+05:30"])
        self.assertEqual(code, 2)
        self.assertEqual(buffer.getvalue().strip(), "S0 error: RuntimeError")
        self.assertNotIn("TOKEN_X", buffer.getvalue())

    def test_cli_requires_anchor_time(self):
        with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stderr(io.StringIO()):
            probe.main(["--phase", "offline", "--anchor-price", "25855.45"])
        self.assertEqual(ctx.exception.code, 2)

    def test_market_cli_rejects_manual_anchor_options(self):
        with self.assertRaises(SystemExit) as ctx, contextlib.redirect_stderr(io.StringIO()):
            probe.main(["--phase", "market", "--anchor-price", "25855.45",
                        "--anchor-time", "2026-12-14T13:41:00+05:30"])
        self.assertEqual(ctx.exception.code, 2)

    def test_expiry_count_is_fixed_not_configurable(self):
        self.assertFalse(hasattr(probe, "EXPIRY_COUNT"))
        self.assertEqual(probe.EXPIRY_COUNT_FIXED, 1)

    def test_host_offset_is_an_integer(self):
        self.assertIsInstance(probe.host_utc_offset_seconds(), int)


if __name__ == "__main__":
    unittest.main()


def _record(token, exch_age, recv_age=0.0):
    """A saved-style packet record: SDK fields plus a timezone-aware receipt time (the SDK gives naive IST times)."""
    rec = raw_quote(token, 10.0, 10.5, ts=(NOW - timedelta(seconds=exch_age)).replace(tzinfo=None))
    rec["received_at"] = (NOW - timedelta(seconds=recv_age)).isoformat()
    return rec


class EvidenceIntegrityTests(ProbeBase):
    """G1: receipt times, exchange times, token lists and quote decisions are reproducible from saved evidence."""

    def _run_saved(self, rows, packets):
        stop = threading.Event()
        stop.set()
        result = probe.run_market(
            rows=rows, now=NOW, index_token=256265, access_token=ACCESS_TOKEN, api_key="KEY", minutes=0.5,
            ticker_factory=lambda k, t: FakeTicker(packets=packets), clock=lambda: NOW, stop_event=stop,
            root=self.root, secrets=(API_SECRET, ACCESS_TOKEN), host_offset_seconds=19800, index_wait_seconds=0.2,
        )
        return result, result["run_dir"]

    @staticmethod
    def _jsonl(run_dir, name):
        return [json.loads(x) for x in (run_dir / name).read_text(encoding="utf-8").splitlines() if x.strip()]

    @staticmethod
    def _json(run_dir, name):
        return json.loads((run_dir / name).read_text(encoding="utf-8"))

    def _packets(self, rows, stale_token=None, stale_age=None):
        selection = selection_for(rows)
        packets = [raw_quote(256265, 0, 0, depth=False, oi=None, last_price=float(ANCHOR))]
        for c in selection.selected:
            ts = (NOW - timedelta(seconds=stale_age)) if c.instrument_token == stale_token else (NOW - timedelta(seconds=2))
            packets.append(raw_quote(c.instrument_token, 10.0, 10.5, ts=ts.replace(tzinfo=None)))
        return packets, selection

    def test_every_packet_has_receipt_and_exchange_times(self):
        rows = full_chain()
        packets, _ = self._packets(rows)
        _, run_dir = self._run_saved(rows, packets)
        records = self._jsonl(run_dir, "s0_packets.jsonl")
        self.assertEqual(len(records), len(packets))
        for rec in records:
            received = datetime.fromisoformat(rec["received_at"])
            self.assertIsNotNone(received.tzinfo)
            self.assertEqual(received.utcoffset(), timedelta(hours=5, minutes=30))
            normalised = datetime.fromisoformat(rec["exchange_timestamp_ist"])
            self.assertEqual(normalised.utcoffset(), timedelta(hours=5, minutes=30))
            # the SDK's exchange timestamp is kept as delivered and agrees with its normalised copy
            self.assertEqual(datetime.fromisoformat(rec["exchange_timestamp"]).replace(tzinfo=IST), normalised)

    def test_subscribe_record_holds_exact_token_lists(self):
        import csv
        rows = full_chain()
        packets, selection = self._packets(rows)
        _, run_dir = self._run_saved(rows, packets)
        calls = {c["label"]: c for c in self._json(run_dir, "s0_subscribe.json")["subscribe_calls"]}
        self.assertEqual(calls["index"]["token_list"], [256265])
        self.assertEqual(calls["index"]["tokens"], 1)
        expected = sorted(selection.option_tokens())
        self.assertEqual(calls["options"]["token_list"], expected)
        self.assertEqual(calls["options"]["tokens"], 42)  # count kept for older readers
        observed = {r["instrument_token"] for r in self._jsonl(run_dir, "s0_packets.jsonl")
                    if r["instrument_token"] != 256265}
        self.assertEqual(observed, set(expected))
        with open(run_dir / "nifty_option_contracts.csv", encoding="utf-8") as h:
            csv_tokens = {int(r["instrument_token"]) for r in csv.DictReader(h)}
        self.assertTrue(set(expected) <= csv_tokens)

    def test_saved_files_reproduce_the_probe_quote_decisions(self):
        rows = full_chain()
        packets, selection = self._packets(rows)
        _, run_dir = self._run_saved(rows, packets)
        assessment = self._json(run_dir, "s0_quote_assessment.json")
        self.assertTrue(assessment["probe_verdicts_reproduced"])
        self.assertEqual(assessment["mismatched_tokens"], [])
        again = probe.reproduce_quote_decisions(
            self._jsonl(run_dir, "s0_packets.jsonl"), assessment["option_tokens"],
            datetime.fromisoformat(assessment["assessment_time"]))
        self.assertEqual({k: v["verdict"] for k, v in again.items()},
                         {int(k): v["verdict"] for k, v in assessment["decisions"].items()})
        self.assertTrue(all(v["verdict"] is None for v in again.values()))

    def test_stale_exchange_time_is_reproduced_from_saved_evidence(self):
        rows = full_chain()
        selection = selection_for(rows)
        far = sorted(selection.option_tokens())[0]
        packets, _ = self._packets(rows, stale_token=far, stale_age=20)
        result, run_dir = self._run_saved(rows, packets)
        assessment = self._json(run_dir, "s0_quote_assessment.json")
        decision = assessment["decisions"][str(far)]
        self.assertEqual(decision["verdict"], "STALE_EXCHANGE_TIME")
        self.assertAlmostEqual(decision["exchange_age_seconds"], 20.0, places=3)
        self.assertEqual(decision["receipt_age_seconds"], 0.0)
        # independent check from the raw strings, without the probe's own freshness function
        exch = datetime.fromisoformat(decision["exchange_timestamp_ist"])
        self.assertAlmostEqual((NOW - exch).total_seconds(), 20.0, places=3)
        self.assertTrue(assessment["probe_verdicts_reproduced"])
        self.assertEqual(result["outcome"], probe.STATUS_DEGRADED)

    def test_reproduction_matches_assess_selection_on_mixed_quotes(self):
        rows = full_chain()
        selection = selection_for(rows)
        tokens = [c.instrument_token for c in selection.selected]
        records, quotes = [], {}
        for i, tok in enumerate(tokens):
            exch_age = 20 if i == 3 else 2
            recv_age = 16 if i == 4 else 1
            rec = _record(tok, exch_age, recv_age)
            records.append(rec)
            quotes[tok] = probe.extract_quote(rec, received_at=datetime.fromisoformat(rec["received_at"]))
        report = probe.assess_selection(selection, quotes, now=NOW)
        decisions = probe.reproduce_quote_decisions(records, tokens, NOW)
        for v in report.verdicts:
            self.assertEqual(decisions[v.contract.instrument_token]["verdict"], v.reason)
        reasons = sorted(d["verdict"] for d in decisions.values() if d["verdict"])
        self.assertEqual(reasons, ["STALE_EXCHANGE_TIME", "STALE_RECEIPT_TIME"])

    def test_reproduction_uses_latest_record_per_token(self):
        fresh_last = probe.reproduce_quote_decisions([_record(1, 30), _record(1, 1)], [1], NOW)
        stale_last = probe.reproduce_quote_decisions([_record(1, 1), _record(1, 30)], [1], NOW)
        self.assertIsNone(fresh_last[1]["verdict"])
        self.assertEqual(stale_last[1]["verdict"], "STALE_EXCHANGE_TIME")
        self.assertEqual(stale_last[1]["packet_line"], 2)

    def test_legacy_records_without_receipt_time_fail_closed(self):
        legacy = raw_quote(7, 10.0, 10.5)  # earlier evidence files carry no receipt time
        out = probe.reproduce_quote_decisions([legacy], [7], NOW)
        self.assertEqual(out[7]["verdict"], "RECEIPT_TIME_MISSING")
        self.assertIsNone(out[7]["freshness_verdict"])

    def test_naive_receipt_time_is_not_accepted(self):
        self.assertIsNone(probe._aware_iso("2026-12-14T13:41:30"))
        self.assertIsNotNone(probe._aware_iso("2026-12-14T13:41:30+05:30"))

    def test_missing_quote_is_reproduced_as_not_received(self):
        self.assertEqual(probe.reproduce_quote_decisions([], [7], NOW)[7]["verdict"], "QUOTE_NOT_RECEIVED")


