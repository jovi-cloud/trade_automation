"""M4.0 in-app Zerodha authentication: synthetic tests only.

No test contacts Zerodha, reads or writes the real .kite directory, or starts/stops any production process. The
helper is exercised in fixture mode (fake KiteConnect + fake browser driving the real localhost callback server)
with token stores under a temporary directory.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from src.broker_auth import controller as C
from src.broker_auth import fixtures as fx
from src.broker_auth import gates
from src.broker_auth import helper as H
from src.broker_auth import models as m
from src.broker_auth import protocol as P
from tests import isolation

REPO_ROOT = Path(__file__).resolve().parents[1]
SECRETS = (fx.FIXTURE_API_SECRET, fx.FIXTURE_ACCESS_TOKEN, fx.FIXTURE_REQUEST_TOKEN, fx.FIXTURE_USER_ID)


def setUpModule() -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    isolation.install()


class _TempStore(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="m40_auth_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.store_path = self.dir / "session.json"
        isolation.assert_outside_protected(self, self.store_path)

    def run_helper(self, *args: str, scenario: str = "success", environ: dict | None = None):
        lines: list[str] = []
        argv = list(args) + ["--fixture", scenario, "--token-store", str(self.store_path)]
        rc = H.main(argv, emit_line=lines.append, environ=environ or {})
        events = [P.decode_line(line) for line in lines]
        blob = "\n".join(lines)
        for s in SECRETS:
            self.assertNotIn(s, blob, "helper output leaked a secret or the full account id")
        return rc, events

    @staticmethod
    def result(events):
        res = [e for e in events if e["event"] == P.EVENT_RESULT]
        assert len(res) == 1, events
        return res[0]

    def seed_session(self, user_id: str, created_at: datetime | None = None) -> None:
        from src.integrations.kite.storage import KiteSession, LocalTokenStore
        LocalTokenStore(self.store_path).save(KiteSession(
            access_token="seeded-token-value-0001", user_id=user_id, user_shortname="Seed", broker="ZERODHA",
            created_at=created_at or datetime.now(timezone.utc), api_key_hint="***0001"))


class ModelsTests(unittest.TestCase):
    def test_mask_account_id(self) -> None:
        self.assertEqual(m.mask_account_id("AB1234"), "AB**34")
        self.assertEqual(m.mask_account_id("ABCDEFGH"), "AB****GH")
        self.assertEqual(m.mask_account_id("ABCD"), "A**D")
        self.assertEqual(m.mask_account_id("AB"), "A*")
        self.assertIsNone(m.mask_account_id(None))
        self.assertIsNone(m.mask_account_id("  "))
        self.assertNotIn("1234", m.mask_account_id("AB1234"))

    def test_expected_expiry_is_next_0600_ist(self) -> None:
        before = datetime(2026, 12, 23, 5, 30, tzinfo=m.IST)
        after = datetime(2026, 12, 23, 9, 15, tzinfo=m.IST)
        self.assertEqual(m.expected_expiry(before), datetime(2026, 12, 23, 6, 0, tzinfo=m.IST))
        self.assertEqual(m.expected_expiry(after), datetime(2026, 12, 24, 6, 0, tzinfo=m.IST))
        utc_evening = datetime(2026, 12, 23, 20, 0, tzinfo=timezone.utc)  # 01:30 IST on the 24th
        self.assertEqual(m.expected_expiry(utc_evening), datetime(2026, 12, 24, 6, 0, tzinfo=m.IST))
        with self.assertRaises(ValueError):
            m.expected_expiry(datetime(2026, 12, 23, 9, 0))

    def test_session_status_validity_and_state(self) -> None:
        created = datetime(2026, 12, 23, 9, 0, tzinfo=m.IST)
        live = m.SessionStatus.from_metadata(user_id="AB1234", broker="ZERODHA", created_at=created,
                                             api_key_hint="***abcd", now=created + timedelta(hours=3))
        self.assertEqual(live.validity, m.SESSION_PRESENT)
        self.assertEqual(live.masked_account, "AB**34")
        self.assertEqual(live.seconds_to_expiry, 18 * 3600)
        dead = m.SessionStatus.from_metadata(user_id="AB1234", broker=None, created_at=created, api_key_hint=None,
                                             now=created + timedelta(days=1))
        self.assertEqual(dead.validity, m.SESSION_EXPIRED)
        self.assertEqual(dead.seconds_to_expiry, 0)
        self.assertEqual(m.state_for_session(live, True), m.CONNECTED_UNVERIFIED)
        self.assertEqual(m.state_for_session(dead, True), m.EXPIRED)
        self.assertEqual(m.state_for_session(None, True), m.DISCONNECTED)
        self.assertEqual(m.state_for_session(live, False), m.NOT_CONFIGURED)
        self.assertEqual(m.state_for_session(m.SessionStatus(validity=m.SESSION_CORRUPT), True), m.FAILED)

    def test_every_code_and_state_has_text(self) -> None:
        for code in m.ERROR_CODES:
            self.assertIn(code, m.RECOVERY_GUIDANCE)
        for st in m.STATES:
            self.assertIn(st, m.STATE_TEXT)
        self.assertIn("supervisor", m.SUPERVISOR_NOTICE)
        self.assertIn("does not mean", m.SUPERVISOR_NOTICE)


class ProtocolTests(unittest.TestCase):
    def test_round_trip(self) -> None:
        line = P.encode_event({"event": P.EVENT_RESULT, "ok": True, "code": m.OK, "message": "Done.",
                               "session": {"validity": "PRESENT", "masked_account": "AB**34"}})
        self.assertEqual(P.decode_line(line)["session"]["masked_account"], "AB**34")

    def test_rejections(self) -> None:
        bad = [
            {"v": 1, "event": "RESULT", "access_token": "x"},
            {"v": 2, "event": "RESULT"},
            {"v": 1, "event": "OTHER"},
            {"v": 1, "event": "RESULT", "message": ["list"]},
            {"v": 1, "event": "RESULT", "message": "token " + "a1B2" * 8},
            {"v": 1, "event": "RESULT", "message": "access_token=abc"},
            {"v": 1, "event": "RESULT", "session": {"access_token": "x"}},
            {"v": 1, "event": "RESULT", "session": {"masked_account": {"nested": 1}}},
        ]
        for event in bad:
            with self.assertRaises(P.ProtocolViolation, msg=event):
                P.decode_line(json.dumps(event))
        with self.assertRaises(P.ProtocolViolation):
            P.decode_line("not json")
        with self.assertRaises(P.ProtocolViolation):
            P.decode_line("x" * (P.MAX_LINE_BYTES + 1))
        with self.assertRaises(P.ProtocolViolation):
            P.encode_event({"event": "RESULT", "message": "has my-secret-value"}, ("my-secret-value",))


class HelperFixtureTests(_TempStore):
    def test_login_success_verifies_before_storing_and_masks_identity(self) -> None:
        rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10")
        self.assertEqual(rc, H.EXIT_OK)
        states = [e["state"] for e in events if e["event"] == P.EVENT_STATE]
        self.assertEqual(states, [m.AWAITING_BROWSER, m.EXCHANGING, m.VERIFYING, m.STORING])
        res = self.result(events)
        self.assertTrue(res["ok"])
        self.assertEqual(res["session"]["masked_account"], "ZX**76")
        self.assertTrue(res["session"]["verified"])
        self.assertEqual(res["session"]["validity"], m.SESSION_PRESENT)
        self.assertTrue(res["session"]["expected_expiry"].endswith("06:00:00+05:30"))
        self.assertIn("reported separately", res["message"])
        stored = json.loads(self.store_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["user_id"], fx.FIXTURE_USER_ID)
        self.assertNotIn("api_secret", stored)
        self.assertNotIn(fx.FIXTURE_API_SECRET, self.store_path.read_text(encoding="utf-8"))

    def test_login_requires_supervisor_acknowledgement(self) -> None:
        rc, events = self.run_helper("login")
        self.assertEqual(rc, H.EXIT_NOT_ACKNOWLEDGED)
        self.assertEqual(self.result(events)["code"], m.NOT_ACKNOWLEDGED)
        self.assertFalse(self.store_path.exists())

    def test_failure_scenarios_never_store_a_session(self) -> None:
        cases = {"cancel": m.CANCELLED, "exchange_fail": m.TOKEN_EXCHANGE_FAILED, "network_fail": m.NETWORK_ERROR,
                 "profile_fail": m.PROFILE_FAILED, "profile_expired": m.SESSION_INVALID,
                 "profile_other_account": m.ACCOUNT_MISMATCH, "leaky_error": m.TOKEN_EXCHANGE_FAILED}
        for scenario, code in cases.items():
            with self.subTest(scenario=scenario):
                rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10",
                                             scenario=scenario)
                res = self.result(events)
                self.assertEqual(rc, H.EXIT_FAILED)
                self.assertEqual(res["code"], code)
                self.assertEqual(res["guidance"], m.RECOVERY_GUIDANCE[code])
                self.assertFalse(self.store_path.exists(), f"{scenario} stored a session")

    def test_callback_timeout(self) -> None:
        rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "1",
                                     scenario="timeout")
        self.assertEqual(self.result(events)["code"], m.CALLBACK_TIMEOUT)
        self.assertFalse(self.store_path.exists())

    def test_expected_account_mismatch_refuses(self) -> None:
        rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10",
                                     environ={H.EXPECTED_ACCOUNT_ENV: "AA0000"})
        self.assertEqual(self.result(events)["code"], m.ACCOUNT_MISMATCH)
        self.assertFalse(self.store_path.exists())
        rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10",
                                     environ={H.EXPECTED_ACCOUNT_ENV: fx.FIXTURE_USER_ID})
        self.assertTrue(self.result(events)["ok"])

    def test_account_change_requires_confirmation(self) -> None:
        self.seed_session(fx.FIXTURE_OTHER_USER_ID)
        before = self.store_path.read_bytes()
        rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10")
        res = self.result(events)
        self.assertEqual(res["code"], m.ACCOUNT_MISMATCH)
        self.assertEqual(res["session"]["masked_account"], "QQ**11")
        self.assertEqual(self.store_path.read_bytes(), before)
        rc, events = self.run_helper("login", "--acknowledge-collector-restart", "--allow-account-change",
                                     "--timeout-seconds", "10")
        self.assertTrue(self.result(events)["ok"])
        self.assertEqual(json.loads(self.store_path.read_text(encoding="utf-8"))["user_id"], fx.FIXTURE_USER_ID)

    def test_status_missing_present_expired_corrupt(self) -> None:
        rc, events = self.run_helper("status")
        status = [e for e in events if e["event"] == P.EVENT_STATUS][0]
        self.assertEqual(status["state"], m.DISCONNECTED)
        self.assertEqual(status["session"]["validity"], m.SESSION_MISSING)

        self.seed_session("AB1234")
        res = self.result(self.run_helper("status")[1])
        self.assertEqual(res["session"]["validity"], m.SESSION_PRESENT)
        self.assertEqual(res["session"]["masked_account"], "AB**34")
        self.assertFalse(res["session"]["verified"])

        self.seed_session("AB1234", created_at=datetime.now(timezone.utc) - timedelta(days=2))
        self.assertEqual(self.result(self.run_helper("status")[1])["session"]["validity"], m.SESSION_EXPIRED)

        self.store_path.write_text("{not json", encoding="utf-8")
        events = self.run_helper("status")[1]
        self.assertEqual([e for e in events if e["event"] == P.EVENT_STATUS][0]["state"], m.FAILED)
        self.assertEqual(self.result(events)["session"]["validity"], m.SESSION_CORRUPT)

    def test_verify_and_disconnect(self) -> None:
        self.assertEqual(self.result(self.run_helper("verify")[1])["code"], m.SESSION_INVALID)  # no session
        self.seed_session(fx.FIXTURE_USER_ID)
        res = self.result(self.run_helper("verify")[1])
        self.assertTrue(res["ok"])
        self.assertTrue(res["session"]["verified"])
        self.assertEqual(self.result(self.run_helper("verify", scenario="profile_expired")[1])["code"],
                         m.SESSION_INVALID)
        self.assertEqual(self.result(self.run_helper("verify", scenario="profile_other_account")[1])["code"],
                         m.ACCOUNT_MISMATCH)
        rc, events = self.run_helper("disconnect")
        self.assertEqual(rc, H.EXIT_NOT_ACKNOWLEDGED)
        self.assertTrue(self.store_path.exists())
        rc, events = self.run_helper("disconnect", "--acknowledge-collector-restart")
        self.assertEqual(rc, H.EXIT_OK)
        self.assertIn("confirmed the API session was revoked", self.result(events)["message"])
        self.assertTrue(self.result(events)["remote_revoked"])
        self.assertFalse(self.store_path.exists())

    def test_fixture_mode_refuses_non_temporary_and_kite_paths(self) -> None:
        for path in (REPO_ROOT / "m40_should_not_exist" / "session.json",
                     self.dir / ".kite" / "session.json"):
            lines: list[str] = []
            rc = H.main(["login", "--acknowledge-collector-restart", "--fixture", "success", "--token-store",
                         str(path)], emit_line=lines.append, environ={})
            self.assertEqual(P.decode_line(lines[-1])["code"], m.FIXTURE_PATH_REFUSED)
            self.assertNotEqual(rc, H.EXIT_OK)
            self.assertFalse(path.exists())
        self.assertFalse((REPO_ROOT / "m40_should_not_exist").exists())

    def test_error_code_mapping(self) -> None:
        from src.integrations.kite.errors import KiteCallbackError, KiteConfigError
        self.assertEqual(H._error_code(KiteCallbackError("Could not bind local callback server")),
                         m.CALLBACK_PORT_IN_USE)
        self.assertEqual(H._error_code(KiteCallbackError("Timed out after 5s")), m.CALLBACK_TIMEOUT)
        self.assertEqual(H._error_code(KiteConfigError("Missing")), m.CONFIG_MISSING)
        self.assertEqual(H._error_code(OSError("disk")), m.STORE_ERROR)


class HelperLiveGateTests(unittest.TestCase):
    def test_live_commands_refused_before_any_credential_or_store_access(self) -> None:
        self.assertFalse(gates.live_broker_auth_enabled())
        with mock.patch.object(H, "_build_context", side_effect=AssertionError("must not build live context")):
            for argv in (["login", "--acknowledge-collector-restart"], ["verify"],
                         ["disconnect", "--acknowledge-collector-restart"], ["login"]):
                lines: list[str] = []
                rc = H.main(argv, emit_line=lines.append, environ={})
                self.assertEqual(rc, H.EXIT_NOT_AUTHORISED, argv)
                self.assertEqual(P.decode_line(lines[-1])["code"], m.LIVE_AUTH_NOT_AUTHORISED)

    def test_usage_errors(self) -> None:
        self.assertEqual(H.main(["bogus"], emit_line=lambda _l: None, environ={}), H.EXIT_USAGE)


# ---------------------------------------------------------------------- controller (scripted helper)

def _line(event: dict) -> str:
    return P.encode_event(event)


class FakeProc:
    def __init__(self, lines, rc: int | None = 0):
        self.lines = list(lines)
        self.rc = rc
        self.delivered = False
        self.terminated = False

    def read_lines(self):
        if self.delivered:
            return []
        self.delivered = True
        return self.lines

    def returncode(self):
        if self.terminated:
            return -15
        return self.rc if self.delivered else None

    def terminate(self):
        self.terminated = True


class FakeLauncher:
    def __init__(self, *procs, live: bool = False):
        self.procs = list(procs)
        self.live = live
        self.started: list[list[str]] = []

    def start(self, args):
        self.started.append(list(args))
        return self.procs.pop(0)


def _status_result(validity="PRESENT", masked="AB**34", verified=False, ok=True, code=m.OK):
    return _line({"event": P.EVENT_RESULT, "ok": ok, "code": code, "message": "m", "configured": True,
                  "guidance": m.RECOVERY_GUIDANCE[code],
                  "session": {"validity": validity, "masked_account": masked, "verified": verified,
                              "broker": "ZERODHA", "expected_expiry": "2026-12-24T06:00:00+05:30",
                              "seconds_to_expiry": 3600}})


class ControllerTests(unittest.TestCase):
    def test_refresh_status_states(self) -> None:
        launcher = FakeLauncher(FakeProc([_status_result()]), FakeProc([_status_result(validity="MISSING")]),
                                FakeProc([_status_result(validity="EXPIRED")]))
        ctl = C.AuthController(launcher)
        seen = []
        ctl.add_listener(seen.append)
        self.assertTrue(ctl.refresh_status())
        self.assertEqual(ctl.pump().state, m.CONNECTED_UNVERIFIED)
        self.assertEqual(ctl.snapshot().masked_account, "AB**34")
        ctl.refresh_status()
        self.assertEqual(ctl.pump().state, m.DISCONNECTED)
        ctl.refresh_status()
        self.assertEqual(ctl.pump().state, m.EXPIRED)
        self.assertTrue(seen)
        self.assertEqual(launcher.started[0], ["status"])

    def test_live_launcher_blocks_mutations_but_allows_offline_status(self) -> None:
        launcher = FakeLauncher(FakeProc([_status_result()]), live=True)
        ctl = C.AuthController(launcher)
        self.assertFalse(ctl.live_auth_enabled())
        self.assertFalse(ctl.connect(acknowledged=True))
        self.assertFalse(ctl.disconnect(acknowledged=True))
        self.assertFalse(ctl.verify())
        self.assertEqual(ctl.state, m.LIVE_AUTH_NOT_AUTHORISED)
        self.assertEqual(launcher.started, [])
        self.assertTrue(ctl.refresh_status())
        self.assertEqual(launcher.started, [["status"]])

    def test_connect_requires_acknowledgement(self) -> None:
        launcher = FakeLauncher()
        ctl = C.AuthController(launcher)
        self.assertFalse(ctl.connect(acknowledged=False))
        self.assertFalse(ctl.disconnect(acknowledged=False))
        self.assertEqual(ctl.last_code, m.NOT_ACKNOWLEDGED)
        self.assertEqual(launcher.started, [])

    def test_connect_progress_and_success(self) -> None:
        lines = [_line({"event": P.EVENT_STATE, "state": s, "message": m.STATE_TEXT[s]})
                 for s in (m.AWAITING_BROWSER, m.EXCHANGING, m.VERIFYING, m.STORING)]
        lines.append(_status_result(verified=True))
        launcher = FakeLauncher(FakeProc(lines))
        ctl = C.AuthController(launcher, login_timeout_seconds=60)
        states = []
        ctl.add_listener(lambda s: states.append(s.state))
        self.assertTrue(ctl.connect(acknowledged=True))
        self.assertEqual(ctl.state, m.CONNECTING)
        self.assertIn("--acknowledge-collector-restart", launcher.started[0])
        snap = ctl.pump()
        self.assertEqual(snap.state, m.CONNECTED_VERIFIED)
        self.assertFalse(snap.busy)
        self.assertEqual(states[:5], [m.CONNECTING, m.AWAITING_BROWSER, m.EXCHANGING, m.VERIFYING, m.STORING])

    def test_protocol_violation_terminates_helper_and_hides_content(self) -> None:
        secret = "a1B2" * 8
        proc = FakeProc([json.dumps({"v": 1, "event": "RESULT", "message": f"token {secret}"})], rc=None)
        ctl = C.AuthController(FakeLauncher(proc))
        ctl.refresh_status()
        snap = ctl.pump()
        self.assertTrue(proc.terminated)
        self.assertEqual(snap.state, m.FAILED)
        self.assertEqual(snap.last_code, m.PROTOCOL_VIOLATION)
        self.assertNotIn(secret, repr(snap))

    def test_helper_crash_timeout_cancel_busy_and_launch_failure(self) -> None:
        ctl = C.AuthController(FakeLauncher(FakeProc([], rc=1)))
        ctl.refresh_status()
        self.assertEqual(ctl.pump().last_code, m.HELPER_CRASHED)

        now = [0.0]
        slow = FakeProc([], rc=None)
        ctl = C.AuthController(FakeLauncher(slow), clock=lambda: now[0], short_op_timeout_seconds=5)
        ctl.refresh_status()
        self.assertTrue(ctl.pump().busy)
        now[0] = 6.0
        snap = ctl.pump()
        self.assertTrue(slow.terminated)
        self.assertEqual(snap.last_code, m.HELPER_TIMEOUT)
        self.assertEqual(snap.state, m.FAILED)

        pending = FakeProc([], rc=None)
        ctl = C.AuthController(FakeLauncher(pending))
        ctl.connect(acknowledged=True)
        self.assertFalse(ctl.refresh_status())
        self.assertEqual(ctl.last_code, m.BUSY)
        ctl.cancel()
        self.assertTrue(pending.terminated)
        self.assertEqual(ctl.last_code, m.CANCELLED)
        self.assertFalse(ctl.busy)

        class Boom:
            live = False

            def start(self, args):
                raise OSError("no python")

        ctl = C.AuthController(Boom())
        self.assertFalse(ctl.refresh_status())
        self.assertEqual((ctl.state, ctl.last_code), (m.FAILED, m.HELPER_CRASHED))

    def test_failure_results_keep_session_state(self) -> None:
        launcher = FakeLauncher(FakeProc([_status_result()]),
                                FakeProc([_status_result(ok=False, code=m.SESSION_INVALID)]),
                                FakeProc([_status_result(ok=False, code=m.CANCELLED)]),
                                FakeProc([_line({"event": P.EVENT_RESULT, "ok": False, "code": m.CONFIG_MISSING,
                                                 "configured": False})]))
        ctl = C.AuthController(launcher)
        ctl.refresh_status(); ctl.pump()
        ctl.verify()
        self.assertEqual(ctl.pump().state, m.EXPIRED)
        ctl.connect(acknowledged=True)
        snap = ctl.pump()
        self.assertEqual(snap.state, m.CONNECTED_UNVERIFIED)
        self.assertEqual(snap.guidance, m.RECOVERY_GUIDANCE[m.CANCELLED])
        ctl.refresh_status()
        self.assertEqual(ctl.pump().state, m.NOT_CONFIGURED)

    def test_auth_and_market_data_are_independent(self) -> None:
        ctl = C.AuthController(FakeLauncher(FakeProc([_status_result(verified=True)])))
        ctl.refresh_status()
        auth = ctl.pump()
        self.assertEqual(auth.state, m.CONNECTED_VERIFIED)
        overview = C.compose_overview(auth, None)
        self.assertEqual(overview.market_data.state, "NOT_REPORTED")
        stale = C.compose_overview(auth, C.MarketDataStatus(state="FEED_STALE", detail="no ticks"))
        self.assertEqual(stale.broker_session.state, m.CONNECTED_VERIFIED)
        self.assertEqual(stale.market_data.state, "FEED_STALE")
        disconnected = C.AuthSnapshot(**{**auth.__dict__, "state": m.DISCONNECTED})
        self.assertEqual(C.compose_overview(disconnected, C.MarketDataStatus(state="HEALTHY")).market_data.state,
                         "HEALTHY")


# ---------------------------------------------------------------------- real helper subprocess (fixture mode)

class SubprocessHelperTests(_TempStore):
    def launcher(self, scenario: str) -> C.SubprocessHelperLauncher:
        env = {k: v for k, v in os.environ.items() if not k.startswith("KITE_") and k != "NIFTY_OPS_DSN"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return C.SubprocessHelperLauncher(
            fixture_args=("--fixture", scenario, "--token-store", str(self.store_path)), env=env)

    def test_full_connect_status_disconnect_cycle(self) -> None:
        ctl = C.AuthController(self.launcher("success"), login_timeout_seconds=20)
        self.assertTrue(ctl.live_auth_enabled())
        ctl.refresh_status()
        self.assertEqual(ctl.wait(60).state, m.DISCONNECTED)
        self.assertTrue(ctl.connect(acknowledged=True))
        snap = ctl.wait(60)
        self.assertEqual(snap.state, m.CONNECTED_VERIFIED, snap)
        self.assertEqual(snap.masked_account, "ZX**76")
        self.assertNotIn(fx.FIXTURE_USER_ID, repr(snap))
        self.assertTrue(self.store_path.exists())
        ctl.refresh_status()
        self.assertEqual(ctl.wait(60).state, m.CONNECTED_UNVERIFIED)
        ctl.disconnect(acknowledged=True)
        self.assertEqual(ctl.wait(60).state, m.DISCONNECTED)
        self.assertFalse(self.store_path.exists())

    def test_cancel_terminates_waiting_helper(self) -> None:
        ctl = C.AuthController(self.launcher("timeout"), login_timeout_seconds=60)
        ctl.connect(acknowledged=True)
        import time
        deadline = time.monotonic() + 60
        while ctl.state != m.AWAITING_BROWSER and time.monotonic() < deadline:
            ctl.pump()
            time.sleep(0.05)
        self.assertEqual(ctl.state, m.AWAITING_BROWSER)
        ctl.cancel()
        self.assertEqual(ctl.last_code, m.CANCELLED)
        self.assertFalse(ctl.busy)
        self.assertFalse(self.store_path.exists())

    def test_profile_failure_through_process_boundary(self) -> None:
        ctl = C.AuthController(self.launcher("profile_fail"), login_timeout_seconds=20)
        ctl.connect(acknowledged=True)
        snap = ctl.wait(60)
        self.assertEqual(snap.last_code, m.PROFILE_FAILED)
        self.assertEqual(snap.guidance, m.RECOVERY_GUIDANCE[m.PROFILE_FAILED])
        self.assertFalse(self.store_path.exists())


# ---------------------------------------------------------------------- import boundaries and gates

def _modules_after_import(code: str) -> set[str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KITE_") and k != "NIFTY_OPS_DSN"}
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    out = subprocess.run([sys.executable, "-c", code + "\nimport sys, json; print(json.dumps(sorted(sys.modules)))"],
                         cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise AssertionError(out.stderr[-2000:])
    return set(json.loads(out.stdout.strip().splitlines()[-1]))


class BoundaryTests(unittest.TestCase):
    def test_controller_never_loads_credentials_or_kite_client(self) -> None:
        mods = _modules_after_import("import src.broker_auth.controller")
        for forbidden in ("kiteconnect", "dotenv", "src.integrations.kite.config", "src.integrations.kite.storage",
                          "src.integrations.kite.auth", "src.broker_auth.helper", "src.broker_auth.fixtures"):
            self.assertNotIn(forbidden, mods)

    def test_panel_adds_no_helper_code_and_never_loads_the_secret(self) -> None:
        # The pre-existing qorvex_ui.widgets import chain already imports Kite modules; the panel must not add the
        # helper and must never call load_kite_config (which is what reads the API secret).
        mods = _modules_after_import("import src.qorvex_ui.broker_connection_panel")
        self.assertNotIn("src.broker_auth.helper", mods)
        self.assertNotIn("src.broker_auth.fixtures", mods)
        code = (
            "import os\nos.environ['QT_QPA_PLATFORM']='offscreen'\n"
            "import src.integrations.kite.config as kc\n"
            "def _boom(*a, **k):\n    raise SystemExit(97)\n"
            "kc.load_kite_config = _boom\n"
            "from PySide6.QtWidgets import QApplication\napp = QApplication([])\n"
            "from src.broker_auth.controller import AuthController\n"
            "from src.qorvex_ui.broker_connection_panel import BrokerConnectionPanel\n"
            "class L:\n    live = True\n    def start(self, a):\n        raise RuntimeError('no launch')\n"
            "p = BrokerConnectionPanel(AuthController(L()), confirm=lambda *a: True)\n"
            "p.on_connect(); p.on_disconnect(); p.controller.verify(); p.controller.refresh_status(); p._tick()\n"
        )
        self.assertIn("src.qorvex_ui.broker_connection_panel", _modules_after_import(code))

    def test_collector_import_closure_excludes_m40_modules(self) -> None:
        mods = _modules_after_import("import src.integrations.kite.collector_cli")
        self.assertFalse({x for x in mods if x.startswith("src.broker_auth")})
        self.assertNotIn("src.qorvex_ui.broker_connection_panel", mods)

    def test_execution_and_auth_gates_remain_disabled(self) -> None:
        from src.execution import gates as exec_gates
        self.assertFalse(exec_gates.REAL_EXECUTION_AVAILABLE)
        self.assertFalse(exec_gates.order_mutation_enabled())
        self.assertFalse(gates.LIVE_BROKER_AUTH_ENABLED)


# ---------------------------------------------------------------------- Qt panel

class PanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_live_disabled_panel(self) -> None:
        from src.qorvex_ui.broker_connection_panel import BrokerConnectionPanel
        launcher = FakeLauncher(live=True)
        ctl = C.AuthController(launcher)
        confirm = mock.Mock(return_value=True)
        panel = BrokerConnectionPanel(ctl, confirm=confirm)
        self.assertFalse(panel.connect_btn.isEnabled())
        self.assertFalse(panel.disconnect_btn.isEnabled())
        self.assertTrue(panel.refresh_btn.isEnabled())
        self.assertIn("not yet authorised", panel.connect_btn.toolTip())
        self.assertFalse(panel.on_connect())
        confirm.assert_not_called()
        self.assertEqual(launcher.started, [])
        self.assertEqual(panel.state_badge.text(), "LIVE LOGIN DISABLED")
        self.assertIn("separate", panel.independence_lbl.text())

    def test_fixture_panel_confirm_flow_and_masked_render(self) -> None:
        from src.qorvex_ui.broker_connection_panel import BrokerConnectionPanel
        launcher = FakeLauncher(FakeProc([_status_result(verified=True, masked="ZX**76")]))
        ctl = C.AuthController(launcher)
        md = C.MarketDataStatus(state="FEED_STALE", detail="collector evidence stale")
        panel = BrokerConnectionPanel(ctl, confirm=lambda *_a: False, market_data_provider=lambda: md)
        self.assertFalse(panel.on_connect())
        self.assertEqual(ctl.last_code, m.NOT_ACKNOWLEDGED)
        self.assertEqual(launcher.started, [])
        captured = {}
        panel._confirm = lambda _p, title, text: captured.setdefault("text", text) is not None
        self.assertTrue(panel.on_connect())
        self.assertIn("supervisor", captured["text"])
        self.assertTrue(panel.cancel_btn.isEnabled())
        self.assertFalse(panel.connect_btn.isEnabled())
        panel._tick()
        self.assertEqual(panel.state_badge.text(), "CONNECTED")
        self.assertIn("ZX**76", panel.account_lbl.text())
        self.assertNotIn(fx.FIXTURE_USER_ID, panel.account_lbl.text())
        self.assertEqual(panel.market_badge.text(), "FEED STALE")
        self.assertIn("06:00", panel.expiry_lbl.text())


if __name__ == "__main__":
    unittest.main()
