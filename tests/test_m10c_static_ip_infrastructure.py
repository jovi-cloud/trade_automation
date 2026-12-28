"""M10C: static IP assessment, egress change detection and whitelist preparation."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.compliance.egress_ip import mask_ip  # noqa: E402
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m10.egress_monitor import (  # noqa: E402
    EgressChangeDetector,
    classify_observed_address,
    inspect_static_ip_infrastructure,
)
from src.execution.m10.whitelist import prepare_whitelist_package  # noqa: E402

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)


class StaticIpInfrastructureTests(unittest.TestCase):
    def test_missing_configuration_fails_closed_and_masks_observation(self) -> None:
        report = inspect_static_ip_infrastructure(
            now=T0,
            observer=lambda: "8.8.8.8",
            config_path="missing-static-ip.json",
            dhcp_enabled=True,
            addressing="UNVERIFIED",
        )
        self.assertEqual(report["classification"], "NOT_CONFIGURED")
        self.assertFalse(report["configured"])
        self.assertFalse(report["verified"])
        self.assertFalse(report["ready"])
        self.assertEqual(report["observed_masked"], "8.8.x.x")
        self.assertNotIn("8.8.8.8", str(report))
        self.assertIn("static_ip_configuration", report["missing_evidence"])
        self.assertFalse(report["suitable_for_kite_order_apis"])
        self.assertTrue(report["owner_authorization_required"])
        self.assertFalse(report["purchase_executed"])
        self.assertFalse(report["whitelist_submitted"])

    def test_observed_address_is_not_treated_as_static(self) -> None:
        report = inspect_static_ip_infrastructure(
            now=T0,
            observer=lambda: "1.1.1.1",
            dhcp_enabled=True,
        )
        self.assertFalse(report["verified"])
        self.assertFalse(report["isp_static_allocation_evidence"])
        self.assertEqual(report["addressing"], "DHCP_OBSERVED_NOT_PROVEN_STATIC")
        self.assertIn("isp_static_allocation_evidence", report["missing_evidence"])

    def test_matching_observer_without_allocation_or_whitelist_is_not_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"9.9.9.9"}', encoding="utf-8")
            report = inspect_static_ip_infrastructure(
                now=T0,
                observer=lambda: "9.9.9.9",
                config_path=str(path),
                addressing="STATIC",
                isp_static_allocation_evidence=False,
                broker_whitelist_confirmed=False,
            )
        self.assertTrue(report["configured"])
        self.assertFalse(report["verified"])
        self.assertNotEqual(report["classification"], "VERIFIED")
        self.assertEqual(report["observed_masked"], mask_ip("9.9.9.9"))
        self.assertFalse(report["whitelist_match"])

    def test_verified_requires_allocation_and_broker_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"9.9.9.9","secondary_ip":"1.0.0.1"}', encoding="utf-8")
            report = inspect_static_ip_infrastructure(
                now=T0,
                observer=lambda: "9.9.9.9",
                config_path=str(path),
                addressing="STATIC",
                dhcp_enabled=False,
                isp_static_allocation_evidence=True,
                broker_whitelist_confirmed=True,
            )
        self.assertTrue(report["verified"])
        self.assertEqual(report["classification"], "VERIFIED")
        self.assertTrue(report["whitelist_match"])
        self.assertFalse(report["ready"])
        self.assertFalse(report["suitable_for_kite_order_apis"])

    def test_unexpected_ip_change_is_detected(self) -> None:
        detector = EgressChangeDetector()
        first = inspect_static_ip_infrastructure(
            now=T0,
            observer=lambda: "1.1.1.1",
            detector=detector,
        )
        second = inspect_static_ip_infrastructure(
            now=T0,
            observer=lambda: "8.8.8.8",
            detector=detector,
        )
        self.assertFalse(first["unexpected_ip_change"])
        self.assertTrue(second["unexpected_ip_change"])
        self.assertEqual(second["observed_masked"], "8.8.x.x")

    def test_cgnat_and_missing_observation_fail_closed(self) -> None:
        cgnat = classify_observed_address("100.64.1.20")
        self.assertTrue(cgnat["cgnat"])
        self.assertFalse(cgnat["suitable_public_egress"])
        missing = inspect_static_ip_infrastructure(now=T0, observer=lambda: (_ for _ in ()).throw(RuntimeError("down")))
        self.assertIsNone(missing["observed_masked"])
        self.assertIn("public_egress_observation", missing["missing_evidence"])
        self.assertFalse(missing["verified"])

    def test_whitelist_package_is_prepared_and_not_submitted(self) -> None:
        package = prepare_whitelist_package(
            assessment=inspect_static_ip_infrastructure(now=T0, observer=lambda: "8.8.8.8")
        )
        self.assertFalse(package["submitted"])
        self.assertFalse(package["ready_to_submit"])
        self.assertTrue(package["owner_declaration_required"])
        self.assertTrue(package["broker_requirements"]["primary_required"])
        self.assertTrue(package["broker_requirements"]["secondary_optional"])
        self.assertEqual(package["broker_requirements"]["change_limit"], "once_per_calendar_week")
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
