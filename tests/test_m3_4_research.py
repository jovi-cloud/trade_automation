"""M3.4 tests: previous-session levels (selection, eligibility, PDH/PDL/MID, opening classes), the level
interaction scanner (touch / rejection / sweep / breakout / acceptance / failure / retest / reclaim / repeated
touches, PDH/PDL symmetry), causality and discovery-only baselines, volatility forecasting, level sequences,
forward validation of frozen hypotheses, the engine program hook (separate store, M3.3 untouched), costs,
reproducibility and the read-only M3.4 UI section.

Synthetic, deterministic data only; every write goes to a temporary directory.
"""

from __future__ import annotations

import ast
import os
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from src.historical_intelligence.cost_model import ApprovedCostModel
from src.historical_intelligence.discovery import levels as LV
from src.historical_intelligence.discovery import m34 as M34
from src.historical_intelligence.discovery import volatility as V
from src.historical_intelligence.discovery.engine import DiscoveryEngine, DiscoveryRunConfig
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods
from src.historical_intelligence.discovery.forward import (
    FORWARD_STATUSES,
    FWD_CONFIRMED,
    FWD_INSUFFICIENT,
    FWD_NOT_TESTED,
    FWD_REVERSED,
    FWD_WEAKENED,
    ForwardConfig,
    blocked_report,
    classify,
    frozen_family,
    frozen_reproduction,
    run_forward,
)
from src.historical_intelligence.discovery.frame import MarketFrame
from src.historical_intelligence.discovery.hypotheses import (
    CATALOGUE_STATUSES,
    DOMAINS,
    KIND_EVENT,
    KIND_RELATION,
    STATUS_FORWARD_CONFIRMED,
)
from src.historical_intelligence.discovery.library import Context, prespecified_specs
from src.historical_intelligence.discovery.store import DiscoveryStore, load_artifacts, load_catalogue
from tests import isolation
from tests.test_m3_3_discovery import perturb_after, synth_frame

REPO = Path(__file__).resolve().parents[1]
SYNTH_DATASET = {"dataset_id": "SYNTHETIC_M34_TEST:v0001", "partition": "SYNTHETIC", "file_sha256": "0" * 64,
                 "content_hash": "1" * 64}
M34_IDS = ("LE01", "LE04", "LP01", "LP05", "LS01", "MO01", "MR01", "MS02", "VF01", "VF03", "VC01", "VC02")


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def _model() -> ApprovedCostModel:
    return ApprovedCostModel(order_value_inr=10_000.0, order_value_basis="unit test")


def _ctx(f: MarketFrame, abnormal: tuple[str, ...] = (), discovery_end: int | None = None) -> Context:
    ctx = Context(discovery_end=discovery_end if discovery_end is not None else f.S)
    ctx.cache["abnormal_dates"] = abnormal
    return ctx


def weekdays(n: int, start: date = date(2024, 1, 1)) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def flat_frame(dates: list[date], price: float = 98.0) -> tuple[np.ndarray, ...]:
    S = len(dates)
    o = np.full((S, 75), price)
    return o, o.copy() + 0.01, o.copy() - 0.01, o.copy()


def scenario(bars: dict[int, tuple[float, float, float, float]], base: float = 98.0) -> MarketFrame:
    """Two sessions; session 1 is flat at `base` except the given bars (open, high, low, close)."""
    dates = weekdays(2)
    o, h, lo, c = flat_frame(dates, base)
    last = base
    for b in range(75):
        if b in bars:
            o[1, b], h[1, b], lo[1, b], c[1, b] = bars[b]
            last = bars[b][3]
        else:
            o[1, b] = c[1, b] = last
            h[1, b], lo[1, b] = last + 0.01, last - 0.01
    return MarketFrame(tuple(dates), o, h, lo, c)


def scan(f: MarketFrame, orient: int = 1, level: float = 100.0, pol: LV.LevelPolicy = LV.LevelPolicy()) -> LV.LevelScan:
    S = f.S
    return LV.scan_level(f, np.full(S, level), np.full(S, orient), np.ones(S), np.array([False] + [True] * (S - 1)), pol)


def mirror(f: MarketFrame, axis: float = 200.0) -> MarketFrame:
    return MarketFrame(f.dates, axis - f.o, axis - f.l, axis - f.h, axis - f.c)


# ---------------------------------------------------------------------- level selection and eligibility


class LevelSelectionTests(unittest.TestCase):
    def test_pdh_pdl_mid_come_from_the_previous_session(self) -> None:
        f = synth_frame(40, seed=3)
        ls = LV.level_set(f, _ctx(f))
        for s in (1, 5, 39):
            self.assertAlmostEqual(ls.pdh[s], f.h[s - 1].max())
            self.assertAlmostEqual(ls.pdl[s], f.l[s - 1].min())
            self.assertAlmostEqual(ls.mid[s], (f.h[s - 1].max() + f.l[s - 1].min()) / 2)
            self.assertAlmostEqual(ls.prev_range[s], ls.pdh[s] - ls.pdl[s])
        self.assertTrue(np.isnan(ls.pdh[0]))
        self.assertEqual(ls.reason[0], "NO_PREVIOUS_SESSION")

    def test_weekend_holiday_abnormal_and_gap_eligibility(self) -> None:
        dates = [date(2024, 1, 15), date(2024, 1, 16), date(2024, 1, 19), date(2024, 1, 20), date(2024, 1, 22),
                 date(2024, 1, 23), date(2024, 2, 12), date(2024, 2, 13)]
        ok, reason = LV.eligibility(MarketFrame(tuple(dates), *flat_frame(dates)), ["2024-01-17"])
        self.assertEqual(list(reason), ["NO_PREVIOUS_SESSION", "ELIGIBLE", "INTERVENING_ABNORMAL",
                                        "SPECIAL_WEEKEND_SESSION", "PREVIOUS_SPECIAL_WEEKEND", "ELIGIBLE",
                                        "LONG_DATA_GAP", "ELIGIBLE"])
        self.assertEqual(ok.tolist(), [r == "ELIGIBLE" for r in reason])
        # an ordinary exchange holiday (no abnormal session between) keeps the next session eligible
        ok2, reason2 = LV.eligibility(MarketFrame(tuple(dates[:2] + [date(2024, 1, 18)]),
                                                  *flat_frame(dates[:3])), [])
        self.assertEqual(reason2[2], "ELIGIBLE")

    def test_levels_are_unavailable_for_ineligible_sessions_in_scans(self) -> None:
        f = synth_frame(60, seed=5)
        ctx = _ctx(f, ("2015-01-10",))           # abnormal (excluded) Saturday session between Fri and Mon
        ls = LV.level_set(f, ctx)
        s = list(f.dates).index(date(2015, 1, 12))
        self.assertEqual(ls.reason[s], "INTERVENING_ABNORMAL")
        self.assertFalse(ls.eligible[s])
        sc = LV.get_scan(f, ctx, "PDH_FROM_BELOW", LV.LevelPolicy())
        self.assertFalse(sc.active[s])
        self.assertFalse(sc.masks["TOUCH"][s].any())

    def test_opening_classes_with_tolerance_band(self) -> None:
        dates = weekdays(8)
        o, h, lo, c = flat_frame(dates, 100.0)
        opens = [100.0, 115.0, 110.2, 105.0, 99.7, 95.0, 89.8, 85.0]
        o[:, 0] = opens
        f = MarketFrame(tuple(dates), o, np.maximum(h, o), np.minimum(lo, o), c)
        ls = LV.level_set(f, _ctx(f))
        ls.pdh[:], ls.pdl[:], ls.mid[:] = 110.0, 90.0, 100.0     # fixed previous range for every session
        ls.eligible[1:] = True
        ls.units["ATR"] = np.full(f.S, 4.0)       # band = 0.10 x 4 = 0.4 points
        cls = LV.open_class(f, ls, LV.LevelPolicy())
        self.assertEqual(list(cls[1:]), ["OPEN_ABOVE_PDH", "OPEN_AT_PDH", "OPEN_BETWEEN_PDH_AND_MID", "OPEN_AT_MID",
                                         "OPEN_BETWEEN_MID_AND_PDL", "OPEN_AT_PDL", "OPEN_BELOW_PDL"])
        self.assertEqual(cls[0], "UNAVAILABLE")

    def test_range_classes_are_causal_ranks(self) -> None:
        f = synth_frame(400, seed=2)
        ls = LV.level_set(f, _ctx(f))
        self.assertEqual(ls.range_class[0], "UNKNOWN")
        known = ls.range_class != "UNKNOWN"
        self.assertGreater(known.sum(), 100)
        self.assertTrue(set(ls.range_class[known]) <= set(LV.RANGE_CLASSES))
        g = perturb_after(f, 300 * 75 - 1)
        ls2 = LV.level_set(g, _ctx(g))
        self.assertTrue((ls.range_class[:301] == ls2.range_class[:301]).all())

    def test_policy_validation_and_versioned_key(self) -> None:
        with self.assertRaises(ValueError):
            LV.LevelPolicy.from_params({"tau_touch": 0.3, "tau_break": 0.25})
        with self.assertRaises(ValueError):
            LV.LevelPolicy.from_params({"norm": "VWAP"})
        self.assertNotEqual(LV.LevelPolicy().key(), LV.LevelPolicy(tau_break=0.5).key())
        self.assertEqual(LV.policy_description()["version"], LV.LEVELS_VERSION)


# ---------------------------------------------------------------------- interaction definitions


class ScannerDefinitionTests(unittest.TestCase):
    def test_touch_and_rejection_without_sweep(self) -> None:
        sc = scan(scenario({5: (99.0, 99.95, 98.9, 99.5)}))
        self.assertTrue(sc.masks["FIRST_TOUCH"][1, 5] and sc.masks["REJECTION_FIRST"][1, 5])
        self.assertFalse(sc.masks["SWEEP_FIRST"][1].any() or sc.masks["BREAKOUT"][1].any())
        self.assertEqual(sc.first_touch_bar[1], 5)
        self.assertTrue(sc.reached[1])

    def test_wick_through_level_is_a_sweep_not_a_breakout(self) -> None:
        sc = scan(scenario({5: (99.0, 101.0, 98.9, 99.6)}))
        self.assertTrue(sc.masks["SWEEP_FIRST"][1, 5])
        self.assertTrue(sc.masks["CROSS"][1, 5])
        self.assertFalse(sc.masks["BREAKOUT"][1].any())
        self.assertFalse(sc.close_beyond[1])

    def test_breakout_acceptance_and_retest_hold(self) -> None:
        bars = {5: (99.5, 100.5, 99.4, 100.4), 6: (100.4, 100.6, 100.2, 100.5), 7: (100.5, 100.8, 100.3, 100.7),
                8: (100.7, 101.5, 100.6, 101.4), 12: (101.4, 101.4, 100.05, 100.6)}
        sc = scan(scenario(bars))
        self.assertEqual(sc.breakout_bar[1], 5)
        self.assertEqual(sc.accept_bar[1], 7)
        self.assertTrue(sc.masks["ACCEPTANCE"][1, 7])
        self.assertEqual(sc.fail_bar[1], -1)
        self.assertEqual(sc.retest_bar[1], 12)
        self.assertTrue(sc.retest_hold[1] and sc.masks["RETEST_HOLD"][1, 12])

    def test_failed_breakout_and_reclaim(self) -> None:
        bars = {5: (99.5, 100.5, 99.4, 100.4), 6: (100.4, 100.45, 100.1, 100.2), 7: (100.2, 100.2, 99.5, 99.7),
                20: (99.7, 100.6, 99.6, 100.5)}
        sc = scan(scenario(bars))
        self.assertEqual(sc.breakout_bar[1], 5)
        self.assertEqual(sc.accept_bar[1], -1, "close 100.2 then 99.7: only one further close beyond")
        self.assertEqual(sc.fail_bar[1], 7)
        self.assertTrue(sc.masks["FAILED_BREAKOUT"][1, 7])
        self.assertEqual(sc.reclaim_bar[1], 20)

    def test_failure_outside_window_is_not_a_failed_breakout(self) -> None:
        bars = {5: (99.5, 100.5, 99.4, 100.4), 6: (100.4, 100.6, 100.3, 100.5), 7: (100.5, 100.7, 100.3, 100.6),
                20: (100.6, 100.6, 99.0, 99.2)}
        sc = scan(scenario(bars))
        self.assertEqual(sc.fail_bar[1], -1)
        self.assertEqual(sc.accept_bar[1], 7)

    def test_repeated_touch_episodes_need_a_reset(self) -> None:
        bars = {5: (99.0, 99.95, 98.9, 99.5), 6: (99.5, 99.97, 99.4, 99.6),       # same episode (no reset)
                10: (99.6, 99.6, 98.5, 98.6),                                     # moves 1u away: re-armed
                15: (98.6, 99.95, 98.5, 99.4), 20: (99.4, 99.4, 98.5, 98.6), 25: (98.6, 99.92, 98.5, 99.3)}
        sc = scan(scenario(bars))
        self.assertEqual(sc.n_touches[1], 3)
        self.assertTrue(sc.masks["FIRST_TOUCH"][1, 5] and not sc.masks["TOUCH"][1, 6])
        self.assertTrue(sc.masks["TOUCH_2"][1, 15] and sc.masks["TOUCH_3P"][1, 25])
        self.assertEqual(list(sc.episodes["k"]), [1, 2, 3])

    def test_untouched_level_is_not_reached(self) -> None:
        sc = scan(scenario({5: (98.0, 99.5, 97.9, 99.0)}))
        self.assertFalse(sc.reached[1])
        self.assertFalse(any(m[1].any() for m in sc.masks.values()))

    def test_pdl_scan_is_the_mirror_image_of_pdh(self) -> None:
        bars = {5: (99.5, 100.5, 99.4, 100.4), 6: (100.4, 100.45, 100.1, 100.2), 8: (100.2, 100.2, 99.5, 99.7),
                14: (99.7, 99.95, 99.0, 99.5), 20: (99.5, 100.6, 99.4, 100.5)}
        f = scenario(bars)
        up = scan(f, orient=1, level=100.0)
        down = scan(mirror(f), orient=-1, level=100.0)
        for k in up.masks:
            np.testing.assert_array_equal(up.masks[k], down.masks[k], err_msg=k)
        np.testing.assert_array_equal(up.z_open, down.z_open)

    def test_tolerances_change_definitions_monotonically(self) -> None:
        f = scenario({5: (99.0, 99.85, 98.9, 99.5)})                 # within 0.15u but not 0.10u
        self.assertFalse(scan(f).reached[1])
        self.assertTrue(scan(f, pol=LV.LevelPolicy(tau_touch=0.2)).reached[1])
        g = scenario({5: (99.5, 100.5, 99.4, 100.3)})                 # close 0.3u beyond
        self.assertEqual(scan(g).breakout_bar[1], 5)
        self.assertEqual(scan(g, pol=LV.LevelPolicy(tau_break=0.5)).breakout_bar[1], -1)


# ---------------------------------------------------------------------- causality / discovery-only fitting


class CausalityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.f = synth_frame(420, seed=11)
        cls.cut = 250 * 75 + 30

    def test_scanner_masks_do_not_use_future_bars(self) -> None:
        g = perturb_after(self.f, self.cut)
        for ap in LV.APPROACHES:
            a = LV.get_scan(self.f, _ctx(self.f), ap, LV.LevelPolicy())
            b = LV.get_scan(g, _ctx(g), ap, LV.LevelPolicy())
            for k in a.masks:
                np.testing.assert_array_equal(a.masks[k].ravel()[:self.cut + 1], b.masks[k].ravel()[:self.cut + 1],
                                              err_msg=f"{ap} {k}")

    def test_visits_and_contexts_are_causal(self) -> None:
        g = perturb_after(self.f, self.cut)
        pol = LV.LevelPolicy()
        va, vb = M34.visits(self.f, _ctx(self.f), pol), M34.visits(g, _ctx(g), pol)
        for n in ("PDH", "PDL", "MID"):
            np.testing.assert_array_equal(va[n + "_hit"].ravel()[:self.cut + 1], vb[n + "_hit"].ravel()[:self.cut + 1])
        for sign in (1, -1):
            d = np.full((self.f.S, self.f.B), sign)
            for name, fn in M34.LEVEL_CONTEXTS.items():
                ma = np.asarray(fn(self.f, _ctx(self.f), d, pol))
                mb = np.asarray(fn(g, _ctx(g), d, pol))
                np.testing.assert_array_equal(ma.ravel()[:self.cut + 1], mb.ravel()[:self.cut + 1], err_msg=name)

    def test_placebo_baselines_are_fitted_on_discovery_only(self) -> None:
        d_end = 200
        g = perturb_after(self.f, d_end * 75 - 1)
        pol = LV.LevelPolicy()
        for q in ("REACH", "REJECT_FIRST", "ACCEPT"):
            a = LV.residual_samples(self.f, _ctx(self.f, discovery_end=d_end), "PDH_FROM_BELOW", q, pol)
            b = LV.residual_samples(g, _ctx(g, discovery_end=d_end), "PDH_FROM_BELOW", q, pol)
            da, db = a["s"] < d_end, b["s"] < d_end
            np.testing.assert_allclose(a["expected"][da], b["expected"][db], err_msg=q)

    def test_volatility_models_fit_on_discovery_and_forecast_causally(self) -> None:
        d_end = 200
        g = perturb_after(self.f, d_end * 75 - 1)
        va = V.fit_models(self.f, _ctx(self.f, discovery_end=d_end), V.WINDOWS["60m"])
        vb = V.fit_models(g, _ctx(g, discovery_end=d_end), V.WINDOWS["60m"])
        for m in va.coefs:
            np.testing.assert_allclose(va.coefs[m], vb.coefs[m], err_msg=m)
        h = perturb_after(self.f, self.cut)
        vh = V.fit_models(h, _ctx(h, discovery_end=d_end), V.WINDOWS["60m"])
        for m in ("HAR", "ATR", "EWMA", "PARKINSON", "PERSIST"):
            a, b = va.pred[m].ravel()[:self.cut + 1], vh.pred[m].ravel()[:self.cut + 1]
            np.testing.assert_allclose(a[np.isfinite(a)], b[np.isfinite(a)], err_msg=m)

    def test_volatility_target_is_strictly_forward(self) -> None:
        y = V.target(self.f, 12)
        s, b = 300, 20
        expect = np.log((self.f.h[s, b + 1:b + 13].max() - self.f.l[s, b + 1:b + 13].min()) / self.f.c[s, b])
        self.assertAlmostEqual(float(y[s, b]), float(expect), places=9)
        self.assertTrue(np.isnan(y[s, 70]))


# ---------------------------------------------------------------------- volatility forecasting


class VolatilityTests(unittest.TestCase):
    def test_forecasts_beat_seasonal_on_clustered_volatility(self) -> None:
        f = synth_frame(500, seed=21)
        periods = Periods.for_sessions(f.S, DiscoveryValidationConfig())
        ctx = _ctx(f, discovery_end=periods.discovery_end)
        res = V.evaluate_forecasts(f, ctx, periods)
        h = res["60m"]["models"]["HAR"]["periods"]["HOLDOUT"]
        self.assertGreater(h["oos_r2_vs_seasonal"], 0.05)
        rel = V.forecast_gain_relation(f, ctx, {"window": "60m", "model": "HAR", "baseline": "SEASONAL"})
        self.assertGreater(float(np.nanmean(rel.y)), 0)

    def test_condition_residual_relation_and_applications(self) -> None:
        f = synth_frame(400, seed=8)
        periods = Periods.for_sessions(f.S, DiscoveryValidationConfig())
        ctx = _ctx(f, discovery_end=periods.discovery_end)
        ap = V.intervals_and_applications(f, ctx, periods, 0.60)
        self.assertEqual(ap["cost_coverage_by_forecast_quintile"]["round_trip_cost_pct"], 0.60)
        cov = ap["interval_80pct"]["coverage"]["DISCOVERY"]
        self.assertAlmostEqual(cov, 0.8, delta=0.03)


# ---------------------------------------------------------------------- sequences


class SequenceTests(unittest.TestCase):
    def test_sequence_labels_follow_first_visit_order(self) -> None:
        dates = weekdays(2)
        o, h, lo, c = flat_frame(dates, 100.0)
        h[0], lo[0] = 110.0, 90.0
        h[1], lo[1], o[1], c[1] = 106.0, 105.0, 105.5, 105.5
        h[1, 10], lo[1, 20], lo[1, 40] = 110.05, 100.0, 89.98       # PDH at 10, MID at 20, PDL at 40
        lo[1, 21:40] = 99.0
        f = MarketFrame(tuple(dates), o, h, np.minimum(lo, o), c)
        ctx = _ctx(f)
        LV.level_set(f, ctx).units["ATR"] = np.full(2, 1.0)
        lab = M34.sequence_labels(f, ctx, LV.LevelPolicy())
        self.assertEqual(lab[1], "PDH>MID>PDL")
        self.assertEqual(lab[0], "UNAVAILABLE")


# ---------------------------------------------------------------------- forward validation


def _spec(kind: str):
    return next(s for s in prespecified_specs() if s.kind == kind)


class ForwardClassificationTests(unittest.TestCase):
    cfg = ForwardConfig()

    def test_insufficient(self) -> None:
        st, _ = classify(_spec(KIND_EVENT), {"n": 5, "effect": 1.0, "p": 1e-9}, 0.5, 17, self.cfg)
        self.assertEqual(st, FWD_INSUFFICIENT)
        st, _ = classify(_spec(KIND_RELATION), {"n": 99, "effect": 1.0, "p": 1e-9}, 0.5, 17, self.cfg)
        self.assertEqual(st, FWD_INSUFFICIENT)

    def test_confirmed_requires_adjusted_significance_and_retention(self) -> None:
        sp = _spec(KIND_RELATION)
        self.assertEqual(classify(sp, {"n": 500, "effect": 0.4, "p": 1e-6}, 0.5, 17, self.cfg)[0], FWD_CONFIRMED)
        self.assertEqual(classify(sp, {"n": 500, "effect": 0.4, "p": 0.01}, 0.5, 17, self.cfg)[0], FWD_WEAKENED)
        self.assertEqual(classify(sp, {"n": 500, "effect": 0.1, "p": 1e-6}, 0.5, 17, self.cfg)[0], FWD_WEAKENED)

    def test_reversed(self) -> None:
        st, _ = classify(_spec(KIND_RELATION), {"n": 500, "effect": -0.2, "p": 0.99, "z_opposite_p": 0.001}, 0.5, 17,
                         self.cfg)
        self.assertEqual(st, FWD_REVERSED)

    def test_status_vocabulary(self) -> None:
        self.assertIn(STATUS_FORWARD_CONFIRMED, CATALOGUE_STATUSES)
        self.assertEqual(FWD_CONFIRMED, "FORWARD_CONFIRMED")
        self.assertEqual(set(FORWARD_STATUSES), {"FORWARD_CONFIRMED", "WEAKENED", "REVERSED", "INSUFFICIENT_DATA",
                                                 "NOT_TESTED"})


class ForwardFrameworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "historical_discovery.sqlite"
        cls.f = synth_frame(400, seed=4)
        cfg = DiscoveryRunConfig(include_autonomous=False, only_ids=("C05", "B01", "B02", "I03", "C10"))
        cls.rep = DiscoveryEngine(DiscoveryStore(cls.db)).run(cls.f, dataset=SYNTH_DATASET, cost_model=_model(),
                                                              config=cfg)
        cls.status = cls.rep.results[0]["status"]

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def _family(self):
        fam = []
        for st in {r["status"] for r in self.rep.results}:
            fam += frozen_family(self.db, self.rep.run_id, status=st)
        return fam

    def test_frozen_family_is_read_only_and_fingerprint_verified(self) -> None:
        mtime = self.db.stat().st_mtime_ns
        fam = self._family()
        self.assertEqual(len(fam), 5)
        self.assertTrue(all(x["fingerprint_verified"] for x in fam))
        self.assertEqual(self.db.stat().st_mtime_ns, mtime)

    def test_frozen_definitions_reproduce_the_published_holdout(self) -> None:
        p = self.rep.periods
        b = Periods.for_sessions(self.f.S, DiscoveryValidationConfig())
        rows = frozen_reproduction(self._family(), self.f, b.bounds[2], b.bounds[3], b.discovery_end, _model())
        self.assertTrue(rows and all(r["match"] for r in rows), rows)
        self.assertEqual(p["HOLDOUT"]["sessions"], b.bounds[3] - b.bounds[2])

    def test_forward_run_on_appended_sessions(self) -> None:
        fam = self._family()
        g = synth_frame(520, seed=9)
        out = run_forward(fam, g, 400, 200, _model())
        self.assertEqual(out["m_forward"], 5)
        self.assertEqual(out["forward_sessions"], 120)
        self.assertTrue(all(r["forward_status"] in FORWARD_STATUSES for r in out["results"]))
        self.assertAlmostEqual(out["adjusted_alpha"], 0.05 / 5)

    def test_unverified_fingerprint_is_not_tested(self) -> None:
        fam = self._family()
        fam[0] = dict(fam[0], fingerprint_verified=False)
        out = run_forward(fam, self.f, 300, 200, _model())
        self.assertEqual(out["results"][0]["forward_status"], FWD_NOT_TESTED)

    def test_blocked_report_marks_everything_not_tested(self) -> None:
        rep = blocked_report(self._family(), "no forward data", {"x": 1})
        self.assertTrue(rep["blocked"])
        self.assertEqual(rep["status_counts"][FWD_NOT_TESTED], 5)
        self.assertTrue(all(r["historical_status"] for r in rep["results"]))


# ---------------------------------------------------------------------- program, store, costs, reproducibility


class ProgramTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.f = synth_frame(600, seed=13)
        cls.m33_db = cls.dir / "historical_discovery.sqlite"
        DiscoveryEngine(DiscoveryStore(cls.m33_db)).run(
            cls.f, dataset=SYNTH_DATASET, cost_model=_model(),
            config=DiscoveryRunConfig(include_autonomous=False, only_ids=("C05", "B01")))
        cls.m33_counts = DiscoveryStore(cls.m33_db).table_counts()
        cls.m33_mtime = cls.m33_db.stat().st_mtime_ns
        cls.db = cls.dir / "historical_m34_research.sqlite"
        cls.program = M34.M34Program(abnormal_dates=(), include_autonomous=False, only_ids=M34_IDS)
        cls.rep = DiscoveryEngine(DiscoveryStore(cls.db)).run(cls.f, dataset=SYNTH_DATASET, cost_model=_model(),
                                                              program=cls.program,
                                                              extra_artifacts={"forward_validation": {"blocked": True}})

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_program_run_publishes_to_its_own_store(self) -> None:
        self.assertTrue(self.rep.published)
        self.assertEqual({r["hypothesis_id"] for r in self.rep.results}, set(M34_IDS))
        self.assertEqual(self.rep.m, len([r for r in self.rep.results if r["status"] != "UNTESTABLE"]))
        self.assertAlmostEqual(self.rep.adjusted_alpha, 0.05 / self.rep.m)
        cat = load_catalogue(self.db)
        self.assertEqual(cat["run"]["run_id"], self.rep.run_id)
        arts = load_artifacts(self.db)
        self.assertEqual(arts["run_id"], self.rep.run_id)
        self.assertEqual(arts["artifacts"]["forward_validation"], {"blocked": True})
        for k in ("level_methodology", "levels", "opening_classes", "sequences", "range_classes",
                  "volatility_forecasts", "volatility_measures", "volatility_applications", "volatility_conditions"):
            self.assertIn(k, arts["artifacts"]["descriptive"])

    def test_m33_store_is_untouched(self) -> None:
        self.assertEqual(self.m33_db.stat().st_mtime_ns, self.m33_mtime)
        conn = sqlite3.connect(f"file:{self.m33_db.as_posix()}?mode=ro", uri=True)
        try:
            counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in self.m33_counts}
        finally:
            conn.close()
        self.assertEqual(counts, self.m33_counts)

    def test_reproducible_and_idempotent(self) -> None:
        again = DiscoveryEngine(None).run(self.f, dataset=SYNTH_DATASET, cost_model=_model(), publish=False,
                                          program=M34.M34Program(abnormal_dates=(), include_autonomous=False,
                                                                 only_ids=M34_IDS))
        self.assertEqual(again.results_hash, self.rep.results_hash)
        dup = DiscoveryEngine(DiscoveryStore(self.db)).run(self.f, dataset=SYNTH_DATASET, cost_model=_model(),
                                                           program=M34.M34Program(abnormal_dates=(),
                                                                                  include_autonomous=False,
                                                                                  only_ids=M34_IDS))
        self.assertFalse(dup.published)
        self.assertEqual(dup.duplicate_of, self.rep.run_id)

    def test_program_changes_the_config_fingerprint_but_not_m33(self) -> None:
        base = DiscoveryEngine(None).run(self.f, dataset=SYNTH_DATASET, cost_model=_model(), publish=False,
                                         config=DiscoveryRunConfig(include_autonomous=False, only_ids=("C05", "B01")))
        self.assertNotEqual(base.config_fingerprint, self.rep.config_fingerprint)
        self.assertFalse(any(r["domain"] in "LMV" for r in base.results))
        other = M34.M34Program(abnormal_dates=("2015-03-02",), include_autonomous=False, only_ids=M34_IDS)
        self.assertNotEqual(other.describe(), self.program.describe())

    def test_trade_like_results_carry_costs_and_non_trade_do_not(self) -> None:
        for r in self.rep.results:
            h = r["raw"]["blocks"]["HOLDOUT"]
            if r["kind"] == "EVENT":
                if h.get("n"):
                    self.assertAlmostEqual(h["gross_mean"] - h["net_mean"], 0.60, delta=0.01)
            else:
                self.assertEqual(r["economic_verdict"], "NOT_TRADE_LIKE")

    def test_domains_and_versions_recorded(self) -> None:
        self.assertTrue({r["domain"] for r in self.rep.results} <= set("LMV"))
        desc = self.program.describe()
        self.assertEqual(desc["levels"]["version"], LV.LEVELS_VERSION)
        self.assertEqual(desc["volatility"]["version"], V.VOL_VERSION)

    def test_autonomous_scan_logs_every_cell(self) -> None:
        specs, screening = M34.scan_interactions(self.f.head(300), (), M34.InteractionScanConfig())
        self.assertEqual(len(screening), len(M34.S8_BASES) * len(M34.LEVEL_CONTEXTS))
        self.assertEqual(sum(c["promoted"] for c in screening), len(specs))
        self.assertTrue(all(s.origin != "PRE_SPECIFIED" for s in specs))


class CostTests(unittest.TestCase):
    def test_round_trip_cost_is_sixty_rupees_on_ten_thousand(self) -> None:
        t = _model().trade(20000.0, 20000.0, 1)
        self.assertAlmostEqual(t.total_transaction_cost, 40.0)
        self.assertAlmostEqual(t.total_slippage, 20.0)
        self.assertAlmostEqual(t.net_pnl, -60.0)
        self.assertAlmostEqual(t.net_return_pct, -0.60)


class CatalogueTextTests(unittest.TestCase):
    def test_midpoint_is_never_called_vwap_or_poc_and_sweeps_are_proxies(self) -> None:
        for s in M34.prespecified_m34():
            text = f"{s.title} {s.statement} {s.measurement}"
            self.assertNotRegex(text, r"\b(VWAP|POC)\b", s.hypothesis_id)
        self.assertTrue(any("proxies" in x and "stop" in x for x in M34.M34_LIMITATIONS))
        self.assertEqual(set("LMV") & set(DOMAINS), set("LMV"))

    def test_hypothesis_ids_unique_and_registered_builders(self) -> None:
        from src.historical_intelligence.discovery.library import BUILDERS

        specs = M34.prespecified_m34()
        ids = [s.hypothesis_id for s in specs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(s.builder in BUILDERS for s in specs))
        self.assertTrue(all(s.domain in "LMV" for s in specs))


# ---------------------------------------------------------------------- UI (read-only)


class M34UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "historical_m34_research.sqlite"
        f = synth_frame(400, seed=6)
        fw = blocked_report([], "no forward data", {})
        DiscoveryEngine(DiscoveryStore(cls.db)).run(
            f, dataset=SYNTH_DATASET, cost_model=_model(),
            program=M34.M34Program(abnormal_dates=(), include_autonomous=False, only_ids=("LP01", "MO01", "VF01")),
            extra_artifacts={"forward_validation": fw, "frozen_reproduction": []})

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_widget_loads_read_only(self) -> None:
        from src.historical_intelligence.lab_screen import M34ResearchWidget

        mtime = self.db.stat().st_mtime_ns
        w = M34ResearchWidget(self.db)
        w.refresh()
        w.levels_catalogue.refresh()
        w.vol_catalogue.refresh()
        w.wait_idle()
        self.assertIn("RESEARCH ONLY", w.banner.text())
        self.assertIn("not VWAP", w.banner.text())
        self.assertIn("PDH_FROM_BELOW", w.levels_text.toPlainText())
        self.assertIn("VOLATILITY FORECASTING", w.vol_text.toPlainText())
        self.assertIn("BLOCKED", w.forward_text.toPlainText())
        self.assertEqual(w.levels_catalogue.table.rowCount(), 2)
        self.assertEqual(w.vol_catalogue.table.rowCount(), 1)
        self.assertEqual(self.db.stat().st_mtime_ns, mtime)
        w.deleteLater()

    def test_widget_without_store(self) -> None:
        from src.historical_intelligence.lab_screen import M34ResearchWidget

        missing = Path(self.tmp.name) / "none" / "historical_m34_research.sqlite"
        w = M34ResearchWidget(missing)
        w.refresh()
        w.wait_idle()
        self.assertIn("No forward-validation record", w.forward_text.toPlainText())
        self.assertFalse(missing.exists())
        w.deleteLater()

    def test_lab_screen_has_m34_section(self) -> None:
        from src.historical_intelligence.lab_screen import HistoricalIntelligenceLabScreen

        lab = HistoricalIntelligenceLabScreen(Path(self.tmp.name) / "lab.sqlite")
        names = [lab.tabs.tabText(i) for i in range(lab.tabs.count())]
        self.assertTrue(any("M3.4" in n for n in names))
        self.assertEqual(lab.m34_tab.db_path, self.db)
        self.assertEqual(lab.discovery_tab.domains, "ABCDEFGHIJ")
        lab.deleteLater()


class SeparationTests(unittest.TestCase):
    def test_new_modules_import_no_live_trading_or_ui_code(self) -> None:
        banned = ("src.engine", "src.execution", "src.integrations", "src.desk_ops", "src.strategy", "kiteconnect",
                  "PySide6", "psycopg")
        for name in ("levels.py", "volatility.py", "m34.py", "forward.py"):
            path = REPO / "src" / "historical_intelligence" / "discovery" / name
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                for n in names:
                    self.assertFalse(n.startswith(banned), f"{name} imports {n}")

    def test_forward_reader_opens_the_store_read_only(self) -> None:
        src = (REPO / "src" / "historical_intelligence" / "discovery" / "forward.py").read_text(encoding="utf-8")
        self.assertIn("mode=ro", src)
        self.assertNotRegex(src, r"\b(INSERT|UPDATE|DELETE)\b")


if __name__ == "__main__":
    unittest.main()
