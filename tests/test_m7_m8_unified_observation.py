"""M7+M8: read-only account observation, market quality, intelligence, and fault isolation.

Synthetic fixtures only. No live account API, no .kite access, no order mutation.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import http.client
import json
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED  # noqa: E402
from src.desk_ops.candle_processing import (  # noqa: E402
    aggregate_1m_to_5m,
    inspect_candle_series,
)
from src.desk_ops.engine_observation import collect_engine_observation  # noqa: E402
from src.desk_ops.historical_research_context import observe_historical_research_context  # noqa: E402
from src.desk_ops.live_market_quality import (  # noqa: E402
    assess_live_market_quality,
    load_approved_quality_thresholds,
    quote_spread_ok,
)
from src.desk_ops.market_session_state import (  # noqa: E402
    HOLIDAY,
    INTRADAY,
    MARKET_CLOSE,
    PRE_MARKET,
    WEEKEND,
    classify_session_state,
)
from src.desk_ops.live_paper_app_server import LivePaperAppServer  # noqa: E402
from src.desk_ops.nifty_intelligence import evaluate_live_nifty_intelligence  # noqa: E402
from src.desk_ops.ops_bars_reader import LiveBarsResult  # noqa: E402
from src.desk_ops.unified_observation import build_unified_observation  # noqa: E402
from src.execution.account_reconciliation import reconcile_account_records  # noqa: E402
from src.execution.account_snapshot_service import AccountSnapshotService  # noqa: E402
from src.execution.broker_account import (  # noqa: E402
    SOURCE_KITE_READ_ONLY,
    SOURCE_MOCK_OFFLINE,
    BrokerAccountError,
    KiteReadOnlyAccountProvider,
    MockOfflineAccountProvider,
)
from src.execution.execution_readiness import NOT_READY, assess_execution_readiness  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.integrations.kite.order_read import KiteBrokerReadClient  # noqa: E402
from src.market_data.models import MarketBar, VOLUME_AVAILABLE  # noqa: E402
from src.operations.read_only_kite import ReadOnlyKiteClient  # noqa: E402
from src.qorvex_ui.screens import _account_overview_rows  # noqa: E402
from tests.test_m6r_runtime_integration import _minimal_dashboard  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
T0 = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)
APPROVED_HASH = "7e8211f7aaf7daffa55b7224e2394c3694dd5b29bafa17a47717c15de3a6fa16"
REPO = Path(__file__).resolve().parents[1]


class FakeKite:
    def __init__(self, **overrides) -> None:
        self.fail = overrides.get("fail")
        self.profile_payload = overrides.get("profile", {"user_id": "SYNTHETIC1"})
        self.margins_payload = overrides.get(
            "margins",
            {"equity": {"available": {"live_balance": "25000", "cash": "25000"}, "utilised": {"debits": "100"}}},
        )
        self.positions_payload = overrides.get(
            "positions",
            {"net": [{"tradingsymbol": "NIFTY", "exchange": "NSE", "quantity": 0, "realised": "0", "unrealised": "0"}], "day": []},
        )
        self.orders_payload = overrides.get("orders", [])

    def profile(self):
        if self.fail:
            raise self.fail
        return self.profile_payload

    def margins(self):
        if self.fail:
            raise self.fail
        return self.margins_payload

    def positions(self):
        if self.fail:
            raise self.fail
        return self.positions_payload

    def orders(self):
        if self.fail:
            raise self.fail
        return self.orders_payload

    def place_order(self, **kw):
        raise AssertionError("must not place")


def _bar(ts: datetime, *, timeframe: str = "5m", close: str = "25000", volume: int = 0) -> MarketBar:
    price = Decimal(close)
    return MarketBar(
        symbol="NIFTY",
        exchange="NSE",
        timeframe=timeframe,
        timestamp=ts,
        open=price,
        high=price + Decimal("5"),
        low=price - Decimal("5"),
        close=price,
        volume=volume,
        source="kite_historical",
        is_complete=True,
        volume_status=VOLUME_AVAILABLE,
    )


def _series(now: datetime, *, timeframe: str, count: int) -> tuple[MarketBar, ...]:
    step = 1 if timeframe == "1m" else 5
    start = now - timedelta(minutes=step * count)
    return tuple(_bar(start + timedelta(minutes=step * i), timeframe=timeframe, close=str(25000 + i)) for i in range(count))


class AccountProviderTests(unittest.TestCase):
    def test_profile_margins_adapter_and_mutation_refusal(self) -> None:
        kite = FakeKite()
        client = KiteBrokerReadClient(lambda: kite)
        self.assertEqual(client.profile()["user_id"], "SYNTHETIC1")
        self.assertIn("equity", client.margins())
        provider = KiteReadOnlyAccountProvider(client)
        self.assertIsInstance(provider._client, ReadOnlyKiteClient)
        snap = provider.snapshot(T0)
        self.assertEqual(snap.source, SOURCE_KITE_READ_ONLY)
        self.assertEqual(snap.available_funds, Decimal("25000"))
        self.assertFalse(snap.positions_verified)
        with self.assertRaises(Exception):
            provider._client.place_order

    def test_missing_identity_funds_margin_pnl_fail_closed(self) -> None:
        with self.assertRaisesRegex(BrokerAccountError, "broker_identity_unverified"):
            KiteReadOnlyAccountProvider(FakeKite(profile={})).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_funds_unavailable|broker_margins_malformed"):
            KiteReadOnlyAccountProvider(FakeKite(margins={"equity": {"available": {}, "utilised": {"debits": "1"}}})).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_used_margin_unavailable"):
            KiteReadOnlyAccountProvider(
                FakeKite(margins={"equity": {"available": {"live_balance": "10", "cash": "10"}, "utilised": {}}})
            ).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_pnl_unavailable"):
            KiteReadOnlyAccountProvider(
                FakeKite(positions={"net": [{"tradingsymbol": "NIFTY", "exchange": "NSE", "quantity": 50}], "day": []})
            ).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_positions_unavailable"):
            KiteReadOnlyAccountProvider(FakeKite(positions=None)).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_orders_unavailable"):
            KiteReadOnlyAccountProvider(FakeKite(orders=None)).snapshot(T0)

    def test_timeout_rate_limit_session_and_naive_timestamp(self) -> None:
        with self.assertRaisesRegex(BrokerAccountError, "broker_account_timeout"):
            KiteReadOnlyAccountProvider(FakeKite(fail=TimeoutError("slow"))).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_account_rate_limited"):
            KiteReadOnlyAccountProvider(FakeKite(fail=RuntimeError("HTTP 429 too many requests"))).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_session_expired"):
            KiteReadOnlyAccountProvider(FakeKite(fail=RuntimeError("session expired"))).snapshot(T0)
        with self.assertRaisesRegex(BrokerAccountError, "broker_account_timestamp_naive"):
            KiteReadOnlyAccountProvider(FakeKite()).snapshot(datetime(2026, 12, 24, 10, 0))

    def test_identity_mismatch_and_mock_separation(self) -> None:
        with self.assertRaisesRegex(BrokerAccountError, "broker_account_identity_mismatch"):
            KiteReadOnlyAccountProvider(FakeKite(), expected_account_id="OTHER").snapshot(T0)
        mock = MockOfflineAccountProvider(lambda: T0).snapshot(T0)
        self.assertEqual(mock.source, SOURCE_MOCK_OFFLINE)
        self.assertFalse(mock.genuine)


class SnapshotServiceTests(unittest.TestCase):
    def test_production_default_does_not_load_session_and_stays_unavailable(self) -> None:
        service = AccountSnapshotService(provider=None)
        obs = service.observe(T0)
        self.assertIn(obs.reason, {"live_broker_auth_disabled", "broker_account_provider_unwired"})
        self.assertIsNone(obs.current)
        public = obs.to_public_dict()
        self.assertEqual(public["figures_display"], "UNAVAILABLE")
        self.assertIsNone(public["available_funds"])
        self.assertNotIn("access_token", str(public))

    def test_fresh_genuine_snapshot_reconciles_empty_internal_book(self) -> None:
        service = AccountSnapshotService(KiteReadOnlyAccountProvider(FakeKite()), clock=lambda: T0)
        obs = service.observe(T0)
        self.assertEqual(obs.freshness, "FRESH")
        self.assertTrue(obs.genuine)
        self.assertEqual(obs.reconciliation.status, "CLEAN")
        self.assertIsNotNone(service.readiness_snapshot(T0))
        self.assertEqual(obs.to_public_dict()["identity_masked"][-1], "1")
        self.assertNotEqual(obs.to_public_dict()["identity_masked"], "SYNTHETIC1")

    def test_stale_cached_snapshot_is_not_presented_as_current(self) -> None:
        old = T0 - timedelta(seconds=120)
        provider = KiteReadOnlyAccountProvider(FakeKite())
        service = AccountSnapshotService(provider, clock=lambda: T0)

        class Aged:
            def snapshot(self, now):
                snap = provider.snapshot(old)
                return snap

        service = AccountSnapshotService(Aged(), clock=lambda: T0)
        obs = service.observe(T0)
        self.assertEqual(obs.freshness, "STALE")
        self.assertIsNone(obs.current)
        self.assertIsNotNone(obs.last_successful)
        self.assertEqual(obs.to_public_dict()["figures_display"], "UNAVAILABLE")
        self.assertIsNone(service.readiness_snapshot(T0))

    def test_mock_provider_cannot_satisfy_genuine_service(self) -> None:
        service = AccountSnapshotService(MockOfflineAccountProvider(lambda: T0), clock=lambda: T0)
        obs = service.observe(T0)
        self.assertEqual(obs.reason, "broker_account_not_genuine")
        self.assertFalse(obs.to_public_dict()["genuine"])

    def test_future_timestamp_refused(self) -> None:
        class Future:
            def snapshot(self, now):
                snap = KiteReadOnlyAccountProvider(FakeKite()).snapshot(now)
                return snap.__class__(**{**snap.__dict__, "observed_at": now + timedelta(seconds=30)})

        obs = AccountSnapshotService(Future(), clock=lambda: T0).observe(T0)
        self.assertEqual(obs.reason, "broker_account_timestamp_in_future")

    def test_cross_account_contamination_refused(self) -> None:
        service = AccountSnapshotService(
            KiteReadOnlyAccountProvider(FakeKite()),
            clock=lambda: T0,
            expected_account_id="SYNTHETIC1",
        )
        self.assertEqual(service.observe(T0).freshness, "FRESH")
        other = AccountSnapshotService(
            KiteReadOnlyAccountProvider(FakeKite(profile={"user_id": "OTHER"})),
            clock=lambda: T0,
            expected_account_id="SYNTHETIC1",
        )
        self.assertEqual(other.observe(T0).reason, "broker_account_identity_mismatch")


class ReconciliationTests(unittest.TestCase):
    def test_external_position_and_unmatched_order(self) -> None:
        report = reconcile_account_records(
            broker_positions=[{"tradingsymbol": "NIFTY", "exchange": "NSE", "quantity": 50}],
            broker_orders=[{"order_id": "B1", "tradingsymbol": "NIFTY", "status": "OPEN"}],
            internal_positions=(),
            internal_orders=(),
        )
        codes = {item.code for item in report.discrepancies}
        self.assertIn("EXTERNAL_POSITION", codes)
        self.assertIn("UNMATCHED_BROKER_ORDER", codes)
        self.assertFalse(report.positions_verified)

    def test_quantity_mismatch_and_incomplete_snapshot(self) -> None:
        mismatch = reconcile_account_records(
            broker_positions=[{"tradingsymbol": "NIFTY", "exchange": "NSE", "quantity": 50}],
            broker_orders=[],
            internal_positions=[{"tradingsymbol": "NIFTY", "exchange": "NSE", "quantity": 25}],
            internal_orders=[],
        )
        self.assertEqual(mismatch.discrepancies[0].code, "QUANTITY_MISMATCH")
        incomplete = reconcile_account_records(broker_positions=None, broker_orders=None, snapshot_complete=False)
        self.assertEqual(incomplete.status, "INCOMPLETE")

    def test_matching_empty_books_are_clean(self) -> None:
        report = reconcile_account_records(broker_positions=[], broker_orders=[], internal_positions=[], internal_orders=[])
        self.assertEqual(report.status, "CLEAN")
        self.assertTrue(report.positions_verified)


class ReadinessAndUiTests(unittest.TestCase):
    def test_stale_account_cannot_make_pillar_ready(self) -> None:
        snap = KiteReadOnlyAccountProvider(FakeKite()).snapshot(T0)
        aged = snap.__class__(**{**snap.__dict__, "observed_at": T0 - timedelta(seconds=61), "positions_verified": True, "orders_reconciled": True})
        report = assess_execution_readiness(now=T0, account=aged, funds_available=True, positions_reconciled=True)
        account = next(p for p in report.pillars if p.name == "account_data")
        self.assertEqual(account.reason, "broker_account_stale")
        self.assertEqual(report.overall, NOT_READY)
        self.assertFalse(report.execution_ready)

    def test_ui_never_shows_mock_funds_as_genuine(self) -> None:
        snap = _minimal_dashboard(
            account_observation={
                "source": "MOCK_OFFLINE",
                "genuine": False,
                "figures_display": "UNAVAILABLE",
                "available_funds": "50000",
                "reason": "broker_account_not_genuine",
                "freshness": "FRESH",
            }
        )
        rows = dict((label, text) for label, text, _kind in _account_overview_rows(snap))
        self.assertIn("UNAVAILABLE", rows["Account Funds"])
        self.assertNotIn("50000", rows["Account Funds"])

    def test_safety_switches_and_hash_unchanged(self) -> None:
        import hashlib

        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(broker_cancel_all_enabled(), False)
        digest = hashlib.sha256((REPO / "config" / "operator" / "desk_config.json").read_bytes()).hexdigest()
        self.assertEqual(digest, APPROVED_HASH)


class MarketQualityAndSessionTests(unittest.TestCase):
    def test_duplicate_out_of_order_missing_and_invalid_ohlc(self) -> None:
        t0 = datetime(2026, 12, 24, 10, 0, tzinfo=IST)
        bars = [
            _bar(t0, timeframe="1m"),
            _bar(t0, timeframe="1m"),
            _bar(t0 - timedelta(minutes=1), timeframe="1m"),
            _bar(t0 + timedelta(minutes=5), timeframe="1m"),
        ]
        codes = {issue.code for issue in inspect_candle_series(bars, timeframe="1m")}
        self.assertIn("duplicate_candle", codes)
        self.assertIn("out_of_order_candle", codes)
        self.assertIn("missing_candle", codes)
        bad = _bar(t0, timeframe="1m")
        object.__setattr__(bad, "high", Decimal("1"))
        self.assertIn("invalid_ohlc", {issue.code for issue in inspect_candle_series([bad], timeframe="1m")})

    def test_partial_1m_bucket_is_not_promoted_to_5m(self) -> None:
        t0 = datetime(2026, 12, 24, 10, 0, tzinfo=IST)
        partial = tuple(_bar(t0 + timedelta(minutes=i), timeframe="1m") for i in range(3))
        self.assertEqual(aggregate_1m_to_5m(partial), ())
        complete = tuple(_bar(t0 + timedelta(minutes=i), timeframe="1m") for i in range(5))
        out = aggregate_1m_to_5m(complete)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["timestamp"], t0)

    def test_quality_reads_approved_thresholds_and_spread_boundary(self) -> None:
        thresholds = load_approved_quality_thresholds(REPO / "config" / "operator" / "desk_config.json")
        self.assertEqual(thresholds["max_quote_age_seconds"], 10)
        self.assertEqual(thresholds["max_underlying_age_seconds"], 120)
        self.assertEqual(thresholds["max_collector_evidence_age_seconds"], 120)
        self.assertEqual(thresholds["max_spread_pct"], "2")
        ok, _ = quote_spread_ok(Decimal("100"), Decimal("101"), "2")
        self.assertTrue(ok)
        bad, reason = quote_spread_ok(Decimal("100"), Decimal("110"), "2")
        self.assertFalse(bad)
        self.assertEqual(reason, "spread_exceeds_profile")

    def test_weekend_holiday_premarket_intraday_close(self) -> None:
        weekend = datetime(2026, 12, 26, 11, 0, tzinfo=IST)
        self.assertEqual(classify_session_state(weekend, calendar=None), WEEKEND)
        pre = datetime(2026, 12, 24, 9, 0, tzinfo=IST)
        self.assertEqual(classify_session_state(pre, calendar=_FakeCalendar("REGULAR")), PRE_MARKET)
        intra = datetime(2026, 12, 24, 11, 0, tzinfo=IST)
        self.assertEqual(classify_session_state(intra, calendar=_FakeCalendar("REGULAR"), freshness="FRESH"), INTRADAY)
        close = datetime(2026, 12, 24, 16, 0, tzinfo=IST)
        self.assertEqual(classify_session_state(close, calendar=_FakeCalendar("REGULAR")), MARKET_CLOSE)
        holiday = datetime(2026, 12, 25, 11, 0, tzinfo=IST)
        self.assertEqual(classify_session_state(holiday, calendar=_FakeCalendar("HOLIDAY")), HOLIDAY)

    def test_stale_quality_and_invalid_provenance(self) -> None:
        now = datetime(2026, 12, 24, 11, 0, tzinfo=IST)
        bars = _series(now, timeframe="5m", count=8)
        report = assess_live_market_quality(
            bars_1m=_series(now, timeframe="1m", count=8),
            bars_5m=bars,
            source="TRANSIENT_KITE_MEMORY",
            bar_source="kite_historical",
            now=now,
            freshness_1m="STALE",
            freshness_5m="STALE",
        )
        self.assertEqual(report.status, "DEGRADED")
        mock = assess_live_market_quality(
            bars_1m=bars,
            bars_5m=bars,
            source="SYNTHETIC",
            bar_source="MOCK",
            now=now,
            freshness_1m="FRESH",
            freshness_5m="FRESH",
        )
        self.assertFalse(mock.provenance_ok)


class _FakeCalendar:
    def __init__(self, session_type: str) -> None:
        self.session_type = session_type

    def get_session(self, day):
        class Info:
            session_type = self.session_type

        return Info()


class IntelligenceAndIsolationTests(unittest.TestCase):
    def test_intelligence_marks_non_executable_and_separates_sentiment(self) -> None:
        now = datetime(2026, 12, 24, 11, 0, tzinfo=IST)
        bars_5m = _series(now, timeframe="5m", count=20)
        bars_1m = _series(now, timeframe="1m", count=20)
        r5 = LiveBarsResult("NIFTY", "5m", bars_5m, "TRANSIENT_KITE_MEMORY", "kite_historical", bars_5m[-1].timestamp, 10.0, "FRESH")
        r1 = LiveBarsResult("NIFTY", "1m", bars_1m, "TRANSIENT_KITE_MEMORY", "kite_historical", bars_1m[-1].timestamp, 10.0, "FRESH")
        rep = evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5, now=now, record_history=False)
        self.assertTrue(rep.non_executable)
        self.assertEqual(rep.news_sentiment, "UNAVAILABLE")
        self.assertEqual(rep.sentiment_source, "UNAVAILABLE")
        self.assertNotEqual(rep.candidate_status, "EXECUTED")
        self.assertTrue(rep.no_trade_reason)
        self.assertIn(rep.regime_display, {"TRENDING", "RANGE_BOUND", "HIGH_VOLATILITY", "LOW_VOLATILITY", "UNCLEAR", "STRONG_DIRECTIONAL"})

    def test_stale_weekend_intelligence_is_rejected_and_not_live(self) -> None:
        now = datetime(2026, 12, 26, 11, 0, tzinfo=IST)
        bars = _series(datetime(2026, 12, 24, 15, 25, tzinfo=IST), timeframe="5m", count=20)
        r5 = LiveBarsResult("NIFTY", "5m", bars, "TRANSIENT_KITE_MEMORY", "kite_historical", bars[-1].timestamp, 100000.0, "STALE")
        r1 = LiveBarsResult("NIFTY", "1m", (), "TRANSIENT_KITE_MEMORY", "kite_historical", None, None, "STALE")
        rep = evaluate_live_nifty_intelligence(bars_1m_result=r1, bars_5m_result=r5, now=now, record_history=False)
        self.assertEqual(rep.session_state, WEEKEND)
        self.assertEqual(rep.candidate_status, "REJECTED")
        self.assertTrue(rep.non_executable)

    def test_historical_research_is_not_merged_with_live(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hist.csv"
            path.write_text("timestamp,close\n", encoding="utf-8")
            ctx = observe_historical_research_context(csv_path=path)
            self.assertTrue(ctx.path_present)
            self.assertFalse(ctx.used_in_live_intelligence)
            self.assertEqual(ctx.provenance, "HISTORICAL_RESEARCH")

    def test_account_failure_does_not_block_market_and_vice_versa(self) -> None:
        now = datetime(2026, 12, 26, 11, 0, tzinfo=IST)
        unified = build_unified_observation(
            now=now,
            account=None,
            market={"source": "TRANSIENT_KITE_MEMORY", "freshness_5m": "STALE", "session_state": "WEEKEND"},
            intelligence={"available": True, "non_executable": True},
        )
        self.assertEqual(unified["account"]["status"], "UNAVAILABLE")
        self.assertEqual(unified["market"]["source"], "TRANSIENT_KITE_MEMORY")
        self.assertTrue(unified["fault_isolation"]["account_independent_of_market"])
        unified2 = build_unified_observation(
            now=now,
            account=AccountSnapshotService(provider=None).observe(now),
            market={"source": "UNAVAILABLE", "freshness_5m": "UNAVAILABLE"},
        )
        self.assertEqual(unified2["market"]["freshness_5m"], "UNAVAILABLE")
        self.assertTrue(unified2["account"]["independent"])

    def test_engine_observation_fail_closed_without_live_auth(self) -> None:
        payload = collect_engine_observation(now=T0)
        account = payload["account_observation"]
        self.assertIn(account["reason"], {"live_broker_auth_disabled", "broker_account_provider_unwired"})
        self.assertEqual(account["figures_display"], "UNAVAILABLE")
        self.assertFalse(payload["execution_readiness"]["execution_ready"])
        self.assertEqual(payload["execution_readiness"]["overall"], "NOT_READY")
        self.assertTrue(payload["intelligence"]["non_executable"])
        self.assertFalse(payload["historical_research"]["used_in_live_intelligence"])

    def test_engine_health_account_and_unified_endpoints_fail_closed(self) -> None:
        class Stub:
            paths = None

            def snapshot(self):
                return {"app_state": "IDLE", "session_id": None}

            def get_risk_profile(self):
                return {}

        server = LivePaperAppServer(Stub(), host="127.0.0.1", port=0)
        server.start()
        self.addCleanup(server.stop)
        port = server.bound_port

        def get(path: str) -> dict:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}"})
                resp = conn.getresponse()
                self.assertEqual(resp.status, 200)
                return json.loads(resp.read().decode())
            finally:
                conn.close()

        health = get("/api/health")
        account = get("/api/account")
        unified = get("/api/unified")
        self.assertFalse(health["real_execution_available"])
        self.assertFalse(health["order_mutation_enabled"])
        self.assertEqual(health["execution_readiness"]["overall"], "NOT_READY")
        self.assertIn(account["reason"], {"live_broker_auth_disabled", "broker_account_provider_unwired"})
        self.assertEqual(account["figures_display"], "UNAVAILABLE")
        self.assertFalse(account["genuine"])
        self.assertEqual(unified["account"]["reason"], account["reason"])
        self.assertTrue(unified["fault_isolation"]["account_independent_of_market"])
        blob = json.dumps({"health": health, "account": account, "unified": unified}).lower()
        for secret in ("access_token", "api_secret", "request_token"):
            self.assertNotIn(secret, blob)


if __name__ == "__main__":
    unittest.main()
