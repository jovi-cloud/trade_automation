"""M11A execution authentication.

Documented Kite Connect login and request-token exchange. Read-only account
observation stays independent. Live broker authentication remains gated off.
Secrets, request tokens, access tokens and OTPs are never logged or returned.
Successful authentication never enables order mutation.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from src.broker_auth.gates import LIVE_BROKER_AUTH_ENABLED, READ_ONLY_ACCOUNT_ACCESS_ENABLED
from src.execution.gates import REAL_EXECUTION_AVAILABLE, order_mutation_enabled
from src.execution.m9.contracts import require_aware

IST = ZoneInfo("Asia/Kolkata")
KITE_LOGIN_URL = "https://kite.zerodha.com/connect/login"
KITE_SESSION_TOKEN = "POST /session/token"
KITE_SESSION_LOGOUT = "DELETE /session/token"
KITE_PROFILE = "GET /user/profile"

STATE_DISCONNECTED = "DISCONNECTED"
STATE_LOGIN_REQUIRED = "LOGIN_REQUIRED"
STATE_SESSION_VALID = "SESSION_VALID"
STATE_SESSION_EXPIRED = "SESSION_EXPIRED"
STATE_AUTH_DISABLED = "AUTH_DISABLED"
STATE_AUTH_FAILED = "AUTH_FAILED"


class ExecutionAuthError(RuntimeError):
    """Execution authentication refused or failed closed."""


def documented_login_url(*, api_key_present: bool) -> dict[str, Any]:
    """Return the documented login endpoint without embedding credentials."""
    query = urlencode({"v": "3"})
    return {
        "method": "GET",
        "url": f"{KITE_LOGIN_URL}?{query}",
        "api_key_query_required": True,
        "api_key_present": bool(api_key_present),
        "api_key_included_in_public_url": False,
        "otp_automated": False,
        "detail": "Operator completes Kite login and 2FA. QORVEX does not bypass OTP.",
    }


def session_checksum(api_key: str, request_token: str, api_secret: str) -> str:
    """Documented SHA-256 of api_key + request_token + api_secret. Never logs inputs."""
    if not api_key or not request_token or not api_secret:
        raise ExecutionAuthError("checksum_inputs_missing")
    material = f"{api_key}{request_token}{api_secret}".encode("utf-8")
    return sha256(material).hexdigest()


def expected_access_token_expiry(login_time: datetime) -> datetime:
    """Kite access tokens expire at 06:00 IST on the next calendar morning."""
    require_aware(login_time, "login_time")
    local = login_time.astimezone(IST)
    candidate = datetime(local.year, local.month, local.day, 6, 0, tzinfo=IST)
    if local >= candidate:
        candidate = candidate + timedelta(days=1)
    return candidate


def redact_auth_payload(payload: Mapping[str, Any] | None) -> dict[str, Any]:
    data = dict(payload or {})
    redacted = {}
    for key, value in data.items():
        lowered = str(key).lower()
        if any(token in lowered for token in ("secret", "token", "password", "otp", "checksum")):
            redacted[key] = "REDACTED"
        else:
            redacted[key] = value
    redacted["secrets_exposed"] = False
    return redacted


@dataclass
class ExecutionAuthSession:
    state: str
    login_time: datetime | None = None
    expires_at: datetime | None = None
    provenance: str = "EXECUTION_AUTH"
    user_id_masked: str | None = None
    last_error: str | None = None

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "login_time": None if self.login_time is None else self.login_time.isoformat(),
            "expires_at": None if self.expires_at is None else self.expires_at.isoformat(),
            "provenance": self.provenance,
            "user_id_masked": self.user_id_masked,
            "last_error": self.last_error,
            "tokens_exposed": False,
        }


class ExecutionAuthController:
    """Independent execution-auth lifecycle. Does not reuse the read-only session as execution proof."""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
        credential_probe: Callable[[], Mapping[str, Any]] | None = None,
        token_exchange: Callable[[Mapping[str, str]], Mapping[str, Any]] | None = None,
    ) -> None:
        self._clock = clock or (lambda: datetime.now(tz=IST))
        self._credential_probe = credential_probe
        self._token_exchange = token_exchange
        self._session = ExecutionAuthSession(state=STATE_DISCONNECTED)

    def public_status(self, *, now: datetime | None = None) -> dict[str, Any]:
        stamp = now or self._clock()
        require_aware(stamp, "now")
        credentials = self._probe_credentials()
        session = self._session
        expired = bool(session.expires_at and stamp >= session.expires_at)
        if expired and session.state == STATE_SESSION_VALID:
            session = ExecutionAuthSession(
                state=STATE_SESSION_EXPIRED,
                login_time=session.login_time,
                expires_at=session.expires_at,
                provenance=session.provenance,
                user_id_masked=session.user_id_masked,
                last_error="session_expired",
            )
            self._session = session
        auth_enabled = bool(LIVE_BROKER_AUTH_ENABLED)
        state = session.state
        if not auth_enabled and state in {STATE_DISCONNECTED, STATE_SESSION_EXPIRED}:
            display_state = STATE_AUTH_DISABLED if state == STATE_DISCONNECTED else STATE_SESSION_EXPIRED
        else:
            display_state = state
        if display_state in {STATE_DISCONNECTED, STATE_AUTH_DISABLED, STATE_SESSION_EXPIRED}:
            operator_step = "OWNER_LOGIN_REQUIRED"
        else:
            operator_step = "NONE"
        return {
            "as_of": stamp.isoformat(),
            "execution_auth_state": display_state,
            "connection_state": "CONNECTED" if display_state == STATE_SESSION_VALID else "DISCONNECTED",
            "read_only_account_access_enabled": bool(READ_ONLY_ACCOUNT_ACCESS_ENABLED),
            "live_broker_auth_enabled": auth_enabled,
            "execution_authentication_enabled": False,
            "authentication_enables_execution": False,
            "real_execution_available": bool(REAL_EXECUTION_AVAILABLE),
            "order_mutation_enabled": bool(order_mutation_enabled()),
            "daily_fresh_login_required": True,
            "fresh_login_required": display_state != STATE_SESSION_VALID,
            "operator_boundary": operator_step,
            "login": documented_login_url(api_key_present=bool(credentials.get("api_key_present"))),
            "session": session.to_public_dict(),
            "credentials": {
                "api_key_present": bool(credentials.get("api_key_present")),
                "app_credential_configured": bool(credentials.get("api_secret_present")),
                "secrets_in_source": False,
                "secrets_logged": False,
            },
            "documented_exchange": KITE_SESSION_TOKEN,
            "documented_logout": KITE_SESSION_LOGOUT,
            "documented_profile": KITE_PROFILE,
            "provenance": "EXECUTION_AUTH",
            "read_only_session_is_not_execution_auth": True,
            "otp_retained": False,
            "tokens_exposed": False,
        }

    def prepare_login(self, *, now: datetime | None = None) -> dict[str, Any]:
        status = self.public_status(now=now)
        if not LIVE_BROKER_AUTH_ENABLED:
            status["execution_auth_state"] = STATE_AUTH_DISABLED
            status["operator_boundary"] = "OWNER_LOGIN_REQUIRED"
            status["paused_at_login_boundary"] = True
            status["login_started"] = False
            status["detail"] = "LIVE_BROKER_AUTH_ENABLED remains False; login workflow is prepared only"
            return status
        status["paused_at_login_boundary"] = True
        status["login_started"] = False
        return status

    def exchange_request_token(
        self,
        *,
        request_token: str,
        now: datetime | None = None,
        api_key: str = "",
        api_secret: str = "",
    ) -> dict[str, Any]:
        stamp = now or self._clock()
        require_aware(stamp, "now")
        if not LIVE_BROKER_AUTH_ENABLED:
            self._session = ExecutionAuthSession(
                state=STATE_AUTH_DISABLED,
                last_error="live_broker_auth_disabled",
            )
            raise ExecutionAuthError("live_broker_auth_disabled")
        if not request_token:
            raise ExecutionAuthError("request_token_missing")
        checksum = session_checksum(api_key, request_token, api_secret)
        if self._token_exchange is None:
            raise ExecutionAuthError("token_exchange_transport_missing")
        raw = self._token_exchange(
            {
                "api_key": api_key,
                "request_token": request_token,
                "checksum": checksum,
            }
        )
        login_time = stamp
        expiry = expected_access_token_expiry(login_time)
        user_id = str((raw or {}).get("user_id") or "")
        masked = None if not user_id else f"{user_id[:2]}***"
        self._session = ExecutionAuthSession(
            state=STATE_SESSION_VALID,
            login_time=login_time,
            expires_at=expiry,
            user_id_masked=masked,
        )
        public = self.public_status(now=stamp)
        public["exchange_response"] = redact_auth_payload(raw if isinstance(raw, Mapping) else {})
        public["authentication_enables_execution"] = False
        return public

    def disconnect(self, *, now: datetime | None = None) -> dict[str, Any]:
        self._session = ExecutionAuthSession(state=STATE_DISCONNECTED)
        status = self.public_status(now=now)
        status["disconnected"] = True
        return status

    def _probe_credentials(self) -> dict[str, Any]:
        if self._credential_probe is None:
            return {"api_key_present": False, "api_secret_present": False}
        probed = dict(self._credential_probe() or {})
        return {
            "api_key_present": bool(probed.get("api_key_present")),
            "api_secret_present": bool(probed.get("api_secret_present")),
        }


def probe_app_credential_presence() -> dict[str, bool]:
    """Boolean credential presence only. Never returns keys, secrets or tokens."""
    if os.environ.get("QORVEX_ISOLATED_TEST_RUN", "").strip() == "1":
        return {"api_key_present": False, "api_secret_present": False}
    key_present = bool(str(os.environ.get("KITE_API_KEY") or "").strip())
    secret_present = bool(str(os.environ.get("KITE_API_SECRET") or "").strip())
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if env_path.is_file():
        try:
            from dotenv import dotenv_values

            values = dotenv_values(env_path)
            key_present = key_present or bool(str(values.get("KITE_API_KEY") or "").strip())
            secret_present = secret_present or bool(str(values.get("KITE_API_SECRET") or "").strip())
        except Exception:  # noqa: BLE001 - missing/unreadable config fails closed
            pass
    return {"api_key_present": key_present, "api_secret_present": secret_present}


def assess_execution_authentication(
    *,
    now: datetime,
    read_only_account: Mapping[str, Any] | None = None,
    execution_session: Mapping[str, Any] | None = None,
    credential_probe: Callable[[], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    require_aware(now, "now")
    controller = ExecutionAuthController(
        clock=lambda: now,
        credential_probe=credential_probe or probe_app_credential_presence,
    )
    status = controller.public_status(now=now)
    account = dict(read_only_account or {})
    session = dict(execution_session or {})
    status["read_only_observation"] = {
        "connection_state": account.get("connection_state") or "UNAVAILABLE",
        "freshness": account.get("freshness") or "UNAVAILABLE",
        "genuine": account.get("genuine") is True,
        "provenance": "READ_ONLY_ACCOUNT",
    }
    status["execution_session_supplied"] = bool(session)
    status["execution_auth_valid"] = status["execution_auth_state"] == STATE_SESSION_VALID
    return status
