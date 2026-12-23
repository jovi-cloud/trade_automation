"""M4.0 broker-authentication models: states, masked identity, session validity and recovery guidance.

Nothing in this module touches the network, the API secret or the access token value. It is imported by the
desktop-side controller, so it must stay free of kiteconnect, .env loading and token-store reads.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, time, timedelta, timezone
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))
# Kite Connect v3 docs (User > access_token): the token expires at 6 AM the next day (regulatory requirement) unless
# invalidated earlier via the API or a master logout from Kite Web, so this is an upper bound, not a guarantee.
SESSION_FLUSH_TIME_IST = time(6, 0)

# Authentication states (desktop-side view of the broker session; independent of market data)
UNKNOWN = "UNKNOWN"
NOT_CONFIGURED = "NOT_CONFIGURED"
DISCONNECTED = "DISCONNECTED"
CONNECTED_UNVERIFIED = "CONNECTED_UNVERIFIED"
CONNECTED_VERIFIED = "CONNECTED_VERIFIED"
EXPIRED = "EXPIRED"
CONNECTING = "CONNECTING"
AWAITING_BROWSER = "AWAITING_BROWSER"
EXCHANGING = "EXCHANGING"
VERIFYING = "VERIFYING"
STORING = "STORING"
DISCONNECTING = "DISCONNECTING"
FAILED = "FAILED"
LIVE_AUTH_NOT_AUTHORISED = "LIVE_AUTH_NOT_AUTHORISED"

STABLE_STATES = (UNKNOWN, NOT_CONFIGURED, DISCONNECTED, CONNECTED_UNVERIFIED, CONNECTED_VERIFIED, EXPIRED, FAILED,
                 LIVE_AUTH_NOT_AUTHORISED)
BUSY_STATES = (CONNECTING, AWAITING_BROWSER, EXCHANGING, VERIFYING, STORING, DISCONNECTING)
STATES = STABLE_STATES + BUSY_STATES
HELPER_PROGRESS_STATES = (AWAITING_BROWSER, EXCHANGING, VERIFYING, STORING)

# Stored-session validity (offline, from token-store metadata only)
SESSION_MISSING = "MISSING"
SESSION_PRESENT = "PRESENT"
SESSION_EXPIRED = "EXPIRED"
SESSION_CORRUPT = "CORRUPT"

# Result / error codes
OK = "OK"
CONFIG_MISSING = "CONFIG_MISSING"
CALLBACK_PORT_IN_USE = "CALLBACK_PORT_IN_USE"
CALLBACK_TIMEOUT = "CALLBACK_TIMEOUT"
CANCELLED = "CANCELLED"
TOKEN_EXCHANGE_FAILED = "TOKEN_EXCHANGE_FAILED"
NETWORK_ERROR = "NETWORK_ERROR"
PROFILE_FAILED = "PROFILE_FAILED"
SESSION_INVALID = "SESSION_INVALID"
ACCOUNT_MISMATCH = "ACCOUNT_MISMATCH"
STORE_ERROR = "STORE_ERROR"
HELPER_CRASHED = "HELPER_CRASHED"
HELPER_TIMEOUT = "HELPER_TIMEOUT"
PROTOCOL_VIOLATION = "PROTOCOL_VIOLATION"
NOT_ACKNOWLEDGED = "NOT_ACKNOWLEDGED"
BUSY = "BUSY"
FIXTURE_PATH_REFUSED = "FIXTURE_PATH_REFUSED"
ERROR_CODES = (OK, CONFIG_MISSING, CALLBACK_PORT_IN_USE, CALLBACK_TIMEOUT, CANCELLED, TOKEN_EXCHANGE_FAILED,
               NETWORK_ERROR, PROFILE_FAILED, SESSION_INVALID, ACCOUNT_MISMATCH, STORE_ERROR, HELPER_CRASHED,
               HELPER_TIMEOUT, PROTOCOL_VIOLATION, NOT_ACKNOWLEDGED, BUSY, FIXTURE_PATH_REFUSED,
               LIVE_AUTH_NOT_AUTHORISED)

RECOVERY_GUIDANCE = {
    OK: "",
    CONFIG_MISSING: "Kite API credentials are not configured for the authentication helper. Add KITE_API_KEY and "
                    "KITE_API_SECRET to the local .env (never to the desktop settings) and try again.",
    CALLBACK_PORT_IN_USE: "The local callback port is in use (another login may be open). Close other login "
                          "windows or helpers and try again.",
    CALLBACK_TIMEOUT: "No authorisation was received from the browser in time. Start the connection again and "
                      "complete the Zerodha login and 2FA within the time limit.",
    CANCELLED: "The Zerodha login was cancelled or not completed. No session was created; start again when ready.",
    TOKEN_EXCHANGE_FAILED: "Zerodha did not accept the authorisation (request tokens are single-use and short-lived). "
                           "Start a fresh connection; do not reuse an old login link.",
    NETWORK_ERROR: "Zerodha could not be reached. Check the internet connection and try again.",
    PROFILE_FAILED: "The account profile could not be verified, so the session was not stored. Try again; if it "
                    "persists, check the Kite Connect app status.",
    SESSION_INVALID: "The stored session is no longer accepted by Zerodha. Reconnect with a fresh login.",
    ACCOUNT_MISMATCH: "The Zerodha account does not match the account expected for this desk. The session was NOT "
                      "stored. Log in with the correct account.",
    STORE_ERROR: "The local session file could not be read or written. Check disk space and permissions; a "
                 "corrupt session file can be cleared with Disconnect.",
    HELPER_CRASHED: "The authentication helper stopped unexpectedly. Try again; if it repeats, check the helper "
                    "log for the error type (it never contains secrets).",
    HELPER_TIMEOUT: "The authentication helper did not finish in time and was stopped. No session change is "
                    "assumed; refresh the status before trying again.",
    PROTOCOL_VIOLATION: "The authentication helper sent an unexpected message, which was discarded for safety. "
                        "Refresh the status and report the issue.",
    NOT_ACKNOWLEDGED: "The collector-recovery warning must be acknowledged before connecting or disconnecting.",
    BUSY: "Another connection operation is already in progress.",
    FIXTURE_PATH_REFUSED: "Fixture mode only writes to a temporary directory; the production session path was "
                          "refused.",
    LIVE_AUTH_NOT_AUTHORISED: "Live Zerodha login from the desktop is not yet authorised by the owner (M4.0 is "
                              "mock-tested only). The existing command-line login remains the operational path.",
}

SUPERVISOR_NOTICE = (
    "Connecting stores a Kite session in the shared session file. The collector supervisor checks that file and, "
    "when it finds a valid session, may start or restart the market-data collector. Disconnecting removes the "
    "session and the supervisor will stop treating authentication as ready. Authentication alone does not mean "
    "market data is flowing: the market-data status is reported separately."
)
MARKET_DATA_INDEPENDENCE_NOTE = ("Broker session and market data are separate: a connected session does not start "
                                 "or confirm the collector, and market-data health is shown from collector evidence "
                                 "only.")


def mask_account_id(user_id: str | None) -> str | None:
    """Masked account identifier (e.g. 'AB1234' -> 'AB**34'); never the full id."""
    if user_id is None:
        return None
    s = str(user_id).strip()
    if not s:
        return None
    if len(s) <= 3:
        return s[0] + "*" * (len(s) - 1)
    if len(s) <= 5:
        return s[0] + "*" * (len(s) - 2) + s[-1]
    return s[:2] + "*" * (len(s) - 4) + s[-2:]


def expected_expiry(created_at: datetime) -> datetime:
    """Next 06:00 IST strictly after the session was created (expected daily token flush)."""
    if created_at.tzinfo is None:
        raise ValueError("created_at must be timezone-aware")
    local = created_at.astimezone(IST)
    flush = datetime.combine(local.date(), SESSION_FLUSH_TIME_IST, tzinfo=IST)
    if local >= flush:
        flush += timedelta(days=1)
    return flush


@dataclass(frozen=True)
class SessionStatus:
    """Offline view of the stored session: masked identity and validity window, never the token."""

    validity: str
    masked_account: str | None = None
    broker: str | None = None
    created_at: str | None = None
    expected_expiry: str | None = None
    seconds_to_expiry: int | None = None
    verified: bool = False
    verified_at: str | None = None
    api_key_hint: str | None = None

    @classmethod
    def from_metadata(cls, *, user_id: str | None, broker: str | None, created_at: datetime,
                      api_key_hint: str | None, now: datetime) -> "SessionStatus":
        exp = expected_expiry(created_at)
        left = int((exp - now).total_seconds())
        return cls(validity=SESSION_PRESENT if left > 0 else SESSION_EXPIRED, masked_account=mask_account_id(user_id),
                   broker=broker, created_at=created_at.astimezone(IST).isoformat(timespec="seconds"),
                   expected_expiry=exp.isoformat(timespec="seconds"), seconds_to_expiry=max(left, 0),
                   api_key_hint=api_key_hint)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SessionStatus":
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__ if k in d})


def state_for_session(status: SessionStatus | None, configured: bool) -> str:
    if not configured:
        return NOT_CONFIGURED
    if status is None or status.validity == SESSION_MISSING:
        return DISCONNECTED
    if status.validity == SESSION_EXPIRED:
        return EXPIRED
    if status.validity == SESSION_CORRUPT:
        return FAILED
    return CONNECTED_VERIFIED if status.verified else CONNECTED_UNVERIFIED


STATE_TEXT = {
    UNKNOWN: "Broker session status not yet checked.",
    NOT_CONFIGURED: "Zerodha is not configured for this desk.",
    DISCONNECTED: "Not connected to Zerodha.",
    CONNECTED_UNVERIFIED: "A Zerodha session is stored and within its expected validity window (not re-verified "
                          "in this check).",
    CONNECTED_VERIFIED: "Connected to Zerodha; the account profile was verified.",
    EXPIRED: "The stored Zerodha session has passed its expected daily expiry; reconnect.",
    CONNECTING: "Starting the secure authentication helper...",
    AWAITING_BROWSER: "Complete the Zerodha login and 2FA in your browser.",
    EXCHANGING: "Authorisation received; establishing the session...",
    VERIFYING: "Verifying the Zerodha account profile...",
    STORING: "Storing the session securely...",
    DISCONNECTING: "Removing the stored session...",
    FAILED: "The last broker-session operation failed.",
    LIVE_AUTH_NOT_AUTHORISED: "Live Zerodha login from the desktop is not yet authorised by the owner.",
}
