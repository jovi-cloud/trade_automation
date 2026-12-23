"""Tests for Stage L5.4 Historical vs WebSocket Candle Discrepancy Auditing."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import threading
import unittest
from zoneinfo import ZoneInfo

from src.database.bars import PostgresMarketDataRepository
from src.database.connection import get_connection
from src.integrations.kite.reconciler import NiftyHistoricalReconciler
from src.market_data import (
    CandleDiscrepancyComparator,
    DISCREPANCY_INVALID_SOURCE_DATA,
    DISCREPANCY_MATCH,
    DISCREPANCY_MATERIAL_DIFFERENCE,
    DISCREPANCY_MINOR_DIFFERENCE,
    DISCREPANCY_UNCOMPARABLE,
    DiscrepancyConfig,
    DiscrepancyTelemetryAuditor,
    MarketBar,
    VOLUME_AVAILABLE,
    VOLUME_COMPARISON_COMPARED,
    VOLUME_COMPARISON_UNAVAILABLE,
    VOLUME_UNAVAILABLE,
)


from tests.verified_calendar import verified_test_calendar

IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


def _make_bar(
    *,
    symbol: str = "NIFTY",
    timeframe: str = "5m",
    timestamp: datetime | None = None,
    open_price: Decimal = Decimal("24000.00"),
    high_price: Decimal = Decimal("24020.00"),
    low_price: Decimal = Decimal("23990.00"),
    close_price: Decimal = Decimal("24010.00"),
    volume: int = 0,
    volume_status: str = VOLUME_UNAVAILABLE,
    source: str = "kite_historical",
    is_complete: bool = True,
) -> MarketBar:
    return MarketBar(
        symbol=symbol,
        exchange="NSE",
        timeframe=timeframe,
        timestamp=timestamp or datetime(2030, 1, 4, 9, 15, tzinfo=IST),
        open=open_price,
        high=high_price,
        low=low_price,
        close=close_price,
        volume=volume,
        source=source,
        is_complete=is_complete,
        volume_status=volume_status,
    )


class _StubProvider:
    def __init__(self, bars: tuple[MarketBar, ...]) -> None:
        self._bars = bars

    def get_historical_bars(self, symbol, timeframe, start, end, *, reference_time=None):
        return tuple(
            b for b in self._bars if b.symbol == symbol and b.timeframe == timeframe
        )


class TestDiscrepancyAuditing(unittest.TestCase):
    """Covers all 18 required test scenarios for Stage L5.4."""

    def setUp(self) -> None:
        self.as_of = datetime(2030, 1, 4, 16, 0, tzinfo=IST)
        self.comparator = CandleDiscrepancyComparator(clock=lambda: self.as_of)

    def test_01_identical_historical_and_websocket_candles(self) -> None:
        ws = _make_bar(source="kite_websocket")
        hist = _make_bar(source="kite_historical")

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.max_abs_diff, Decimal("0"))
        self.assertEqual(rec.max_pct_diff, Decimal("0"))
        self.assertEqual(rec.authoritative_source, "kite_historical")

    def test_02_small_ohlc_discrepancy(self) -> None:
        # 24010 -> 24015 is +5.00 (~0.0208% <= 0.1% default minor_pct_threshold)
        ws = _make_bar(source="kite_websocket", close_price=Decimal("24010.00"))
        hist = _make_bar(source="kite_historical", close_price=Decimal("24015.00"))

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MINOR_DIFFERENCE)
        self.assertEqual(rec.close_abs_diff, Decimal("5.00"))
        self.assertEqual(rec.max_abs_diff, Decimal("5.00"))
        self.assertGreater(rec.max_pct_diff, Decimal("0"))
        self.assertLessEqual(rec.max_pct_diff, Decimal("0.001"))

    def test_03_material_ohlc_discrepancy(self) -> None:
        # 24010 -> 24150 is +140.00 (~0.583% > 0.1% default minor_pct_threshold)
        ws = _make_bar(source="kite_websocket", close_price=Decimal("24010.00"))
        hist = _make_bar(
            source="kite_historical",
            high_price=Decimal("24160.00"),
            close_price=Decimal("24150.00"),
        )

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATERIAL_DIFFERENCE)
        self.assertEqual(rec.max_abs_diff, Decimal("140.00"))
        self.assertGreater(rec.max_pct_diff, Decimal("0.001"))

    def test_04_unavailable_volume(self) -> None:
        ws = _make_bar(source="kite_websocket", volume=0, volume_status=VOLUME_UNAVAILABLE)
        hist = _make_bar(source="kite_historical", volume=0, volume_status=VOLUME_UNAVAILABLE)

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.volume_comparison_status, VOLUME_COMPARISON_UNAVAILABLE)
        self.assertIsNone(rec.volume_abs_diff)
        self.assertIsNone(rec.volume_pct_diff)

    def test_05_invalid_source_candle(self) -> None:
        # WebSocket candle has open > high (invalid OHLC)
        ws_bad = _make_bar(
            source="kite_websocket",
            open_price=Decimal("24050.00"),
            high_price=Decimal("24020.00"),
        )
        hist = _make_bar(source="kite_historical")

        rec = self.comparator.compare(ws_bad, hist)

        self.assertEqual(rec.classification, DISCREPANCY_INVALID_SOURCE_DATA)
        self.assertIsNone(rec.max_abs_diff)
        self.assertTrue(any("ws:OPEN_OUTSIDE_RANGE" in n for n in rec.notes))

    def test_06_different_timestamps(self) -> None:
        ws = _make_bar(
            source="kite_websocket",
            timestamp=datetime(2030, 1, 4, 9, 15, tzinfo=IST),
        )
        hist = _make_bar(
            source="kite_historical",
            timestamp=datetime(2030, 1, 4, 9, 20, tzinfo=IST),
        )

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_UNCOMPARABLE)
        self.assertIsNone(rec.max_abs_diff)

    def test_07_timezone_normalized_matching(self) -> None:
        # 03:45 UTC == 09:15 IST
        ws = _make_bar(
            source="kite_websocket",
            timestamp=datetime(2030, 1, 4, 3, 45, tzinfo=UTC),
        )
        hist = _make_bar(
            source="kite_historical",
            timestamp=datetime(2030, 1, 4, 9, 15, tzinfo=IST),
        )

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.candle_timestamp, datetime(2030, 1, 4, 9, 15, tzinfo=IST))

    def test_08_and_09_historical_upgrade_comparison_before_overwrite_and_precedence(self) -> None:
        ts = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        ws_bar = _make_bar(
            source="kite_websocket",
            timestamp=ts,
            close_price=Decimal("24005.00"),
        )
        hist_bar = _make_bar(
            source="kite_historical",
            timestamp=ts,
            close_price=Decimal("24015.00"),
        )
        auditor = DiscrepancyTelemetryAuditor(
            comparator=self.comparator,
        )

        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            repo.register_instrument("NIFTY", exchange="NSE", instrument_type="INDEX", is_fno=False)
            repo.save_bars([ws_bar])

            staged = []
            outcomes = repo.save_bars_with_outcomes(
                [hist_bar],
                on_upgrade_comparison=lambda prior, incoming: staged.append((prior, incoming)),
            )
            self.assertEqual(outcomes, {"inserted": 0, "upgraded": 1, "skipped": 0})
            self.assertEqual(len(staged), 1)
            prior_ws, incoming_hist = staged[0]
            self.assertEqual(prior_ws.source, "kite_websocket")
            self.assertEqual(prior_ws.close, Decimal("24005.00"))
            self.assertEqual(incoming_hist.source, "kite_historical")
            self.assertEqual(incoming_hist.close, Decimal("24015.00"))

            record = auditor.record_upgrade(prior_ws, incoming_hist, as_of=self.as_of)
            self.assertEqual(record.classification, DISCREPANCY_MINOR_DIFFERENCE)

            # Historical precedence won in DB
            stored = repo.get_historical_bars("NIFTY", "5m", ts, datetime(2030, 1, 4, 9, 20, tzinfo=IST))
            self.assertEqual(len(stored), 1)
            self.assertEqual(stored[0].source, "kite_historical")
            self.assertEqual(stored[0].close, Decimal("24015.00"))
        finally:
            conn.rollback()
            conn.close()

    def test_10_transaction_rollback_does_not_record_upgrade(self) -> None:
        ts = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        ws_bar = _make_bar(
            symbol="TEST_L54_ROLLBACK",
            source="kite_websocket",
            timestamp=ts,
            close_price=Decimal("24005.00"),
        )
        hist_bar = _make_bar(
            symbol="TEST_L54_ROLLBACK",
            source="kite_historical",
            timestamp=ts,
            close_price=Decimal("24015.00"),
        )

        # Seed ws_bar cleanly, then force a commit failure in reconciler
        seed_conn = get_connection()
        try:
            seed_repo = PostgresMarketDataRepository(seed_conn)
            seed_repo.register_instrument("TEST_L54_ROLLBACK", exchange="NSE", instrument_type="INDEX")
            seed_repo.save_bars([ws_bar])
            seed_conn.commit()
        finally:
            seed_conn.close()

        class _FailingCommitConn:
            def __init__(self, real_conn) -> None:
                self._real = real_conn

            def cursor(self):
                return self._real.cursor()

            def commit(self) -> None:
                raise RuntimeError("simulated commit failure")

            def rollback(self) -> None:
                self._real.rollback()

            def close(self) -> None:
                self._real.close()

        auditor = DiscrepancyTelemetryAuditor(comparator=self.comparator)
        reconciler = NiftyHistoricalReconciler(
            _StubProvider((hist_bar,)),
            connect=lambda: _FailingCommitConn(get_connection()),
            discrepancy_auditor=auditor, calendar=verified_test_calendar())
        reconciler.SYMBOL = "TEST_L54_ROLLBACK"

        try:
            with self.assertRaises(RuntimeError):
                reconciler._persist_confirmed_bars((hist_bar,))
            self.assertEqual(auditor.summary()["total_recorded"], 0)
            self.assertEqual(auditor.records(), ())
        finally:
            cleanup = get_connection()
            try:
                with cleanup.cursor() as cur:
                    cur.execute("DELETE FROM market_bars WHERE symbol = 'TEST_L54_ROLLBACK'")
                    cur.execute("DELETE FROM instruments WHERE symbol = 'TEST_L54_ROLLBACK'")
                cleanup.commit()
            finally:
                cleanup.close()

    def test_11_concurrent_reconciliation_safety(self) -> None:
        ts = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        sym = "TEST_L54_CONC"
        ws_bar = _make_bar(symbol=sym, source="kite_websocket", timestamp=ts, close_price=Decimal("24005.00"))
        hist_bar = _make_bar(symbol=sym, source="kite_historical", timestamp=ts, close_price=Decimal("24015.00"))

        seed_conn = get_connection()
        try:
            seed_repo = PostgresMarketDataRepository(seed_conn)
            seed_repo.register_instrument(sym, exchange="NSE", instrument_type="INDEX")
            seed_repo.save_bars([ws_bar])
            seed_conn.commit()
        finally:
            seed_conn.close()

        auditor = DiscrepancyTelemetryAuditor(comparator=self.comparator)
        barrier = threading.Barrier(2)
        outcomes_list = []
        lock = threading.Lock()

        def worker() -> None:
            conn = get_connection()
            try:
                repo = PostgresMarketDataRepository(conn)
                pending = []
                barrier.wait(timeout=5)
                out = repo.save_bars_with_outcomes(
                    [hist_bar],
                    on_upgrade_comparison=lambda w, h: pending.append((w, h)),
                )
                conn.commit()
                for w, h in pending:
                    auditor.record_upgrade(w, h, as_of=self.as_of)
                with lock:
                    outcomes_list.append(out)
            finally:
                conn.close()

        try:
            t1 = threading.Thread(target=worker)
            t2 = threading.Thread(target=worker)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

            self.assertEqual(len(outcomes_list), 2)
            total_upgraded = sum(o["upgraded"] for o in outcomes_list)
            total_skipped = sum(o["skipped"] for o in outcomes_list)
            self.assertEqual(total_upgraded, 1)
            self.assertEqual(total_skipped, 1)
            self.assertEqual(auditor.summary()["total_recorded"], 1)
        finally:
            cleanup = get_connection()
            try:
                with cleanup.cursor() as cur:
                    cur.execute("DELETE FROM market_bars WHERE symbol = %s", (sym,))
                    cur.execute("DELETE FROM instruments WHERE symbol = %s", (sym,))
                cleanup.commit()
            finally:
                cleanup.close()

    def test_12_repeated_reconciliation_does_not_duplicate_audit_events(self) -> None:
        ts = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        ws_bar = _make_bar(source="kite_websocket", timestamp=ts, close_price=Decimal("24005.00"))
        hist_bar = _make_bar(source="kite_historical", timestamp=ts, close_price=Decimal("24015.00"))
        auditor = DiscrepancyTelemetryAuditor(comparator=self.comparator)

        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            repo.register_instrument("NIFTY", exchange="NSE", instrument_type="INDEX")
            repo.save_bars([ws_bar])

            out1 = repo.save_bars_with_outcomes(
                [hist_bar],
                on_upgrade_comparison=lambda w, h: auditor.record_upgrade(w, h, as_of=self.as_of),
            )
            out2 = repo.save_bars_with_outcomes(
                [hist_bar],
                on_upgrade_comparison=lambda w, h: auditor.record_upgrade(w, h, as_of=self.as_of),
            )
            self.assertEqual(out1["upgraded"], 1)
            self.assertEqual(out2["upgraded"], 0)
            self.assertEqual(out2["skipped"], 1)
            self.assertEqual(auditor.summary()["total_recorded"], 1)
        finally:
            conn.rollback()
            conn.close()

    def test_13_bounded_telemetry(self) -> None:
        auditor = DiscrepancyTelemetryAuditor(comparator=self.comparator, max_records=3)
        ws = _make_bar(source="kite_websocket")
        for idx in range(5):
            hist = _make_bar(
                source="kite_historical",
                close_price=Decimal("24010.00") + Decimal(idx),
            )
            auditor.record_upgrade(ws, hist, as_of=self.as_of)

        summary = auditor.summary()
        self.assertEqual(summary["total_recorded"], 5)
        self.assertEqual(summary["retained_records"], 3)
        self.assertEqual(len(auditor.records()), 3)

    def test_14_jsonl_export_append_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "discrepancies.jsonl"
            auditor = DiscrepancyTelemetryAuditor(
                comparator=self.comparator,
                jsonl_path=log_path,
            )
            ws = _make_bar(source="kite_websocket", close_price=Decimal("24005.00"))
            h1 = _make_bar(source="kite_historical", close_price=Decimal("24010.00"))
            h2 = _make_bar(source="kite_historical", close_price=Decimal("24012.00"))

            auditor.record_upgrade(ws, h1, as_of=self.as_of)
            auditor.record_upgrade(ws, h2, as_of=self.as_of)

            lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            row1 = json.loads(lines[0])
            row2 = json.loads(lines[1])
            self.assertEqual(row1["classification"], DISCREPANCY_MINOR_DIFFERENCE)
            self.assertEqual(row2["authoritative_source"], "kite_historical")

    def test_15_secret_redaction_in_jsonl_and_errors(self) -> None:
        secret = "SUPER_SECRET_TOKEN_XYZ"
        with tempfile.TemporaryDirectory() as tmpdir:
            log_path = Path(tmpdir) / "redacted.jsonl"
            auditor = DiscrepancyTelemetryAuditor(
                comparator=self.comparator,
                jsonl_path=log_path,
                secrets=(secret,),
            )
            rec = self.comparator.compare(
                _make_bar(source="kite_websocket"),
                _make_bar(source="kite_historical"),
            )
            # Inject a note containing a secret to verify redaction on export
            tainted = type(rec)(
                **{**rec.__dict__, "notes": (f"token={secret}",)}
            )
            auditor.record(tainted)
            content = log_path.read_text(encoding="utf-8")
            self.assertNotIn(secret, content)

    def test_16_logging_failure_handling_keeps_memory_and_counts_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            # Point jsonl_path at an existing directory so open("a") raises IsADirectoryError / PermissionError
            auditor = DiscrepancyTelemetryAuditor(
                comparator=self.comparator,
                jsonl_path=Path(tmpdir),
            )
            ws = _make_bar(source="kite_websocket")
            hist = _make_bar(source="kite_historical")
            auditor.record_upgrade(ws, hist, as_of=self.as_of)

            summary = auditor.summary()
            self.assertEqual(summary["total_recorded"], 1)
            self.assertEqual(summary["retained_records"], 1)
            self.assertEqual(summary["logging_errors"], 1)
            self.assertIsNotNone(summary["last_logging_error"])

    def test_17_no_false_discrepancy_from_unavailable_vs_zero_volume(self) -> None:
        ws = _make_bar(source="kite_websocket", volume=0, volume_status=VOLUME_UNAVAILABLE)
        hist = _make_bar(source="kite_historical", volume=0, volume_status=VOLUME_AVAILABLE)

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.volume_comparison_status, VOLUME_COMPARISON_UNAVAILABLE)
        self.assertIsNone(rec.volume_abs_diff)

        # When both are AVAILABLE, genuine volume comparison is performed.
        ws_avail = _make_bar(symbol="RELIANCE", source="kite_websocket", volume=100, volume_status=VOLUME_AVAILABLE)
        hist_avail = _make_bar(symbol="RELIANCE", source="kite_historical", volume=120, volume_status=VOLUME_AVAILABLE)
        rec_avail = self.comparator.compare(ws_avail, hist_avail)
        self.assertEqual(rec_avail.volume_comparison_status, VOLUME_COMPARISON_COMPARED)
        self.assertEqual(rec_avail.volume_abs_diff, 20)
        self.assertEqual(rec_avail.volume_pct_diff, Decimal("0.2"))

    def test_18_existing_repository_save_bars_with_outcomes_unchanged(self) -> None:
        ts1 = datetime(2030, 1, 4, 9, 15, tzinfo=IST)
        ts2 = datetime(2030, 1, 4, 9, 20, tzinfo=IST)
        ws1 = _make_bar(source="kite_websocket", timestamp=ts1)
        hist1 = _make_bar(source="kite_historical", timestamp=ts1)
        hist2 = _make_bar(source="kite_historical", timestamp=ts2)

        conn = get_connection()
        try:
            repo = PostgresMarketDataRepository(conn)
            repo.register_instrument("NIFTY", exchange="NSE", instrument_type="INDEX")
            repo.save_bars([ws1])
            outcomes = repo.save_bars_with_outcomes([hist1, hist2])
            self.assertEqual(outcomes, {"inserted": 1, "upgraded": 1, "skipped": 0})
        finally:
            conn.rollback()
            conn.close()

    def test_19_volume_edge_cases_both_zero(self) -> None:
        ws = _make_bar(symbol="RELIANCE", source="kite_websocket", volume=0, volume_status=VOLUME_AVAILABLE)
        hist = _make_bar(symbol="RELIANCE", source="kite_historical", volume=0, volume_status=VOLUME_AVAILABLE)

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.volume_comparison_status, VOLUME_COMPARISON_COMPARED)
        self.assertEqual(rec.volume_abs_diff, 0)
        self.assertIsNone(rec.volume_pct_diff)

    def test_20_volume_edge_cases_ws_zero_hist_positive(self) -> None:
        ws = _make_bar(symbol="RELIANCE", source="kite_websocket", volume=0, volume_status=VOLUME_AVAILABLE)
        hist = _make_bar(symbol="RELIANCE", source="kite_historical", volume=250, volume_status=VOLUME_AVAILABLE)

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.volume_comparison_status, VOLUME_COMPARISON_COMPARED)
        self.assertEqual(rec.volume_abs_diff, 250)
        self.assertIsNone(rec.volume_pct_diff)

    def test_21_volume_edge_cases_ws_positive_hist_zero(self) -> None:
        ws = _make_bar(symbol="RELIANCE", source="kite_websocket", volume=250, volume_status=VOLUME_AVAILABLE)
        hist = _make_bar(symbol="RELIANCE", source="kite_historical", volume=0, volume_status=VOLUME_AVAILABLE)

        rec = self.comparator.compare(ws, hist)

        self.assertEqual(rec.classification, DISCREPANCY_MATCH)
        self.assertEqual(rec.volume_comparison_status, VOLUME_COMPARISON_COMPARED)
        self.assertEqual(rec.volume_abs_diff, 250)
        self.assertEqual(rec.volume_pct_diff, Decimal("1"))

    def test_22_volume_edge_cases_both_positive_equal_and_different(self) -> None:
        ws_eq = _make_bar(symbol="RELIANCE", source="kite_websocket", volume=500, volume_status=VOLUME_AVAILABLE)
        hist_eq = _make_bar(symbol="RELIANCE", source="kite_historical", volume=500, volume_status=VOLUME_AVAILABLE)
        rec_eq = self.comparator.compare(ws_eq, hist_eq)
        self.assertEqual(rec_eq.volume_comparison_status, VOLUME_COMPARISON_COMPARED)
        self.assertEqual(rec_eq.volume_abs_diff, 0)
        self.assertEqual(rec_eq.volume_pct_diff, Decimal("0"))

        ws_diff = _make_bar(symbol="RELIANCE", source="kite_websocket", volume=500, volume_status=VOLUME_AVAILABLE)
        hist_diff = _make_bar(symbol="RELIANCE", source="kite_historical", volume=625, volume_status=VOLUME_AVAILABLE)
        rec_diff = self.comparator.compare(ws_diff, hist_diff)
        self.assertEqual(rec_diff.volume_comparison_status, VOLUME_COMPARISON_COMPARED)
        self.assertEqual(rec_diff.volume_abs_diff, 125)
        self.assertEqual(rec_diff.volume_pct_diff, Decimal("0.25"))

    def test_23_volume_edge_cases_either_unavailable(self) -> None:
        ws_unavail = _make_bar(symbol="NIFTY", source="kite_websocket", volume=0, volume_status=VOLUME_UNAVAILABLE)
        hist_avail = _make_bar(symbol="NIFTY", source="kite_historical", volume=100, volume_status=VOLUME_AVAILABLE)
        rec1 = self.comparator.compare(ws_unavail, hist_avail)
        self.assertEqual(rec1.volume_comparison_status, VOLUME_COMPARISON_UNAVAILABLE)
        self.assertIsNone(rec1.volume_abs_diff)
        self.assertIsNone(rec1.volume_pct_diff)

        ws_avail = _make_bar(symbol="NIFTY", source="kite_websocket", volume=100, volume_status=VOLUME_AVAILABLE)
        hist_unavail = _make_bar(symbol="NIFTY", source="kite_historical", volume=0, volume_status=VOLUME_UNAVAILABLE)
        rec2 = self.comparator.compare(ws_avail, hist_unavail)
        self.assertEqual(rec2.volume_comparison_status, VOLUME_COMPARISON_UNAVAILABLE)
        self.assertIsNone(rec2.volume_abs_diff)
        self.assertIsNone(rec2.volume_pct_diff)


if __name__ == "__main__":
    unittest.main()
