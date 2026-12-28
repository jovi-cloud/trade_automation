"""M11A: execution authentication separation, redaction and fail-closed login boundary."""

from __future__ import annotations

from datetime import datetime, timezone
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m11.auth import (  # noqa: E402
    ExecutionAuthController,
    ExecutionAuthError,
    assess_execution_authentication,
    documented_login_url,
    expected_access_token_expiry,
    redact_auth_payload,
    session_checksum,
)
from zoneinfo import ZoneInfo  # noqa: E402

IST = ZoneInfo("Asia/Kolkata")
T0 = datetime(2026, 12, 26, 10, 0, tzinfo=IST)


class ExecutionAuthenticationTests(unittest.TestCase):
    def test_safety_gates_remain_closed(self) -> None:
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)

    def test_login_url_is_documented_and_does_not_embed_secrets(self) -> None:
        payload = documented_login_url(api_key_present=True)
        self.assertEqual(payload["url"], "https://kite.zerodha.com/connect/login?v=3")
        self.assertFalse(payload["api_key_included_in_public_url"])
        self.assertFalse(payload["otp_automated"])
        self.assertNotIn("secret", str(payload).lower())

    def test_checksum_matches_documented_sha256_and_redacts_secrets(self) -> None:
        digest = session_checksum("key", "token", "secret")
        self.assertEqual(len(digest), 64)
        redacted = redact_auth_payload(
            {
                "api_key": "dummy-key-value",
                "access_token": "dummy-access-token-value",
                "api_secret": "dummy-api-secret-value",
                "user_id": "AB1234",
            }
        )
        self.assertEqual(redacted["access_token"], "REDACTED")
        self.assertEqual(redacted["api_secret"], "REDACTED")
        self.assertFalse(redacted["secrets_exposed"])
        self.assertNotIn("dummy-access-token-value", str(redacted))
        self.assertNotIn("dummy-api-secret-value", str(redacted))

    def test_session_expiry_is_next_0600_ist(self) -> None:
        morning = datetime(2026, 12, 26, 5, 0, tzinfo=IST)
        after = datetime(2026, 12, 26, 7, 0, tzinfo=IST)
        self.assertEqual(expected_access_token_expiry(morning), datetime(2026, 12, 26, 6, 0, tzinfo=IST))
        self.assertEqual(expected_access_token_expiry(after), datetime(2026, 12, 27, 6, 0, tzinfo=IST))

    def test_live_token_exchange_is_refused_while_auth_gate_is_false(self) -> None:
        called = {"n": 0}

        def transport(_payload):
            called["n"] += 1
            return {"access_token": "should-not-run"}

        controller = ExecutionAuthController(clock=lambda: T0, token_exchange=transport)
        with self.assertRaises(ExecutionAuthError):
            controller.exchange_request_token(
                request_token="dummy-request-token",
                api_key="dummy-api-key",
                api_secret="dummy-api-secret-value",
                now=T0,
            )
        self.assertEqual(called["n"], 0)
        status = controller.public_status(now=T0)
        self.assertFalse(status["authentication_enables_execution"])
        self.assertFalse(status["tokens_exposed"])
        self.assertNotIn("dummy-api-secret-value", str(status))
        self.assertNotIn("dummy-request-token", str(status))
        self.assertNotIn("should-not-run", str(status))

    def test_prepare_login_pauses_at_owner_boundary(self) -> None:
        controller = ExecutionAuthController(clock=lambda: T0)
        status = controller.prepare_login(now=T0)
        self.assertTrue(status["paused_at_login_boundary"])
        self.assertFalse(status["login_started"])
        self.assertEqual(status["operator_boundary"], "OWNER_LOGIN_REQUIRED")

    def test_read_only_observation_is_not_execution_auth(self) -> None:
        status = assess_execution_authentication(
            now=T0,
            read_only_account={"connection_state": "CONNECTED", "freshness": "FRESH", "genuine": True},
        )
        self.assertTrue(status["read_only_session_is_not_execution_auth"])
        self.assertFalse(status["execution_auth_valid"])
        self.assertEqual(status["read_only_observation"]["connection_state"], "CONNECTED")
        self.assertFalse(status["authentication_enables_execution"])

    def test_disconnect_clears_session_without_enabling_execution(self) -> None:
        controller = ExecutionAuthController(clock=lambda: T0)
        status = controller.disconnect(now=T0)
        self.assertTrue(status["disconnected"])
        self.assertFalse(status["order_mutation_enabled"])
        self.assertEqual(status["connection_state"], "DISCONNECTED")
