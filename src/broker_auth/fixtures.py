"""Synthetic Kite fixtures for exercising the authentication helper without any network access.

Fixture mode never contacts Zerodha: a fake KiteConnect replaces the client and a fake browser delivers the
redirect to the real localhost callback server. Token storage is restricted to the system temporary directory.
"""

from __future__ import annotations

import socket
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from kiteconnect import exceptions as kite_exceptions

FIXTURE_API_KEY = "fixturekey0001"
FIXTURE_API_SECRET = "fixture-secret-never-real-0001"
FIXTURE_REQUEST_TOKEN = "fixture-request-token-0001"
FIXTURE_ACCESS_TOKEN = "fixture-access-token-0001"
FIXTURE_USER_ID = "ZX9876"
FIXTURE_OTHER_USER_ID = "QQ1111"

SCENARIOS = ("success", "cancel", "timeout", "exchange_fail", "network_fail", "profile_fail", "profile_expired",
             "profile_other_account", "leaky_error", "wrong_state", "root_path", "forged_first", "revoke_fail")


class FixtureKite:
    """Stand-in for kiteconnect.KiteConnect covering only the auth endpoints the helper uses."""

    def __init__(self, api_key: str, scenario: str, redirect_url: str):
        self.api_key = api_key
        self.scenario = scenario
        self.redirect_url = redirect_url
        self.access_token: str | None = None

    def login_url(self) -> str:
        return f"https://kite.zerodha.invalid/connect/login?v=3&api_key={self.api_key}"

    def generate_session(self, request_token: str, api_secret: str) -> dict:
        if self.scenario == "exchange_fail":
            raise kite_exceptions.TokenException("Token is invalid or has expired.", code=403)
        if self.scenario == "network_fail":
            raise ConnectionError("fixture network unreachable")
        if self.scenario == "leaky_error":
            raise RuntimeError(f"upstream echoed access_token={FIXTURE_ACCESS_TOKEN} secret={api_secret}")
        return {"access_token": FIXTURE_ACCESS_TOKEN, "user_id": FIXTURE_USER_ID, "user_shortname": "Fixture",
                "broker": "ZERODHA"}

    def set_access_token(self, token: str) -> None:
        self.access_token = token

    def invalidate_access_token(self, access_token: str | None = None) -> bool:
        if self.scenario == "revoke_fail":
            raise ConnectionError("fixture revocation unreachable")
        return True

    def profile(self) -> dict:
        if self.scenario == "profile_fail":
            raise RuntimeError("fixture profile service error")
        if self.scenario == "profile_expired":
            raise kite_exceptions.TokenException("Incorrect `api_key` or `access_token`.", code=403)
        uid = FIXTURE_OTHER_USER_ID if self.scenario == "profile_other_account" else FIXTURE_USER_ID
        return {"user_id": uid, "user_name": "Fixture User", "user_shortname": "Fixture", "broker": "ZERODHA",
                "exchanges": ["NSE", "NFO"], "products": ["CNC", "MIS"], "order_types": ["LIMIT"]}


def kite_factory(scenario: str, redirect_url: str):
    return lambda api_key: FixtureKite(api_key, scenario, redirect_url)


def browser_opener(scenario: str, redirect_url: str):
    """Fake browser: delivers the scenario's redirect to the local callback server on a background thread."""

    def _open(login_url: str) -> bool:
        if scenario == "timeout":
            return True
        echoed = parse_qs(parse_qs(urlparse(login_url).query).get("redirect_params", [""])[0])
        state = (echoed.get("state") or [""])[0]
        query = "status=cancelled" if scenario == "cancel" else f"status=success&request_token={FIXTURE_REQUEST_TOKEN}"
        base = redirect_url
        if scenario == "root_path":
            parts = urlparse(redirect_url)
            base = f"{parts.scheme}://{parts.netloc}/"
        urls = [f"{base}?{query}&state={'not-the-login-state-0000' if scenario == 'wrong_state' else state}"]
        if scenario == "forged_first":
            urls.insert(0, f"{redirect_url}?status=success&request_token=forged-token-0000&state=forged-state-000000")

        def _deliver():
            for url in urls:
                try:
                    with urllib.request.urlopen(url, timeout=5) as response:
                        response.read()
                except urllib.error.HTTPError as err:
                    err.close()
                except OSError:
                    pass

        threading.Thread(target=_deliver, name="fixture-browser", daemon=True).start()
        return True

    return _open


def free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def is_safe_fixture_path(path: Path) -> bool:
    """Fixture token stores must live under the system temp directory and never under a .kite directory."""
    try:
        resolved = Path(path).resolve()
        temp_root = Path(tempfile.gettempdir()).resolve()
    except OSError:
        return False
    if ".kite" in {p.lower() for p in resolved.parts}:
        return False
    return resolved.is_relative_to(temp_root)
