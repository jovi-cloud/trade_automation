"""M10D: compliance matrix, OPS monitoring, tagging, session policy and RMS separation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, broker_cancel_all_enabled, order_mutation_enabled  # noqa: E402
from src.execution.m10.broker_risk import broker_risk_assessment  # noqa: E402
from src.execution.m10.compliance import compliance_matrix, compliance_ready  # noqa: E402
from src.execution.m10.ops_monitor import (  # noqa: E402
    KIND_BROKER_CONFIRMED,
    KIND_CANCELLATION,
    KIND_DUPLICATE,
    KIND_LOCAL_REFUSAL,
    KIND_MODIFICATION,
    KIND_REJECTION,
    KIND_REQUEST,
    KIND_RETRY,
    KIND_SUBMISSION,
    OpsMonitor,
)
from src.execution.m10.owner_decisions import owner_decision_register  # noqa: E402
from src.execution.m10.session_policy import assess_session_policy, expected_session_expiry  # noqa: E402
from src.execution.m10.tagging import assess_tagging_readiness, refuse_unverified_order_type  # noqa: E402

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)
REQUIRED_CONTROLS = {
    "C_PERSONAL_ACCOUNT",
    "C_STATIC_IP",
    "C_STATIC_IP_SECONDARY",
    "C_OPS_10",
    "C_OPS_ABOVE_10",
    "C_ORDER_TAG",
    "C_FREQUENCY",
    "C_MARKET_IOC",
    "C_UNDERTAKINGS",
    "C_RECORDKEEPING",
    "C_DAILY_LOGOUT",
    "C_SESSION",
    "C_BROKER_RMS",
    "C_INTERNAL_RISK",
    "C_ESTOP",
}


class ComplianceClosureTests(unittest.TestCase):
    def test_fifteen_controls_keep_conservative_classifications(self) -> None:
        rows = {item.control_id: item for item in compliance_matrix()}
        self.assertEqual(set(rows), REQUIRED_CONTROLS)
        self.assertFalse(compliance_ready())
        self.assertEqual(rows["C_STATIC_IP"].classification, "NOT_CONFIGURED")
        self.assertEqual(rows["C_OPS_10"].classification, "REQUIRES_BROKER_ACTION")
        self.assertEqual(rows["C_BROKER_RMS"].classification, "REQUIRES_EXTERNAL_VERIFICATION")
        self.assertEqual(rows["C_PERSONAL_ACCOUNT"].classification, "REQUIRES_OWNER_DECISION")
        for item in rows.values():
            self.assertNotEqual(item.classification, "VERIFIED")

    def test_ops_monitor_distinguishes_local_refusals_from_exchange_operations(self) -> None:
        monitor = OpsMonitor()
        monitor.record(KIND_REQUEST, now=T0, correlation_id="r1")
        monitor.record(KIND_LOCAL_REFUSAL, now=T0, correlation_id="r1", detail="execution_disabled")
        monitor.record(KIND_REJECTION, now=T0, correlation_id="r2")
        monitor.record(KIND_RETRY, now=T0, correlation_id="r2")
        monitor.record(KIND_DUPLICATE, now=T0, correlation_id="r2")
        snap = monitor.snapshot(T0)
        self.assertEqual(snap["current_ops"], 0)
        self.assertEqual(snap["daily_totals"]["local_refusals"], 1)
        self.assertEqual(snap["daily_totals"]["order_requests"], 1)
        self.assertFalse(snap["local_refusal_counts_as_exchange_ops"])
        self.assertTrue(snap["threshold_is_not_exemption"])
        self.assertTrue(snap["live_mutation_disabled"])

        later = T0 + timedelta(milliseconds=100)
        monitor.record(KIND_SUBMISSION, now=later, correlation_id="s1")
        monitor.record(KIND_MODIFICATION, now=later, correlation_id="s1")
        monitor.record(KIND_CANCELLATION, now=later, correlation_id="s1")
        monitor.record(KIND_BROKER_CONFIRMED, now=later, correlation_id="s1")
        counted = monitor.snapshot(later)
        self.assertEqual(counted["current_ops"], 4)
        self.assertEqual(counted["daily_totals"]["exchange_ops"], 4)
        self.assertEqual(counted["threshold_warnings"], [])
        self.assertTrue(counted["audit_records"])
        self.assertIn("5 OPS", counted["configuration_provenance"])

    def test_ops_threshold_warning_and_breach(self) -> None:
        monitor = OpsMonitor()
        for index in range(10):
            monitor.record(KIND_SUBMISSION, now=T0, correlation_id=f"b{index}")
        snap = monitor.snapshot(T0)
        self.assertEqual(snap["current_ops"], 10)
        self.assertIn("client_limit_5_ops", snap["threshold_warnings"])
        self.assertIn("exchange_threshold_10_ops", snap["breach_events"])
        self.assertTrue(snap["ops_above_10_requires_exchange_registration"])

    def test_tagging_and_order_restrictions_fail_closed(self) -> None:
        tagging = assess_tagging_readiness()
        self.assertTrue(tagging["broker_tag_representable"])
        self.assertTrue(tagging["broker_tag_is_not_algo_id"])
        self.assertFalse(tagging["algo_id_fabricated"])
        self.assertTrue(tagging["unverified_algo_id_fails_closed"])
        self.assertFalse(tagging["market_orders_permitted"])
        self.assertFalse(tagging["ioc_orders_permitted"])
        self.assertFalse(tagging["live_test_orders_sent"])
        self.assertFalse(refuse_unverified_order_type("MARKET")["allowed"])
        self.assertFalse(refuse_unverified_order_type("SL-M")["allowed"])
        self.assertFalse(refuse_unverified_order_type("LIMIT", "IOC")["allowed"])
        self.assertTrue(refuse_unverified_order_type("LIMIT", "DAY")["allowed"])
        self.assertTrue(refuse_unverified_order_type("SL", "DAY")["allowed"])

    def test_session_policy_separates_read_only_and_execution_auth(self) -> None:
        created = datetime(2026, 12, 26, 4, 0, tzinfo=timezone.utc)
        expiry = expected_session_expiry(created)
        policy = assess_session_policy(
            now=T0,
            account={"connection_state": "CONNECTED", "freshness": "FRESH"},
            session_created_at=created,
            session_expires_at=expiry,
        )
        self.assertEqual(policy["session_observation"], "READ_ONLY_SESSION_OBSERVED")
        self.assertTrue(policy["daily_logout_required"])
        self.assertTrue(policy["fresh_login_required"])
        self.assertEqual(policy["execution_authentication_state"], "DISABLED")
        self.assertFalse(policy["tokens_exposed"])
        self.assertFalse(policy["session_manipulated"])
        expired = assess_session_policy(
            now=expiry + timedelta(minutes=1),
            account={"connection_state": "CONNECTED", "freshness": "FRESH"},
            session_created_at=created,
            session_expires_at=expiry,
        )
        self.assertTrue(expired["session_expired"])
        self.assertEqual(expired["session_observation"], "SESSION_EXPIRED_OR_UNAVAILABLE")
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)

    def test_broker_rms_is_not_internal_software(self) -> None:
        report = broker_risk_assessment()
        self.assertFalse(report["internal_controls_replace_broker_rms"])
        self.assertFalse(report["broker_rms_verified"])
        names = {item["control"] for item in report["items"]}
        for required in (
            "order_quantity_limits",
            "order_value_limits",
            "exposure",
            "position_limits",
            "daily_loss",
            "rate_limits",
            "rejection_behaviour",
            "emergency_controls",
        ):
            self.assertIn(required, names)
        for item in report["items"]:
            self.assertFalse(item["configured_on_account"])
            self.assertNotEqual(item["broker_side"], item["internal"])

    def test_owner_decisions_are_open_and_undeclared(self) -> None:
        register = owner_decision_register()
        self.assertFalse(register["declarations_made_for_owner"])
        self.assertGreaterEqual(register["open_count"], 8)
        ids = {item["id"] for item in register["open_decisions"]}
        self.assertIn("static_ip_purchase", ids)
        self.assertIn("whitelist_submission", ids)
        self.assertIn("broker_registration_and_undertakings", ids)
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
        self.assertIs(broker_cancel_all_enabled(), False)
