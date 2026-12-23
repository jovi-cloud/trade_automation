"""M3.3 tests: causal features and builders, discovery/holdout isolation, autonomous hypothesis
generation, statistics and multiple testing, splits / purging / walk-forward, measurement and costs,
ranking, append-only publication, lineage, STALE handling and synthetic/genuine separation.

Synthetic, deterministic data only (a seeded random walk with intraday volatility seasonality and one
planted time-slot drift). Every write goes to a temporary directory.
"""

from __future__ import annotations

import ast
import os
import sqlite3
import tempfile
import unittest
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np

from src.historical_intelligence import analytics as an
from src.historical_intelligence.cost_model import ApprovedCostModel
from src.historical_intelligence.discovery.engine import DiscoveryEngine, DiscoveryRunConfig
from src.historical_intelligence.discovery.evaluation import (
    DiscoveryValidationConfig,
    Periods,
    _folds,
    _purge,
    discovery_direction,
)
from src.historical_intelligence.discovery.frame import MarketFrame, bar_of_time
from src.historical_intelligence.discovery.generator import generate
from src.historical_intelligence.discovery.hypotheses import (
    KIND_EVENT,
    KIND_UNTESTABLE,
    STATUS_INSUFFICIENT,
    STATUS_STALE,
    STATUS_TIER,
    registry_fingerprint,
)
from src.historical_intelligence.discovery.library import (
    Context,
    _pdh,
    _pdl,
    build,
    candle_code,
    kmeans_regimes,
    prespecified_specs,
)
from src.historical_intelligence.discovery.measures import EventDef, ExitSpec, measure_events
from src.historical_intelligence.discovery.stats import bh_qvalues, bonferroni, mean_test, slope_test
from src.historical_intelligence.discovery.store import DiscoveryStore, load_catalogue
from src.historical_intelligence.models import IST, Candle, LabStorageError
from src.historical_intelligence.outcomes import OutcomeConfig, measure_all
from src.historical_intelligence.patterns import SetupEvent
from tests import isolation

REPO = Path(__file__).resolve().parents[1]
DRIFT_BAR = 31
SYNTH_DATASET = {"dataset_id": "SYNTHETIC_M33_TEST:v0001", "partition": "SYNTHETIC", "file_sha256": "0" * 64,
                 "content_hash": "1" * 64}


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def _model() -> ApprovedCostModel:
    return ApprovedCostModel(order_value_inr=10_000.0, order_value_basis="unit test")


def synth_frame(sessions: int = 500, seed: int = 7, drift: float = 0.0) -> MarketFrame:
    rng = np.random.default_rng(seed)
    dates, d = [], date(2015, 1, 5)
    while len(dates) < sessions:
        if d.weekday() < 5:
            dates.append(d)
        d += timedelta(days=1)
    b = np.arange(75)
    profile = 1 + 1.5 * np.exp(-b / 6) + 0.8 * np.exp(-(74 - b) / 5)
    lv = np.zeros(sessions)
    for s in range(1, sessions):
        lv[s] = 0.95 * lv[s - 1] + 0.2 * rng.standard_normal()
    sd = 0.0006 * profile[None, :] * np.exp(lv)[:, None]
    r = rng.standard_normal((sessions, 75)) * sd
    r[:, DRIFT_BAR] += drift
    gaps = rng.normal(0.0005, 0.004, sessions)
    o, c = np.zeros((sessions, 75)), np.zeros((sessions, 75))
    prev = 8000.0
    for s in range(sessions):
        lp = np.log(prev * (1 + gaps[s])) + np.cumsum(r[s])
        c[s] = np.exp(lp)
        o[s, 0] = prev * (1 + gaps[s])
        o[s, 1:] = c[s, :-1]
        prev = c[s, -1]
    h = np.maximum(o, c) * (1 + np.abs(rng.standard_normal(o.shape)) * sd * 0.5)
    lo = np.minimum(o, c) * (1 - np.abs(rng.standard_normal(o.shape)) * sd * 0.5)
    return MarketFrame(tuple(dates), o, h, lo, c)


def perturb_after(f: MarketFrame, flat_index: int, seed: int = 99) -> MarketFrame:
    """Same data up to and including flat_index; every later bar rescaled by a random factor."""
    rng = np.random.default_rng(seed)
    k = np.exp(rng.normal(0, 0.01, f.c.size)).reshape(f.c.shape)
    k.flat[:flat_index + 1] = 1.0
    return MarketFrame(f.dates, f.o * k, f.h * k, f.l * k, f.c * k)


def to_candles(f: MarketFrame) -> list[Candle]:
    out = []
    for s, d in enumerate(f.dates):
        t0 = datetime.combine(d, time(9, 15), tzinfo=IST)
        for b in range(f.B):
            out.append(Candle(t0 + timedelta(minutes=5 * b), float(f.o[s, b]), float(f.h[s, b]), float(f.l[s, b]),
                              float(f.c[s, b]), None))
    return out


def flat_frame(sessions: int = 2) -> MarketFrame:
    dates = tuple(date(2024, 1, 1) + timedelta(days=i) for i in range(sessions))
    o = np.full((sessions, 75), 100.0)
    return MarketFrame(dates, o.copy(), o + 0.5, o - 0.5, o.copy())


# ---------------------------------------------------------------------- features


class FeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.f = synth_frame(300)

    def test_atr_matches_lab_analytics(self) -> None:
        ref = an.atr(to_candles(self.f), 14)
        mine = self.f.atr.ravel()
        for i, v in enumerate(ref):
            if v is None:
                self.assertTrue(np.isnan(mine[i]))
            else:
                self.assertAlmostEqual(mine[i], v, places=9)

    def test_bar_features_are_causal(self) -> None:
        f = self.f
        i_star = 200 * f.B + 37
        g = perturb_after(f, i_star)
        feats = {
            "ret": lambda x: x.ret, "atr": lambda x: x.atr, "move_atr_6": lambda x: x.move_atr(6),
            "window_high_12": lambda x: x.window_high(12), "window_low_12": lambda x: x.window_low(12),
            "streak": lambda x: x.streak()[0], "session_high_prior": lambda x: x.session_high_prior,
            "session_low_prior": lambda x: x.session_low_prior,
            "swing_high": lambda x: x.swing_levels()[0], "swing_low": lambda x: x.swing_levels()[1],
            "mean_abs_ret_12": lambda x: x.mean_abs_ret(12), "pdh": _pdh, "pdl": _pdl,
        }
        for name, fn in feats.items():
            a, b = np.asarray(fn(f), dtype=float).ravel(), np.asarray(fn(g), dtype=float).ravel()
            np.testing.assert_allclose(a[:i_star + 1], b[:i_star + 1], rtol=1e-12, equal_nan=True, err_msg=name)

    def test_session_features_use_prior_sessions_only(self) -> None:
        f = self.f
        s_star = 220
        g = perturb_after(f, s_star * f.B)  # bar 0 of s_star unchanged, everything after changes
        for name in ("vol_rank", "trend_er", "memory_prior", "gap_pct"):
            a, b = getattr(f, name), getattr(g, name)
            np.testing.assert_allclose(a[:s_star + 1], b[:s_star + 1], rtol=1e-12, equal_nan=True, err_msg=name)
        for name in ("vol_regime", "trend_regime"):
            self.assertEqual(list(getattr(f, name)[:s_star + 1]), list(getattr(g, name)[:s_star + 1]), name)

    def test_opening_range_conditions_wait_for_completion(self) -> None:
        hi, lo = self.f.opening_range(6)
        np.testing.assert_allclose(hi, self.f.h[:, :6].max(axis=1))
        np.testing.assert_allclose(lo, self.f.l[:, :6].min(axis=1))
        ev = build("or_breakout", self.f, Context(150), {"k": 6, "horizon": 6})
        self.assertFalse(ev.mask[:, :6].any())  # no opening-range condition before the range is complete

    def test_reference_levels_previous_session(self) -> None:
        pdh, pdl = _pdh(self.f), _pdl(self.f)
        self.assertTrue(np.isnan(pdh[0]).all())
        np.testing.assert_allclose(pdh[10], np.full(75, self.f.h[9].max()))
        np.testing.assert_allclose(pdl[10], np.full(75, self.f.l[9].min()))

    def test_segments_and_bar_times(self) -> None:
        self.assertEqual(bar_of_time("09:15"), 0)
        self.assertEqual(bar_of_time("09:45"), 6)
        self.assertEqual(bar_of_time("15:25"), 74)
        seg = self.f.segments()
        self.assertEqual((seg[0], seg[5], seg[6], seg[bar_of_time("11:30")], seg[bar_of_time("14:30")]),
                         ("OPENING", "OPENING", "MORNING", "MIDDAY", "CLOSING"))

    def test_candle_code_and_streak(self) -> None:
        f = flat_frame(1 + 1)
        c = f.c.copy()
        c[1, 10:13] = [100.2, 100.4, 100.6]   # three up bars (vs open 100)
        o = f.o.copy()
        o[1, 11:13] = c[1, 10:12]
        g = MarketFrame(f.dates, o, np.maximum(f.h, c), np.minimum(f.l, c), c)
        up, _ = g.streak()
        self.assertEqual(int(up[1, 12]), 3)
        code = candle_code(g, 3)
        self.assertNotEqual(code[1, 12], code[1, 30])  # up-up-up differs from flat-flat-flat
        self.assertEqual(code[1, 30], code[1, 40])


# ---------------------------------------------------------------------- builders and isolation


class CausalityAndIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.f = synth_frame(500, drift=0.001)
        cls.cfg = DiscoveryValidationConfig()
        cls.periods = Periods.for_sessions(cls.f.S, cls.cfg)
        cls.d_end = cls.periods.discovery_end
        cls.g = perturb_after(cls.f, cls.d_end * cls.f.B - 1)  # all post-discovery data differs

    def test_event_builders_do_not_look_ahead(self) -> None:
        """Every event condition at (s, b) is unchanged when every later bar is altered."""
        f = self.f
        specs = [s for s in prespecified_specs() if s.kind == KIND_EVENT and s.builder != "m32_pattern"]
        auto, _ = generate(f.head(self.d_end))
        specs += [s for s in auto if s.kind == KIND_EVENT]
        self.assertGreater(len(specs), 50)
        for i_star in ((self.d_end + 40) * f.B + 23, (self.d_end + 41) * f.B + 3, (self.d_end + 42) * f.B + 73):
            g = perturb_after(f, i_star)
            self._check_prefix(specs, f, g, i_star)

    def _check_prefix(self, specs, f, g, i_star) -> None:
        for s in specs:
            a = build(s.builder, f, Context(self.d_end), s.params)
            b = build(s.builder, g, Context(self.d_end), s.params)
            ma, mb = a.mask.ravel()[:i_star + 1], b.mask.ravel()[:i_star + 1]
            self.assertTrue(np.array_equal(ma, mb), f"{s.hypothesis_id} mask changed with future data")
            da = np.broadcast_to(a.direction, a.mask.shape).ravel()[:i_star + 1]
            db = np.broadcast_to(b.direction, b.mask.shape).ravel()[:i_star + 1]
            self.assertTrue(np.array_equal(da[ma], db[mb]), f"{s.hypothesis_id} direction changed with future data")

    def test_generator_sees_discovery_only(self) -> None:
        a, log_a = generate(self.f.head(self.d_end))
        b, log_b = generate(self.g.head(self.d_end))
        self.assertEqual([s.fingerprint() for s in a], [s.fingerprint() for s in b])
        self.assertEqual(len(log_a), len(log_b))

    def test_direction_fixing_ignores_post_discovery_data(self) -> None:
        engine = DiscoveryEngine(None)
        run_cfg = DiscoveryRunConfig()
        sa, _ = engine.build_specs(self.f, self.periods, run_cfg)
        sb, _ = engine.build_specs(self.g, self.periods, run_cfg)
        self.assertEqual(registry_fingerprint(sa), registry_fingerprint(sb))
        for s in sa:
            if s.kind == KIND_UNTESTABLE or s.builder == "m32_pattern":
                continue
            ra = discovery_direction(s, self.f, Context(self.d_end), _model(), self.periods)
            rb = discovery_direction(s, self.g, Context(self.d_end), _model(), self.periods)
            self.assertEqual(ra[0], rb[0], s.hypothesis_id)
            self.assertEqual(ra[1].get("n"), rb[1].get("n"), s.hypothesis_id)

    def test_kmeans_regimes_fitted_on_discovery_only(self) -> None:
        ka = kmeans_regimes(self.f, Context(self.d_end))
        kb = kmeans_regimes(self.g, Context(self.d_end))
        np.testing.assert_allclose(np.asarray(ka["centroids_z"]), np.asarray(kb["centroids_z"]))

    def test_multi_condition_is_intersection(self) -> None:
        ctx = Context(self.d_end)
        base = build("condition_in_context", self.f, ctx, {"base": "or_breakout", "context": "segment_MIDDAY",
                                                           "horizon": 6})
        seg = self.f.segments() == "MIDDAY"
        self.assertTrue(base.mask.any())
        self.assertFalse(base.mask[:, ~seg].any())

    def test_untestable_hypotheses_declared(self) -> None:
        un = {s.hypothesis_id: s for s in prespecified_specs() if s.kind == KIND_UNTESTABLE}
        self.assertTrue({"G09", "G10", "G11"} <= set(un))
        for s in un.values():
            self.assertTrue(s.untestable_reason)


# ---------------------------------------------------------------------- statistics


class StatisticsTests(unittest.TestCase):
    def test_bonferroni_and_bh(self) -> None:
        self.assertAlmostEqual(bonferroni(0.05, 125), 0.0004)
        q = bh_qvalues([0.01, 0.04, None, 0.03, 0.5])
        self.assertIsNone(q[2])
        self.assertAlmostEqual(q[0], 0.04)        # 0.01 * 4 / 1
        self.assertAlmostEqual(q[3], 0.04 * 4 / 3 if 0.04 * 4 / 3 < 0.06 else 0.06, places=9)
        self.assertAlmostEqual(q[1], 0.04 * 4 / 3, places=9)
        self.assertAlmostEqual(q[4], 0.5)

    def test_mean_and_slope_tests(self) -> None:
        rng = np.random.default_rng(1)
        y = rng.normal(0.5, 1, 4000)
        r = mean_test(y)
        self.assertGreater(r["z"], 10)
        x = rng.normal(size=4000)
        s = slope_test(x, 2 * x + rng.normal(size=4000))
        self.assertAlmostEqual(s["slope"], 2.0, delta=0.1)
        n = mean_test(rng.normal(0, 1, 4000))
        self.assertLess(abs(n["z"]), 4)


# ---------------------------------------------------------------------- splits, measurement, costs


class SplitMeasureCostTests(unittest.TestCase):
    def test_split_and_walk_forward_folds(self) -> None:
        p = Periods.for_sessions(1000, DiscoveryValidationConfig())
        self.assertEqual(p.bounds, (0, 500, 700, 1000))
        self.assertEqual(list(p.code(np.array([0, 499, 500, 699, 700, 999]))), [0, 0, 1, 1, 2, 2])
        folds = _folds(p, 4)
        self.assertEqual(folds[0][0], 500)
        self.assertEqual(folds[-1][1], 1000)
        for (a0, a1), (b0, _b1) in zip(folds, folds[1:]):
            self.assertEqual(a1, b0)

    def test_purge_drops_trades_crossing_a_boundary(self) -> None:
        f = synth_frame(10)
        p = Periods.for_sessions(10, DiscoveryValidationConfig())
        mask = np.zeros(f.c.shape, dtype=bool)
        mask[4, 70] = True   # NEXT_CLOSE from discovery session 4 exits in confirmation session 5
        mask[2, 70] = True
        t = measure_events(f, EventDef(mask, np.ones(f.c.shape, dtype=int), ExitSpec("NEXT_CLOSE", 0)), 1, _model())
        kept, purged = _purge(t, f, p)
        self.assertEqual(purged, 1)
        self.assertEqual(list(kept.session), [2])

    def test_round_trip_cost_is_sixty_rupees(self) -> None:
        m = _model()
        self.assertAlmostEqual(m.net_return_pct(100.0, 100.0, 1), -0.6, places=6)
        self.assertAlmostEqual(m.net_return_pct(100.0, 101.0, 1), 1.0 - 0.6 - 0.001, delta=0.002)

    def test_time_exits_match_m32_outcomes(self) -> None:
        f = synth_frame(40, seed=3)
        candles = to_candles(f)
        rng = np.random.default_rng(5)
        flat = sorted(set(rng.integers(0, f.c.size, 600).tolist()))
        mask = np.zeros(f.c.size, dtype=bool)
        mask[flat] = True
        mask = mask.reshape(f.c.shape)
        model = _model()
        t = measure_events(f, EventDef(mask, np.ones(f.c.shape, dtype=int), ExitSpec("TIME", 6)), 1, model)
        events = [SetupEvent("t", "v", i, candles[i].timestamp, 1) for i in flat]
        outs, _ = measure_all(candles, events, OutcomeConfig(cost_model=model, horizons=(6,)))
        ref = outs[6]
        self.assertEqual(len(t), len(ref))
        np.testing.assert_allclose(t.gross, [o.forward_return_pct for o in ref], atol=1e-5)
        np.testing.assert_allclose(t.net, [o.net_forward_return_pct for o in ref], atol=1e-5)

    def test_bracket_stop_first_and_gap_through(self) -> None:
        f = flat_frame(2)
        mask = np.zeros(f.c.shape, dtype=bool)
        mask[1, 10] = True
        ex = ExitSpec("BRACKET", 20, 1.0, 1.0)
        for (o, h, lo), (reason, px) in (((100.0, 101.5, 98.9), ("STOP", 99.0)),     # both touched: stop first
                                          ((98.5, 100.2, 98.0), ("STOP", 98.5)),     # gap through: fill at open
                                          ((100.0, 101.2, 99.6), ("TARGET", 101.0))):
            g = MarketFrame(f.dates, f.o.copy(), f.h.copy(), f.l.copy(), f.c.copy())
            g.o[1, 12], g.h[1, 12], g.l[1, 12] = o, h, lo
            t = measure_events(g, EventDef(mask, np.ones(g.c.shape, dtype=int), ex), 1, _model())
            self.assertEqual(len(t), 1)
            self.assertEqual(t.reason[0], reason)
            self.assertAlmostEqual(float(t.exit[0]), px, places=6)

    def test_non_overlapping_single_position(self) -> None:
        f = synth_frame(5)
        mask = np.zeros(f.c.shape, dtype=bool)
        mask[2, 20:26] = True
        t = measure_events(f, EventDef(mask, np.ones(f.c.shape, dtype=int), ExitSpec("TIME", 6)), 1, _model())
        self.assertEqual(len(t), 1)
        self.assertEqual(t.excluded["OVERLAPPING_WINDOW"], 5)


# ---------------------------------------------------------------------- engine, store, lineage


class EngineAndStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "historical_discovery.sqlite"
        cls.f = synth_frame(500, drift=0.001)
        cls.store = DiscoveryStore(cls.db)
        cls.rep = DiscoveryEngine(cls.store).run(cls.f, dataset=SYNTH_DATASET, cost_model=_model())

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_autonomous_generator_finds_planted_effect(self) -> None:
        auto = [r for r in self.rep.results if r["origin"] != "PRE_SPECIFIED"]
        self.assertTrue(auto)
        s1 = [r for r in auto if r["hypothesis_id"].startswith("AUTO-S1-")]
        self.assertTrue(s1, "the planted slot drift was not promoted")
        self.assertTrue(any(r["status"] in ("VALIDATED", "PROMISING") for r in s1))
        promoted = [c for c in self.rep.screening if c["promoted"]]
        self.assertEqual(len(promoted), len(auto))

    def test_every_hypothesis_has_a_status_and_reasons(self) -> None:
        for r in self.rep.results:
            self.assertIn(r["status"], STATUS_TIER)
            self.assertTrue(r["reasons"] or r["status"] == "VALIDATED", r["hypothesis_id"])
            self.assertTrue(r["explanation"])
            self.assertEqual(r["result_basis"], "UNDERLYING_INDEX_RESEARCH")
        un = [r for r in self.rep.results if r["kind"] == KIND_UNTESTABLE]
        self.assertTrue(un and all(r["status"] == STATUS_INSUFFICIENT for r in un))

    def test_ranking_is_tier_then_holdout_p(self) -> None:
        R = self.rep.results
        self.assertEqual([r["rank"] for r in R], list(range(1, len(R) + 1)))
        tiers = [STATUS_TIER[r["status"]] for r in R]
        self.assertEqual(tiers, sorted(tiers))
        for r in R:
            self.assertNotIn("score", r["ranking"])

    def test_multiple_testing_counts_all_testable(self) -> None:
        testable = [r for r in self.rep.results if r["kind"] != KIND_UNTESTABLE]
        self.assertEqual(self.rep.m, len(testable))
        self.assertAlmostEqual(self.rep.adjusted_alpha, 0.05 / len(testable))

    def test_lineage_and_registration_before_results(self) -> None:
        regs = {r["hypothesis_id"]: r for r in self.store.registrations(self.rep.run_id)}
        res = self.store.results(self.rep.run_id)
        self.assertEqual(set(regs), {r["hypothesis_id"] for r in res})
        for r in res:
            self.assertEqual(r["fingerprint"], regs[r["hypothesis_id"]]["fingerprint"])
            hist = self.store.status_history(self.rep.run_id, r["hypothesis_id"])
            self.assertEqual(hist[0][1], "DISCOVERED")
            self.assertLessEqual(regs[r["hypothesis_id"]]["registered_at"], hist[-1][3])
        run = next(x for x in self.store.runs() if x["run_id"] == self.rep.run_id)
        self.assertEqual(run["dataset_partition"], "SYNTHETIC")
        self.assertEqual(run["summary"]["frame"]["content_hash"], self.f.content_hash())
        self.assertEqual(run["summary"]["results_hash"], self.rep.results_hash)

    def test_reproducible_and_duplicate_detected(self) -> None:
        before = self.store.table_counts()
        again = DiscoveryEngine(self.store).run(self.f, dataset=SYNTH_DATASET, cost_model=_model())
        self.assertEqual(again.duplicate_of, self.rep.run_id)
        self.assertFalse(again.published)
        self.assertEqual(again.results_hash, self.rep.results_hash)
        self.assertEqual(self.store.table_counts(), before)

    def test_append_only_and_atomic_publication(self) -> None:
        conn = sqlite3.connect(self.db)
        try:
            for sql in ("UPDATE hypothesis_results SET status='VALIDATED'", "DELETE FROM status_events",
                        "UPDATE discovery_runs SET dataset_id='x'", "DELETE FROM hypothesis_registrations"):
                with self.assertRaises(sqlite3.DatabaseError):
                    conn.execute(sql)
        finally:
            conn.close()
        st = DiscoveryStore(Path(self.tmp.name) / "atomic.sqlite")
        st.register("D-atomic", dataset_id="X", dataset_partition="SYNTHETIC", config_fingerprint="c",
                    registry_fingerprint="r", config={}, specs=[{"hypothesis_id": "A", "fingerprint": "f",
                                                                 "origin": "PRE_SPECIFIED", "domain": "A"}],
                    screening=[])
        good = {"hypothesis_id": "A", "fingerprint": "f", "status": "REJECTED", "economic_verdict": "NOT_TESTED",
                "reasons": ["x"]}
        bad = {**good, "hypothesis_id": "UNREGISTERED"}
        with self.assertRaises(LabStorageError):
            st.publish_results("D-atomic", results=[good, bad], results_hash="h", summary={}, artifacts={})
        counts = st.table_counts()
        self.assertEqual((counts["hypothesis_results"], counts["run_completions"]), (0, 0))

    def test_stale_marking_and_read_only_catalogue(self) -> None:
        tmp = Path(self.tmp.name) / "stale.sqlite"
        st = DiscoveryStore(tmp)
        f = synth_frame(300, seed=11)
        cfg1 = DiscoveryRunConfig(include_autonomous=False, only_ids=("C05", "B01", "J12", "G09"))
        cfg2 = DiscoveryRunConfig(include_autonomous=False, only_ids=("C05", "I03"))
        r1 = DiscoveryEngine(st).run(f, dataset=SYNTH_DATASET, cost_model=_model(), config=cfg1)
        r2 = DiscoveryEngine(st).run(f, dataset=SYNTH_DATASET, cost_model=_model(), config=cfg2)
        self.assertEqual(r2.stale_marked, 4)
        for hid in ("C05", "B01", "J12", "G09"):
            self.assertEqual(st.current_status(r1.run_id, hid), STATUS_STALE)
        mtime = tmp.stat().st_mtime_ns
        cat = load_catalogue(tmp)
        self.assertEqual(cat["run"]["run_id"], r2.run_id)
        self.assertEqual(cat["run"]["partition"], "SYNTHETIC")
        self.assertEqual({r["hypothesis_id"] for r in cat["results"]}, {"C05", "I03"})
        self.assertTrue(all(r["current_status"] != STATUS_STALE for r in cat["results"]))
        self.assertEqual(tmp.stat().st_mtime_ns, mtime)
        missing = Path(self.tmp.name) / "absent.sqlite"
        self.assertIsNone(load_catalogue(missing))
        self.assertFalse(missing.exists())


# ---------------------------------------------------------------------- UI catalogue (read-only)


class DiscoveryUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.tmp.name) / "historical_discovery.sqlite"
        cfg = DiscoveryRunConfig(include_autonomous=False, only_ids=("C05", "B01", "J12", "G09", "I03"))
        cls.rep = DiscoveryEngine(DiscoveryStore(cls.db)).run(synth_frame(300, seed=4), dataset=SYNTH_DATASET,
                                                               cost_model=_model(), config=cfg)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_catalogue_widget_loads_filters_and_explains(self) -> None:
        from src.historical_intelligence.lab_screen import DiscoveryCatalogueWidget

        mtime = self.db.stat().st_mtime_ns
        w = DiscoveryCatalogueWidget(self.db)
        w.refresh()
        w.wait_idle()
        self.assertIn("Not a trading signal", w.banner.text())
        self.assertEqual(w.table.rowCount(), 5)
        self.assertIn("SYNTHETIC", w.run_lbl.text())
        w.domain_combo.setCurrentIndex(w.domain_combo.findData("G"))
        self.assertEqual(w.table.rowCount(), 1)
        w.domain_combo.setCurrentIndex(0)
        w.search.setText("J12")
        self.assertEqual(w.table.rowCount(), 1)
        w.table.selectRow(0)
        text = w.detail.toPlainText()
        self.assertIn("What it means:", text)
        self.assertIn("Null hypothesis:", text)
        self.assertIn(self.rep.run_id, text)
        self.assertEqual(self.db.stat().st_mtime_ns, mtime)
        w.deleteLater()

    def test_catalogue_widget_without_store(self) -> None:
        from src.historical_intelligence.lab_screen import DiscoveryCatalogueWidget

        missing = Path(self.tmp.name) / "none" / "historical_discovery.sqlite"
        w = DiscoveryCatalogueWidget(missing)
        w.refresh()
        w.wait_idle()
        self.assertIn("No discovery run", w.run_lbl.text())
        self.assertFalse(missing.exists())
        w.deleteLater()

    def test_lab_screen_has_discovery_tab(self) -> None:
        from src.historical_intelligence.lab_screen import HistoricalIntelligenceLabScreen

        lab = HistoricalIntelligenceLabScreen(Path(self.tmp.name) / "lab.sqlite")
        names = [lab.tabs.tabText(i) for i in range(lab.tabs.count())]
        self.assertIn("Discovery", names)
        self.assertEqual(lab.discovery_tab.db_path, self.db)
        lab.deleteLater()


# ---------------------------------------------------------------------- separation from live code


class SeparationTests(unittest.TestCase):
    PKG = REPO / "src" / "historical_intelligence" / "discovery"

    def test_discovery_imports_no_live_trading_code(self) -> None:
        banned = ("src.engine", "src.execution", "src.integrations", "src.desk_ops", "src.strategy", "kiteconnect")
        for path in self.PKG.glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    [node.module or ""] if isinstance(node, ast.ImportFrom) else []
                for n in names:
                    self.assertFalse(n.startswith(banned), f"{path.name} imports {n}")

    def test_live_code_never_reads_discovery_results(self) -> None:
        allowed = {"lab_screen.py"}
        for path in (REPO / "src").rglob("*.py"):
            if self.PKG in path.parents or path.name in allowed:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            self.assertNotIn("historical_intelligence.discovery", text, str(path))
            self.assertNotIn("historical_discovery.sqlite", text, str(path))


if __name__ == "__main__":
    unittest.main()
