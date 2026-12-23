"""Deterministic unit and integration tests for QORVEX M2.3 Volatility Research."""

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

from src.volatility_research import (  # noqa: E402
    CLASS_DERIVED_REALISED_VOLATILITY,
    CLASS_GENUINE_HISTORICAL,
    CLASS_SYNTHETIC_TEST_FIXTURE,
    PERM_AVAILABLE_PERMISSION_UNCONFIRMED,
    PERM_PAID_SUBSCRIPTION_REQUIRED,
    QUALITY_MISSING_DATA,
    QUALITY_STALE,
    QUALITY_VALID,
    VIX_ELEVATED,
    VIX_LOW,
    VIX_NORMAL,
    VIX_SHOCK,
    VIX_UNAVAILABLE,
    OhlcBar,
    VixObservation,
    VolatilityDataUnavailableError,
    VolatilityResearchService,
    VolatilityResearchStore,
    VolatilityValidationError,
)


def _make_bars(closes: list[float], *, start: datetime) -> list[OhlcBar]:
    bars: list[OhlcBar] = []
    for idx, c in enumerate(closes):
        ts = (start + timedelta(days=idx)).isoformat()
        close_d = Decimal(f"{c:.2f}")
        bars.append(
            OhlcBar(
                timestamp=ts,
                open=close_d - Decimal("10"),
                high=close_d + Decimal("40"),
                low=close_d - Decimal("40"),
                close=close_d,
            )
        )
    return bars


def _make_vix(
    values: list[float],
    *,
    start: datetime,
    classification: str = CLASS_SYNTHETIC_TEST_FIXTURE,
    source_id: str = "SYNTHETIC_FIXTURE",
) -> list[VixObservation]:
    obs: list[VixObservation] = []
    ret_ts = datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc).isoformat()
    for idx, v in enumerate(values):
        ts = (start + timedelta(days=idx)).isoformat()
        obs.append(
            VixObservation(
                source_id=source_id,
                instrument="INDIA VIX",
                observation_timestamp=ts,
                retrieval_timestamp=ret_ts,
                timeframe="1d",
                vix_value=Decimal(f"{v:.2f}"),
                data_classification=classification,
                quality_status=QUALITY_VALID,
                provenance="deterministic_test",
            )
        )
    return obs


class VolatilityResearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "volatility_research.sqlite"
        self.store = VolatilityResearchStore(self.db_path)
        self.service = VolatilityResearchService(self.store)
        self.start = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_01_vix_source_permissions_fail_closed(self) -> None:
        perms = {p.source_id: p.permission_status for p in self.service.get_source_permissions()}
        self.assertEqual(perms["KITE_INDIA_VIX"], PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertEqual(perms["NSE_PUBLIC_INDIA_VIX"], PERM_AVAILABLE_PERMISSION_UNCONFIRMED)
        self.assertEqual(perms["NSE_INDICES_VIX_LICENSED"], PERM_PAID_SUBSCRIPTION_REQUIRED)

        for src_id in perms:
            with self.assertRaises(VolatilityDataUnavailableError):
                self.service.assert_vix_source_authorised(src_id)

    def test_02_synthetic_versus_genuine_data_separation(self) -> None:
        syn_obs = _make_vix([12.0, 12.5, 13.5], start=self.start, classification=CLASS_SYNTHETIC_TEST_FIXTURE)
        res = self.store.ingest_vix_observations(syn_obs)
        self.assertEqual(res["inserted"], 3)

        # Synthetic fixtures must NOT appear when allow_synthetic=False
        self.assertEqual(self.service.get_vix_analytics(allow_synthetic=False), [])
        fresh = self.service.get_freshness_and_quality_report(allow_synthetic=False)
        self.assertEqual(fresh["quality_status"], QUALITY_MISSING_DATA)

        # Explicitly requesting synthetic fixtures for test inspection works
        pts = self.service.get_vix_analytics(allow_synthetic=True, rolling_window=2)
        self.assertEqual(len(pts), 3)
        self.assertEqual(pts[0].data_classification, CLASS_SYNTHETIC_TEST_FIXTURE)

    def test_03_vix_regimes_shocks_and_realised_volatility_boundaries(self) -> None:
        vix_vals = [11.5, 12.0, 13.5, 21.0, 29.5]
        # 12.0 -> 13.5 is +12.5% (< 15% shock threshold) -> NORMAL_VOLATILITY
        # Wait: 13.5 -> 21.0 is +55.6%, so add intermediate 15.5 -> 17.8 -> 20.4 -> 29.5
        vix_vals = [11.5, 12.0, 13.5, 15.0, 21.0, 29.5]
        # 15.0 -> 21.0 is +40%, so use 18.5 -> 21.0 (+13.5%)
        vix_vals = [11.5, 12.0, 13.5, 18.5, 21.0, 29.5]
        # 13.5 -> 18.5 is +37%, so use 13.5 -> 15.2 -> 17.2 -> 19.5 -> 21.0 -> 29.5
        vix_vals = [11.5, 12.0, 13.5, 15.2, 17.2, 19.5, 21.0, 29.5]
        self.store.ingest_vix_observations(_make_vix(vix_vals, start=self.start))
        vix_pts = self.service.get_vix_analytics(allow_synthetic=True, rolling_window=2)
        self.assertEqual(vix_pts[0].regime, VIX_LOW)
        self.assertEqual(vix_pts[2].regime, VIX_NORMAL)
        self.assertEqual(vix_pts[6].regime, VIX_ELEVATED)
        self.assertEqual(vix_pts[7].regime, VIX_SHOCK)
        self.assertTrue(vix_pts[7].is_shock)
        self.assertAlmostEqual(vix_pts[2].rolling_change or 0.0, 2.0, places=3)

        # Realised volatility: rolling window = 5 -> indices 0..4 have None, index 5+ has values
        closes = [24000, 24040, 24010, 24080, 24050, 24120, 24250, 24000, 24300, 24100]
        bars = _make_bars(closes, start=self.start)
        rv_pts = self.service.get_realised_volatility_report(bars, window=5, trading_days_per_year=252, bars_per_day=1)
        self.assertEqual(len(rv_pts), 10)
        self.assertIsNone(rv_pts[4].annualised_realised_vol_pct)
        self.assertIsNotNone(rv_pts[5].annualised_realised_vol_pct)
        self.assertEqual(rv_pts[5].annualisation_assumption, "sqrt(252 * 1)")
        self.assertEqual(rv_pts[5].data_classification, CLASS_DERIVED_REALISED_VOLATILITY)

    def test_04_alignment_stale_detection_and_validation_failures(self) -> None:
        # Invalid VIX <= 0 rejected
        with self.assertRaises(VolatilityValidationError):
            self.store.ingest_vix_observations(_make_vix([0.0], start=self.start))

        # Invalid OHLC rejected
        bad_bar = OhlcBar(
            timestamp=self.start.isoformat(),
            open=Decimal("24000"),
            high=Decimal("23900"),
            low=Decimal("23800"),
            close=Decimal("23950"),
        )
        with self.assertRaises(VolatilityValidationError):
            self.service.get_realised_volatility_report([bad_bar, bad_bar], window=2)

        # Genuine-classified observation stale check
        gen = _make_vix(
            [14.0, 14.5],
            start=self.start,
            classification=CLASS_GENUINE_HISTORICAL,
            source_id="AUTHORISED_TEST_FIXTURE",
        )
        self.store.ingest_vix_observations(gen)
        stale_rep = self.service.get_freshness_and_quality_report(
            now=self.start + timedelta(days=10),
            stale_after_hours=48.0,
            allow_synthetic=False,
        )
        self.assertTrue(stale_rep["is_stale"])
        self.assertEqual(stale_rep["quality_status"], QUALITY_STALE)

    def test_05_no_lookahead_and_chronological_validation(self) -> None:
        closes = [
            24000, 24020, 24040, 24030, 24060, 24080, 24100, 24090,
            24120, 24150, 24250, 24100, 24350, 24050, 24400, 24200,
        ]
        vix_vals = [
            12.0, 12.1, 12.2, 12.3, 12.4, 12.5, 13.2, 14.0,
            15.0, 16.5, 18.0, 21.0, 24.0, 22.0, 20.0, 19.0,
        ]
        bars = _make_bars(closes, start=self.start)
        self.store.ingest_vix_observations(_make_vix(vix_vals, start=self.start))

        # Query as_of day 7 -> must not include days 8..15
        as_of = self.start + timedelta(days=7)
        rep = self.service.get_combined_volatility_report(
            bars,
            as_of=as_of,
            realised_window=3,
            rolling_vix_window=2,
            allow_synthetic=True,
        )
        self.assertEqual(len(rep["combined"]), 8)
        self.assertEqual(rep["validation"].sample_size, 8)

        # Full chronological validation (16 observations -> in-sample & OOS populated)
        full = self.service.get_combined_volatility_report(
            bars,
            realised_window=3,
            rolling_vix_window=2,
            allow_synthetic=True,
        )
        val = full["validation"]
        self.assertEqual(val.sample_size, 16)
        self.assertIn("count", val.in_sample_results)
        self.assertIn("count", val.out_of_sample_results)
        self.assertEqual(val.disclaimer, "RESEARCH_VALIDATION_ONLY_NO_TRADING_AUTHORITY")


if __name__ == "__main__":
    unittest.main()
