"""F1-B settlement lifecycle, policy and verifier. Synthetic data and temporary files only."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.settlement import (
    DEFAULT_POLICY,
    KIND_HISTORICAL,
    KIND_LIVE,
    STATE_CORRECTED,
    STATE_PROVISIONAL,
    STATE_SETTLED,
    STATE_SETTLEMENT_PENDING,
    STATE_SETTLEMENT_UNSTABLE,
    CandleKey,
    CandleObservation,
    InMemoryObservationStore,
    Ohlc,
    SettlementPolicy,
    SettlementVerifier,
    assess_candle,
    derive_5m_from_settled_1m,
    load_settlement_policy,
)
from src.settlement.policy import STATUS_APPROVED, STATUS_DEFAULT, STATUS_INVALID, STATUS_UNAPPROVED, SettlementPolicyError

from tests import isolation

IST = ZoneInfo("Asia/Kolkata")
REPO = Path(__file__).resolve().parents[1]
BAR = datetime(2026, 12, 22, 10, 0, tzinfo=IST)
KEY = CandleKey("NIFTY", "1m", BAR)
CLOSE = KEY.close_time
A = Ohlc("25600.10", "25610.00", "25595.50", "25605.25")
B = Ohlc("25600.10", "25610.00", "25595.50", "25606.40")
C = Ohlc("25600.10", "25611.00", "25595.50", "25607.00")


def setUpModule() -> None:
    isolation.install()


def hist(ohlc: Ohlc, age_s: float, key: CandleKey = KEY) -> CandleObservation:
    return CandleObservation(key, ohlc, key.close_time + timedelta(seconds=age_s), "kite_historical", KIND_HISTORICAL)


def live(ohlc: Ohlc, age_s: float = 0.5, key: CandleKey = KEY) -> CandleObservation:
    return CandleObservation(key, ohlc, key.close_time + timedelta(seconds=age_s), "kite_websocket", KIND_LIVE)


def at(age_s: float, key: CandleKey = KEY) -> datetime:
    return key.close_time + timedelta(seconds=age_s)


class Clock:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t

    def to_age(self, age_s: float, key: CandleKey = KEY) -> None:
        self.t = key.close_time + timedelta(seconds=age_s)


class FakeFetcher:
    """Returns scripted values per call; can fail or omit candles."""

    def __init__(self, script):
        self.script = list(script)
        self.calls: list[tuple] = []

    def fetch(self, symbol, timeframe, start, end):
        self.calls.append((symbol, timeframe, start, end))
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class LifecycleTests(unittest.TestCase):
    def test_live_candle_displays_immediately_as_provisional(self) -> None:
        a = assess_candle(KEY, [live(A)], now=at(1))
        self.assertEqual(a.state, STATE_PROVISIONAL)
        self.assertEqual(a.display, A)
        self.assertEqual(a.display_kind, KIND_LIVE)
        self.assertFalse(a.eligible_for_qualification)

    def test_identical_observations_before_min_age_do_not_settle(self) -> None:
        a = assess_candle(KEY, [hist(A, 10), hist(A, 80)], now=at(100))
        self.assertEqual(a.state, STATE_PROVISIONAL)
        a = assess_candle(KEY, [hist(A, 10), hist(A, 80)], now=at(200))
        self.assertEqual(a.state, STATE_SETTLEMENT_PENDING)
        self.assertEqual(a.qualifying_observations, 0)

    def test_two_identical_qualifying_observations_settle(self) -> None:
        a = assess_candle(KEY, [live(B), hist(A, 125), hist(A, 190)], now=at(200))
        self.assertEqual(a.state, STATE_SETTLED)
        self.assertEqual(a.settled, A)
        self.assertTrue(a.eligible_for_qualification)
        self.assertIsNone(a.next_observation_due_at)
        self.assertEqual(a.first_settled_at, at(190))

    def test_observations_closer_than_min_gap_do_not_confirm(self) -> None:
        a = assess_candle(KEY, [hist(A, 125), hist(A, 150)], now=at(160))
        self.assertEqual(a.state, STATE_SETTLEMENT_PENDING)
        self.assertEqual(a.next_observation_due_at, at(185))
        a = assess_candle(KEY, [hist(A, 125), hist(A, 150), hist(A, 186)], now=at(190))
        self.assertEqual(a.state, STATE_SETTLED)

    def test_live_observations_never_count(self) -> None:
        a = assess_candle(KEY, [live(A, 130), live(A, 200), hist(A, 125)], now=at(260))
        self.assertEqual(a.state, STATE_SETTLEMENT_PENDING)

    def test_unstable_then_settles_when_values_agree(self) -> None:
        obs = [hist(A, 120), hist(B, 180), hist(A, 240), hist(C, 300)]
        a = assess_candle(KEY, obs, now=at(310))
        self.assertEqual(a.state, STATE_SETTLEMENT_UNSTABLE)
        self.assertEqual(a.disagreement_count, 3)
        a = assess_candle(KEY, obs + [hist(C, 360)], now=at(370))
        self.assertEqual(a.state, STATE_SETTLED)
        self.assertEqual(a.settled, C)

    def test_late_correction_preserves_previous_version(self) -> None:
        obs = [hist(A, 125), hist(A, 190), hist(B, 900)]
        a = assess_candle(KEY, obs, now=at(910))
        self.assertEqual(a.state, STATE_CORRECTED)
        self.assertEqual(a.settled, A)
        self.assertEqual(a.display, B)
        self.assertFalse(a.eligible_for_qualification)
        a = assess_candle(KEY, obs + [hist(B, 960)], now=at(970))
        self.assertEqual(a.state, STATE_SETTLED)
        self.assertEqual(a.settled, B)
        self.assertEqual(a.superseded, (A,))
        self.assertEqual(a.correction_count, 1)

    def test_observation_for_other_candle_rejected(self) -> None:
        other = CandleKey("NIFTY", "1m", BAR + timedelta(minutes=1))
        with self.assertRaises(ValueError):
            assess_candle(KEY, [hist(A, 130, other)], now=at(200))

    def test_key_alignment_enforced(self) -> None:
        with self.assertRaises(ValueError):
            CandleKey("NIFTY", "5m", BAR + timedelta(minutes=1))
        with self.assertRaises(ValueError):
            CandleKey("NIFTY", "1m", BAR + timedelta(seconds=30))
        with self.assertRaises(ValueError):
            CandleKey("NIFTY", "1m", BAR.replace(tzinfo=None))

    def test_derived_5m_requires_five_settled_minutes(self) -> None:
        mins = []
        for i, close in enumerate(("1.0", "2.0", "3.0", "4.0", "5.0")):
            k = CandleKey("NIFTY", "1m", BAR + timedelta(minutes=i))
            o = Ohlc("10", Decimal("20") + i, Decimal("5") - i, close)
            mins.append(assess_candle(k, [hist(o, 125, k), hist(o, 190, k)], now=at(200, k)))
        d = derive_5m_from_settled_1m(BAR, mins)
        self.assertEqual((d.open, d.high, d.low, d.close), (Decimal("10"), Decimal("24"), Decimal("1"), Decimal("5.0")))
        k4 = mins[4].key
        mins[4] = assess_candle(k4, [hist(A, 125, k4)], now=at(200, k4))
        self.assertIsNone(derive_5m_from_settled_1m(BAR, mins))


class VerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = Clock(at(1))
        self.store = InMemoryObservationStore()

    def test_not_due_before_min_age_and_no_fetch(self) -> None:
        f = FakeFetcher([])
        v = SettlementVerifier(f, self.store, clock=self.clock)
        v.record_live(KEY, A)
        self.clock.to_age(60)
        res = v.verify([KEY])
        self.assertEqual(res[KEY].state, STATE_PROVISIONAL)
        self.assertEqual(f.calls, [])

    def test_repeated_fetches_settle_and_versions_preserved(self) -> None:
        f = FakeFetcher([{BAR: A}, {BAR: A}])
        v = SettlementVerifier(f, self.store, clock=self.clock)
        v.record_live(KEY, B)
        self.clock.to_age(121)
        self.assertEqual(v.verify([KEY])[KEY].state, STATE_SETTLEMENT_PENDING)
        self.clock.to_age(150)
        v.verify([KEY])
        self.assertEqual(len(f.calls), 1)  # not due again until the min gap elapses
        self.clock.to_age(185)
        a = v.verify([KEY])[KEY]
        self.assertEqual(a.state, STATE_SETTLED)
        kinds = [o.kind for o in self.store.observations(KEY)]
        self.assertEqual(kinds, [KIND_LIVE, KIND_HISTORICAL, KIND_HISTORICAL])
        self.assertEqual(self.store.observations(KEY)[0].ohlc, B)
        self.clock.to_age(400)
        v.verify([KEY])
        self.assertEqual(len(f.calls), 2)  # settled candles are not re-fetched

    def test_fetch_failures_and_missing_rows_never_settle(self) -> None:
        f = FakeFetcher([ConnectionError("down"), {}, {BAR: A}])
        v = SettlementVerifier(f, self.store, clock=self.clock)
        self.clock.to_age(125)
        a = v.verify([KEY])[KEY]
        self.assertEqual(a.state, STATE_SETTLEMENT_PENDING)
        self.assertEqual(a.verification_failures, 1)
        self.clock.to_age(130)
        a = v.verify([KEY])[KEY]
        self.assertEqual(a.verification_failures, 2)
        self.assertIn("failed attempts", a.reason)
        self.clock.to_age(135)
        a = v.verify([KEY])[KEY]
        self.assertEqual(a.state, STATE_SETTLEMENT_PENDING)
        self.assertEqual(a.qualifying_observations, 1)
        self.assertEqual([r.reason for r in self.store.failures(KEY)],
                         ["fetch_error:ConnectionError", "missing_from_response"])

    def test_unstable_fetches_continue_verification(self) -> None:
        f = FakeFetcher([{BAR: A}, {BAR: B}, {BAR: C}, {BAR: A}, {BAR: A}])
        v = SettlementVerifier(f, self.store, clock=self.clock)
        states = []
        for age in (121, 182, 243, 304, 365):
            self.clock.to_age(age)
            states.append(v.verify([KEY])[KEY].state)
        self.assertEqual(states[3], STATE_SETTLEMENT_UNSTABLE)
        self.assertEqual(states[4], STATE_SETTLED)

    def test_5m_requests_are_boundary_aligned_and_grouped(self) -> None:
        k1 = CandleKey("NIFTY", "5m", BAR)
        k2 = CandleKey("NIFTY", "5m", BAR + timedelta(minutes=5))
        f = FakeFetcher([{BAR: A, BAR + timedelta(minutes=5): B}])
        v = SettlementVerifier(f, self.store, clock=self.clock)
        self.clock.to_age(130, k2)
        v.verify([k1, k2])
        self.assertEqual(len(f.calls), 1)
        _, tf, start, end = f.calls[0]
        self.assertEqual((tf, start, end), ("5m", BAR, k2.close_time))
        self.assertEqual(start.minute % 5, 0)

    def test_duplicate_observation_is_ignored(self) -> None:
        o = hist(A, 130)
        self.assertTrue(self.store.append(o))
        self.assertFalse(self.store.append(o))
        self.assertEqual(len(self.store.observations(KEY)), 1)


class PolicyTests(unittest.TestCase):
    def _write(self, payload) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        p = Path(tmp.name) / "settlement_policy.json"
        isolation.assert_outside_protected(self, p)
        p.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
        return p

    def test_defaults(self) -> None:
        self.assertEqual((DEFAULT_POLICY.min_age_seconds, DEFAULT_POLICY.required_matching_observations), (120, 2))
        r = load_settlement_policy(None)
        self.assertEqual((r.status, r.policy), (STATUS_DEFAULT, DEFAULT_POLICY))
        self.assertEqual(r.fingerprint, DEFAULT_POLICY.fingerprint)

    def test_bounds(self) -> None:
        for bad in ({"min_age_seconds": 30}, {"required_matching_observations": 1}, {"min_age_seconds": True}):
            with self.assertRaises(SettlementPolicyError):
                SettlementPolicy(**bad)

    def test_approved_policy_is_used(self) -> None:
        p = self._write({"schema_version": 1, "policy": {"min_age_seconds": 180},
                         "approval": {"owner_approved": True, "approved_by": "owner", "approved_at": "2026-12-22"}})
        r = load_settlement_policy(p)
        self.assertEqual(r.status, STATUS_APPROVED)
        self.assertEqual(r.policy.min_age_seconds, 180)
        self.assertNotEqual(r.fingerprint, DEFAULT_POLICY.fingerprint)

    def test_unapproved_and_invalid_fall_back_to_defaults(self) -> None:
        r = load_settlement_policy(self._write({"schema_version": 1, "policy": {"min_age_seconds": 180}}))
        self.assertEqual((r.status, r.policy), (STATUS_UNAPPROVED, DEFAULT_POLICY))
        self.assertEqual(r.proposed, {"min_age_seconds": 180})
        for payload in ("{bad", {"schema_version": 2, "policy": {}}, {"schema_version": 1, "policy": {"x": 1}},
                        {"schema_version": 1, "policy": {"min_age_seconds": 5},
                         "approval": {"owner_approved": True, "approved_by": "o", "approved_at": "t"}}):
            r = load_settlement_policy(self._write(payload))
            self.assertEqual((r.status, r.policy), (STATUS_INVALID, DEFAULT_POLICY))


class SafetyBoundaryTests(unittest.TestCase):
    def test_settlement_not_imported_by_collector(self) -> None:
        code = (
            "import sys, importlib\n"
            "importlib.import_module('src.integrations.kite.collector_cli')\n"
            "print(any(x.startswith('src.settlement') for x in sys.modules))\n"
        )
        out = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr[-500:])
        self.assertEqual(out.stdout.strip().splitlines()[-1], "False")

    def test_risk_config_and_gates_unchanged(self) -> None:
        digest = hashlib.sha256((REPO / "config" / "operator" / "desk_config.json").read_bytes()).hexdigest()
        self.assertEqual(digest, "7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16")
        self.assertFalse(REAL_EXECUTION_AVAILABLE)
        self.assertFalse(order_mutation_enabled())


if __name__ == "__main__":
    unittest.main()
