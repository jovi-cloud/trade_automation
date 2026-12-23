"""M3.6 early-session direction: live core state machine, research program integrity and core/research parity.

Synthetic data only; any engine run writes to a temporary directory. Nothing under data/, logs/, research/ or
config/ is read or written.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from src.historical_intelligence.cost_model import ApprovedCostModel
from src.historical_intelligence.discovery import opening as M
from src.historical_intelligence.discovery.engine import DiscoveryEngine
from src.historical_intelligence.discovery.evaluation import DiscoveryValidationConfig, Periods
from src.historical_intelligence.discovery.hypotheses import DOMAINS
from src.historical_intelligence.discovery.library import Context
from src.historical_intelligence.discovery.store import DiscoveryStore
from src.live_intelligence import opening_direction as OD
from src.live_intelligence.core import wilder_atr
from tests import isolation
from tests.test_m3_3_discovery import perturb_after, synth_frame

SYNTH_DATASET = {"dataset_id": "SYNTHETIC_M36_TEST:v0001", "partition": "SYNTHETIC", "file_sha256": "0" * 64,
                 "content_hash": "1" * 64}
CTX = OD.SessionContext(unit=1.0)
_FIX: dict = {}


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def tearDownModule() -> None:
    tmp = _FIX.pop("tmp", None)
    if tmp is not None:
        tmp.cleanup()


def research_fixture() -> dict:
    """Synthetic frame, its Base and a discovery-only model selection (built once per module)."""
    if "B" in _FIX:
        return _FIX
    f = synth_frame(360, seed=36)
    periods = Periods.for_sessions(f.S, DiscoveryValidationConfig())
    ctx = Context(discovery_end=periods.discovery_end)
    ctx.cache["abnormal_dates"] = ()
    B = M.base(f, ctx)
    _FIX.update(frame=f, periods=periods, ctx=ctx, B=B, selection=M.select_models(B))
    return _FIX


def sess(bars: dict[int, tuple[float, float, float, float]], open_: float = 100.0, n: int = 75):
    """Session with the given (o, h, l, c) bars; unspecified bars are flat at the previous close."""
    o, h, lo, c = [], [], [], []
    last = open_
    for b in range(n):
        if b in bars:
            bo, bh, bl, bc = bars[b]
        else:
            bo = bc = last
            bh, bl = last + 0.01, last - 0.01
        o.append(bo), h.append(bh), lo.append(bl), c.append(bc)
        last = bc
    return o, h, lo, c


def path_session(closes: dict[int, float], open_: float = 100.0, n: int = 75):
    """Bars whose closes step to the given values (held flat in between); tight wicks."""
    bars, last = {}, open_
    for b in range(n):
        cb = closes.get(b, last)
        bars[b] = (last, max(last, cb) + 0.01, min(last, cb) - 0.01, cb)
        last = cb
    return sess(bars, open_, n)


def mirror(arrs, axis: float = 200.0):
    o, h, lo, c = arrs
    return [axis - x for x in o], [axis - x for x in lo], [axis - x for x in h], [axis - x for x in c]


def run(arrs, **kw) -> OD.BiasResult:
    return OD.evaluate_session(*arrs, CTX, OD.BiasPolicy(**kw))


# ---------------------------------------------------------------------- live core: state machine


class StateMachineTests(unittest.TestCase):
    def test_provisional_and_unconfirmed(self):
        r = run(sess({0: (100.0, 100.35, 99.95, 100.3)}, n=1), conf_disp=1.5)
        self.assertEqual(r.state, OD.PROVISIONAL_BULLISH)
        self.assertEqual((r.initial_direction, r.initial_bar), (1, 0))
        self.assertIsNone(r.lock_bar)
        self.assertEqual(r.evidence_class, "AWAITING_CONFIRMATION")
        r = run(sess({0: (100.0, 100.15, 99.95, 100.1)}, n=1), conf_disp=1.5)
        self.assertEqual(r.state, OD.UNCONFIRMED)
        self.assertEqual(r.initial_direction, 0)

    def test_early_lock_on_first_candle_requires_close_location(self):
        strong = sess({0: (100.0, 101.7, 99.9, 101.6)}, n=1)
        r = run(strong, conf_disp=1.5, require_break=True)
        self.assertEqual((r.state, r.lock_bar, r.lock_direction), (OD.FINAL_BULLISH, 0, 1))
        self.assertEqual(r.evidence_class, "LOCKED_EARLY")
        self.assertEqual(r.transitions[-1]["time"], "09:20")
        wicky = sess({0: (100.0, 103.0, 99.9, 101.6)}, n=1)
        r = run(wicky, conf_disp=1.5, require_break=True)
        self.assertIsNone(r.lock_bar)
        self.assertEqual(r.state, OD.PROVISIONAL_BULLISH)
        r = run(wicky, conf_disp=1.5, require_break=False)
        self.assertEqual(r.lock_bar, 0)

    def test_late_lock_records_actual_lock_bar(self):
        arrs = path_session({0: 100.4, 2: 100.9, 4: 101.2, 6: 101.7})
        r = run(arrs, conf_disp=1.5, require_break=True, lock_deadline_bar=11)
        self.assertEqual((r.lock_bar, r.lock_direction, r.state), (6, 1, OD.FINAL_BULLISH))
        self.assertEqual(r.evidence_class, "LOCKED")
        lock = [t for t in r.transitions if t["to"] == OD.FINAL_BULLISH]
        self.assertEqual((lock[0]["bar"], lock[0]["time"]), (6, OD.bar_close_time(6)))
        self.assertEqual(OD.bar_close_time(6), "09:50")

    def test_break_rule_needs_new_session_extreme(self):
        bars = {0: (100.0, 102.5, 99.9, 100.2), 1: (100.2, 101.8, 100.1, 101.7)}
        r = run(sess(bars, n=2), conf_disp=1.5, require_break=True)
        self.assertIsNone(r.lock_bar)
        r = run(sess(bars, n=2), conf_disp=1.5, require_break=False)
        self.assertEqual(r.lock_bar, 1)

    def test_hold_confirmation_locks_after_hold(self):
        arrs = path_session({2: 101.6, 3: 101.8})
        r = run(arrs, conf_disp=1.5, require_break=False, hold_bars=1)
        self.assertEqual((r.confirm_bar, r.lock_bar), (2, 3))
        states = [t["to"] for t in r.transitions]
        self.assertIn(OD.CONFIRMED_BULLISH, states)
        self.assertLess(states.index(OD.CONFIRMED_BULLISH), states.index(OD.FINAL_BULLISH))
        snap = OD.evaluate_session(*(x[:3] for x in arrs), CTX,
                                   OD.BiasPolicy(conf_disp=1.5, require_break=False, hold_bars=1))
        self.assertEqual((snap.state, snap.evidence_class), (OD.CONFIRMED_BULLISH, "CONFIRMING"))

    def test_invalid_confirmation_then_reconfirmation(self):
        arrs = path_session({2: 101.6, 3: 100.5, 5: 101.7, 6: 101.9})
        r = run(arrs, conf_disp=1.5, require_break=False, hold_bars=1)
        reasons = [t["reason"] for t in r.transitions]
        self.assertTrue(any(x.startswith("invalid confirmation") for x in reasons))
        self.assertEqual((r.confirm_bar, r.lock_bar), (5, 6))

    def test_deadline_closes_window_without_forcing_a_bias(self):
        arrs = path_session({0: 100.4, 8: 103.0})
        r = run(arrs, conf_disp=1.5, require_break=False, lock_deadline_bar=5)
        self.assertIsNone(r.lock_bar)
        self.assertTrue(r.window_closed)
        self.assertEqual((r.state, r.current_direction), (OD.UNCONFIRMED, 0))
        self.assertEqual(r.evidence_class, "NO_RELIABLE_BIAS")
        self.assertEqual(r.initial_direction, 1)

    def test_one_reversal_then_allowance_consumed(self):
        arrs = path_session({0: 101.6, 3: 100.5, 5: 99.0, 9: 105.0, 12: 95.0})
        pol = dict(conf_disp=1.5, require_break=False, allow_reversal=True, rev_disp=2.0, rev_beyond_range=True)
        r = run(arrs, **pol)
        self.assertEqual((r.lock_bar, r.reversal_bar), (0, 5))
        self.assertEqual((r.lock_direction, r.current_direction, r.state), (1, -1, OD.FINAL_BEARISH))
        self.assertTrue(r.reversal_used)
        self.assertEqual(r.evidence_class, "REVERSED")
        self.assertIn("allowance used", r.invalidation)
        self.assertEqual(sum(t["to"].startswith("FINAL") for t in r.transitions), 2)

    def test_single_opposite_candle_does_not_reverse(self):
        arrs = path_session({0: 101.6, 3: 100.5})
        r = run(arrs, conf_disp=1.5, require_break=False, allow_reversal=True, rev_disp=2.0)
        self.assertFalse(r.reversal_used)
        self.assertEqual(r.current_direction, 1)

    def test_reversal_needs_other_side_of_open(self):
        arrs = path_session({0: 101.6, 4: 104.5, 6: 101.5})
        r = run(arrs, conf_disp=1.5, require_break=False, allow_reversal=True, rev_disp=2.0, rev_beyond_range=False)
        self.assertEqual(r.lock_bar, 0)
        self.assertFalse(r.reversal_used)

    def test_reversal_cutoff(self):
        arrs = path_session({0: 101.6, 20: 98.0})
        pol = dict(conf_disp=1.5, require_break=False, allow_reversal=True, rev_disp=2.0)
        self.assertEqual(run(arrs, **pol, rev_cutoff_bar=23).reversal_bar, 20)
        r = run(arrs, **pol, rev_cutoff_bar=11)
        self.assertFalse(r.reversal_used)
        self.assertIn("window closed", r.invalidation)

    def test_no_reversal_policy_holds(self):
        arrs = path_session({0: 101.6, 5: 95.0})
        r = run(arrs, conf_disp=1.5, require_break=False)
        self.assertEqual((r.current_direction, r.reversal_used), (1, False))
        self.assertIn("no reversal permitted", r.invalidation)

    def test_session_completion_and_symmetry(self):
        arrs = path_session({0: 101.6, 5: 99.0, 30: 98.0})
        pol = dict(conf_disp=1.5, require_break=True, allow_reversal=True, rev_disp=2.0)
        r, rm = run(arrs, **pol), run(mirror(arrs), **pol)
        self.assertEqual(r.bars_seen, 75)
        self.assertEqual((r.lock_bar, r.reversal_bar), (rm.lock_bar, rm.reversal_bar))
        self.assertEqual((r.lock_direction, r.current_direction), (-rm.lock_direction, -rm.current_direction))

    def test_truncated_replay_has_no_look_ahead(self):
        rng = np.random.default_rng(5)
        pol = OD.BiasPolicy(conf_disp=1.0, require_break=True, hold_bars=1, allow_reversal=True, rev_disp=1.5,
                            lock_deadline_bar=11)
        for _ in range(10):
            c = 100 + np.cumsum(rng.normal(0, 0.6, 75))
            o = np.concatenate([[100.0], c[:-1]])
            h, lo = np.maximum(o, c) + 0.1, np.minimum(o, c) - 0.1
            full = OD.evaluate_session(o, h, lo, c, CTX, pol)
            for b, snap in enumerate(OD.replay_session(o, h, lo, c, CTX, pol)):
                self.assertEqual(snap.transitions, [t for t in full.transitions if t["bar"] <= b])
                c2 = c.copy()
                c2[b + 1:] += 50.0
                again = OD.evaluate_session(o, h, lo, c2, CTX, pol)
                self.assertEqual([t for t in again.transitions if t["bar"] <= b], snap.transitions)

    def test_regime_thresholds_and_validation(self):
        pol = OD.BiasPolicy(conf_disp=1.5, regime_conf=(0.5, 1.0, 2.0))
        self.assertEqual([pol.conf_for(r) for r in (*OD.REGIMES, None)], [0.5, 1.0, 2.0, 1.5])
        arrs = sess({0: (100.0, 100.85, 99.95, 100.8)}, n=1)
        self.assertEqual(OD.evaluate_session(*arrs, replace(CTX, regime="LOW"),
                                             replace(pol, require_break=False)).lock_bar, 0)
        self.assertIsNone(OD.evaluate_session(*arrs, replace(CTX, regime="HIGH"),
                                              replace(pol, require_break=False)).lock_bar)
        for bad in (dict(earliest_bar=5, lock_deadline_bar=2), dict(hold_bars=3, lock_deadline_bar=2),
                    dict(conf_disp=0.0), dict(regime_conf=(1.0, 2.0)), dict(lock_deadline_bar=74)):
            with self.assertRaises(ValueError):
                OD.BiasPolicy(**bad).validate()
        self.assertEqual(OD.BiasPolicy.from_dict(pol.describe()), pol)

    def test_unit_unavailable_and_context_from_history(self):
        arrs = sess({0: (100.0, 101.7, 99.9, 101.6)}, n=1)
        r = OD.evaluate_session(*arrs, OD.SessionContext(unit=float("nan")), OD.BiasPolicy())
        self.assertEqual((r.evidence_class, r.state), ("UNIT_UNAVAILABLE", OD.UNCONFIRMED))
        rng = np.random.default_rng(1)
        c = 100 + np.cumsum(rng.normal(0, 0.3, 300))
        h, lo = c + 0.2, c - 0.2
        cx = OD.context_from_history(h, lo, c, regime_cuts=[-2.0, -1.0])
        self.assertAlmostEqual(cx.unit, float(wilder_atr(h, lo, c)[-1]))
        self.assertEqual((cx.pdh, cx.pdl, cx.prev_close), (float(h[-75:].max()), float(lo[-75:].min()), float(c[-1])))
        self.assertEqual(cx.regime, OD.regime_of(cx.unit, cx.prev_close, [-2.0, -1.0]))


# ---------------------------------------------------------------------- research program integrity


class ResearchIntegrityTests(unittest.TestCase):
    def test_vectorised_runner_matches_live_core(self):
        fx = research_fixture()
        f, B = fx["frame"], fx["B"]
        pols = [OD.BiasPolicy.from_dict(fx["selection"][m]) for m in ("G", "H", "HC", "I")]
        pols += [OD.BiasPolicy(conf_disp=1.0, require_break=True, hold_bars=1, min_eff=0.4, earliest_bar=1,
                               lock_deadline_bar=11, allow_reversal=True, rev_disp=1.5, rev_cutoff_bar=32),
                 OD.BiasPolicy(conf_disp=0.5, require_break=True, regime_conf=(0.5, 1.0, 1.5), lock_deadline_bar=5,
                               allow_reversal=True, rev_disp=1.0, rev_beyond_range=False)]
        for pol in pols:
            d = M.run_policy(B, pol)
            for s in np.nonzero(B.elig)[0]:
                rg = OD.REGIMES[B.regime[s]] if B.regime[s] >= 0 else None
                r = OD.evaluate_session(f.o[s], f.h[s], f.l[s], f.c[s], OD.SessionContext(unit=float(B.u[s]), regime=rg),
                                        pol)
                got = (int(d.tau[s]) if d.dir[s] else None, int(d.dir[s]), int(d.rev_tau[s]), int(d.init_dir[s]),
                       int(d.confirm[s]))
                want = (r.lock_bar, r.lock_direction, -9 if r.reversal_bar is None else r.reversal_bar,
                        r.initial_direction, -9 if r.confirm_bar is None else r.confirm_bar)
                self.assertEqual(got, want, f"session {s} policy {pol}")

    def test_selection_uses_discovery_sessions_only(self):
        fx = research_fixture()
        f, periods = fx["frame"], fx["periods"]
        g = perturb_after(f, periods.discovery_end * f.B - 1)
        ctx = Context(discovery_end=periods.discovery_end)
        ctx.cache["abnormal_dates"] = ()
        sel2 = M.select_models(M.base(g, ctx))
        strip = lambda s: {k: v for k, v in s.items() if k != "log"}  # noqa: E731
        self.assertEqual(strip(sel2), strip(fx["selection"]))

    def test_scoring_from_decision_close_and_reversal_segments(self):
        fx = research_fixture()
        B = fx["B"]
        S, H = B.S, 44
        tau, rv = np.full(S, 10), np.full(S, 20)
        d = np.where(B.sess % 2 == 0, 1, -1)
        dec = M.Decision("T", tau, d, rv, -d)
        ev = M.evaluate(B, dec, H)
        m = B.elig
        with np.errstate(invalid="ignore"):
            exp_adj = d * ((B.c[:, H] - B.c[:, 10]) / B.u - (B.M[H + 1] - B.M[11]))
            exp_cap = (d * ((B.c[:, 20] - B.c[:, 10]) / B.u - (B.M[21] - B.M[11]))
                       - d * ((B.c[:, H] - B.c[:, 20]) / B.u - (B.M[H + 1] - B.M[21])))
        np.testing.assert_allclose(ev["adj_final"][m], exp_adj[m], atol=1e-12)
        np.testing.assert_allclose(ev["cap_adj"][m], exp_cap[m], atol=1e-12)
        np.testing.assert_array_equal(ev["hit"][m], (np.sign(B.c[:, H] - B.c[:, 10]) == d)[m])
        np.testing.assert_array_equal(ev["rev_hit"][m], (np.sign(B.c[:, H] - B.c[:, 20]) == -d)[m])
        late = M.Decision("L", np.full(S, 50), d, M._none(S), np.zeros(S, dtype=int))
        ev2 = M.evaluate(B, late, H)
        self.assertFalse(ev2["com"].any())
        self.assertEqual(float(np.abs(ev2["cap_adj"]).sum()), 0.0)

    def test_pre_decision_movement_is_never_credited(self):
        fx = research_fixture()
        B = fx["B"]
        S, H = B.S, 32
        dec = M.Decision("T", np.full(S, 12), np.ones(S, dtype=int), M._none(S), np.zeros(S, dtype=int))
        ev = M.evaluate(B, dec, H)
        m = B.elig
        with np.errstate(invalid="ignore"):
            np.testing.assert_allclose(ev["cap_raw"][m], ((B.c[:, H] - B.c[:, 12]) / B.u)[m], atol=1e-12)
            np.testing.assert_array_equal(ev["hit"][m], (B.c[:, H] > B.c[:, 12])[m])
        # the open-to-horizon move is reported separately and never used as the score
        self.assertFalse(np.array_equal(ev["credited"][m], ev["cap_raw"][m]))
        self.assertTrue(np.all(ev["ref"] == 12))

    def test_summary_coverage_accuracy_and_wilson(self):
        fx = research_fixture()
        B = fx["B"]
        S, H = B.S, 74
        d = np.where(B.sess % 3 == 0, 0, 1)
        dec = M.Decision("T", np.full(S, 5), d, M._none(S), np.zeros(S, dtype=int))
        ev = M.evaluate(B, dec, H)
        sm = M.summarize(B, ev, B.elig)
        com = B.elig & (d != 0)
        hits = int((com & (B.c[:, H] > B.c[:, 5])).sum())
        self.assertEqual(sm["committed"], int(com.sum()))
        self.assertAlmostEqual(sm["coverage"], round(com.sum() / B.elig.sum(), 4))
        self.assertAlmostEqual(sm["accuracy"], round(hits / com.sum(), 4))
        self.assertEqual(sm["abstained"], int((B.elig & (d == 0)).sum()))
        lo, hi = M.wilson(hits, int(com.sum()))
        self.assertLess(lo, sm["accuracy"])
        self.assertGreater(hi, sm["accuracy"])
        self.assertIsNone(M.wilson(0, 0))

    def test_outcome_labels_are_consistent(self):
        B = research_fixture()["B"]
        for _n, H in M.HZ:
            oc = M.outcome(B, np.full(B.S, -1), H)
            lab, N = oc["label"], oc["N"]
            m = B.elig
            self.assertTrue(set(lab[m]).issubset(set(M.LABELS)))
            self.assertTrue(np.all(N[m & (lab == "BULLISH_DOMINANT")] > 0))
            self.assertTrue(np.all(N[m & (lab == "BEARISH_DOMINANT")] < 0))
            self.assertTrue(np.all(np.abs(N[m & (lab == "SIDEWAYS")]) < oc["nmin"][m & (lab == "SIDEWAYS")]))
            self.assertTrue(np.all(oc["dir3"][m & (lab == "MIXED_OR_UNCLEAR")] == M.UNCLEAR))

    def test_period_masks_are_disjoint(self):
        fx = research_fixture()
        B, periods = fx["B"], fx["periods"]
        mk = M._period_masks(B, periods)
        tot = mk["DISCOVERY"].astype(int) + mk["CONFIRMATION"] + mk["HOLDOUT"]
        self.assertTrue(np.all(tot[B.elig] == 1))
        self.assertTrue(np.array_equal(mk["PRE_HOLDOUT"], mk["DISCOVERY"] | mk["CONFIRMATION"]))
        self.assertEqual(int(B.disc.sum()), int(mk["DISCOVERY"].sum()))

    def test_hypotheses_registered_and_valid(self):
        self.assertIn("R", DOMAINS)
        self.assertIn("S", DOMAINS)
        specs = M.prespecified_m36(research_fixture()["selection"])
        ids = [s.hypothesis_id for s in specs]
        self.assertEqual(len(ids), len(set(ids)))
        for s in specs:
            s.validate()
            if s.builder in ("m36_model", "m36_compare", "m36_reversal"):
                self.assertEqual(s.fixed_sign, 1)
        self.assertEqual(len(specs), 133)


class EngineRunTests(unittest.TestCase):
    def test_engine_run_multiple_testing_and_pack(self):
        fx = research_fixture()
        only = ("RF07", "RW01", "SM13", "SX07", "SR01")
        with tempfile.TemporaryDirectory() as td:
            store = DiscoveryStore(Path(td) / "m36.sqlite")
            model = ApprovedCostModel(order_value_inr=10_000.0, order_value_basis="unit test")
            rep = DiscoveryEngine(store).run(fx["frame"], dataset=SYNTH_DATASET, cost_model=model,
                                             program=M.M36Program(abnormal_dates=(), only_ids=only))
            self.assertEqual(rep.m, len(only))
            self.assertAlmostEqual(rep.adjusted_alpha, 0.05 / len(only))
            self.assertEqual(sorted(r["hypothesis_id"] for r in rep.results), sorted(only))
            for r in rep.results:
                self.assertIn(r["status"], ("DISCOVERED", "EXPLORATORY", "PROMISING", "VALIDATED", "REJECTED",
                                            "INSUFFICIENT_DATA"))
            self.assertIn("models", rep.descriptive)
            pack = M.build_opening_pack(descriptive=rep.descriptive, results=rep.results,
                                        run={"run_id": rep.run_id, "results_hash": rep.results_hash,
                                             "dataset_id": SYNTH_DATASET["dataset_id"],
                                             "content_hash": SYNTH_DATASET["content_hash"]}, recommended=None)
            self.assertTrue(pack["activation"].startswith("NOT ACTIVATED"))
            p = Path(td) / "pack.json"
            p.write_text(json.dumps(pack, sort_keys=True), encoding="utf-8")
            self.assertEqual(OD.load_opening_pack(p)["content_hash"], pack["content_hash"])
            pack["recommended_policy"] = "G"
            p.write_text(json.dumps(pack, sort_keys=True), encoding="utf-8")
            with self.assertRaises(ValueError):
                OD.load_opening_pack(p)
            again = DiscoveryEngine(None).run(fx["frame"], dataset=SYNTH_DATASET, cost_model=model, publish=False,
                                              program=M.M36Program(abnormal_dates=(), only_ids=only))
            self.assertEqual(again.results_hash, rep.results_hash)


if __name__ == "__main__":
    unittest.main()
