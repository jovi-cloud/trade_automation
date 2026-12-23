"""M3.7 continuous price-action intelligence: live core, narrative state machine and research program integrity.

Synthetic data only; any engine run writes to a temporary directory. Nothing under data/, logs/, research/,
config/ or .kite/ is read or written.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import numpy as np

from src.historical_intelligence.cost_model import ApprovedCostModel
from src.historical_intelligence.discovery import pressure as P
from src.historical_intelligence.discovery.engine import DiscoveryEngine
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods
from src.historical_intelligence.discovery.hypotheses import DOMAINS
from src.historical_intelligence.discovery.library import Context, build
from src.historical_intelligence.discovery.store import DiscoveryStore
from src.live_intelligence import price_action as PA
from tests import isolation
from tests.test_m3_3_discovery import perturb_after, synth_frame

SYNTH_DATASET = {"dataset_id": "SYNTHETIC_M37_TEST:v0001", "partition": "SYNTHETIC", "file_sha256": "0" * 64,
                 "content_hash": "1" * 64}
_FIX: dict = {}


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def tearDownModule() -> None:
    tmp = _FIX.pop("tmp", None)
    if tmp is not None:
        tmp.cleanup()


def cal(entry: float = 0.6, exit_: float = 0.3, cuts=(0.7, 1.2), half_life: float = PA.HALF_LIFE_BARS):
    """Hand-made calibration: amplitude percentiles are linear over 0..2u."""
    grid = tuple(float(x) for x in np.linspace(0, 2, 101))
    return PA.PressureCalibration(buy_grid=grid, sell_grid=grid, net_entry=entry, net_exit=exit_,
                                  conviction_cuts=cuts, half_life_bars=half_life)


def up_bar(last: float, step: float = 1.0):
    """Strong bullish candle: opens at the previous close, closes at its high."""
    return last, last + step, last - 0.1, last + step


def down_bar(last: float, step: float = 1.0):
    return last, last + 0.1, last - step, last - step


def feed(nar: PA.PressureNarrator, bars, start: int = 0):
    out = []
    for i, (o, h, l, c) in enumerate(bars, start=start):  # noqa: E741
        out.append(nar.update(i, o, h, l, c))
    return out


def trend(n: int, direction: int = 1, start: float = 100.0, step: float = 1.0):
    bars, last = [], start
    for _ in range(n):
        b = up_bar(last, step) if direction > 0 else down_bar(last, step)
        bars.append(b)
        last = b[3]
    return bars


def research_fixture() -> dict:
    if "f" in _FIX:
        return _FIX
    f = synth_frame(300, seed=37)
    periods = Periods.for_sessions(f.S, DiscoveryValidationConfig())
    ctx = Context(discovery_end=periods.discovery_end)
    ctx.cache["abnormal_dates"] = ()
    _FIX.update(f=f, periods=periods, ctx=ctx, ep=P.engine_pass(f, ctx))
    return _FIX


class FeatureTests(unittest.TestCase):
    def test_components_of_a_known_candle(self) -> None:
        # o=100 h=104 l=98 c=103, previous close 101, previous bar h=102 l=99.5, session so far 99..102.5
        b, s = PA.bar_components(100, 104, 98, 103, 101, 102, 99.5, 102.5, 99.0, 2.0)
        self.assertEqual(len(b), len(PA.COMPONENTS))
        self.assertAlmostEqual(b[0], 1.0)                 # progress (103-101)/2
        self.assertAlmostEqual(b[1], 2 * (103 - 101) / 2)  # close location above mid 101
        self.assertAlmostEqual(b[2], (100 - 98) / 2)      # lower wick
        self.assertAlmostEqual(b[3], (103 - 99.5) / 2)    # recovered the break of the previous low
        self.assertAlmostEqual(b[4], (103 - 102.5) / 2)   # extension beyond the session high so far
        self.assertAlmostEqual(b[5], 0.0)                 # low broke the previous low: no defence
        self.assertAlmostEqual(s[0], 0.0)
        self.assertAlmostEqual(s[1], 0.0)
        self.assertAlmostEqual(s[2], (104 - 103) / 2)     # upper wick
        self.assertAlmostEqual(s[3], 0.0)                 # closed above the previous high: no failed buying
        self.assertTrue(all(x >= 0 for x in b + s))

    def test_buy_and_sell_components_are_mirror_images(self) -> None:
        rng = np.random.default_rng(1)
        for _ in range(200):
            o, c = rng.normal(100, 2, 2)
            h, l = max(o, c) + abs(rng.normal(0, 1)), min(o, c) - abs(rng.normal(0, 1))  # noqa: E741
            pc, ph, pl = rng.normal(100, 2), None, None
            ph = pc + abs(rng.normal(0, 1))
            pl = pc - abs(rng.normal(0, 1))
            shi, slo = max(ph, 101.0), min(pl, 99.0)
            b, s = PA.bar_components(o, h, l, c, pc, ph, pl, shi, slo, 1.5)
            mb, ms = PA.bar_components(-o, -l, -h, -c, -pc, -pl, -ph, -slo, -shi, 1.5)
            np.testing.assert_allclose(b, ms, atol=1e-12)
            np.testing.assert_allclose(s, mb, atol=1e-12)

    def test_first_bar_has_no_previous_bar_or_extension_terms(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        st = nar.update(0, 100, 101, 99.5, 100.8)
        self.assertEqual(st.buy_parts[3:], (0.0, 0.0, 0.0))
        self.assertEqual(st.sell_parts[3:], (0.0, 0.0, 0.0))
        self.assertAlmostEqual(st.buy_parts[0], 0.8)  # progress from the session open


class AmplitudeTests(unittest.TestCase):
    def test_bias_corrected_ewma(self) -> None:
        nar = PA.PressureNarrator(1.0, None)
        bars = trend(4)
        sts = feed(nar, bars)
        k = PA.DECAY
        raws = [s.buy_raw for s in sts]
        num = sum(r * k ** (len(raws) - 1 - i) for i, r in enumerate(raws))
        den = sum(k ** i for i in range(len(raws)))
        self.assertAlmostEqual(sts[-1].buy_amp, num / den)
        self.assertAlmostEqual(sts[0].buy_amp, raws[0])

    def test_buy_and_sell_amplitudes_are_independent(self) -> None:
        wide = PA.PressureNarrator(1.0, cal())
        quiet = PA.PressureNarrator(1.0, cal())
        last = 100.0
        for b in range(6):  # long wicks on both sides, close unchanged
            wide.update(b, last, last + 3, last - 3, last)
            quiet.update(b, last, last + 0.02, last - 0.02, last)
        w, q = wide.last, quiet.last
        self.assertGreater(w.buy_amp, 1.0)
        self.assertGreater(w.sell_amp, 1.0)
        self.assertGreater(w.buy_pct + w.sell_pct, 100)   # both high: not complementary
        self.assertLess(q.buy_pct + q.sell_pct, 10)       # both low
        self.assertAlmostEqual(w.net, 0.0)

    def test_percentile_and_bands(self) -> None:
        c = cal()
        self.assertEqual(c.percentile(-1.0, "BUY"), 0)
        self.assertEqual(c.percentile(1.0, "BUY"), 50)
        self.assertEqual(c.percentile(5.0, "SELL"), 100)
        self.assertEqual([PA.band(p) for p in (0, 49, 50, 79, 80, 94, 95, 100)],
                         ["LOW", "LOW", "MODERATE", "MODERATE", "HIGH", "HIGH", "EXTREME", "EXTREME"])
        self.assertIsNone(PA.band(None))

    def test_calibration_validation_and_builder(self) -> None:
        with self.assertRaises(ValueError):
            PA.PressureCalibration(buy_grid=(0.0,) * 101, sell_grid=(0.0,) * 101, net_entry=0.2, net_exit=0.3,
                                   conviction_cuts=(0.1, 0.2)).validate()
        with self.assertRaises(ValueError):
            PA.PressureCalibration(buy_grid=(0.0,) * 50, sell_grid=(0.0,) * 101, net_entry=0.4, net_exit=0.3,
                                   conviction_cuts=(0.1, 0.2)).validate()
        rng = np.random.default_rng(3)
        b, s = rng.gamma(2, 0.4, 5000), rng.gamma(2, 0.4, 5000)
        c = PA.build_calibration(np.append(b, np.nan), np.append(s, 1.0), half_life_bars=4.0)
        c.validate()
        self.assertAlmostEqual(c.net_entry, float(np.quantile(np.abs(b - s[:5000]), 0.7)))
        self.assertEqual(c.half_life_bars, 4.0)
        self.assertEqual(PA.PressureCalibration.from_dict(json.loads(json.dumps(c.describe()))), c)


class StateMachineTests(unittest.TestCase):
    def test_sustained_buying_becomes_bullish_with_conviction(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        sts = feed(nar, trend(6))
        self.assertEqual(sts[-1].state, PA.BULLISH)
        self.assertEqual(sts[-1].direction, 1)
        self.assertIn(sts[-1].conviction, PA.CONVICTIONS)
        kinds = [m[1] for m in nar.milestones]
        self.assertIn("ESTABLISHED", kinds)

    def test_single_opposite_candle_cannot_reverse(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        bars = trend(6)
        feed(nar, bars)
        st = nar.update(6, *down_bar(bars[-1][3], 3.0))
        self.assertNotEqual(st.state, PA.BEARISH)
        self.assertIn(st.state, (PA.BULLISH, PA.TRANSITIONING))

    def test_repeated_contradiction_ends_the_old_interpretation(self) -> None:
        nar = PA.PressureNarrator(1.0, cal(entry=0.6, exit_=0.05))
        bars = trend(8, step=2.0)
        feed(nar, bars)
        last = bars[-1][3]
        states = []
        for i in range(PA.CONTRADICTION_BARS):
            b = down_bar(last, 0.5)
            states.append(nar.update(8 + i, *b).state)
            last = b[3]
        self.assertNotIn(PA.BULLISH, states[PA.CONTRADICTION_BARS - 1:])
        self.assertTrue(any(m[1] == "WEAKENED" for m in nar.milestones))

    def test_reversal_passes_through_transitioning(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        bars = trend(8)
        bars += trend(10, -1, start=bars[-1][3])
        sts = feed(nar, bars)
        seq = [s.state for s in sts]
        self.assertEqual(seq[-1], PA.BEARISH)
        for a, b in zip(seq, seq[1:]):
            self.assertFalse({a, b} == {PA.BULLISH, PA.BEARISH}, seq)
        self.assertIn(PA.TRANSITIONING, seq)

    def test_never_direct_flip_on_random_sessions(self) -> None:
        rng = np.random.default_rng(5)
        for _ in range(60):
            c = 100 + np.cumsum(rng.normal(0, 1, 75))
            o = np.concatenate([[100.0], c[:-1]])
            h = np.maximum(o, c) + abs(rng.normal(0, 0.5, 75))
            l = np.minimum(o, c) - abs(rng.normal(0, 0.5, 75))  # noqa: E741
            nar = PA.run_session(o, h, l, c, 1.0, cal())
            seq = [s.state for s in nar.history]
            self.assertEqual(len(seq), 75)
            for a, b in zip(seq, seq[1:]):
                self.assertFalse({a, b} == {PA.BULLISH, PA.BEARISH})

    def test_quiet_market_stays_neutral(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        for b in range(30):
            nar.update(b, 100.0, 100.05, 99.95, 100.0 + (0.01 if b % 2 else -0.01))
        self.assertTrue(all(s.state == PA.NEUTRAL for s in nar.history))
        self.assertTrue(any(s.events & PA.EV_INDECISION for s in nar.history))

    def test_repeated_identical_candles_converge_and_do_not_flip(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        for b in range(40):
            nar.update(b, 100.0, 100.6, 99.4, 100.0)
        amps = [(s.buy_amp, s.sell_amp) for s in nar.history]
        self.assertAlmostEqual(amps[-1][0], amps[-2][0], places=9)
        self.assertAlmostEqual(amps[-1][0], amps[-1][1], places=9)
        self.assertEqual({s.state for s in nar.history[5:]}, {PA.NEUTRAL})

    def test_transitioning_returns_to_neutral_when_pressure_fades(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        bars = trend(6)
        feed(nar, bars)
        last = bars[-1][3]
        for b in range(6, 40):
            nar.update(b, last, last + 0.02, last - 0.02, last)
        self.assertEqual(nar.last.state, PA.NEUTRAL)
        self.assertEqual([m[1] for m in nar.milestones if m[1] in ("WEAKENED", "NEUTRAL")][-2:],
                         ["WEAKENED", "NEUTRAL"])

    def test_events_extension_rejection_recovery(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        nar.update(0, 100, 101, 99, 100.5)
        s1 = nar.update(1, 100.5, 102, 100.2, 101.8)
        self.assertTrue(s1.events & PA.EV_UP_EXTENSION)
        s2 = nar.update(2, 101.8, 103, 101.0, 101.5)  # new high 103 rejected below the prior session high 102
        self.assertTrue(s2.events & PA.EV_REJECTED_ADVANCE)
        s3 = nar.update(3, 101.5, 101.9, 98.5, 99.5)  # new session low 98.5 rejected back above 99
        self.assertTrue(s3.events & PA.EV_REJECTED_DECLINE)
        s4 = nar.update(4, 99.5, 100.2, 98.0, 99.9)   # broke previous low 98.5, closed back above it
        self.assertTrue(s4.events & PA.EV_RECOVERY_UP)
        self.assertIn("RECOVERY_UP", s4.event_names)


class DataQualityTests(unittest.TestCase):
    def test_invalid_and_missing_candles_are_rejected_without_state_change(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        feed(nar, trend(3))
        before = nar.last.to_dict()
        for bad in ((101, 100, 102, 101), (float("nan"), 101, 99, 100), (None, 101, 99, 100), (100, 101, 99, "x"),
                    (100, 101, 99, float("inf"))):
            self.assertIsNone(nar.update(3, *bad))
        self.assertEqual(nar.last.to_dict(), before)
        self.assertEqual(len(nar.rejected), 5)
        self.assertIsNone(nar.update(75, 100, 101, 99, 100))
        self.assertIsNone(nar.update(-1, 100, 101, 99, 100))

    def test_duplicate_bar_is_idempotent_and_gap_is_flagged(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        feed(nar, trend(3))
        n = len(nar.history)
        self.assertIsNone(nar.update(2, 100, 200, 50, 150))
        self.assertEqual(len(nar.history), n)
        st = nar.update(5, 103, 104, 102.5, 103.8)
        self.assertEqual(st.status, "GAP")
        self.assertEqual(nar.gaps, [5])

    def test_missing_unit_rejects_bars(self) -> None:
        for u in (None, float("nan"), 0.0, -1.0):
            nar = PA.PressureNarrator(u, cal())
            self.assertIsNone(nar.update(0, 100, 101, 99, 100))
            self.assertEqual(nar.explain()["status"], "NO_DATA")

    def test_session_boundaries_reset_everything(self) -> None:
        first = PA.run_session(*zip(*trend(75)), 1.0, cal())
        self.assertEqual(first.last.state, PA.BULLISH)
        nxt = PA.PressureNarrator(1.0, cal())
        st = nxt.update(0, 200.0, 200.5, 199.5, 200.0)
        self.assertEqual(st.state, PA.NEUTRAL)
        self.assertEqual(st.prev_state, PA.NEUTRAL)
        self.assertEqual(nxt.milestones, [])
        long = PA.run_session(*([100.0] * 90,) * 4, 1.0, cal())
        self.assertEqual(len(long.history), PA.BARS_PER_SESSION)


class ExplanationTests(unittest.TestCase):
    def test_explanation_uses_only_recorded_evidence(self) -> None:
        nar = PA.PressureNarrator(1.0, cal())
        bars = trend(6)
        feed(nar, bars)
        e = nar.explain()
        self.assertEqual(e["state"], PA.BULLISH)
        self.assertEqual(e["events"], list(nar.last.event_names))
        self.assertIn("price-action-derived", e["narrative"])
        self.assertIn("below", e["invalidation"])
        self.assertTrue(e["supporting"])
        self.assertIn("not probabilities", e["wording"])
        self.assertEqual(e["buy_band"], PA.band(nar.last.buy_pct))
        nar.update(6, *down_bar(bars[-1][3], 3.0))
        e2 = nar.explain()
        self.assertTrue(e2["contradicting"] or e2["state"] == PA.TRANSITIONING)
        self.assertIn(e2["time"], e2["what_changed"])

    def test_uncalibrated_and_empty_explanations(self) -> None:
        self.assertEqual(PA.PressureNarrator(1.0, cal()).explain()["status"], "NO_DATA")
        nar = PA.PressureNarrator(1.0, None)
        feed(nar, trend(3))
        e = nar.explain()
        self.assertEqual(e["state"], PA.NEUTRAL)
        self.assertIsNone(e["buy_percentile"])
        self.assertIn("uncalibrated", e["narrative"])


class ReplayTests(unittest.TestCase):
    def _session(self, seed: int):
        rng = np.random.default_rng(seed)
        c = 100 + np.cumsum(rng.normal(0, 1, 75))
        o = np.concatenate([[100.0], c[:-1]])
        return o, np.maximum(o, c) + abs(rng.normal(0, .5, 75)), np.minimum(o, c) - abs(rng.normal(0, .5, 75)), c

    def test_replay_is_deterministic(self) -> None:
        o, h, l, c = self._session(11)  # noqa: E741
        a = PA.run_session(o, h, l, c, 1.0, cal())
        b = PA.run_session(o, h, l, c, 1.0, cal())
        self.assertEqual([s.to_dict() for s in a.history], [s.to_dict() for s in b.history])
        self.assertEqual(a.explain(), b.explain())

    def test_no_look_ahead_future_bars_never_change_the_past(self) -> None:
        o, h, l, c = self._session(12)  # noqa: E741
        full = PA.run_session(o, h, l, c, 1.0, cal())
        for cut in (0, 10, 40, 73):
            o2, h2, l2, c2 = o.copy(), h.copy(), l.copy(), c.copy()
            c2[cut + 1:] -= 25.0
            o2[cut + 1:] -= 25.0
            h2[cut + 1:] -= 20.0
            l2[cut + 1:] -= 30.0
            alt = PA.run_session(o2, h2, l2, c2, 1.0, cal())
            self.assertEqual([s.to_dict() for s in alt.history[: cut + 1]],
                             [s.to_dict() for s in full.history[: cut + 1]])

    def test_unit_from_history_matches_frame_atr(self) -> None:
        f = synth_frame(20, seed=4)
        u = PA.unit_from_history(f.h[:10].ravel(), f.l[:10].ravel(), f.c[:10].ravel())
        self.assertAlmostEqual(u, float(f.atr[9, -1]), places=9)
        self.assertTrue(math.isnan(PA.unit_from_history([1.0], [0.5], [0.8])))


class StructureBaselineTests(unittest.TestCase):
    def test_structure_series_mirrors_detect_confirmed_swings(self) -> None:
        from src.market_data.models import MarketBar
        from src.market_regime.features import detect_confirmed_swings
        from src.market_regime.models import SWING_HH_HL, SWING_LH_LL

        rng = np.random.default_rng(8)
        t0 = datetime(2024, 1, 2, 9, 15, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        for _ in range(4):
            c = np.round(100 + np.cumsum(rng.normal(0, 1, 75)), 2)
            o = np.concatenate([[100.0], c[:-1]])
            h = np.round(np.maximum(o, c) + abs(rng.normal(0, .4, 75)), 2)
            l = np.round(np.minimum(o, c) - abs(rng.normal(0, .4, 75)), 2)  # noqa: E741
            ours = P.structure_series(h[None, :], l[None, :])[0]
            bars = [MarketBar("NIFTY 50", "NSE", "5m", t0 + timedelta(minutes=5 * i), Decimal(str(o[i])),
                              Decimal(str(h[i])), Decimal(str(l[i])), Decimal(str(c[i])), 0, "synthetic", True)
                    for i in range(75)]
            ref = []
            for t in range(75):
                _ev, st = detect_confirmed_swings(bars[: t + 1], left_bars=2, right_bars=2)
                ref.append(1 if st == SWING_HH_HL else -1 if st == SWING_LH_LL else 0)
            self.assertEqual(ours.tolist(), ref)

    def test_baselines_are_causal(self) -> None:
        f = synth_frame(6, seed=9)
        base = P.baselines(f)
        cut = 30
        g = perturb_after(f, 2 * 75 + cut)
        alt = P.baselines(g)
        for name in P.BASELINES:
            np.testing.assert_array_equal(base[name][:2], alt[name][:2])
            np.testing.assert_array_equal(base[name][2, : cut + 1], alt[name][2, : cut + 1])
        self.assertTrue((base["OPENING_RANGE"][:, :5] == 0).all())


class ResearchProgramTests(unittest.TestCase):
    def test_specs_registry(self) -> None:
        specs = P.prespecified_m37()
        self.assertEqual(len(specs), 76)
        self.assertEqual(len({s.hypothesis_id for s in specs}), 76)
        self.assertEqual({s.domain for s in specs}, {"T", "U"})
        self.assertIn("T", DOMAINS)
        self.assertIn("U", DOMAINS)
        for s in specs:
            s.validate()
            self.assertEqual(s.fixed_sign, 1)
            self.assertIn(s.params["horizon"], P.HZ_NAMES)

    def test_engine_pass_matches_live_core_and_calibration_is_discovery_only(self) -> None:
        fx = research_fixture()
        f, ctx, ep = fx["f"], fx["ctx"], fx["ep"]
        B = P.OP.base(f, ctx)
        for s in np.flatnonzero(B.elig)[-5:]:
            nar = PA.run_session(f.o[s], f.h[s], f.l[s], f.c[s], float(B.u[s]), ep.cal)
            self.assertEqual([PA.STATES.index(x.state) for x in nar.history], ep.code[s].tolist())
        cut = int(fx["periods"].discovery_end) * 75 + 10
        g = perturb_after(f, cut)
        ctx2 = Context(discovery_end=fx["periods"].discovery_end)
        ctx2.cache["abnormal_dates"] = ()
        ep2 = P.engine_pass(g, ctx2)
        self.assertEqual(ep2.cal, ep.cal)
        d_end = int(fx["periods"].discovery_end)
        np.testing.assert_array_equal(ep2.code[:d_end], ep.code[:d_end])

    def test_session_sum_is_unbiased_where_the_session_mean_is_not(self) -> None:
        f = synth_frame(600, seed=71)  # random walk: no direction series can carry information
        periods = Periods.for_sessions(f.S, DiscoveryValidationConfig())
        ctx = Context(discovery_end=periods.discovery_end)
        ctx.cache["abnormal_dates"] = ()
        B, O, ep = P.OP.base(f, ctx), P.outcomes(f, ctx), P.engine_pass(f, ctx)

        def t(y):
            return y.mean() / (y.std(ddof=1) / math.sqrt(y.size))

        D = P.feature_dir(ep, "EXTENSION")
        ym, _ = P.session_mean(B, D, O.mv[24])
        ys, ss = P.session_sum(B, D, O.mv[24])
        self.assertLess(t(ym), -3.0)          # future-dependent weights manufacture "reversal"
        self.assertLess(abs(t(ys)), 3.0)
        self.assertEqual(len(ys), int(B.elig.sum()))
        self.assertTrue(set(ss.tolist()) == set(np.flatnonzero(B.elig).tolist()))

    def test_outcomes_never_cross_the_session_close(self) -> None:
        fx = research_fixture()
        O = P.outcomes(fx["f"], fx["ctx"])
        for _n, H in P.HZ:
            self.assertTrue(np.isnan(O.fwd[H][:, 75 - H:]).all())
            self.assertTrue(np.isfinite(O.fwd[H][P.OP.base(fx["f"], fx["ctx"]).elig, : 75 - H]).all())

    def test_builders_give_one_observation_per_session(self) -> None:
        fx = research_fixture()
        B = P.OP.base(fx["f"], fx["ctx"])
        for s in P.prespecified_m37()[::7]:
            rel = build(s.builder, fx["f"], fx["ctx"], s.params)
            self.assertEqual(len(rel.y), len(set(rel.session.tolist())))
            self.assertTrue(set(rel.session.tolist()) <= set(np.flatnonzero(B.elig).tolist()))
            self.assertTrue(np.isfinite(rel.y).all())

    def test_engine_run_publishes_to_temp_store_and_reproduces(self) -> None:
        fx = research_fixture()
        tmp = tempfile.TemporaryDirectory()
        _FIX["tmp"] = tmp
        store = DiscoveryStore(Path(tmp.name) / "m37.sqlite")
        model = ApprovedCostModel(order_value_inr=10_000.0, order_value_basis="synthetic test")
        ids = ("TF05", "TE05", "UE05", "UB05")
        rep = DiscoveryEngine(store).run(fx["f"], dataset=SYNTH_DATASET, cost_model=model, publish=True,
                                         program=P.M37Program(abnormal_dates=(), only_ids=ids))
        self.assertTrue(rep.published)
        self.assertEqual(sorted(r["hypothesis_id"] for r in rep.results), sorted(ids))
        again = DiscoveryEngine(None).run(fx["f"], dataset=SYNTH_DATASET, cost_model=model, publish=False,
                                          program=P.M37Program(abnormal_dates=(), only_ids=ids))
        self.assertEqual(again.results_hash, rep.results_hash)
        d = rep.descriptive
        self.assertIn("ENGINE", d["performance"])
        self.assertEqual(set(d["performance"]["ENGINE"]), set(P.HZ_NAMES))
        self.assertTrue(d["examples"])
        pack = P.build_price_action_pack(descriptive=d, results=rep.results,
                                         run={"run_id": rep.run_id, "results_hash": rep.results_hash,
                                              "dataset_id": SYNTH_DATASET["dataset_id"],
                                              "content_hash": SYNTH_DATASET["content_hash"]})
        self.assertIn("NOT ACTIVATED", pack["activation"])
        path = Path(tmp.name) / "pack.json"
        path.write_text(json.dumps(pack, default=str), encoding="utf-8")
        self.assertEqual(PA.load_price_action_pack(path)["content_hash"], pack["content_hash"])
        bad = json.loads(path.read_text(encoding="utf-8"))
        bad["activation"] = "ACTIVE"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ValueError):
            PA.load_price_action_pack(path)


class SafetyTests(unittest.TestCase):
    def test_execution_stays_disabled_and_core_is_isolated(self) -> None:
        from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled

        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())
        for mod in (PA, P):
            src = Path(mod.__file__).read_text(encoding="utf-8")
            for word in ("import src.execution", "from src.execution", "src.integrations", "psycopg",
                         "place_order", "src.orchestration", "src.risk", "src.ui"):
                self.assertNotIn(word, src)


if __name__ == "__main__":
    unittest.main()
