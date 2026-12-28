"""F1 activation preparation: settlement reconciliation, worker, Kite fetcher, provider, engine wiring.

Synthetic data and fakes only; PostgreSQL behaviour is covered by tests/test_f1_migration_012_pg.py
against a disposable cluster.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, time as dtime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.settlement.kite_fetcher import KiteHistoricalFetcher
from src.settlement.lifecycle import (
    KIND_HISTORICAL,
    KIND_LEGACY,
    KIND_LIVE,
    STATE_CORRECTED,
    STATE_PROVISIONAL,
    STATE_SETTLED,
    STATE_SETTLEMENT_PENDING,
    STATE_SETTLEMENT_UNSTABLE,
    CandleKey,
    Ohlc,
)
from src.settlement.canonical import (
    STATUS_CANONICAL_CONFLICT,
    STATUS_CANONICAL_UNRESOLVED,
    STATUS_MISSING,
    STATUS_OUT_OF_SESSION,
    STATUS_UNVERIFIED,
    CanonicalRow,
    InputCandleStatus,
    resolve_window,
)
from src.settlement.pg import (
    NOT_DEPLOYED,
    BarSettlement,
    PostgresSettlementInputProvider,
    settlement_provider_from_env,
)
from src.settlement.qualification import (
    OUTCOME_QUALIFIED,
    OUTCOME_WAIT,
    UnavailableSettlementProvider,
    qualify_decision,
)
from src.settlement.reconciliation import InMemorySettlementStore, SettlementReconciler, StoredBar
from src.settlement.verifier import SettlementFetchBackoff, SettlementFetchError, SettlementFetchFatal
from src.settlement.worker_cli import (
    EXIT_ERRORS,
    EXIT_OK,
    EXIT_SESSION,
    EXIT_STOPPED,
    run_worker,
)

from tests import isolation

IST = ZoneInfo("Asia/Kolkata")
REPO = Path(__file__).resolve().parents[1]
DAY = datetime(2026, 12, 22, tzinfo=IST)
A = Ohlc("25600.10", "25610.00", "25595.50", "25605.25")
B = Ohlc("25600.10", "25612.00", "25595.50", "25606.00")
C = Ohlc("25601.00", "25611.00", "25596.00", "25604.00")


def setUpModule() -> None:
    isolation.install()


def at(h: int, m: int, s: int = 0) -> datetime:
    return DAY.replace(hour=h, minute=m, second=s)


class Clock:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


class FakeFetcher:
    def __init__(self, truth: dict[str, dict[datetime, Ohlc]]) -> None:
        self.truth = truth
        self.calls: list[tuple[str, datetime, datetime]] = []
        self.raise_exc: BaseException | None = None
        self.omit: set[datetime] = set()

    def fetch(self, symbol, timeframe, start, end):
        self.calls.append((timeframe, start, end))
        if self.raise_exc is not None:
            raise self.raise_exc
        return {t: o for t, o in self.truth[timeframe].items() if start <= t < end and t not in self.omit}


def _setup(bar_value: Ohlc = A, truth_value: Ohlc = A):
    minutes = [at(10, m) for m in range(5)]
    bars = {("NIFTY", "1m"): [StoredBar(t, bar_value, "kite_websocket") for t in minutes],
            ("NIFTY", "5m"): [StoredBar(at(10, 0), bar_value, "kite_websocket")]}
    store = InMemorySettlementStore(bars)
    fetcher = FakeFetcher({"1m": {t: truth_value for t in minutes}, "5m": {at(10, 0): truth_value}})
    clock = Clock(at(10, 7, 10))
    rec = SettlementReconciler(store=store, fetcher=fetcher, clock=clock)
    return store, fetcher, clock, rec


KEY_1M = CandleKey("NIFTY", "1m", at(10, 4))
KEY_5M = CandleKey("NIFTY", "5m", at(10, 0))


class ReconciliationTests(unittest.TestCase):
    def test_two_identical_timed_observations_settle_with_events(self) -> None:
        store, fetcher, clock, rec = _setup()
        r1 = rec.run_cycle()
        self.assertEqual(r1.candidates, 6)
        self.assertEqual(r1.states, {STATE_SETTLEMENT_PENDING: 6})
        self.assertEqual([c[0] for c in fetcher.calls], ["1m", "5m"])
        self.assertEqual(fetcher.calls[1][1], at(10, 0))
        clock.t = at(10, 8, 20)
        r2 = rec.run_cycle()
        self.assertEqual(r2.states, {STATE_SETTLED: 6})
        self.assertEqual(store.settlement[KEY_1M][0], STATE_SETTLED)
        transitions = [(e[1], e[2]) for e in store.events if e[0] == KEY_5M]
        self.assertEqual(transitions, [(None, STATE_SETTLEMENT_PENDING), (STATE_SETTLEMENT_PENDING, STATE_SETTLED)])
        self.assertEqual(store.commits, 2)
        clock.t = at(10, 9, 30)
        fetcher.calls.clear()
        self.assertEqual(rec.run_cycle().changed, 0)
        self.assertEqual(fetcher.calls, [])
        self.assertTrue(rec.all_settled())
        self.assertEqual(len([o for o in store.observations(KEY_1M) if o.kind == KIND_LIVE]), 1)

    def test_young_candles_stay_provisional_and_are_not_fetched(self) -> None:
        store, fetcher, clock, rec = _setup()
        clock.t = at(10, 5, 30)
        r = rec.run_cycle()
        self.assertEqual(r.states, {STATE_PROVISIONAL: 3, STATE_SETTLEMENT_PENDING: 3})
        self.assertEqual(fetcher.calls, [("1m", at(10, 0), at(10, 3))])
        self.assertEqual(rec.verifier.assess(KEY_1M).state, STATE_PROVISIONAL)
        live = [o for o in store.observations(KEY_1M) if o.kind == KIND_LIVE]
        self.assertEqual(len(live), 1)
        self.assertEqual(live[0].source, "market_bars:kite_websocket")

    def test_disagreeing_observations_become_unstable_and_keep_verifying(self) -> None:
        store, fetcher, clock, rec = _setup()
        for i, value in enumerate((A, B, A, B)):
            fetcher.truth["1m"][KEY_1M.bar_time] = value
            clock.t = at(10, 7, 10) + timedelta(seconds=70 * i)
            rec.run_cycle()
        a = rec.verifier.assess(KEY_1M)
        self.assertEqual(a.state, STATE_SETTLEMENT_UNSTABLE)
        self.assertIsNotNone(a.next_observation_due_at)
        hist = [o for o in store.observations(KEY_1M) if o.kind == KIND_HISTORICAL]
        self.assertEqual([o.ohlc for o in hist], [A, B, A, B])

    def test_fetch_failures_are_recorded_and_never_settle(self) -> None:
        store, fetcher, clock, rec = _setup()
        fetcher.raise_exc = SettlementFetchError("boom")
        r = rec.run_cycle()
        self.assertFalse(r.backoff_requested)
        self.assertEqual(len(store.failures(KEY_1M)), 1)
        fetcher.raise_exc = SettlementFetchBackoff("rate")
        clock.t = at(10, 8, 20)
        self.assertTrue(rec.run_cycle().backoff_requested)
        self.assertEqual(rec.verifier.assess(KEY_1M).state, STATE_SETTLEMENT_PENDING)
        self.assertEqual(store.settlement[KEY_1M][4], 2)

    def test_missing_rows_are_failures(self) -> None:
        store, fetcher, clock, rec = _setup()
        fetcher.omit = {KEY_1M.bar_time}
        rec.run_cycle()
        self.assertEqual([f.reason for f in store.failures(KEY_1M)], ["missing_from_response"])

    def test_fatal_session_error_stops_after_recording(self) -> None:
        store, fetcher, clock, rec = _setup()
        fetcher.raise_exc = SettlementFetchFatal("expired")
        with self.assertRaises(SettlementFetchFatal):
            rec.run_cycle()
        self.assertEqual(len(store.failures(KEY_1M)), 1)
        self.assertEqual(store.commits, 1)
        self.assertEqual(len(fetcher.calls), 1)

    def test_late_correction_via_recheck_supersedes_and_preserves_versions(self) -> None:
        store, fetcher, clock, rec = _setup()
        rec.run_cycle()
        clock.t = at(10, 8, 20)
        rec.run_cycle()
        fetcher.truth["1m"][KEY_1M.bar_time] = C
        clock.t = at(15, 50)
        rec.run_cycle()
        self.assertEqual(rec.verifier.assess(KEY_1M).state, STATE_SETTLED)
        rec.run_cycle(recheck_settled=True)
        self.assertEqual(rec.verifier.assess(KEY_1M).state, STATE_CORRECTED)
        self.assertEqual(store.settlement[KEY_1M][0], STATE_CORRECTED)
        clock.t = at(15, 51, 10)
        rec.run_cycle()
        a = rec.verifier.assess(KEY_1M)
        self.assertEqual((a.state, a.settled, a.superseded, a.correction_count), (STATE_SETTLED, C, (A,), 1))
        hist = [o.ohlc for o in store.observations(KEY_1M) if o.kind == KIND_HISTORICAL]
        self.assertEqual(hist, [A, A, C, C])
        states = [e[2] for e in store.events if e[0] == KEY_1M]
        self.assertEqual(states, [STATE_SETTLEMENT_PENDING, STATE_SETTLED, STATE_CORRECTED, STATE_SETTLED])
        unchanged = CandleKey("NIFTY", "1m", at(10, 3))
        self.assertEqual(rec.verifier.assess(unchanged).correction_count, 0)

    def test_market_bars_overwrite_is_versioned_but_never_qualifies(self) -> None:
        store, fetcher, clock, rec = _setup()
        rec.run_cycle()
        store.bars[("NIFTY", "1m")][-1] = StoredBar(KEY_1M.bar_time, B, "kite_historical")
        clock.t = at(10, 8, 20)
        rec.run_cycle()
        snaps = [(o.kind, o.ohlc) for o in store.observations(KEY_1M) if o.kind in (KIND_LIVE, KIND_LEGACY)]
        self.assertEqual(snaps, [(KIND_LIVE, A), (KIND_LEGACY, B)])
        a = rec.verifier.assess(KEY_1M)
        self.assertEqual((a.state, a.settled), (STATE_SETTLED, A))

    def test_repeated_cycle_at_same_instant_does_not_duplicate(self) -> None:
        store, fetcher, clock, rec = _setup()
        rec.run_cycle()
        rec.run_cycle()
        self.assertEqual(len([o for o in store.observations(KEY_1M) if o.kind == KIND_HISTORICAL]), 1)
        self.assertEqual(len(fetcher.calls), 2)

    def test_store_rolls_back_on_unexpected_error(self) -> None:
        store, fetcher, clock, rec = _setup()
        fetcher.raise_exc = KeyboardInterrupt()
        rollbacks = []
        store.rollback = lambda: rollbacks.append(1)
        with self.assertRaises(KeyboardInterrupt):
            rec.run_cycle()
        self.assertEqual((rollbacks, store.commits), ([1], 0))


class _FakeRec:
    def __init__(self, outcomes) -> None:
        self.outcomes = list(outcomes)
        self.rechecks: list[bool] = []

    def run_cycle(self, *, recheck_settled=False):
        self.rechecks.append(recheck_settled)
        out = self.outcomes.pop(0) if self.outcomes else SimpleNamespace(backoff_requested=False, summary=dict)
        if isinstance(out, BaseException):
            raise out
        return out


def _ok(backoff=False):
    return SimpleNamespace(backoff_requested=backoff, summary=dict)


class WorkerLoopTests(unittest.TestCase):
    def _run(self, rec, clock, **kw):
        """Returns the total wait between consecutive cycles (sleeps are taken in short steps)."""
        waits: list[float] = []
        events: list[dict] = []
        pending = [0.0]
        original = rec.run_cycle

        def run_cycle(**kwargs):
            if pending[0]:
                waits.append(pending[0])
                pending[0] = 0.0
            return original(**kwargs)

        def sleep(s):
            self.assertLessEqual(s, 1.0)
            pending[0] += s
            clock.t += timedelta(seconds=s)

        rec.run_cycle = run_cycle
        code = run_worker(rec, clock=clock, sleep=sleep, emit=events.append, interval_seconds=30, **kw)
        if pending[0]:
            waits.append(pending[0])
        return code, waits, events

    def test_session_expiry_stops(self) -> None:
        code, _, events = self._run(_FakeRec([_ok(), SettlementFetchFatal("x")]), Clock(at(10, 0)))
        self.assertEqual(code, EXIT_SESSION)
        self.assertEqual(events[-1]["reason"], "kite_session")

    def test_repeated_errors_stop_with_backoff(self) -> None:
        code, sleeps, _ = self._run(_FakeRec([RuntimeError()] * 3), Clock(at(10, 0)), max_consecutive_errors=3)
        self.assertEqual(code, EXIT_ERRORS)
        self.assertEqual(sleeps, [60, 120])

    def test_rate_limit_backoff_doubles_and_resets(self) -> None:
        rec = _FakeRec([_ok(True), _ok(True), _ok(False), SettlementFetchFatal("x")])
        _, sleeps, _ = self._run(rec, Clock(at(10, 0)))
        self.assertEqual(sleeps, [60, 120, 30])

    def test_window_end_and_single_eod_recheck(self) -> None:
        rec = _FakeRec([])
        code, _, _ = self._run(rec, Clock(at(15, 49)), eod_recheck_at=dtime(15, 50), stop_at=dtime(15, 52))
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(rec.rechecks.count(True), 1)
        self.assertEqual(rec.rechecks[:3], [False, False, True])

    def test_stop_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            isolation.assert_outside_protected(self, Path(tmp))
            stop = Path(tmp) / "STOP"
            stop.write_text("stop")
            code, _, _ = self._run(_FakeRec([]), Clock(at(10, 0)), stop_file=stop)
        self.assertEqual(code, EXIT_STOPPED)


class _Kex:
    class TokenException(Exception):
        pass

    class NetworkException(Exception):
        pass

    class PermissionException(Exception):
        pass


class FakeKite:
    def __init__(self, rows=None, errors=()) -> None:
        self.rows = rows or []
        self.errors = list(errors)
        self.requests: list[tuple] = []

    def historical_data(self, token, from_str, to_str, interval, continuous=False, oi=False):
        self.requests.append((token, from_str, to_str, interval))
        if self.errors:
            raise self.errors.pop(0)
        return self.rows


class KiteFetcherTests(unittest.TestCase):
    def _fetcher(self, kite, now=at(10, 10, 30)):
        return KiteHistoricalFetcher(kite, clock=lambda: now, sleep=lambda s: None, monotonic=lambda: 0.0)

    def test_aligned_inclusive_request_and_complete_rows_only(self) -> None:
        rows = [{"date": at(10, m), "open": 1, "high": 2, "low": 1, "close": 2, "volume": 0} for m in (0, 5, 10)]
        rows.append({"date": at(9, 55), "open": 1, "high": 2, "low": 1, "close": 2})
        kite = FakeKite(rows)
        out = self._fetcher(kite, now=at(10, 12)).fetch("NIFTY", "5m", at(10, 0), at(10, 15))
        self.assertEqual(kite.requests, [(256265, "2026-12-22 10:00:00", "2026-12-22 10:14:59", "5minute")])
        self.assertEqual(sorted(out), [at(10, 0), at(10, 5)])

    def test_error_classification_and_retries(self) -> None:
        with patch.dict(sys.modules, {"kiteconnect": SimpleNamespace(exceptions=_Kex),
                                      "kiteconnect.exceptions": _Kex}):
            kite = FakeKite(errors=[_Kex.TokenException("expired")])
            with self.assertRaises(SettlementFetchFatal):
                self._fetcher(kite).fetch("NIFTY", "1m", at(10, 0), at(10, 5))
            self.assertEqual(len(kite.requests), 1)
            kite = FakeKite(errors=[_Kex.NetworkException("x")] * 3)
            with self.assertRaises(SettlementFetchBackoff):
                self._fetcher(kite).fetch("NIFTY", "1m", at(10, 0), at(10, 5))
            self.assertEqual(len(kite.requests), 3)
            kite = FakeKite(rows=[], errors=[RuntimeError("429 Too Many Requests")])
            self.assertEqual(self._fetcher(kite).fetch("NIFTY", "1m", at(10, 0), at(10, 5)), {})
            kite = FakeKite(errors=[ValueError("bad input")])
            with self.assertRaises(SettlementFetchError) as ctx:
                self._fetcher(kite).fetch("NIFTY", "1m", at(10, 0), at(10, 5))
            self.assertNotIsInstance(ctx.exception, (SettlementFetchBackoff, SettlementFetchFatal))

    def test_unknown_symbol_refused(self) -> None:
        with self.assertRaises(SettlementFetchError):
            self._fetcher(FakeKite()).fetch("BANKNIFTY", "1m", at(10, 0), at(10, 5))


ANCHOR = at(10, 4)
QNOW = at(10, 8)


def _decision():
    return SimpleNamespace(final_decision="QUALIFIED", setup_classification="BULLISH_MOMENTUM_SETUP",
                           risk_status="APPROVED", failed_conditions=(),
                           candle_timestamp_1m=at(10, 7).isoformat(), candle_timestamp_5m=at(10, 0).isoformat())


class _StatusProvider:
    detail = ""

    def __init__(self, override: dict[str, str] | None = None, missing_tf: str | None = None) -> None:
        self.override = override or {}
        self.missing_tf = missing_tf
        self.anchors: dict[str, datetime] = {}

    def assess_inputs(self, timeframe, anchor, count):
        self.anchors[timeframe] = anchor
        if timeframe == self.missing_tf:
            return [InputCandleStatus(anchor, STATUS_MISSING)]
        states = [STATE_SETTLED] * count
        if timeframe in self.override:
            states[0] = self.override[timeframe]
        return [InputCandleStatus(anchor, s, A, A if s == STATE_SETTLED else None, 1 if s == STATE_SETTLED else None)
                for s in states]


class ProviderAndQualificationTests(unittest.TestCase):
    def test_resolve_window_statuses(self) -> None:
        self.assertEqual(resolve_window([], anchor=ANCHOR, timeframe="1m")[0].state, STATUS_MISSING)
        self.assertEqual(resolve_window([CanonicalRow(at(10, 3), A)], anchor=ANCHOR, timeframe="1m")[0].state,
                         STATUS_MISSING)
        rows = [CanonicalRow(ANCHOR, A, state=STATE_SETTLED, settled=B, canonical_version=1, canonical=B),
                CanonicalRow(at(10, 3), A),
                CanonicalRow(at(10, 2), A, state=STATE_SETTLEMENT_UNSTABLE),
                CanonicalRow(at(10, 1), A, state=STATE_SETTLED, settled=A),
                CanonicalRow(at(10, 0), A, state=STATE_SETTLED, settled=A, canonical_version=1, canonical=B)]
        states = [s.state for s in resolve_window(rows, anchor=ANCHOR, timeframe="1m")]
        self.assertEqual(states, [STATE_SETTLED, STATUS_UNVERIFIED, STATE_SETTLEMENT_UNSTABLE,
                                  STATUS_CANONICAL_UNRESOLVED, STATUS_CANONICAL_CONFLICT])

    def test_input_windows_are_aligned_to_the_5m_anchor(self) -> None:
        p = _StatusProvider()
        qualify_decision(_decision(), provider=p, now=QNOW)
        self.assertEqual(p.anchors, {"5m": at(10, 0), "1m": at(10, 4)})

    def test_every_non_settled_input_blocks_qualification(self) -> None:
        self.assertEqual(qualify_decision(_decision(), provider=_StatusProvider(), now=QNOW).outcome,
                         OUTCOME_QUALIFIED)
        for bad in (STATE_PROVISIONAL, STATE_SETTLEMENT_PENDING, STATE_SETTLEMENT_UNSTABLE, STATE_CORRECTED,
                    STATUS_UNVERIFIED, STATUS_CANONICAL_UNRESOLVED, STATUS_CANONICAL_CONFLICT, STATUS_MISSING,
                    STATUS_OUT_OF_SESSION):
            for tf in ("1m", "5m"):
                r = qualify_decision(_decision(), provider=_StatusProvider({tf: bad}), now=QNOW)
                self.assertEqual(r.outcome, OUTCOME_WAIT, (tf, bad))
                self.assertFalse(r.to_payload()["executable"])
        for tf in ("1m", "5m"):
            self.assertEqual(qualify_decision(_decision(), provider=_StatusProvider(missing_tf=tf), now=QNOW).outcome,
                             OUTCOME_WAIT)
        unapproved = _decision()
        unapproved.risk_status = "UNAPPROVED"
        self.assertEqual(qualify_decision(unapproved, provider=_StatusProvider(), now=QNOW).outcome, OUTCOME_WAIT)
        stale = qualify_decision(_decision(), provider=_StatusProvider(), now=at(10, 13))
        self.assertEqual(stale.outcome, OUTCOME_WAIT)
        self.assertTrue(any("inputs stale" in r for r in stale.reasons))

    def test_provider_factory_and_unavailable_paths(self) -> None:
        self.assertIsInstance(settlement_provider_from_env({}), UnavailableSettlementProvider)
        # M3 data compliance: persisted Kite bars are never read back for live settlement.
        p = settlement_provider_from_env({"NIFTY_OPS_DSN": "postgresql://x"})
        self.assertIsInstance(p, UnavailableSettlementProvider)

        def boom():
            raise ConnectionError("refused")

        failing = PostgresSettlementInputProvider(boom)
        self.assertIsNone(failing.assess_inputs("1m", ANCHOR, 60))
        self.assertIn("ConnectionError", failing.detail)
        self.assertIsNone(failing.bar_states("1m", ANCHOR, ANCHOR))
        self.assertIsNone(failing.stamp())

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, *a):
                pass

            def fetchone(self):
                return (False, False, False)

        conn = SimpleNamespace(cursor=_Cur, close=lambda: None)
        undeployed = PostgresSettlementInputProvider(lambda: conn)
        self.assertIsNone(undeployed.assess_inputs("1m", ANCHOR, 60))
        self.assertEqual(undeployed.detail, NOT_DEPLOYED)
        r = qualify_decision(_decision(), provider=undeployed, now=QNOW)
        self.assertEqual(r.outcome, OUTCOME_WAIT)
        self.assertTrue(any("migration 012 pending" in x for x in r.reasons))


class EngineWiringTests(unittest.TestCase):
    def test_bars_endpoint_carries_settlement_states_and_stamp_includes_settlement(self) -> None:
        import urllib.request
        from http.server import ThreadingHTTPServer

        from src.desk_ops import live_paper_app_server as srv_mod

        now = datetime.now(IST).replace(second=0, microsecond=0)
        old, young = now - timedelta(minutes=10), now - timedelta(minutes=1)
        bars = [SimpleNamespace(timestamp=t, open=1, high=2, low=1, close=2, volume=0, source="kite_websocket",
                                timeframe="1m") for t in (old, young)]
        res = SimpleNamespace(symbol="NIFTY", timeframe="1m", source="PG", bar_source="x", last_bar_at=young,
                              age_seconds=1, freshness="FRESH", error=None, bars=tuple(bars))

        class _P:
            def bar_settlement(self, tf, start, end):
                return {old: BarSettlement("SUPERSEDED", 2, B)}

            def stamp(self):
                return "stamp-1"

        app = SimpleNamespace(paths=SimpleNamespace(journal=None, desk_config=None), snapshot=lambda: {})
        server = ThreadingHTTPServer(("127.0.0.1", 0), srv_mod.make_handler(app))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with patch.object(srv_mod, "read_ops_completed_bars", return_value=res), \
                 patch.object(srv_mod, "settlement_provider_from_env", return_value=_P()):
                url = f"http://127.0.0.1:{server.server_address[1]}/api/bars?timeframe=1m"
                data = json.loads(urllib.request.urlopen(url, timeout=5).read())
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual([b["settlement_state"] for b in data["bars"]], ["SUPERSEDED", STATE_PROVISIONAL])
        self.assertEqual(data["bars"][0]["canonical_version"], 2)
        self.assertEqual(data["bars"][0]["canonical_ohlc"], [float(p) for p in B.prices()])
        self.assertNotIn("canonical_version", data["bars"][1])
        self.assertEqual(len(data["bars"]), 2)
        src = (REPO / "src" / "desk_ops" / "live_paper_app_server.py").read_text(encoding="utf-8")
        self.assertIn("settlement_provider_from_env().stamp()", src)

    def test_decision_endpoint_and_desktop_use_the_shared_qualification(self) -> None:
        for rel in (("desk_ops", "live_paper_app_server.py"), ("desktop_app", "boundary.py")):
            src = (REPO / "src" / Path(*rel)).read_text(encoding="utf-8")
            self.assertIn("qualify_engine_decision(", src, rel)
            self.assertNotIn("qualify_decision(", src, rel)
            self.assertNotIn("UnavailableSettlementProvider()", src, rel)
        shared = (REPO / "src" / "desk_ops" / "settled_qualification.py").read_text(encoding="utf-8")
        self.assertIn("settlement_provider_from_env()", shared)


class SafetyBoundaryTests(unittest.TestCase):
    def test_no_paper_or_execution_module_consumes_decisions(self) -> None:
        forbidden = ("src.desk_ops.trade_decision_engine", "src.settlement")
        for pkg in ("paper_trading", "options_paper", "execution", "options_engine"):
            for path in (REPO / "src" / pkg).rglob("*.py"):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                for node in ast.walk(tree):
                    names = []
                    if isinstance(node, ast.ImportFrom) and node.module:
                        names = [node.module]
                    elif isinstance(node, ast.Import):
                        names = [a.name for a in node.names]
                    for n in names:
                        self.assertFalse(n.startswith(forbidden), f"{path} imports {n}")

    def test_engine_does_not_import_worker_or_kite_fetcher_and_collector_imports_nothing(self) -> None:
        code = (
            "import sys, importlib\n"
            "importlib.import_module('src.desk_ops.paper_engine_service')\n"
            "print(sorted(m for m in sys.modules if m.startswith('src.settlement')))\n"
        )
        out = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-500:])
        mods = out.stdout.strip().splitlines()[-1]
        self.assertNotIn("worker_cli", mods)
        self.assertNotIn("kite_fetcher", mods)

    def test_gates_unchanged(self) -> None:
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
