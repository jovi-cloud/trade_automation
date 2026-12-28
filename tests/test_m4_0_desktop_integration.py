"""M4.0 closure: BrokerConnectionPanel registered in QorvexMainWindow; full mocked workflow through the desktop.

Synthetic only: temporary operator root and token store, fixture-mode helper (fake KiteConnect + fake browser
driving the real localhost callback server). No Zerodha contact, no real .kite access, no process changes.
"""

from __future__ import annotations

import logging
import os
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from zoneinfo import ZoneInfo

from src.broker_auth import controller as C
from src.broker_auth import fixtures as fx
from src.broker_auth import gates
from src.broker_auth import models as m
from tests import isolation

SECRETS = (fx.FIXTURE_API_SECRET, fx.FIXTURE_ACCESS_TOKEN, fx.FIXTURE_REQUEST_TOKEN, fx.FIXTURE_USER_ID,
           fx.FIXTURE_API_KEY)


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


def _qt_app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


class _NoLaunch:
    """Live launcher stand-in that records any launch attempt (must never happen at startup)."""

    live = True

    def __init__(self) -> None:
        self.started: list[list[str]] = []

    def start(self, args):
        self.started.append(list(args))
        raise AssertionError("helper launched unexpectedly")


class DesktopIntegrationBase(unittest.TestCase):
    def setUp(self) -> None:
        _qt_app()
        tmp = tempfile.TemporaryDirectory(prefix="m40c_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store_path = self.root / "auth" / "session.json"
        self.store_path.parent.mkdir()
        isolation.assert_outside_protected(self, self.root, self.store_path)
        self.log_records: list[str] = []
        handler = logging.Handler(level=logging.DEBUG)
        handler.emit = lambda rec: self.log_records.append(rec.getMessage())  # type: ignore[assignment]
        root_logger = logging.getLogger()
        old_level = root_logger.level
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.DEBUG)
        self.addCleanup(root_logger.removeHandler, handler)
        self.addCleanup(root_logger.setLevel, old_level)

    def window(self, controller):
        from src.desktop_app.boundary import LocalDeskEngineBoundary
        from src.qorvex_ui.main_window import QorvexMainWindow
        boundary = LocalDeskEngineBoundary(
            project_root=self.root, now_fn=lambda: datetime(2099, 3, 2, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
        win = QorvexMainWindow(boundary=boundary, preferences_path=self.root / "prefs.json", project_root=self.root,
                               journal_path=self.root / "j.sqlite", broker_auth_controller=controller)
        self.addCleanup(win.close)
        return win

    def fixture_controller(self, scenario: str, login_timeout: int = 20) -> C.AuthController:
        env = {k: v for k, v in os.environ.items() if not k.startswith("KITE_") and k != "NIFTY_OPS_DSN"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        launcher = C.SubprocessHelperLauncher(
            fixture_args=("--fixture", scenario, "--token-store", str(self.store_path)), env=env)
        return C.AuthController(launcher, login_timeout_seconds=login_timeout)

    @staticmethod
    def pump_until(win, predicate, timeout: float = 60.0) -> None:
        from PySide6.QtWidgets import QApplication
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            QApplication.processEvents()
            win.broker_panel.controller.pump()
            if predicate():
                return
            time.sleep(0.05)
        raise AssertionError("condition not reached")

    def wait_idle(self, win, timeout: float = 60.0) -> C.AuthSnapshot:
        self.pump_until(win, lambda: not win.broker_panel.controller.busy, timeout)
        return win.broker_panel.controller.snapshot()

    def ui_text(self, win) -> str:
        from PySide6.QtWidgets import QAbstractButton, QLabel
        parts = []
        for w in win.broker_screen.findChildren(QLabel) + win.broker_screen.findChildren(QAbstractButton):
            parts.append(w.text())
            parts.append(w.toolTip())
        parts.append(win.status_lbl.text())
        return "\n".join(parts)

    def assert_no_secrets(self, win) -> None:
        blob = self.ui_text(win) + "\n" + "\n".join(self.log_records) + "\n" + repr(
            win.broker_panel.controller.snapshot())
        for s in SECRETS:
            self.assertNotIn(s, blob)

    def seed_session(self, user_id: str, created_at: datetime) -> None:
        from src.integrations.kite.storage import KiteSession, LocalTokenStore
        LocalTokenStore(self.store_path).save(KiteSession(
            access_token="seeded-token-value-0001", user_id=user_id, user_shortname="Seed", broker="ZERODHA",
            created_at=created_at, api_key_hint="***0001"))


class RegistrationTests(DesktopIntegrationBase):
    def test_panel_registered_visible_and_existing_sections_intact(self) -> None:
        from src.desktop_app.models import NAV_SECTIONS
        from src.historical_intelligence.lab_screen import HISTORICAL_LAB_SECTION
        from src.qorvex_ui.broker_connection_panel import BROKER_CONNECTION_SECTION, BrokerConnectionPanel
        launcher = _NoLaunch()
        win = self.window(C.AuthController(launcher))
        self.assertEqual(len(NAV_SECTIONS), 10)
        self.assertNotIn(BROKER_CONNECTION_SECTION, NAV_SECTIONS)
        for section in (*NAV_SECTIONS, HISTORICAL_LAB_SECTION, BROKER_CONNECTION_SECTION):
            self.assertIn(section, win._screens)
            self.assertIn(section, win._nav_buttons)
        self.assertEqual(win._nav_buttons[BROKER_CONNECTION_SECTION].text(), "⇄ Broker Connection")
        self.assertIsInstance(win.broker_panel, BrokerConnectionPanel)
        win.show()
        for section in NAV_SECTIONS:
            win.select_section(section)
            self.assertEqual(win.active_section, section)
        win._nav_buttons[BROKER_CONNECTION_SECTION].click()
        self.assertEqual(win.active_section, BROKER_CONNECTION_SECTION)
        self.assertIs(win.stack.currentWidget(), win.broker_screen)
        self.assertTrue(win.broker_panel.isVisible())
        win.select_section("Dashboard")
        self.assertEqual(win.pill_real.text(), "REAL EXEC: DISABLED")
        self.assertEqual(launcher.started, [], "startup or navigation launched the helper")
        self.assertEqual(win.broker_panel.controller.state, m.UNKNOWN)

    def test_default_controller_is_live_gated_and_launches_nothing(self) -> None:
        with mock.patch("subprocess.Popen", side_effect=AssertionError("no process at startup")) as popen:
            win = self.window(None)
            win.refresh()
            win.close()
        popen.assert_not_called()
        self.assertFalse(gates.LIVE_BROKER_AUTH_ENABLED)
        panel = win.broker_panel
        self.assertFalse(panel.controller.live_auth_enabled())
        self.assertFalse(panel.connect_btn.isEnabled())
        self.assertFalse(panel.verify_btn.isEnabled())
        self.assertFalse(panel.disconnect_btn.isEnabled())
        self.assertIn("not yet authorised", panel.connect_btn.toolTip())
        self.assertFalse(panel.on_connect())
        self.assertEqual(panel.state_badge.text(), "LIVE LOGIN DISABLED")
        self.assertEqual(panel.guidance_lbl.text(), m.RECOVERY_GUIDANCE[m.LIVE_AUTH_NOT_AUTHORISED])
        self.assertIn("supervisor", panel.notice_lbl.text())

    def test_feed_and_collector_rows_come_from_engine_snapshot(self) -> None:
        win = self.window(C.AuthController(_NoLaunch()))
        dash = win._latest_bundle["dash"]
        self.assertEqual(win.broker_panel.market_badge.text(), dash.feed_overall_state.replace("_", " "))
        self.assertEqual(win.broker_panel.collector_badge.text(), dash.collector_process_state.replace("_", " "))
        self.assertEqual(win.broker_panel.controller.state, m.UNKNOWN)


class MockedWorkflowTests(DesktopIntegrationBase):
    def test_full_connect_verify_disconnect_through_main_window(self) -> None:
        win = self.window(self.fixture_controller("success"))
        panel = win.broker_panel
        self.assertTrue(panel.connect_btn.isEnabled())
        panel.refresh_btn.click()
        snap = self.wait_idle(win)
        self.assertEqual(snap.state, m.DISCONNECTED)
        self.assertEqual(panel.state_badge.text(), "DISCONNECTED")

        prompts = []
        panel._confirm = lambda _p, title, text: prompts.append(text) or True
        panel.connect_btn.click()
        self.assertIn("supervisor", prompts[0])
        self.pump_until(win, lambda: panel.cancel_btn.isEnabled() or not panel.controller.busy)
        snap = self.wait_idle(win)
        self.assertEqual(snap.state, m.CONNECTED_VERIFIED, snap)
        self.assertEqual(panel.state_badge.text(), "CONNECTED")
        self.assertIn("Account: ZX**76", panel.account_lbl.text())
        self.assertIn("Broker: ZERODHA", panel.account_lbl.text())
        self.assertRegex(panel.expiry_lbl.text(), r"Expected expiry: \d{4}-\d\d-\d\dT06:00:00\+05:30 \(in \d+h \d\dm\)")
        self.assertTrue(panel.verified_lbl.text().startswith("Profile verified: 20"))
        self.assertIn("reported separately", panel.message_lbl.text())
        self.assertTrue(self.store_path.exists())

        panel.refresh_btn.click()
        self.assertEqual(self.wait_idle(win).state, m.CONNECTED_UNVERIFIED)
        self.assertEqual(panel.state_badge.text(), "SESSION STORED")
        self.assertEqual(panel.verified_lbl.text(), "Profile verified: not in this check")

        panel.verify_btn.click()
        self.assertEqual(self.wait_idle(win).state, m.CONNECTED_VERIFIED)

        panel.disconnect_btn.click()
        snap = self.wait_idle(win)
        self.assertEqual(snap.state, m.DISCONNECTED)
        self.assertIn("confirmed the API session was revoked", panel.message_lbl.text())
        self.assertFalse(self.store_path.exists())
        self.assert_no_secrets(win)

    def test_declined_confirmation_launches_nothing(self) -> None:
        win = self.window(self.fixture_controller("success"))
        win.broker_panel._confirm = lambda *_a: False
        self.assertFalse(win.broker_panel.on_connect())
        self.assertFalse(win.broker_panel.on_disconnect())
        self.assertEqual(win.broker_panel.controller.last_code, m.NOT_ACKNOWLEDGED)
        self.assertFalse(win.broker_panel.controller.busy)
        self.assertFalse(self.store_path.exists())

    def test_failures_are_represented_with_guidance_and_store_nothing(self) -> None:
        cases = {"cancel": m.CANCELLED, "exchange_fail": m.TOKEN_EXCHANGE_FAILED, "network_fail": m.NETWORK_ERROR,
                 "profile_fail": m.PROFILE_FAILED, "profile_other_account": m.ACCOUNT_MISMATCH,
                 "leaky_error": m.TOKEN_EXCHANGE_FAILED}
        for scenario, code in cases.items():
            with self.subTest(scenario=scenario):
                win = self.window(self.fixture_controller(scenario))
                win.broker_panel._confirm = lambda *_a: True
                win.broker_panel.on_connect()
                snap = self.wait_idle(win)
                self.assertEqual(snap.last_code, code)
                self.assertEqual(win.broker_panel.guidance_lbl.text(), m.RECOVERY_GUIDANCE[code])
                self.assertFalse(self.store_path.exists())
                self.assert_no_secrets(win)
                win.close()

    def test_expired_offline_verified_and_corrupt_states_are_distinguishable(self) -> None:
        win = self.window(self.fixture_controller("success"))
        panel = win.broker_panel
        seen = {}
        self.seed_session(fx.FIXTURE_USER_ID, datetime.now(timezone.utc) - timedelta(days=2))
        panel.refresh_btn.click()
        self.wait_idle(win)
        seen["expired"] = (panel.state_badge.text(), panel.expiry_lbl.text())
        self.assertTrue(panel.expiry_lbl.text().endswith("(passed)"))

        self.seed_session(fx.FIXTURE_USER_ID, datetime.now(timezone.utc))
        panel.refresh_btn.click()
        self.wait_idle(win)
        seen["offline"] = (panel.state_badge.text(),)
        panel.verify_btn.click()
        self.wait_idle(win)
        seen["verified"] = (panel.state_badge.text(),)

        win2 = self.window(self.fixture_controller("profile_expired"))
        win2.broker_panel.refresh_btn.click()
        self.wait_idle(win2)
        win2.broker_panel.verify_btn.click()
        snap = self.wait_idle(win2)
        seen["rejected_by_broker"] = (win2.broker_panel.state_badge.text(),)
        self.assertEqual(snap.last_code, m.SESSION_INVALID)
        self.assertEqual(win2.broker_panel.guidance_lbl.text(), m.RECOVERY_GUIDANCE[m.SESSION_INVALID])

        self.store_path.write_text("{corrupt", encoding="utf-8")
        panel.refresh_btn.click()
        self.wait_idle(win)
        seen["corrupt"] = (panel.state_badge.text(),)

        self.assertEqual(seen["expired"][0], "EXPIRED")
        self.assertEqual(seen["offline"][0], "SESSION STORED")
        self.assertEqual(seen["verified"][0], "CONNECTED")
        self.assertEqual(seen["rejected_by_broker"][0], "EXPIRED")
        self.assertEqual(seen["corrupt"][0], "FAILED")
        self.assertEqual(len({seen[k][0] for k in ("expired", "offline", "verified", "corrupt")}), 4)
        self.assert_no_secrets(win)

    def freeze_engine_context(self, win) -> None:
        """Stop every engine-snapshot writer of the feed/collector rows so the test is the only source."""
        win._timer.stop()
        win._unsubscribe()
        self.pump_until(win, lambda: not win._refresh_in_flight)

    def test_auth_market_data_and_collector_are_independent(self) -> None:
        win = self.window(self.fixture_controller("success"))
        self.freeze_engine_context(win)
        panel = win.broker_panel
        stale = SimpleNamespace(feed_overall_state="FEED_STALE", feed_status_display="STALE 40s",
                                collector_process_state="RECOVERY_FAILED", supervisor_state="RECOVERY_FAILED")
        win._update_broker_panel_context(stale)
        self.assertEqual(panel.market_badge.text(), "FEED STALE")
        self.assertEqual(panel.collector_badge.text(), "RECOVERY FAILED")
        self.assertEqual(panel.controller.state, m.UNKNOWN)

        panel._confirm = lambda *_a: True
        panel.on_connect()
        self.assertEqual(self.wait_idle(win).state, m.CONNECTED_VERIFIED)
        self.assertEqual(panel.market_badge.text(), "FEED STALE")
        self.assertEqual(panel.collector_badge.text(), "RECOVERY FAILED")

        healthy = SimpleNamespace(feed_overall_state="HEALTHY", feed_status_display="", collector_process_state="RUNNING",
                                  supervisor_state="ACTIVE")
        win._update_broker_panel_context(healthy)
        self.assertEqual(panel.controller.state, m.CONNECTED_VERIFIED)
        self.assertEqual((panel.market_badge.text(), panel.collector_badge.text()), ("HEALTHY", "RUNNING"))

        panel.on_disconnect()
        self.assertEqual(self.wait_idle(win).state, m.DISCONNECTED)
        self.assertEqual((panel.market_badge.text(), panel.collector_badge.text()), ("HEALTHY", "RUNNING"))
        mixed = SimpleNamespace(feed_overall_state="HEALTHY", feed_status_display="", collector_process_state="STOPPED",
                                supervisor_state="STOPPED")
        win._update_broker_panel_context(mixed)
        self.assertEqual((panel.market_badge.text(), panel.collector_badge.text()), ("HEALTHY", "STOPPED"))
        self.assertEqual(panel.controller.state, m.DISCONNECTED)

    def test_window_close_terminates_in_flight_login(self) -> None:
        win = self.window(self.fixture_controller("timeout", login_timeout=60))
        win.broker_panel._confirm = lambda *_a: True
        win.broker_panel.on_connect()
        self.pump_until(win, lambda: win.broker_panel.controller.state == m.AWAITING_BROWSER)
        self.assertTrue(win.broker_panel.cancel_btn.isEnabled())
        win.close()
        ctl = win.broker_panel.controller
        self.assertFalse(ctl.busy)
        self.assertEqual(ctl.last_code, m.CANCELLED)
        self.assertFalse(self.store_path.exists())


if __name__ == "__main__":
    unittest.main()
