"""Kite Connect v3 authentication, single-use token exchange, and profile verification."""

from dataclasses import dataclass
import webbrowser

from kiteconnect import KiteConnect
from kiteconnect import exceptions as kite_exceptions
import requests

from src.integrations.kite.callback import KiteCallbackServer
from src.integrations.kite.config import KiteAuthConfig
from src.integrations.kite.errors import (
    KiteCallbackError,
    KiteNetworkError,
    KiteProfileError,
    KiteSessionExpiredError,
    KiteTokenExchangeError,
)
from src.integrations.kite.redact import safe_error_text
from src.integrations.kite.storage import LocalTokenStore, build_session


@dataclass(frozen=True)
class KiteProfile:
    """Non-sensitive Zerodha/Kite profile details from the official profile endpoint."""

    user_id: str
    user_name: str | None
    user_shortname: str | None
    broker: str | None
    exchanges: tuple
    products: tuple
    order_types: tuple


@dataclass(frozen=True)
class KiteAuthResult:
    """Safe authentication outcome containing no secrets or tokens."""

    message: str
    profile: KiteProfile
    token_store_path: str


def _default_kite_factory(api_key):
    return KiteConnect(api_key=api_key)


def _is_token_error(error):
    token_exc = getattr(kite_exceptions, "TokenException", ())
    return isinstance(error, token_exc)


def _is_network_error(error):
    net_exc = getattr(kite_exceptions, "NetworkException", ())
    return isinstance(error, (net_exc, requests.RequestException, TimeoutError, ConnectionError))


def _profile_from_payload(payload):
    if not isinstance(payload, dict) or not payload.get("user_id"):
        raise KiteProfileError("Kite profile response is missing user_id")
    return KiteProfile(
        user_id=str(payload["user_id"]),
        user_name=payload.get("user_name"),
        user_shortname=payload.get("user_shortname"),
        broker=payload.get("broker"),
        exchanges=tuple(payload.get("exchanges") or ()),
        products=tuple(payload.get("products") or ()),
        order_types=tuple(payload.get("order_types") or ()),
    )


class KiteAuthService:
    """Coordinates Kite Connect v3 login, token exchange, storage, and profile check.

    Does not implement or call any order placement, modification, cancellation,
    or execution endpoint.
    """

    def __init__(
        self,
        config,
        *,
        token_store=None,
        kite_factory=None,
        browser_opener=None,
        callback_server_factory=None,
    ):
        if not isinstance(config, KiteAuthConfig):
            raise TypeError("config must be a KiteAuthConfig")
        self.config = config
        self.token_store = (
            token_store
            if token_store is not None
            else LocalTokenStore(config.token_store_path)
        )
        self._kite_factory = (
            kite_factory if kite_factory is not None else _default_kite_factory
        )
        self._browser_opener = (
            browser_opener if browser_opener is not None else webbrowser.open
        )
        self._callback_server_factory = (
            callback_server_factory
            if callback_server_factory is not None
            else KiteCallbackServer
        )

    def _secrets(self, *extra):
        return (self.config.api_secret,) + tuple(item for item in extra if item)

    def get_login_url(self):
        """Return the official Kite Connect v3 login URL for this API key."""
        kite = self._kite_factory(self.config.api_key)
        return kite.login_url()

    def exchange_request_token(self, request_token):
        """Exchange a single-use request_token for an access_token exactly once.

        Never retries automatically because request_token is single-use.
        Uses KiteConnect.generate_session, which computes the official SHA-256
        checksum(api_key + request_token + api_secret).
        """
        if not isinstance(request_token, str) or not request_token.strip():
            raise KiteTokenExchangeError("request_token must be a non-empty string")
        token = request_token.strip()
        kite = self._kite_factory(self.config.api_key)
        secrets = self._secrets(token)
        try:
            data = kite.generate_session(token, api_secret=self.config.api_secret)
        except Exception as error:
            if _is_token_error(error):
                raise KiteTokenExchangeError(
                    f"Request token is invalid or expired: {safe_error_text(error, secrets)}"
                ) from error
            if _is_network_error(error):
                raise KiteNetworkError(
                    f"Network error during token exchange: {safe_error_text(error, secrets)}"
                ) from error
            raise KiteTokenExchangeError(
                f"Token exchange failed: {safe_error_text(error, secrets)}"
            ) from error

        if not isinstance(data, dict) or not data.get("access_token"):
            raise KiteTokenExchangeError("Kite session response did not include access_token")
        access_token = str(data["access_token"]).strip()
        if not access_token:
            raise KiteTokenExchangeError("Kite session response contained an empty access_token")
        return build_session(access_token, data, self.config.api_key)

    def verify_profile(self, access_token):
        """Verify an access_token against the official Kite profile endpoint."""
        if not isinstance(access_token, str) or not access_token.strip():
            raise KiteSessionExpiredError("access_token is missing or empty")
        token = access_token.strip()
        kite = self._kite_factory(self.config.api_key)
        kite.set_access_token(token)
        secrets = self._secrets(token)
        try:
            payload = kite.profile()
        except Exception as error:
            if _is_token_error(error):
                raise KiteSessionExpiredError(
                    "Kite access token is invalid or expired. Re-authenticate to obtain a new session."
                ) from error
            if _is_network_error(error):
                raise KiteNetworkError(
                    f"Network error during profile verification: {safe_error_text(error, secrets)}"
                ) from error
            raise KiteProfileError(
                f"Profile verification failed: {safe_error_text(error, secrets)}"
            ) from error
        return _profile_from_payload(payload)

    def verify_stored_session(self):
        """Load the locally stored access_token and verify it via profile()."""
        session = self.token_store.load()
        if session is None:
            raise KiteSessionExpiredError(
                "No stored Kite session found. Run authentication first."
            )
        return self.verify_profile(session.access_token)

    def authenticate(self, *, timeout_seconds=180):
        """Run the local localhost-only OAuth flow, store the token, and verify profile."""
        server = self._callback_server_factory(
            host=self.config.callback_host,
            port=self.config.callback_port,
            callback_path=self.config.callback_path,
        )
        with server:
            login_url = self.get_login_url()
            self._browser_opener(login_url)
            callback = server.wait_for_callback(timeout_seconds=timeout_seconds)

        if callback is None or callback.status != "success" or not callback.request_token:
            reason = callback.reason if callback is not None else "no_callback"
            raise KiteCallbackError(
                f"Kite Connect authorization did not succeed ({reason})"
            )

        session = self.exchange_request_token(callback.request_token)
        stored_path = self.token_store.save(session)
        profile = self.verify_profile(session.access_token)
        return KiteAuthResult(
            message="Kite Connect authentication succeeded.",
            profile=profile,
            token_store_path=str(stored_path),
        )

    def session_status(self) -> dict[str, object]:
        """Return operator-visible Kite session status without exposing tokens."""
        recovery_cmd = r".\.venv\Scripts\python.exe -m src.integrations.kite --timeout-seconds 300"
        try:
            profile = self.verify_stored_session()
            return {
                "valid": True,
                "status": "VALID",
                "user_id": profile.user_id,
                "exchanges": tuple(profile.exchanges),
                "recovery_instruction": None,
            }
        except KiteSessionExpiredError as exc:
            return {
                "valid": False,
                "status": "EXPIRED_OR_MISSING",
                "user_id": None,
                "exchanges": (),
                "error": str(exc),
                "recovery_instruction": f"Run interactive login with 2FA: {recovery_cmd}",
            }

    def logout_local_session(self) -> bool:
        """Invalidate/remove locally persisted Kite session file without printing secrets."""
        path = getattr(self.token_store, "path", None)
        if path is not None and path.exists():
            path.unlink()
            return True
        return False
