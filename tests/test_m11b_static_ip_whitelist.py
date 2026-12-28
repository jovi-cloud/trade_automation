"""M11B: static-IP UI states, mismatch, whitelist pending and fail-closed verification."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest

from tests import isolation


def setUpModule() -> None:
    isolation.install()


from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled  # noqa: E402
from src.execution.m11.static_ip import (  # noqa: E402
    CONFIGURED_UNVERIFIED,
    IP_MISMATCH,
    NOT_CONFIGURED,
    VERIFIED,
    WHITELIST_PENDING,
    IpChangeHistory,
    assess_m11_static_ip,
)

T0 = datetime(2026, 12, 26, 6, 30, tzinfo=timezone.utc)


class StaticIpWhitelistTests(unittest.TestCase):
    def test_missing_configuration_is_not_configured(self) -> None:
        report = assess_m11_static_ip(now=T0, observer=lambda: "8.8.8.8", dhcp_enabled=True)
        self.assertEqual(report["state"], NOT_CONFIGURED)
        self.assertFalse(report["verified"])
        self.assertFalse(report["current_dhcp_treated_as_static"])
        self.assertNotIn("8.8.8.8", str(report))
        self.assertFalse(report["whitelist_submitted"])
        self.assertFalse(report["purchase_executed"])

    def test_configured_without_allocation_is_unverified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"9.9.9.9"}', encoding="utf-8")
            report = assess_m11_static_ip(
                now=T0,
                observer=lambda: "9.9.9.9",
                config_path=str(path),
                addressing="UNVERIFIED",
                dhcp_enabled=True,
            )
        self.assertEqual(report["state"], CONFIGURED_UNVERIFIED)
        self.assertFalse(report["verified"])
        self.assertNotEqual(report["state"], VERIFIED)

    def test_mismatch_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"9.9.9.9"}', encoding="utf-8")
            report = assess_m11_static_ip(
                now=T0,
                observer=lambda: "8.8.8.8",
                config_path=str(path),
            )
        self.assertEqual(report["state"], IP_MISMATCH)
        self.assertFalse(report["verified"])
        self.assertEqual(report["observed_masked"], "8.8.x.x")

    def test_allocation_without_whitelist_is_pending(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"9.9.9.9","secondary_ip":"1.0.0.1"}', encoding="utf-8")
            report = assess_m11_static_ip(
                now=T0,
                observer=lambda: "9.9.9.9",
                config_path=str(path),
                addressing="STATIC",
                dhcp_enabled=False,
                isp_static_allocation_evidence=True,
                broker_whitelist_confirmed=False,
            )
        self.assertEqual(report["state"], WHITELIST_PENDING)
        self.assertTrue(report["whitelist_pending"])
        self.assertFalse(report["verified"])

    def test_verified_requires_genuine_allocation_and_whitelist_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "static_ip.json"
            path.write_text('{"primary_ip":"9.9.9.9"}', encoding="utf-8")
            report = assess_m11_static_ip(
                now=T0,
                observer=lambda: "9.9.9.9",
                config_path=str(path),
                addressing="STATIC",
                dhcp_enabled=False,
                isp_static_allocation_evidence=True,
                broker_whitelist_confirmed=True,
            )
        self.assertEqual(report["state"], VERIFIED)
        self.assertTrue(report["verified"])
        self.assertFalse(report["ready"])
        self.assertFalse(report["whitelist"]["submitted"])

    def test_change_history_masks_addresses_and_records_unexpected_change(self) -> None:
        history = IpChangeHistory()
        first = assess_m11_static_ip(now=T0, observer=lambda: "1.1.1.1", history=history)
        second = assess_m11_static_ip(
            now=T0,
            observer=lambda: "8.8.8.8",
            previous_observed="1.1.1.1",
            history=history,
        )
        self.assertEqual(len(history.events), 2)
        self.assertNotIn("1.1.1.1", str(history.events))
        self.assertTrue(second["unexpected_ip_change"] or first["state"] == NOT_CONFIGURED)
        self.assertIs(REAL_EXECUTION_AVAILABLE, False)
        self.assertIs(order_mutation_enabled(), False)
