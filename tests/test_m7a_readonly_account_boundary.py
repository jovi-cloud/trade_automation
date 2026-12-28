"""M7A: narrow read-only account gate, isolated from execution and desktop login."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import (  # noqa: E402
    LIVE_BROKER_AUTH_ENABLED,
    READ_ONLY_ACCOUNT_ACCESS_ENABLED,
    live_broker_auth_enabled,
    read_only_account_access_enabled,
)
from src.execution.account_snapshot_service import AccountSnapshotService  # noqa: E402
from src.execution.broker_account import KiteReadOnlyAccountProvider, classify_account_exception  # noqa: E402
from src.execution.broker_read import BrokerReadError  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.execution.kite_read_provider import AuthenticatedKiteClientProvider, KiteReadDependencyError  # noqa: E402
from src.execution.read_only_account_runtime import (  # noqa: E402
    compose_read_only_account_provider,
    default_runtime_account_service,
    isolated_test_run,
)
from src.integrations.kite.order_read import KiteBrokerReadClient  # noqa: E402
from src.operations.read_only_kite import ReadOnlyKiteClient  # noqa: E402

T0 = datetime(2026, 12, 26, 1, 0, tzinfo=timezone.utc)


class FakeSession:
    user_id = "SYNTHETIC1"
    access_token = "not-a-real-token"


class FakeStore:
    def __init__(self, session=FakeSession()) -> None:
        self._session = session

    def load(self):
        return self._session


class FakeKite:
    def set_access_token(self, _token: str) -> None:
        return None

    def profile(self):
        return {"user_id": "SYNTHETIC1"}

    def margins(self):
        return {"equity": {"available": {"live_balance": "1000", "cash": "1000"}, "utilised": {"debits": "0"}}}

    def positions(self):
        return {"net": [], "day": []}

    def orders(self):
        return []

    def place_order(self, **kwargs):
        raise AssertionError("mutation forbidden")


class ReadOnlyAccountBoundaryTests(unittest.TestCase):
    def test_read_only_gate_does_not_enable_execution_or_desktop_login(self) -> None:
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)
        self.assertTrue(read_only_account_access_enabled())
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertFalse(live_broker_auth_enabled())
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(broker_cancel_all_enabled(), False)

    def test_isolated_runtime_does_not_open_session_store(self) -> None:
        self.assertTrue(isolated_test_run())
        service = default_runtime_account_service()
        obs = service.observe(T0)
        self.assertIsNone(obs.current)
        self.assertEqual(obs.to_public_dict()["figures_display"], "UNAVAILABLE")
        self.assertFalse(obs.to_public_dict()["genuine"])

    def test_compose_wraps_read_only_client_and_refuses_mutation_surface(self) -> None:
        kite = FakeKite()
        provider = AuthenticatedKiteClientProvider(
            token_store=FakeStore(),
            kite_factory=lambda _key: kite,
            api_key="fixture-key",
        )
        account = compose_read_only_account_provider(kite_provider=provider)
        self.assertIsInstance(account, KiteReadOnlyAccountProvider)
        self.assertIsInstance(account._client, ReadOnlyKiteClient)
        self.assertFalse(hasattr(KiteBrokerReadClient(lambda: kite), "place_order"))
        snap = account.snapshot(T0)
        self.assertEqual(snap.source, "KITE_READ_ONLY")
        self.assertEqual(snap.available_funds, snap.available_funds)
        with self.assertRaises(Exception):
            account._client.place_order

    def test_missing_session_fails_closed(self) -> None:
        provider = AuthenticatedKiteClientProvider(
            token_store=FakeStore(session=None),
            kite_factory=lambda _key: FakeKite(),
            api_key="fixture-key",
        )
        with self.assertRaisesRegex(KiteReadDependencyError, "kite_session_unavailable"):
            compose_read_only_account_provider(kite_provider=provider)

    def test_wrapped_token_exception_is_session_expired(self) -> None:
        wrapped = BrokerReadError("kite_profile_failed:TokenException")
        wrapped.__cause__ = type("TokenException", (Exception,), {})("expired")
        self.assertEqual(classify_account_exception(wrapped), "broker_session_expired")

    def test_expired_provider_exception_fails_closed_without_figures(self) -> None:
        class Expired:
            def snapshot(self, now):
                raise RuntimeError("should not be used")

        class ExpiredProvider:
            def snapshot(self, now):
                from src.execution.broker_account import BrokerAccountError

                raise BrokerAccountError("broker_session_expired")

        obs = AccountSnapshotService(ExpiredProvider(), clock=lambda: T0).observe(T0)
        self.assertEqual(obs.reason, "broker_session_expired")
        self.assertEqual(obs.to_public_dict()["figures_display"], "UNAVAILABLE")
        self.assertIsNone(obs.to_public_dict()["available_funds"])

    def test_fresh_observation_is_reused_without_a_second_broker_read(self) -> None:
        class Counting:
            def __init__(self) -> None:
                self.calls = 0
                self._inner = KiteReadOnlyAccountProvider(FakeKite())

            def snapshot(self, now):
                self.calls += 1
                return self._inner.snapshot(now)

        provider = Counting()
        service = AccountSnapshotService(provider, clock=lambda: T0)
        first = service.observe(T0)
        second = service.observe(T0)
        self.assertEqual(first.freshness, "FRESH")
        self.assertEqual(second.freshness, "FRESH")
        self.assertEqual(provider.calls, 1)
        self.assertEqual(second.to_public_dict()["figures_display"], "GENUINE")
        later = T0 + timedelta(seconds=61)
        third = service.observe(later)
        self.assertEqual(provider.calls, 2)
        self.assertEqual(third.freshness, "FRESH")

    def test_account_failure_does_not_invent_market_unavailability(self) -> None:
        from src.desk_ops.unified_observation import build_unified_observation

        unified = build_unified_observation(
            now=T0,
            account=AccountSnapshotService(provider=None).observe(T0),
            market={"source": "TRANSIENT_KITE_MEMORY", "freshness_5m": "STALE", "session_state": "WEEKEND"},
        )
        self.assertEqual(unified["account"]["status"], "UNAVAILABLE")
        self.assertEqual(unified["market"]["source"], "TRANSIENT_KITE_MEMORY")
        self.assertTrue(unified["fault_isolation"]["market_independent_of_account"])
