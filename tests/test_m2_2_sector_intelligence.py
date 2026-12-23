"""Deterministic unit and integration tests for QORVEX M2.2 Sector Intelligence."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.sector_intelligence import (  # noqa: E402
    MODE_DERIVED_ANALYTICS,
    MODE_GENUINE_LIVE,
    MODE_HISTORICAL_RESEARCH,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_BROKER_PERMISSION_PENDING,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    QUALITY_INCOMPLETE_SESSION,
    QUALITY_MISSING_DATA,
    QUALITY_STALE,
    QUALITY_VALID,
    TREND_BEARISH,
    TREND_BULLISH,
    TREND_UNAVAILABLE,
    SectorCandle,
    SectorDataUnavailableError,
    SectorIntelligenceStore,
    SectorResearchService,
    SectorValidationError,
)


def _make_series(
    sector_id: str,
    closes: list[float],
    *,
    start_day: datetime,
    observation_mode: str = MODE_HISTORICAL_RESEARCH,
    source_id: str = "FIXTURE_RESEARCH",
) -> list[SectorCandle]:
    candles: list[SectorCandle] = []
    for idx, close_val in enumerate(closes):
        ts = (start_day + timedelta(days=idx)).isoformat()
        c = Decimal(f"{close_val:.2f}")
        candles.append(
            SectorCandle(
                sector_id=sector_id,
                timeframe="1d",
                timestamp=ts,
                open=c,
                high=c + Decimal("5.00"),
                low=c - Decimal("5.00"),
                close=c,
                volume=None,
                source_id=source_id,
                observation_mode=observation_mode,
                quality_status=QUALITY_VALID,
            )
        )
    return candles


class SectorIntelligenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "sector_research.sqlite"
        self.store = SectorIntelligenceStore(self.db_path)
        self.service = SectorResearchService(self.store)
        self.start = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_sector_registry_and_permission_gate_fail_closed(self) -> None:
        sectors = self.service.get_sector_catalog(include_benchmark=False)
        self.assertEqual(len(sectors), 9)
        expected_ids = {
            "NIFTY_BANK",
            "NIFTY_IT",
            "NIFTY_AUTO",
            "NIFTY_FMCG",
            "NIFTY_PHARMA",
            "NIFTY_METAL",
            "NIFTY_REALTY",
            "NIFTY_ENERGY",
            "NIFTY_FIN_SERVICE",
        }
        self.assertEqual({s.sector_id for s in sectors}, expected_ids)

        perms = {p.source_id: p.permission_status for p in self.service.get_source_permissions()}
        self.assertEqual(perms["KITE_NSE_INDICES"], PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertEqual(perms["NSE_INDICES_COMMERCIAL"], PERM_PAID_SUBSCRIPTION_REQUIRED)
        self.assertEqual(perms["KITE_NFO_SECTOR_DERIVATIVES"], PERM_BROKER_PERMISSION_PENDING)

        for src_id in perms:
            with self.assertRaises(SectorDataUnavailableError):
                self.service.assert_source_authorised(src_id)

    def test_02_relative_strength_ranking_and_nifty_comparison(self) -> None:
        # 6 daily bars -> supports horizons (1, 5)
        nifty = _make_series("NIFTY_50", [24000, 24050, 24100, 24150, 24200, 24240], start_day=self.start)  # 5-bar = +1.00%
        bank = _make_series("NIFTY_BANK", [50000, 50200, 50500, 50800, 51200, 52000], start_day=self.start)  # 5-bar = +4.00%
        it = _make_series("NIFTY_IT", [40000, 39900, 39800, 39600, 39400, 39200], start_day=self.start)  # 5-bar = -2.00%
        auto = _make_series("NIFTY_AUTO", [22000, 22100, 22150, 22250, 22350, 22440], start_day=self.start)  # 5-bar = +2.00%

        self.store.ingest_candles(nifty + bank + it + auto)
        as_of = self.start + timedelta(days=5)
        report = self.service.get_relative_strength_overview(
            as_of=as_of,
            horizons=(1, 5),
            stale_after_hours=24.0,
        )
        self.assertEqual(report["analytics_mode"], MODE_DERIVED_ANALYTICS)
        rows = {r.sector_id: r for r in report["sectors"]}

        self.assertEqual(rows["NIFTY_BANK"].rank, 1)
        self.assertEqual(rows["NIFTY_AUTO"].rank, 2)
        self.assertEqual(rows["NIFTY_IT"].rank, 3)
        self.assertEqual(rows["NIFTY_BANK"].trend, TREND_BULLISH)
        self.assertEqual(rows["NIFTY_IT"].trend, TREND_BEARISH)
        self.assertAlmostEqual(rows["NIFTY_BANK"].relative_to_nifty_pct[5], 3.0, places=3)
        self.assertAlmostEqual(rows["NIFTY_IT"].relative_to_nifty_pct[5], -3.0, places=3)
        self.assertIsNotNone(rows["NIFTY_BANK"].volatility_pct)
        self.assertIsNotNone(rows["NIFTY_BANK"].momentum_delta_pct)
        self.assertEqual(rows["NIFTY_BANK"].leadership_persistence, 1.0)
        self.assertEqual(report["breadth"].outperforming_benchmark, 2)
        self.assertEqual(report["breadth"].underperforming_benchmark, 1)

    def test_03_missing_data_and_incomplete_session_never_become_zero(self) -> None:
        nifty = _make_series("NIFTY_50", [24000, 24100, 24200, 24300, 24400, 24500], start_day=self.start)
        # Missing day 2 and day 3 for NIFTY_METAL -> only 4 aligned bars, cannot compute 5-bar return
        metal_all = _make_series("NIFTY_METAL", [9000, 9050, 9100, 9150, 9200, 9250], start_day=self.start)
        metal_sparse = [metal_all[0], metal_all[1], metal_all[4], metal_all[5]]
        self.store.ingest_candles(nifty + metal_sparse)

        report = self.service.get_relative_strength_overview(
            as_of=self.start + timedelta(days=5),
            horizons=(1, 5),
        )
        rows = {r.sector_id: r for r in report["sectors"]}
        self.assertIsNone(rows["NIFTY_METAL"].horizon_returns_pct[5])
        self.assertIsNone(rows["NIFTY_METAL"].relative_to_nifty_pct[5])
        self.assertIsNone(rows["NIFTY_METAL"].rank)
        self.assertEqual(rows["NIFTY_METAL"].quality_status, QUALITY_MISSING_DATA)

        # Incomplete session candle is excluded from valid ranking
        incomplete = SectorCandle(
            sector_id="NIFTY_PHARMA",
            timeframe="1d",
            timestamp=(self.start + timedelta(days=5)).isoformat(),
            open=Decimal("20000"),
            high=Decimal("20100"),
            low=Decimal("19900"),
            close=Decimal("20050"),
            volume=None,
            source_id="FIXTURE_RESEARCH",
            observation_mode=MODE_HISTORICAL_RESEARCH,
            quality_status=QUALITY_INCOMPLETE_SESSION,
        )
        self.store.ingest_candles([incomplete])
        rep2 = self.service.get_relative_strength_overview(as_of=self.start + timedelta(days=5), horizons=(1, 5))
        rows2 = {r.sector_id: r for r in rep2["sectors"]}
        self.assertEqual(rows2["NIFTY_PHARMA"].quality_status, QUALITY_INCOMPLETE_SESSION)
        self.assertEqual(rows2["NIFTY_PHARMA"].trend, TREND_UNAVAILABLE)

    def test_04_duplicate_detection_validation_and_stale_exclusion(self) -> None:
        nifty = _make_series("NIFTY_50", [24000, 24100, 24200], start_day=self.start)
        res1 = self.store.ingest_candles(nifty)
        self.assertEqual(res1, {"inserted": 3, "duplicates": 0})
        res2 = self.store.ingest_candles(nifty)
        self.assertEqual(res2, {"inserted": 0, "duplicates": 3})

        # Invalid OHLC bounds rejected
        bad = SectorCandle(
            sector_id="NIFTY_BANK",
            timeframe="1d",
            timestamp=self.start.isoformat(),
            open=Decimal("50000"),
            high=Decimal("49000"),
            low=Decimal("48000"),
            close=Decimal("49500"),
            volume=None,
            source_id="FIXTURE_RESEARCH",
            observation_mode=MODE_HISTORICAL_RESEARCH,
        )
        with self.assertRaises(SectorValidationError):
            self.store.ingest_candles([bad])

        # Stale sector excluded from valid ranking
        bank = _make_series("NIFTY_BANK", [50000, 50500, 51000], start_day=self.start)
        self.store.ingest_candles(bank)
        stale_as_of = self.start + timedelta(days=10)
        report = self.service.get_relative_strength_overview(
            as_of=stale_as_of,
            horizons=(1, 2),
            stale_after_hours=48.0,
        )
        rows = {r.sector_id: r for r in report["sectors"]}
        self.assertTrue(rows["NIFTY_BANK"].is_stale)
        self.assertEqual(rows["NIFTY_BANK"].quality_status, QUALITY_STALE)
        self.assertIsNone(rows["NIFTY_BANK"].rank)

    def test_05_no_lookahead_and_historical_live_separation(self) -> None:
        nifty = _make_series("NIFTY_50", [24000, 24100, 24200], start_day=self.start)
        bank_hist = _make_series(
            "NIFTY_BANK",
            [50000, 50500, 55000],  # day 2 spike is in the future relative to day 1
            start_day=self.start,
            observation_mode=MODE_HISTORICAL_RESEARCH,
        )
        bank_live = _make_series(
            "NIFTY_BANK",
            [50000, 50100],
            start_day=self.start,
            observation_mode=MODE_GENUINE_LIVE,
        )
        self.store.ingest_candles(nifty + bank_hist + bank_live)

        # Query as_of day 1 -> day 2 spike (55000) must NOT leak
        rep = self.service.get_relative_strength_overview(
            as_of=self.start + timedelta(days=1),
            observation_mode=MODE_HISTORICAL_RESEARCH,
            horizons=(1,),
        )
        rows = {r.sector_id: r for r in rep["sectors"]}
        self.assertEqual(rows["NIFTY_BANK"].latest_close, Decimal("50500.00"))
        self.assertAlmostEqual(rows["NIFTY_BANK"].horizon_returns_pct[1], 1.0, places=3)

        # Freshness report separated by observation_mode
        fresh_live = self.service.get_freshness_and_quality_report(
            observation_mode=MODE_GENUINE_LIVE,
            now=self.start + timedelta(days=2),
            stale_after_hours=48.0,
        )
        live_bank = next(r for r in fresh_live if r["sector_id"] == "NIFTY_BANK")
        self.assertEqual(live_bank["observation_mode"], MODE_GENUINE_LIVE)
        self.assertEqual(live_bank["latest_timestamp"], (self.start + timedelta(days=1)).isoformat())


if __name__ == "__main__":
    unittest.main()
