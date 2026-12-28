"""M10A: static IP, session lifecycle, OPS/compliance matrix and infrastructure."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m10.broker_risk import broker_risk_assessment  # noqa: E402
from src.execution.m10.compliance import compliance_matrix, compliance_ready, matrix_payload  # noqa: E402
from src.execution.m10.infrastructure import REQUIRED_CHECKS, assess_infrastructure  # noqa: E402
from src.execution.m10.session import assess_execution_auth_lifecycle  # noqa: E402
from src.execution.m10.static_ip import assess_static_ip_readiness  # noqa: E402

T0 = datetime(2026, 1, 5, 4, 0, tzinfo=timezone.utc)


class StaticIpTests(unittest.TestCase):
    def test_missing_config_is_not_configured_and_masks_nothing_private(self) -> None:
        report = assess_static_ip_readiness(config_path=Path("missing-static-ip.json"), addressing="DHCP", now=T0)
        payload = report.to_dict()
        self.assertEqual(report.classification, "NOT_CONFIGURED")
        self.assertFalse(report.configured)
        self.assertFalse(report.verified)
        self.assertFalse(payload["ready"])
        self.assertIsNone(report.observed_masked)
        self.assertTrue(report.owner_authorization_required)

    def test_matching_observer_is_not_broker_whitelist_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"8.8.8.8"}', encoding="utf-8")
            report = assess_static_ip_readiness(
                config_path=path,
                observer=lambda: "8.8.8.8",
                addressing="STATIC",
                broker_whitelist_confirmed=False,
                now=T0,
            )
        self.assertTrue(report.configured)
        self.assertTrue(report.verified)
        self.assertEqual(report.classification, "REQUIRES_EXTERNAL_VERIFICATION")
        self.assertEqual(report.observed_masked, "8.8.x.x")
        self.assertFalse(report.to_dict()["ready"])


class SessionLifecycleTests(unittest.TestCase):
    def test_read_only_observation_does_not_enable_execution_auth(self) -> None:
        life = assess_execution_auth_lifecycle(
            now=T0,
            account_connection_state="CONNECTED",
            account_freshness="FRESH",
        )
        payload = life.to_dict()
        self.assertTrue(life.read_only_account_access_enabled)
        self.assertFalse(life.live_broker_auth_enabled)
        self.assertFalse(life.execution_auth_enabled)
        self.assertFalse(life.tokens_exposed)
        self.assertTrue(life.account_observation_separate_from_execution)
        self.assertFalse(payload["execution_authorization_from_login"])
        self.assertIs(LIVE_BROKER_AUTH_ENABLED, False)
        self.assertIs(READ_ONLY_ACCOUNT_ACCESS_ENABLED, True)
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)

    def test_expired_session_fails_closed(self) -> None:
        life = assess_execution_auth_lifecycle(now=T0, session_valid=False)
        self.assertEqual(life.session_observation, "SESSION_EXPIRED_OR_UNAVAILABLE")


class ComplianceAndInfraTests(unittest.TestCase):
    def test_matrix_has_required_fields_and_is_not_ready(self) -> None:
        self.assertFalse(compliance_ready())
        rows = compliance_matrix()
        self.assertGreaterEqual(len(rows), 15)
        required = {
            "evidence",
            "current_status",
            "required_action",
            "responsible_party",
            "dependency",
            "owner_authorization_required",
        }
        for row in rows:
            payload = row.to_dict()
            self.assertTrue(required <= set(payload))
            self.assertNotEqual(payload["classification"], "VERIFIED")
        payload = matrix_payload()
        self.assertFalse(payload["compliance_ready"])
        self.assertFalse(payload["legal_opinion"])
        ids = {row.control_id for row in rows}
        self.assertIn("C_OPS_10", ids)
        self.assertIn("C_UNDERTAKINGS", ids)
        self.assertIn("C_STATIC_IP", ids)

    def test_ops_threshold_is_not_treated_as_bypass(self) -> None:
        ops = next(row for row in compliance_matrix() if row.control_id == "C_OPS_10")
        self.assertEqual(ops.classification, "REQUIRES_BROKER_ACTION")
        market = next(row for row in compliance_matrix() if row.control_id == "C_MARKET_IOC")
        self.assertEqual(market.classification, "REQUIRES_OWNER_DECISION")

    def test_broker_rms_is_distinct_from_internal_controls(self) -> None:
        report = broker_risk_assessment()
        self.assertFalse(report["internal_controls_replace_broker_rms"])
        self.assertFalse(report["broker_rms_verified"])
        self.assertGreaterEqual(len(report["items"]), 9)

    def test_missing_infrastructure_fails_closed(self) -> None:
        report = assess_infrastructure({}, now=T0)
        self.assertEqual(report.overall, "NOT_READY")
        self.assertEqual(len(report.checks), len(REQUIRED_CHECKS))
        self.assertTrue(report.blockers)
        self.assertFalse(report.to_dict()["ready"])
