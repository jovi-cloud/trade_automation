"""Remaining-work programme, Phases 1 and 3: broker-auth and process security closure.

Synthetic only. No Zerodha contact, no real login, no access to .kite/ or .env: fixture scenarios, temporary
token stores and loopback callback servers on ephemeral ports.
"""

from __future__ import annotations

import io
import json
import logging
import os
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

from src.broker_auth import controller as C
from src.broker_auth import fixtures as fx
from src.broker_auth import gates as auth_gates
from src.broker_auth import helper as H
from src.broker_auth import models as m
from src.broker_auth import protocol as P
from src.broker_auth.callback import (
    MAX_REJECTED_CALLBACKS,
    REASON_STATE_MISMATCH,
    StateBoundCallbackServer,
    login_url_with_state,
    new_state,
)
from src.broker_auth.file_protection import PROTECTED, inspect_protection, restrict_to_current_user
from src.execution import gates as exec_gates
from src.operations import log_redaction
from tests import isolation

SECRETS = (fx.FIXTURE_API_SECRET, fx.FIXTURE_ACCESS_TOKEN, fx.FIXTURE_REQUEST_TOKEN, fx.FIXTURE_USER_ID)


def setUpModule():
    isolation.install()


def _get(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as err:
        err.close()
        return err.code


class StateBoundCallbackTests(unittest.TestCase):
    def setUp(self):
        self.state = new_state()
        self.server = StateBoundCallbackServer(state=self.state, host="127.0.0.1", port=0, callback_path="/kite/cb")
        self.server.start()
        self.addCleanup(self.server.close)
        self.base = f"http://127.0.0.1:{self.server.port}"

    def test_root_path_is_not_served(self):
        self.assertEqual(_get(f"{self.base}/?status=success&request_token=abc&state={self.state}"), 404)
        with self.assertRaises(Exception):
            self.server.wait_for_callback(timeout_seconds=0.3)

    def test_missing_or_wrong_state_is_refused_and_does_not_end_the_wait(self):
        self.assertEqual(_get(f"{self.base}/kite/cb?status=success&request_token=forged"), 400)
        self.assertEqual(_get(f"{self.base}/kite/cb?status=success&request_token=forged&state=wrong-state-0000000"), 400)
        self.assertEqual(_get(f"{self.base}/kite/cb?status=success&request_token=real&state={self.state}"), 200)
        result = self.server.wait_for_callback(timeout_seconds=2)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.request_token, "real")
        self.assertEqual(self.server.rejected, 2)

    def test_repeated_wrong_state_fails_closed(self):
        for _ in range(MAX_REJECTED_CALLBACKS):
            _get(f"{self.base}/kite/cb?status=success&request_token=x&state=nope-nope-nope-nope")
        result = self.server.wait_for_callback(timeout_seconds=2)
        self.assertEqual(result.status, "failed")
        self.assertEqual(result.reason, REASON_STATE_MISMATCH)
        self.assertIsNone(result.request_token)

    def test_short_state_rejected(self):
        # Other suites purge src.integrations.kite.* from sys.modules, so compare by class name, not identity.
        with self.assertRaises(Exception) as caught:
            StateBoundCallbackServer(state="short", host="127.0.0.1", port=0, callback_path="/x")
        self.assertEqual(type(caught.exception).__name__, "KiteCallbackError")
        self.assertIn("16 characters", str(caught.exception))

    def test_login_url_carries_state_in_redirect_params(self):
        url = login_url_with_state("https://kite.zerodha.com/connect/login?v=3&api_key=k", "abcDEF123456789xyz")
        params = parse_qs(urlparse(url).query)
        self.assertEqual(params["v"], ["3"])
        self.assertEqual(parse_qs(params["redirect_params"][0]), {"state": ["abcDEF123456789xyz"]})


class _Store(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="rw_auth_", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.store_path = self.dir / "session.json"
        isolation.assert_outside_protected(self, self.store_path)

    def run_helper(self, *args, scenario="success", environ=None):
        lines: list[str] = []
        rc = H.main(list(args) + ["--fixture", scenario, "--token-store", str(self.store_path)],
                    emit_line=lines.append, environ=environ or {})
        blob = "\n".join(lines)
        for s in SECRETS:
            self.assertNotIn(s, blob)
        events = [P.decode_line(x) for x in lines]
        return rc, [e for e in events if e["event"] == P.EVENT_RESULT][-1]


class HelperStateAndRevocationTests(_Store):
    def test_forged_callback_before_real_redirect_does_not_win(self):
        rc, res = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10",
                                  scenario="forged_first")
        self.assertTrue(res["ok"], res)
        stored = json.loads(self.store_path.read_text(encoding="utf-8"))
        self.assertEqual(stored["user_id"], fx.FIXTURE_USER_ID)

    def test_wrong_state_and_root_path_never_store_a_session(self):
        for scenario in ("wrong_state", "root_path"):
            with self.subTest(scenario=scenario):
                rc, res = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "2",
                                          scenario=scenario)
                self.assertFalse(res["ok"])
                self.assertEqual(res["code"], m.CALLBACK_TIMEOUT)
                self.assertFalse(self.store_path.exists())

    def test_login_restricts_session_file_to_current_user(self):
        rc, res = self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10")
        self.assertTrue(res["ok"])
        self.assertEqual(res["file_protection"], PROTECTED)
        self.assertEqual(inspect_protection(self.store_path).status, PROTECTED)

    def test_disconnect_reports_unconfirmed_remote_revocation(self):
        self.run_helper("login", "--acknowledge-collector-restart", "--timeout-seconds", "10")
        rc, res = self.run_helper("disconnect", "--acknowledge-collector-restart", scenario="revoke_fail")
        self.assertTrue(res["ok"])
        self.assertFalse(res["remote_revoked"])
        self.assertIn("did not confirm revocation", res["message"])
        self.assertFalse(self.store_path.exists())

    def test_disconnect_without_session_revokes_nothing(self):
        rc, res = self.run_helper("disconnect", "--acknowledge-collector-restart")
        self.assertFalse(res["remote_revoked"])
        self.assertIn("nothing to revoke", res["message"])

    def test_live_commands_still_gated(self):
        lines: list[str] = []
        for cmd in ("login", "verify", "disconnect"):
            rc = H.main([cmd, "--acknowledge-collector-restart"], emit_line=lines.append, environ={})
            self.assertEqual(rc, H.EXIT_NOT_AUTHORISED)
        self.assertFalse(auth_gates.LIVE_BROKER_AUTH_ENABLED)


class CliSecureLoginTests(_Store):
    def cli(self, scenario, environ=None, allow=False):
        from src.integrations.kite.cli import secure_login

        out: list[str] = []
        rc = secure_login(timeout_seconds=10, allow_account_change=allow, environ=environ or {}, out=out.append,
                          fixture=scenario, token_store=self.store_path)
        text = "\n".join(out)
        for s in SECRETS:
            self.assertNotIn(s, text)
        return rc, text

    def test_cli_login_verifies_and_masks(self):
        rc, text = self.cli("success")
        self.assertEqual(rc, 0, text)
        self.assertIn("account=ZX**76", text)
        self.assertTrue(self.store_path.exists())

    def test_cli_rejects_unexpected_account_before_storing(self):
        rc, text = self.cli("success", environ={H.EXPECTED_ACCOUNT_ENV: "AA0000"})
        self.assertEqual(rc, 1)
        self.assertIn(m.ACCOUNT_MISMATCH, text)
        self.assertFalse(self.store_path.exists())

    def test_cli_rejects_profile_for_other_account(self):
        rc, text = self.cli("profile_other_account")
        self.assertEqual(rc, 1)
        self.assertFalse(self.store_path.exists())


class FileProtectionTests(unittest.TestCase):
    def test_restrict_and_inspect(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            p = Path(tmp) / "f.json"
            p.write_text("{}", encoding="utf-8")
            if os.name == "nt":
                self.assertNotEqual(inspect_protection(p).status, PROTECTED)  # inherited ACL from temp dir
            self.assertEqual(restrict_to_current_user(p).status, PROTECTED)
            self.assertEqual(inspect_protection(p).status, PROTECTED)
            self.assertEqual(p.read_text(encoding="utf-8"), "{}")

    def test_missing_file(self):
        self.assertEqual(restrict_to_current_user(Path(tempfile.gettempdir()) / "rw-no-such-file.json").status,
                         "MISSING")


class HelperEnvironmentTests(unittest.TestCase):
    SOURCE = {"SYSTEMROOT": "C:\\Windows", "PATH": "C:\\bin", "TEMP": "C:\\t", "KITE_API_KEY": "k",
              "NIFTY_OPS_DSN": "postgresql://u:p@h/db", "QORVEX_ENGINE_URL": "http://127.0.0.1:1",
              "OPENAI_API_KEY": "x", "PYTHONPATH": "C:\\evil"}

    def test_allowlist(self):
        env = C.helper_environment(self.SOURCE)
        self.assertEqual(set(env), {"SYSTEMROOT", "PATH", "TEMP", "KITE_API_KEY"})

    def test_launcher_default_env_is_allowlisted(self):
        captured = {}

        class FakePopen:
            def __init__(self, cmd, **kw):
                captured.update(kw)
                raise RuntimeError("stop")

        with mock.patch.dict(os.environ, {"NIFTY_OPS_DSN": "postgresql://u:p@h/db"}), \
                mock.patch.object(C.subprocess, "Popen", FakePopen):
            with self.assertRaises(RuntimeError):
                C.SubprocessHelperLauncher().start(["status"])
        self.assertNotIn("NIFTY_OPS_DSN", captured["env"])
        self.assertIn("PATH", {k.upper() for k in captured["env"]})


class LogRedactionTests(unittest.TestCase):
    def test_records_from_any_logger_are_scrubbed(self):
        log_redaction.install(environ={"KITE_API_SECRET": "super-secret-value-123"})
        self.assertTrue(log_redaction.installed())
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        logger = logging.getLogger("rw.redaction.test")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
        try:
            logger.info("url ?request_token=%s&x=1", "rt-abcdef123456")
            logger.info("dsn postgresql://desk:pa55word@localhost/ops")
            logger.info("header Authorization: token apikey123:accesstok456789")
            logger.info('json {"access_token": "at-999888777"}')
            logger.info("env secret super-secret-value-123 seen")
            try:
                raise RuntimeError("boom access_token=leak-in-exception-1")
            except RuntimeError:
                logger.exception("failure")
        finally:
            logger.removeHandler(handler)
        text = stream.getvalue()
        for leaked in ("rt-abcdef123456", "pa55word", "accesstok456789", "at-999888777", "super-secret-value-123",
                       "leak-in-exception-1"):
            self.assertNotIn(leaked, text)
        self.assertIn("RuntimeError", text)
        self.assertIn("[REDACTED]", text)


class EngineErrorResponseTests(unittest.TestCase):
    def test_safe_refusal(self):
        from src.desk_ops.live_paper_app_server import _safe_refusal

        self.assertEqual(_safe_refusal(ValueError("pause_refused: runtime not running")),
                         "pause_refused: runtime not running")
        self.assertNotIn("tok-123456", _safe_refusal(RuntimeError("bad access_token=tok-123456")))
        logging.getLogger("src.desk_ops.live_paper_app_server").disabled = True
        try:
            text = _safe_refusal(OSError("C:\\Users\\owner\\secret\\path.sqlite locked"))
        finally:
            logging.getLogger("src.desk_ops.live_paper_app_server").disabled = False
        self.assertNotIn("secret", text)
        self.assertTrue(text.startswith("OSError"))
        self.assertLessEqual(len(_safe_refusal(ValueError("x" * 1000))), 200)


class SafetyFlagTests(unittest.TestCase):
    def test_flags(self):
        self.assertFalse(exec_gates.REAL_EXECUTION_AVAILABLE)
        self.assertFalse(exec_gates.order_mutation_enabled())
        self.assertFalse(auth_gates.LIVE_BROKER_AUTH_ENABLED)
        self.assertFalse(auth_gates.live_broker_auth_enabled())


if __name__ == "__main__":
    unittest.main()
