"""F1 pre-activation closure: canonical-candle policy, lifecycle hardening, aligned qualification windows,
canonical re-evaluation by the engine, worker hardening, and API/desktop consistency.

Synthetic data and fakes only. PostgreSQL behaviour (migration 013, versions, locks, restart) is covered
by tests/test_f1_migration_012_pg.py against a disposable cluster.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.settlement.canonical import (
    DISPLAY_SUPERSEDED,
    REASON_INITIAL,
    REASON_LATE_CORRECTION,
    STATUS_CANONICAL_UNRESOLVED,
    STATUS_MISSING,
    STATUS_OUT_OF_SESSION,
    CanonicalRow,
    InputCandleStatus,
    canonical_bars,
    display_state_for,
    next_canonical_version,
    resolve_window,
    window_gaps,
)
from src.settlement.lifecycle import (
    KIND_HISTORICAL,
    STATE_CORRECTED,
    STATE_PROVISIONAL,
    STATE_SETTLED,
    STATE_SETTLEMENT_PENDING,
    STATE_SETTLEMENT_UNSTABLE,
    CandleKey,
    CandleObservation,
    Ohlc,
    assess_candle,
)
from src.settlement.qualification import (
    OUTCOME_NO_OPPORTUNITY,
    OUTCOME_QUALIFIED,
    OUTCOME_WAIT,
    PaperQualificationError,
    assert_paper_eligible,
    qualify_decision,
)
from src.settlement.reconciliation import InMemorySettlementStore, SettlementReconciler, StoredBar
from src.settlement.verifier import SettlementFetchBackoff

from tests import isolation

IST = ZoneInfo("Asia/Kolkata")
DAY = datetime(2026, 12, 22, tzinfo=IST)   # Tuesday
PREV = datetime(2026, 12, 21, tzinfo=IST)  # Monday
A = Ohlc("25600.10", "25610.00", "25595.50", "25605.25")
B = Ohlc("25600.10", "25612.00", "25595.50", "25606.00")
C = Ohlc("25601.00", "25611.00", "25596.00", "25604.00")


def setUpModule() -> None:
    isolation.install()


def at(h: int, m: int, s: int = 0, day: datetime = DAY) -> datetime:
    return day.replace(hour=h, minute=m, second=s)


def hist(key: CandleKey, ohlc: Ohlc, age_s: float) -> CandleObservation:
    return CandleObservation(key, ohlc, key.close_time + timedelta(seconds=age_s), "kite_historical", KIND_HISTORICAL)


KEY = CandleKey("NIFTY", "1m", at(10, 0))
LATER = KEY.close_time + timedelta(hours=2)


class LifecyclePolicyTests(unittest.TestCase):
    def test_price_normalisation_matches_numeric_18_6(self) -> None:
        self.assertEqual(Ohlc(25600.1, 25610, 25595.5, 25605.25).prices(), A.prices())
        self.assertEqual(Ohlc("1.0000005", "2", "1", "1").open, Decimal("1.000001"))
        self.assertEqual(Ohlc("25600.100000", "25610", "25595.5", "25605.250").prices(), A.prices())

    def test_provisional_pending_settled_and_spacing(self) -> None:
        self.assertEqual(assess_candle(KEY, (), now=KEY.close_time + timedelta(seconds=60)).state, STATE_PROVISIONAL)
        self.assertEqual(assess_candle(KEY, (hist(KEY, A, 119), hist(KEY, A, 200)), now=LATER).state,
                         STATE_SETTLEMENT_PENDING)  # the 119s observation is too young to count
        self.assertEqual(assess_candle(KEY, (hist(KEY, A, 130), hist(KEY, A, 189)), now=LATER).state,
                         STATE_SETTLEMENT_PENDING)  # 59s apart: below the 60s gap
        settled = assess_candle(KEY, (hist(KEY, A, 130), hist(KEY, A, 190)), now=LATER)
        self.assertEqual((settled.state, settled.settled), (STATE_SETTLED, A))

    def test_one_confirmed_late_correction_resettles_without_instability(self) -> None:
        obs = [hist(KEY, A, 130), hist(KEY, A, 190), hist(KEY, B, 3600)]
        self.assertEqual(assess_candle(KEY, obs, now=LATER).state, STATE_CORRECTED)
        a = assess_candle(KEY, obs + [hist(KEY, B, 3660)], now=LATER)
        self.assertEqual((a.state, a.settled, a.correction_count, a.superseded), (STATE_SETTLED, B, 1, (A,)))

    def test_oscillation_after_settlement_becomes_unstable(self) -> None:
        obs = [hist(KEY, A, 130), hist(KEY, A, 190), hist(KEY, B, 400), hist(KEY, A, 500), hist(KEY, B, 600)]
        a = assess_candle(KEY, obs, now=LATER)
        self.assertEqual(a.state, STATE_SETTLEMENT_UNSTABLE)
        self.assertIn("after settlement", a.reason)
        self.assertFalse(a.eligible_for_qualification)

    def test_disagreement_before_settlement_is_unstable(self) -> None:
        obs = [hist(KEY, A, 130), hist(KEY, B, 200), hist(KEY, C, 300), hist(KEY, A, 400)]
        self.assertEqual(assess_candle(KEY, obs, now=LATER).state, STATE_SETTLEMENT_UNSTABLE)


class CanonicalVersionTests(unittest.TestCase):
    def test_versions_are_numbered_and_supersede(self) -> None:
        settled_a = assess_candle(KEY, (hist(KEY, A, 130), hist(KEY, A, 190)), now=LATER)
        pending = assess_candle(KEY, (hist(KEY, A, 130),), now=LATER)
        self.assertIsNone(next_canonical_version(pending, None, now=LATER))
        v1 = next_canonical_version(settled_a, None, now=LATER, raw=C, raw_source="kite_websocket")
        self.assertEqual((v1.version, v1.reason, v1.supersedes, v1.ohlc, v1.raw), (1, REASON_INITIAL, None, A, C))
        self.assertIsNone(next_canonical_version(settled_a, v1, now=LATER))
        settled_b = assess_candle(
            KEY, (hist(KEY, A, 130), hist(KEY, A, 190), hist(KEY, B, 3600), hist(KEY, B, 3660)), now=LATER)
        v2 = next_canonical_version(settled_b, v1, now=LATER)
        self.assertEqual((v2.version, v2.reason, v2.supersedes, v2.ohlc), (2, REASON_LATE_CORRECTION, 1, B))


class _Fetcher:
    """Serves a configurable historical value per candle; records calls."""

    def __init__(self, values: dict[datetime, Ohlc]) -> None:
        self.values = values
        self.calls: list[tuple] = []
        self.raise_exc: BaseException | None = None

    def fetch(self, symbol, timeframe, start, end):
        self.calls.append((timeframe, start, end))
        if self.raise_exc is not None:
            raise self.raise_exc
        return {t: v for t, v in self.values.items() if start <= t < end and timeframe == "1m"}


class _Clock:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


def _reconciler(raw: Ohlc = C, hist_value: Ohlc = A, canonical_enabled: bool = True):
    bar_time = at(10, 0)
    store = InMemorySettlementStore({("NIFTY", "1m"): [StoredBar(bar_time, raw, "kite_websocket")]},
                                    canonical_enabled=canonical_enabled)
    fetcher = _Fetcher({bar_time: hist_value})
    clock = _Clock(at(10, 1, 0) + timedelta(seconds=125))
    rec = SettlementReconciler(store=store, fetcher=fetcher, clock=clock, windows={"1m": 10})
    return store, fetcher, clock, rec


def _cycles(rec, clock, n: int, step_s: int = 61, **kw) -> None:
    for _ in range(n):
        rec.run_cycle(**kw)
        clock.t += timedelta(seconds=step_s)


class ReconcilerCanonicalTests(unittest.TestCase):
    def test_settlement_creates_version_one_with_raw_audit(self) -> None:
        store, _, clock, rec = _reconciler()
        _cycles(rec, clock, 2)
        versions = store.versions[KEY]
        self.assertEqual([(v.version, v.ohlc, v.raw, v.raw_source) for v in versions], [(1, A, C, "kite_websocket")])
        self.assertEqual(rec.verifier.assess(KEY).state, STATE_SETTLED)

    def test_late_correction_appends_version_two_and_preserves_history(self) -> None:
        store, fetcher, clock, rec = _reconciler()
        _cycles(rec, clock, 2)
        fetcher.values[at(10, 0)] = B
        clock.t += timedelta(hours=1)
        rec.run_cycle(recheck_settled=True)
        self.assertEqual(rec.verifier.assess(KEY).state, STATE_CORRECTED)
        self.assertEqual(len(store.versions[KEY]), 1)  # an unconfirmed change never becomes canonical
        clock.t += timedelta(seconds=61)
        rec.run_cycle()
        self.assertEqual([(v.version, v.ohlc, v.supersedes) for v in store.versions[KEY]], [(1, A, None), (2, B, 1)])
        hist_obs = [o.ohlc for o in store.observations(KEY) if o.kind == KIND_HISTORICAL]
        self.assertEqual(hist_obs, [A, A, B, B])
        self.assertEqual([e[2] for e in store.events], [STATE_SETTLEMENT_PENDING, STATE_SETTLED, STATE_CORRECTED,
                                                        STATE_SETTLED])

    def test_versions_backfilled_when_canonical_schema_arrives_later(self) -> None:
        store, _, clock, rec = _reconciler(canonical_enabled=False)
        _cycles(rec, clock, 2)
        self.assertEqual(store.versions, {})
        store.canonical_enabled = True
        rec.run_cycle()
        self.assertEqual([v.version for v in store.versions[KEY]], [1])
        rec.run_cycle()
        self.assertEqual(len(store.versions[KEY]), 1)

    def test_failed_fetches_never_settle_or_version(self) -> None:
        store, fetcher, clock, rec = _reconciler()
        fetcher.raise_exc = SettlementFetchBackoff("429")
        _cycles(rec, clock, 4)
        self.assertEqual(rec.verifier.assess(KEY).state, STATE_SETTLEMENT_PENDING)
        self.assertEqual(len(store.failures(KEY)), 4)
        self.assertEqual(store.versions, {})

    def test_observation_time_is_request_start(self) -> None:
        store, fetcher, clock, rec = _reconciler()
        started = clock.t
        fetcher.last_request_started_at = started + timedelta(seconds=3)
        original = fetcher.fetch

        def slow_fetch(*args):
            clock.t += timedelta(seconds=5)
            return original(*args)

        fetcher.fetch = slow_fetch
        rec.run_cycle()
        obs = [o for o in store.observations(KEY) if o.kind == KIND_HISTORICAL]
        self.assertEqual(obs[0].observed_at, started + timedelta(seconds=3))


def _session_times(tf: str, end: datetime, n: int) -> list[datetime]:
    from src.market_data.session import session_bar_times

    out: list[datetime] = []
    day = end.date()
    while len(out) < n:
        out.extend(t for t in reversed(session_bar_times(day, timeframe=tf)) if t <= end)
        day -= timedelta(days=1)
    return out[:n]  # newest first


class WindowResolutionTests(unittest.TestCase):
    def test_contiguous_windows_across_sessions(self) -> None:
        for tf, end in (("1m", at(9, 30)), ("5m", at(10, 0))):
            times = _session_times(tf, end, 60)
            self.assertEqual(window_gaps(times, tf), ([], []), tf)
            self.assertLess(times[-1], at(9, 15))  # the window reaches into the previous session

    def test_gaps_and_out_of_session_candles_are_reported(self) -> None:
        times = [t for t in _session_times("1m", at(9, 30), 60) if t != at(9, 20)]
        self.assertEqual(window_gaps(times, "1m"), ([at(9, 20)], []))
        no_last = [t for t in _session_times("1m", at(9, 20), 30) if t != at(15, 29, day=PREV)]
        self.assertEqual(window_gaps(no_last, "1m")[0], [at(15, 29, day=PREV)])
        odd = [at(9, 16), at(9, 15), at(15, 30, day=PREV), at(15, 29, day=PREV)]
        self.assertEqual(window_gaps(odd, "1m"), ([], [at(15, 30, day=PREV)]))

    def test_resolve_window_marks_gaps_missing(self) -> None:
        times = [t for t in _session_times("1m", at(10, 4), 61) if t != at(10, 1)][:60]
        rows = [CanonicalRow(t, A, state=STATE_SETTLED, settled=A, canonical_version=1, canonical=A) for t in times]
        statuses = resolve_window(rows, anchor=at(10, 4), timeframe="1m")
        self.assertEqual([s.bar_time for s in statuses if s.state == STATUS_MISSING], [at(10, 1)])
        odd = rows[:1] + [CanonicalRow(at(15, 30, day=PREV), A, state=STATE_SETTLED, settled=A,
                                       canonical_version=1, canonical=A)]
        self.assertIn(STATUS_OUT_OF_SESSION, [s.state for s in resolve_window(odd, anchor=at(10, 4), timeframe="1m")])

    def test_display_states(self) -> None:
        self.assertIsNone(display_state_for(CanonicalRow(at(10, 0), A)))
        self.assertEqual(display_state_for(CanonicalRow(at(10, 0), A, state=STATE_SETTLED, settled=A,
                                                        canonical_version=1, canonical=A)), STATE_SETTLED)
        self.assertEqual(display_state_for(CanonicalRow(at(10, 0), C, state=STATE_SETTLED, settled=A,
                                                        canonical_version=1, canonical=A)), DISPLAY_SUPERSEDED)
        self.assertEqual(display_state_for(CanonicalRow(at(10, 0), C, state=STATE_SETTLED, settled=A)),
                         DISPLAY_SUPERSEDED)  # 013 not deployed: compared with the settled value
        self.assertEqual(display_state_for(CanonicalRow(at(10, 0), C, state=STATE_CORRECTED, settled=A,
                                                        canonical_version=1, canonical=A)), STATE_CORRECTED)


ANCHOR_5M = at(10, 0)
QNOW = at(10, 8)


def _decision(final="QUALIFIED", setup="BULLISH_MOMENTUM_SETUP"):
    return SimpleNamespace(final_decision=final, setup_classification=setup, risk_status="APPROVED",
                           failed_conditions=(), candle_timestamp_1m=at(10, 7).isoformat(),
                           candle_timestamp_5m=ANCHOR_5M.isoformat())


class _CanonicalProvider:
    """60 contiguous canonical candles per timeframe; `corrected` newest candles have raw C vs canonical B."""

    symbol, exchange = "NIFTY", "NSE"

    def __init__(self, corrected: int = 0, versions: bool = True) -> None:
        self.corrected = corrected
        self.versions = versions
        self.detail = "" if versions else "canonical candle versions not deployed (migration 013 pending)"

    def assess_inputs(self, timeframe, anchor, count):
        rows = []
        for i, t in enumerate(_session_times(timeframe, anchor, count)):
            canonical = B if i < self.corrected else A
            raw = C if i < self.corrected else A
            rows.append(CanonicalRow(t, raw, state=STATE_SETTLED, settled=canonical,
                                     canonical_version=1 if self.versions else None,
                                     canonical=canonical if self.versions else None))
        return resolve_window(rows, anchor=anchor, timeframe=timeframe, versions_available=self.versions)


class _Evaluator:
    def __init__(self, final="QUALIFIED", setup="BULLISH_MOMENTUM_SETUP", anchor=ANCHOR_5M, exc=None) -> None:
        self.final, self.setup, self.anchor, self.exc = final, setup, anchor, exc
        self.windows = None

    def __call__(self, bars_1m, bars_5m):
        self.windows = (bars_1m, bars_5m)
        if self.exc:
            raise self.exc
        dec = SimpleNamespace(final_decision=self.final, setup_classification=self.setup, risk_status="APPROVED",
                              candle_timestamp_5m=self.anchor.isoformat())
        intel = SimpleNamespace(last_close=str(bars_5m[-1].close), support="25500", resistance="25700")
        return dec, intel


class CanonicalQualificationTests(unittest.TestCase):
    def test_raw_equal_to_canonical_qualifies_and_confirms(self) -> None:
        ev = _Evaluator()
        r = qualify_decision(_decision(), provider=_CanonicalProvider(), canonical_evaluator=ev, now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_QUALIFIED, r.reasons)
        self.assertTrue(r.canonical.agrees)
        self.assertEqual(r.canonical.corrected_inputs, 0)
        self.assertEqual([len(w) for w in ev.windows], [60, 60])
        self.assertEqual(ev.windows[0][-1].timestamp, at(10, 4))
        self.assertEqual(ev.windows[1][-1].timestamp, ANCHOR_5M)
        assert_paper_eligible(r)

    def test_mismatch_without_canonical_reevaluation_fails_closed(self) -> None:
        r = qualify_decision(_decision(), provider=_CanonicalProvider(corrected=3), now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_WAIT)
        self.assertTrue(any(x.startswith("VALUE_MISMATCH") for x in r.reasons), r.reasons)
        self.assertEqual(qualify_decision(_decision(), provider=_CanonicalProvider(), now=QNOW).outcome,
                         OUTCOME_QUALIFIED)

    def test_corrected_inputs_qualify_only_on_agreeing_canonical_decision(self) -> None:
        ev = _Evaluator()
        r = qualify_decision(_decision(), provider=_CanonicalProvider(corrected=3), canonical_evaluator=ev, now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_QUALIFIED, r.reasons)
        self.assertEqual(r.canonical.corrected_inputs, 6)
        self.assertEqual(ev.windows[1][-1].close, B.close)  # the engine saw the canonical value, not raw C
        self.assertEqual(ev.windows[1][-1].source, "canonical_v1")
        self.assertEqual(dict(r.to_payload()["plan"])["label"], "CANONICAL (verified inputs)")
        payload = r.to_payload()
        self.assertTrue(all("3 stored candle(s) differ from their canonical version" in i for i in payload["inputs"]))
        self.assertEqual((payload["canonical"]["agrees"], payload["executable"]), (True, False))

    def test_disagreeing_failing_or_misaligned_reevaluation_blocks(self) -> None:
        for ev, text in ((_Evaluator(final="WAIT"), "canonical re-evaluation differs"),
                         (_Evaluator(setup="BEARISH_MOMENTUM_SETUP"), "canonical re-evaluation differs"),
                         (_Evaluator(anchor=at(10, 5)), "canonical re-evaluation differs"),
                         (_Evaluator(exc=ValueError("x")), "canonical re-evaluation failed")):
            r = qualify_decision(_decision(), provider=_CanonicalProvider(corrected=2), canonical_evaluator=ev,
                                 now=QNOW)
            self.assertEqual(r.outcome, OUTCOME_WAIT, text)
            self.assertTrue(any(text in x for x in r.reasons), r.reasons)
            with self.assertRaises(PaperQualificationError):
                assert_paper_eligible(r)

    def test_missing_canonical_versions_fail_closed(self) -> None:
        r = qualify_decision(_decision(), provider=_CanonicalProvider(versions=False), canonical_evaluator=_Evaluator(),
                             now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_WAIT)
        self.assertIn(STATUS_CANONICAL_UNRESOLVED, " ".join(r.reasons))
        self.assertIn("migration 013 pending", " ".join(r.reasons))

    def test_provisional_analysis_is_immediate_and_never_waits_for_settlement(self) -> None:
        r = qualify_decision(_decision("WAIT"), provider=_CanonicalProvider(versions=False), now=QNOW)
        self.assertEqual(r.outcome, "POTENTIAL")
        r = qualify_decision(_decision("REJECTED", "NONE"), provider=_CanonicalProvider(), now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_NO_OPPORTUNITY)

    def test_canonical_bars_refuse_ineligible_inputs(self) -> None:
        with self.assertRaises(ValueError):
            canonical_bars([InputCandleStatus(at(10, 0), STATE_SETTLED)], symbol="NIFTY", exchange="NSE",
                           timeframe="1m")


def _market_bars(tf: str, end: datetime, n: int, base: float = 25000.0, drift: float = 4.0):
    from src.market_data.models import MarketBar

    out = []
    for i, t in enumerate(reversed(_session_times(tf, end, n))):
        o = Decimal(str(base + drift * i))
        out.append(MarketBar(symbol="NIFTY", exchange="NSE", timeframe=tf, timestamp=t, open=o,
                             high=o + Decimal("6"), low=o - Decimal("2"), close=o + Decimal("4"), volume=0,
                             source="kite_websocket", is_complete=True, volume_status="UNAVAILABLE"))
    return tuple(out)


class EngineCanonicalEvaluationTests(unittest.TestCase):
    """The canonical evaluator runs the real engine functions and writes nothing."""

    def setUp(self) -> None:
        from src.desk_ops.trade_decision_engine import RiskEvaluationResult

        self.risk = RiskEvaluationResult(status="APPROVED", profile_id="SYNTH", passed_checks=("synthetic",),
                                         failed_checks=(), summary="synthetic")

    def _evaluate(self, bars_1m, bars_5m):
        from src.desk_ops.settled_qualification import canonical_evaluator

        with patch("src.desk_ops.trade_decision_engine.evaluate_risk_constraints", return_value=self.risk), \
             patch("src.desk_ops.nifty_intelligence.record_analysis_history",
                   side_effect=AssertionError("canonical evaluation must not persist")):
            return canonical_evaluator(now=QNOW, desk_config_path=None)(bars_1m, bars_5m)

    def test_identical_windows_reproduce_the_engine_decision(self) -> None:
        from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence
        from src.desk_ops.settled_qualification import canonical_bars_result
        from src.desk_ops.trade_decision_engine import evaluate_trade_decision

        b1, b5 = _market_bars("1m", at(10, 4), 60), _market_bars("5m", ANCHOR_5M, 60)
        intel = evaluate_live_nifty_intelligence(
            bars_1m_result=canonical_bars_result("1m", b1, QNOW), bars_5m_result=canonical_bars_result("5m", b5, QNOW),
            now=QNOW, record_history=False)
        raw = evaluate_trade_decision(intel, risk=self.risk, now=QNOW)
        cdec, cintel = self._evaluate(b1, b5)
        self.assertEqual((cdec.final_decision, cdec.setup_classification, cdec.candle_timestamp_5m),
                         (raw.final_decision, raw.setup_classification, raw.candle_timestamp_5m))
        self.assertEqual(cintel.last_close, intel.last_close)
        self.assertEqual(datetime.fromisoformat(cdec.candle_timestamp_5m), ANCHOR_5M)

    def test_indicators_use_the_canonical_value(self) -> None:
        b1, b5 = _market_bars("1m", at(10, 4), 60), _market_bars("5m", ANCHOR_5M, 60)
        corrected = b5[:-1] + (replace(b5[-1], close=b5[-1].close + Decimal("1.5")),)
        _, intel = self._evaluate(b1, corrected)
        self.assertEqual(Decimal(intel.last_close), corrected[-1].close)
        self.assertEqual(intel.freshness_5m, "FRESH")


class ConsistencyTests(unittest.TestCase):
    def test_remote_and_local_qualification_views_match(self) -> None:
        from src.desktop_app.boundary import qualification_view_from_payload

        r = qualify_decision(_decision(), provider=_CanonicalProvider(corrected=2), canonical_evaluator=_Evaluator(),
                             now=QNOW)
        local = qualification_view_from_payload(r.to_payload())
        remote = qualification_view_from_payload(json.loads(json.dumps(r.to_payload())))
        self.assertEqual(local, remote)
        self.assertIn("agrees", local.canonical)
        self.assertFalse(local.executable)

    def test_remote_and_local_bars_carry_the_same_canonical_annotation(self) -> None:
        from src.desktop_app.models import CompletedBarItem
        from src.desktop_app.remote_boundary import RemoteDeskEngineBoundary
        from src.settlement.display import annotate_bar_states
        from src.settlement.pg import BarSettlement

        t = at(10, 0)
        item = CompletedBarItem(timestamp=t.isoformat(), open=float(C.open), high=float(C.high), low=float(C.low),
                                close=float(C.close), volume=0, source="kite_websocket", timeframe="1m")
        local = annotate_bar_states([item], now=QNOW, known_states={t: BarSettlement(DISPLAY_SUPERSEDED, 2, B)})[0]
        payload = {"symbol": "NIFTY", "timeframe": "1m", "bars": [{
            "timestamp": t.isoformat(), "open": float(C.open), "high": float(C.high), "low": float(C.low),
            "close": float(C.close), "volume": 0, "source": "kite_websocket", "timeframe": "1m",
            "settlement_state": DISPLAY_SUPERSEDED, "settlement_age_s": local.settlement_age_s,
            "canonical_version": 2, "canonical_ohlc": [float(p) for p in B.prices()]}]}
        remote_boundary = RemoteDeskEngineBoundary("http://127.0.0.1:1", local_boundary=SimpleNamespace(),
                                                   now_fn=lambda: QNOW)
        remote_boundary._request_json = lambda method, path: (200, payload)  # type: ignore[method-assign]
        remote = remote_boundary.read_completed_bars("1m").bars[0]
        self.assertEqual(remote, local)
        self.assertEqual(local.canonical_version, 2)

    def test_chart_status_line_names_the_canonical_value(self) -> None:
        from src.desktop_app.models import CompletedBarItem
        from src.qorvex_ui.widgets import _settlement_suffix

        bar = CompletedBarItem(timestamp=at(10, 0).isoformat(), open=1, high=2, low=1, close=2, volume=0,
                               source="x", timeframe="1m", settlement_state=DISPLAY_SUPERSEDED,
                               canonical_version=2, canonical_ohlc=(25600.1, 25612.0, 25595.5, 25606.0))
        self.assertIn("canonical v2", _settlement_suffix(bar))
        self.assertIn("C:25606.00", _settlement_suffix(bar))


class WorkerHardeningTests(unittest.TestCase):
    def test_stop_file_interrupts_a_long_wait(self) -> None:
        from src.settlement.worker_cli import EXIT_STOPPED, run_worker

        with tempfile.TemporaryDirectory() as tmp:
            isolation.assert_outside_protected(self, Path(tmp))
            stop = Path(tmp) / "STOP"
            clock = _Clock(at(10, 0))
            slept: list[float] = []

            class _Rec:
                def run_cycle(self, **kw):
                    return SimpleNamespace(backoff_requested=False, summary=dict)

            def sleep(s):
                slept.append(s)
                clock.t += timedelta(seconds=s)
                if len(slept) == 3:
                    stop.write_text("stop", encoding="utf-8")

            code = run_worker(_Rec(), clock=clock, sleep=sleep, interval_seconds=300, stop_file=stop,
                              emit=lambda e: None)
        self.assertEqual(code, EXIT_STOPPED)
        self.assertLessEqual(sum(slept), 4.0)

    def test_keyboard_interrupt_stops_cleanly(self) -> None:
        from src.settlement.worker_cli import EXIT_STOPPED, run_worker

        class _Rec:
            def run_cycle(self, **kw):
                raise KeyboardInterrupt

        events: list[dict] = []
        code = run_worker(_Rec(), clock=_Clock(at(10, 0)), sleep=lambda s: None, emit=events.append)
        self.assertEqual((code, events[-1]["reason"]), (EXIT_STOPPED, "interrupted"))

    def test_lost_connection_reconnects_and_lost_lock_stops(self) -> None:
        from src.settlement.pg import SettlementLockLost
        from src.settlement.worker_cli import EXIT_LOCKED, EXIT_SESSION, run_worker
        from src.settlement.verifier import SettlementFetchFatal

        class _Rec:
            def __init__(self, recover_result):
                self.calls = 0
                self.recover_result = recover_result

            def run_cycle(self, **kw):
                self.calls += 1
                if self.calls == 1:
                    raise ConnectionError("server closed the connection")
                raise SettlementFetchFatal("stop test")

            def recover(self):
                if isinstance(self.recover_result, BaseException):
                    raise self.recover_result
                return self.recover_result

        events: list[dict] = []
        code = run_worker(_Rec(True), clock=_Clock(at(10, 0)), sleep=lambda s: None, emit=events.append)
        self.assertEqual(code, EXIT_SESSION)
        self.assertIn("reconnected", [e["event"] for e in events])
        events.clear()
        code = run_worker(_Rec(SettlementLockLost("taken")), clock=_Clock(at(10, 0)), sleep=lambda s: None,
                          emit=events.append)
        self.assertEqual((code, events[-1]["reason"]), (EXIT_LOCKED, "lock_lost"))

    def test_worker_has_no_order_or_broker_mutation_path(self) -> None:
        import ast

        repo = Path(__file__).resolve().parents[1]
        banned_calls = {"place_order", "modify_order", "cancel_order", "exit_order", "place_gtt", "modify_gtt",
                        "delete_gtt", "convert_position"}
        for path in (repo / "src" / "settlement").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, banned_calls, f"{path.name} references {node.attr}")
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mod = getattr(node, "module", None) or ""
                    names = [mod] + [a.name for a in node.names]
                    for n in names:
                        self.assertFalse(str(n).startswith(("src.execution", "src.paper_trading", "src.options_paper")),
                                         f"{path.name} imports {n}")

    def test_gates_unchanged(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
