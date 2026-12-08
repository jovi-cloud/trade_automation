"""Deterministic unit tests for Kite Connect Authentication v1.

No real credentials, no browser launches, and no external network calls.
"""

import ast
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

from kiteconnect.exceptions import NetworkException, TokenException

from src.integrations.kite import (
    KiteAuthConfig,
    KiteAuthService,
    KiteCallbackError,
    KiteCallbackServer,
    KiteConfigError,
    KiteNetworkError,
    KiteSessionExpiredError,
    KiteTokenExchangeError,
    LocalTokenStore,
    REDACTED,
    load_kite_config,
    redact_text,
    safe_error_text,
)
from src.integrations.kite.cli import main as cli_main

FAKE_API_KEY = "test_api_key_1234"
FAKE_API_SECRET = "test_api_secret_xyz"
FAKE_REQUEST_TOKEN = "req_tok_single_use_999"
FAKE_ACCESS_TOKEN = "acc_tok_session_888"


class SpyKiteClient:
    """In-memory stand-in for kiteconnect.KiteConnect."""

    def __init__(
        self,
        api_key,
        *,
        session_response=None,
        session_error=None,
        profile_response=None,
        profile_error=None,
    ):
        self.api_key = api_key
        self.calls = []
        self.access_token = None
        self._session_response = session_response or {
            "access_token": FAKE_ACCESS_TOKEN,
            "user_id": "AB1234",
            "user_shortname": "TestUser",
            "broker": "ZERODHA",
        }
        self._session_error = session_error
        self._profile_response = profile_response or {
            "user_id": "AB1234",
            "user_name": "Test User",
            "user_shortname": "TestUser",
            "broker": "ZERODHA",
            "exchanges": ["NSE", "NFO"],
            "products": ["MIS", "CNC"],
            "order_types": ["MARKET", "LIMIT"],
        }
        self._profile_error = profile_error

    def login_url(self):
        self.calls.append(("login_url",))
        return f"https://kite.zerodha.com/connect/login?api_key={self.api_key}&v=3"

    def generate_session(self, request_token, api_secret):
        self.calls.append(("generate_session", request_token, api_secret))
        if self._session_error is not None:
            raise self._session_error
        return dict(self._session_response)

    def set_access_token(self, access_token):
        self.calls.append(("set_access_token", access_token))
        self.access_token = access_token

    def profile(self):
        self.calls.append(("profile",))
        if self._profile_error is not None:
            raise self._profile_error
        return dict(self._profile_response)

    def __getattr__(self, name):
        raise AssertionError(f"Unexpected KiteConnect method called: {name}")


class KiteConfigTests(unittest.TestCase):
    def test_missing_credentials_raise_config_error_without_leaking(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty_env = Path(tmp) / ".env"
            empty_env.write_text("", encoding="utf-8")
            with self.assertRaises(KiteConfigError) as missing_both:
                load_kite_config(env_path=empty_env, environ={})
            self.assertIn("KITE_API_KEY", str(missing_both.exception))

            with self.assertRaises(KiteConfigError) as missing_secret:
                load_kite_config(
                    env_path=empty_env,
                    environ={"KITE_API_KEY": FAKE_API_KEY},
                )
            self.assertIn("KITE_API_SECRET", str(missing_secret.exception))
            self.assertNotIn(FAKE_API_KEY, str(missing_secret.exception))

    def test_loads_credentials_from_env_file_without_modifying_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            original = f"KITE_API_KEY={FAKE_API_KEY}\nKITE_API_SECRET={FAKE_API_SECRET}\n"
            env_file.write_text(original, encoding="utf-8")
            config = load_kite_config(
                env_path=env_file,
                environ={},
                token_store_path=Path(tmp) / ".kite" / "session.json",
            )
            self.assertEqual(config.api_key, FAKE_API_KEY)
            self.assertEqual(config.api_secret, FAKE_API_SECRET)
            self.assertEqual(env_file.read_text(encoding="utf-8"), original)

    def test_non_localhost_callback_host_is_rejected(self):
        with self.assertRaises(KiteConfigError):
            KiteAuthConfig(
                api_key=FAKE_API_KEY,
                api_secret=FAKE_API_SECRET,
                callback_host="0.0.0.0",
            )
        with self.assertRaises(KiteConfigError):
            KiteAuthConfig(
                api_key=FAKE_API_KEY,
                api_secret=FAKE_API_SECRET,
                callback_host="192.168.1.10",
            )


class KiteCallbackServerTests(unittest.TestCase):
    def test_callback_server_restricted_to_localhost(self):
        with self.assertRaises(KiteCallbackError):
            KiteCallbackServer(host="0.0.0.0", port=0)
        with self.assertRaises(KiteCallbackError):
            KiteCallbackServer(host="localhost", port=0)

        with KiteCallbackServer(host="127.0.0.1", port=0) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")

    def test_successful_callback_captures_token_and_returns_safe_html(self):
        with KiteCallbackServer(host="127.0.0.1", port=0, callback_path="/callback") as server:
            port = server.server_address[1]
            url = (
                f"http://127.0.0.1:{port}/callback"
                f"?status=success&action=login&request_token={FAKE_REQUEST_TOKEN}"
            )
            with urllib.request.urlopen(url, timeout=5) as response:
                status_code = response.status
                html = response.read().decode("utf-8")
            result = server.wait_for_callback(timeout_seconds=2)

        self.assertEqual(status_code, 200)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.request_token, FAKE_REQUEST_TOKEN)
        self.assertNotIn(FAKE_REQUEST_TOKEN, html)
        self.assertNotIn(FAKE_REQUEST_TOKEN, str(result))
        self.assertNotIn(FAKE_REQUEST_TOKEN, repr(result))

    def test_root_path_callback_is_also_accepted(self):
        with KiteCallbackServer(host="127.0.0.1", port=0, callback_path="/callback") as server:
            port = server.server_address[1]
            url = (
                f"http://127.0.0.1:{port}/"
                f"?status=success&action=login&request_token={FAKE_REQUEST_TOKEN}"
            )
            with urllib.request.urlopen(url, timeout=5) as response:
                status_code = response.status
                html = response.read().decode("utf-8")
            result = server.wait_for_callback(timeout_seconds=2)

        self.assertEqual(status_code, 200)
        self.assertEqual(result.status, "success")
        self.assertEqual(result.request_token, FAKE_REQUEST_TOKEN)
        self.assertNotIn(FAKE_REQUEST_TOKEN, html)

    def test_port_conflict_raises_callback_error_immediately(self):
        with KiteCallbackServer(host="127.0.0.1", port=0, callback_path="/callback") as first:
            occupied_port = first.server_address[1]
            with self.assertRaises(KiteCallbackError) as ctx:
                with KiteCallbackServer(
                    host="127.0.0.1",
                    port=occupied_port,
                    callback_path="/callback",
                ):
                    pass
            self.assertIn(str(occupied_port), str(ctx.exception))

    def test_cancelled_authorization_returns_400_and_records_cancellation(self):
        with KiteCallbackServer(host="127.0.0.1", port=0, callback_path="/callback") as server:
            port = server.server_address[1]
            url = f"http://127.0.0.1:{port}/callback?status=cancelled&action=login"
            with self.assertRaises(urllib.error.HTTPError) as http_err:
                urllib.request.urlopen(url, timeout=5)
            html = http_err.exception.read().decode("utf-8")
            self.assertEqual(http_err.exception.code, 400)
            http_err.exception.close()
            result = server.wait_for_callback(timeout_seconds=2)

        self.assertEqual(result.status, "cancelled")
        self.assertIsNone(result.request_token)
        self.assertIn("Cancelled", html)


class KiteAuthServiceTests(unittest.TestCase):
    def _config(self, tmp):
        return KiteAuthConfig(
            api_key=FAKE_API_KEY,
            api_secret=FAKE_API_SECRET,
            callback_host="127.0.0.1",
            callback_port=8000,
            token_store_path=Path(tmp) / ".kite" / "session.json",
        )

    def test_login_url_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            spy = SpyKiteClient(FAKE_API_KEY)
            service = KiteAuthService(
                self._config(tmp),
                kite_factory=lambda key: spy,
            )
            url = service.get_login_url()
            self.assertIn(f"api_key={FAKE_API_KEY}", url)
            self.assertEqual(spy.calls, [("login_url",)])

    def test_request_token_exchange_called_once_and_never_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            spy = SpyKiteClient(
                FAKE_API_KEY,
                session_error=TokenException(
                    f"invalid request_token={FAKE_REQUEST_TOKEN} api_secret={FAKE_API_SECRET}"
                ),
            )
            service = KiteAuthService(
                self._config(tmp),
                kite_factory=lambda key: spy,
            )
            with self.assertRaises(KiteTokenExchangeError) as ctx:
                service.exchange_request_token(FAKE_REQUEST_TOKEN)

            generate_calls = [c for c in spy.calls if c[0] == "generate_session"]
            self.assertEqual(len(generate_calls), 1)
            self.assertNotIn(FAKE_REQUEST_TOKEN, str(ctx.exception))
            self.assertNotIn(FAKE_API_SECRET, str(ctx.exception))

    def test_network_error_during_exchange_is_not_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            spy = SpyKiteClient(
                FAKE_API_KEY,
                session_error=NetworkException("upstream timeout"),
            )
            service = KiteAuthService(
                self._config(tmp),
                kite_factory=lambda key: spy,
            )
            with self.assertRaises(KiteNetworkError):
                service.exchange_request_token(FAKE_REQUEST_TOKEN)

            generate_calls = [c for c in spy.calls if c[0] == "generate_session"]
            self.assertEqual(len(generate_calls), 1)

    def test_full_authenticate_flow_stores_token_and_verifies_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = self._config(tmp)
            spy = SpyKiteClient(FAKE_API_KEY)

            def fake_open_browser(login_url):
                def _send_redirect():
                    # Wait briefly for server port assignment via bound server address.
                    callback_url = (
                        f"http://127.0.0.1:{active_server.server_address[1]}/callback"
                        f"?status=success&action=login&request_token={FAKE_REQUEST_TOKEN}"
                    )
                    with urllib.request.urlopen(callback_url, timeout=5):
                        pass

                threading.Thread(target=_send_redirect, daemon=True).start()

            active_server = None

            def server_factory(**kwargs):
                nonlocal active_server
                kwargs["port"] = 0
                active_server = KiteCallbackServer(**kwargs)
                return active_server

            service = KiteAuthService(
                config,
                kite_factory=lambda key: spy,
                browser_opener=fake_open_browser,
                callback_server_factory=server_factory,
            )
            result = service.authenticate(timeout_seconds=5)

            self.assertEqual(result.profile.user_id, "AB1234")
            self.assertEqual(result.profile.broker, "ZERODHA")
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(result))
            self.assertNotIn(FAKE_API_SECRET, str(result))
            self.assertNotIn(FAKE_REQUEST_TOKEN, str(result))

            stored = LocalTokenStore(config.token_store_path).load()
            self.assertIsNotNone(stored)
            self.assertEqual(stored.access_token, FAKE_ACCESS_TOKEN)

            raw_json = json.loads(config.token_store_path.read_text(encoding="utf-8"))
            self.assertNotIn("api_secret", raw_json)
            self.assertNotIn("request_token", raw_json)
            self.assertEqual(
                [c[0] for c in spy.calls],
                ["login_url", "generate_session", "set_access_token", "profile"],
            )

    def test_cancelled_flow_does_not_exchange_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = self._config(tmp)
            spy = SpyKiteClient(FAKE_API_KEY)
            active_server = None

            def fake_open_browser(_login_url):
                def _send_cancel():
                    url = (
                        f"http://127.0.0.1:{active_server.server_address[1]}/callback"
                        "?status=cancelled"
                    )
                    try:
                        urllib.request.urlopen(url, timeout=5)
                    except urllib.error.HTTPError:
                        pass

                threading.Thread(target=_send_cancel, daemon=True).start()

            def server_factory(**kwargs):
                nonlocal active_server
                kwargs["port"] = 0
                active_server = KiteCallbackServer(**kwargs)
                return active_server

            service = KiteAuthService(
                config,
                kite_factory=lambda key: spy,
                browser_opener=fake_open_browser,
                callback_server_factory=server_factory,
            )
            with self.assertRaises(KiteCallbackError):
                service.authenticate(timeout_seconds=5)

            self.assertEqual([c[0] for c in spy.calls], ["login_url"])
            self.assertIsNone(LocalTokenStore(config.token_store_path).load())

    def test_expired_access_token_raises_session_expired_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = self._config(tmp)
            spy = SpyKiteClient(
                FAKE_API_KEY,
                profile_error=TokenException(f"Token expired: {FAKE_ACCESS_TOKEN}"),
            )
            service = KiteAuthService(config, kite_factory=lambda key: spy)
            with self.assertRaises(KiteSessionExpiredError) as ctx:
                service.verify_profile(FAKE_ACCESS_TOKEN)
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(ctx.exception))


class SecurityAndRedactionTests(unittest.TestCase):
    def test_redaction_scrubs_secrets_tokens_and_query_params(self):
        raw = (
            f"url=http://127.0.0.1:8000/callback?request_token={FAKE_REQUEST_TOKEN}"
            f"&api_secret={FAKE_API_SECRET} token={FAKE_ACCESS_TOKEN}"
        )
        cleaned = redact_text(
            raw,
            secrets=(FAKE_API_SECRET, FAKE_REQUEST_TOKEN, FAKE_ACCESS_TOKEN),
        )
        self.assertNotIn(FAKE_REQUEST_TOKEN, cleaned)
        self.assertNotIn(FAKE_API_SECRET, cleaned)
        self.assertNotIn(FAKE_ACCESS_TOKEN, cleaned)
        self.assertIn(REDACTED, cleaned)

        err_text = safe_error_text(
            RuntimeError(f"failed with {FAKE_API_SECRET} and {FAKE_ACCESS_TOKEN}"),
            secrets=(FAKE_API_SECRET, FAKE_ACCESS_TOKEN),
        )
        self.assertNotIn(FAKE_API_SECRET, err_text)
        self.assertNotIn(FAKE_ACCESS_TOKEN, err_text)

    def test_config_and_session_repr_do_not_expose_secrets(self):
        config = KiteAuthConfig(api_key=FAKE_API_KEY, api_secret=FAKE_API_SECRET)
        self.assertNotIn(FAKE_API_SECRET, repr(config))
        self.assertNotIn(FAKE_API_SECRET, str(config))

        with tempfile.TemporaryDirectory() as tmp:
            store = LocalTokenStore(Path(tmp) / "session.json")
            spy = SpyKiteClient(FAKE_API_KEY)
            service = KiteAuthService(config, token_store=store, kite_factory=lambda k: spy)
            session = service.exchange_request_token(FAKE_REQUEST_TOKEN)
            self.assertNotIn(FAKE_ACCESS_TOKEN, repr(session))
            self.assertNotIn(FAKE_ACCESS_TOKEN, str(session))

    def test_cli_verify_only_prints_non_sensitive_profile_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / ".kite" / "session.json"
            config = KiteAuthConfig(
                api_key=FAKE_API_KEY,
                api_secret=FAKE_API_SECRET,
                token_store_path=store_path,
            )
            spy = SpyKiteClient(FAKE_API_KEY)
            service = KiteAuthService(config, kite_factory=lambda k: spy)
            session = service.exchange_request_token(FAKE_REQUEST_TOKEN)
            service.token_store.save(session)

            stdout = io.StringIO()
            with (
                patch("src.integrations.kite.cli.load_kite_config", return_value=config),
                patch(
                    "src.integrations.kite.cli.KiteAuthService",
                    return_value=KiteAuthService(config, kite_factory=lambda k: spy),
                ),
                patch("sys.stdout", stdout),
            ):
                code = cli_main(["--verify-only"])

            output = stdout.getvalue()
            self.assertEqual(code, 0)
            self.assertIn("user_id=AB1234", output)
            self.assertIn("ZERODHA", output)
            self.assertNotIn(FAKE_API_SECRET, output)
            self.assertNotIn(FAKE_ACCESS_TOKEN, output)
            self.assertNotIn(FAKE_REQUEST_TOKEN, output)

    def test_no_order_endpoints_exist_or_are_called_in_kite_package(self):
        kite_dir = Path(__file__).resolve().parents[1] / "src" / "integrations" / "kite"
        forbidden = {
            "place_order",
            "modify_order",
            "cancel_order",
            "exit_order",
            "place_gtt",
            "modify_gtt",
            "delete_gtt",
            "convert_position",
        }
        for py_file in kite_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(
                        node.attr,
                        forbidden,
                        f"Forbidden order attribute {node.attr} in {py_file.name}",
                    )
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    self.assertNotIn(
                        node.func.id,
                        forbidden,
                        f"Forbidden order call {node.func.id} in {py_file.name}",
                    )

    def test_token_store_directory_is_git_ignored(self):
        gitignore = (Path(__file__).resolve().parents[1] / ".gitignore").read_text(
            encoding="utf-8"
        )
        lines = [line.strip() for line in gitignore.splitlines()]
        self.assertIn(".kite/", lines)
        self.assertIn(".env", lines)
        self.assertIn("!.env.example", lines)
